"""
Admin panel — operatsion markaz, iz (trace), provayder operatsiyalari,
zaxira va texnik xizmat, kalendar istisnolari va ommaviy tarif o'zgarishi.

Har bir yozuv amali: ruxsat → qamrov (404) → domen servisi → audit.
"""

from __future__ import annotations

import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework.response import Response

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.models import BillingCalendarException, DailyCharge
from apps.contracts.models import ContractStatus, RentalContract
from apps.payments.constants import PaymentStatus, WebhookProcessingStatus
from apps.payments.models import Payment, PaymentWebhookEvent, ProviderTransaction
from apps.reports import metrics, operations_center, trace
from apps.reports.analytics.common import iso, paginate_list
from apps.reports.cash_chain_views import EXPORT_LIMIT, wants_csv
from apps.reports.analytics_views import csv_response
from apps.reports.models import MaintenanceNote, RiskReview, RiskReviewStatus
from apps.reports.periods import _parse_date
from apps.reports.scope import build_admin_scope, scope_from_request
from apps.roles.constants import Permission, Role
from core.admin_views import AdminAPIView
from core.dates import business_today
from core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from core.pagination import DefaultPagination

SYSTEM_ROLES = {Role.OWNER, Role.SUPER_ADMIN}


# ================================================================ qarz izi
def _trace_response(request, payload):
    qs = payload.pop("queryset")
    today = business_today()
    if wants_csv(request):
        rows = trace.charge_rows(qs[:EXPORT_LIMIT], today)
        return csv_response(
            "qarz-izi.csv",
            ["Kun", "Joy", "To'lanadi (tiyin)", "To'langan (tiyin)", "Qoldiq (tiyin)", "Holat", "Yoshi (kun)", "To'lovlar"],
            ([r["billing_date"], r["place"], r["payable_tiyin"], r["paid_tiyin"], r["remaining_tiyin"], r["status"],
              r["age_days"] or "", " ".join(a["payment_public_id"][:8] for a in r["allocations"])] for r in rows),
        )
    paginator = DefaultPagination()
    page = paginator.paginate_queryset(qs, request)
    response = paginator.get_paginated_response(trace.charge_rows(page, today))
    response.data.update(payload)
    return response


class SellerDebtTraceView(AdminAPIView):
    """GET admin/sellers/<user uuid>/debt-trace/?tenant&date_from&date_to&status[&export=csv]"""

    required_permission = Permission.BILLING_VIEW

    def get(self, request, public_id):
        from apps.tenants.models import Tenant
        from apps.users.views_admin import _visible_users

        user = _visible_users(request.access).filter(public_id=public_id).first()
        if user is None:
            raise NotFoundError("Sotuvchi topilmadi.")
        tenant_ids = list(Tenant.objects.filter(user=user).values_list("id", flat=True))
        if request.query_params.get("tenant"):
            try:
                wanted = int(request.query_params["tenant"])
            except ValueError as exc:
                raise ValidationError("tenant butun son bo'lishi kerak.") from exc
            tenant_ids = [t for t in tenant_ids if t == wanted]
        payload = trace.debt_trace(scope_from_request(request), tenant_ids=tenant_ids, params=request.query_params)
        return _trace_response(request, payload)


class ContractDebtTraceView(AdminAPIView):
    """GET admin/contracts/<uuid>/debt-trace/ — kunlar + hisoblanmagan kunlar sababi."""

    required_permission = Permission.BILLING_VIEW

    def get(self, request, public_id):
        from apps.reports.structure_views import _contract_or_404

        contract = _contract_or_404(request, public_id)
        payload = trace.debt_trace(scope_from_request(request), contract=contract, params=request.query_params)
        today = business_today()
        date_to = _parse_date(request.query_params.get("date_to"), "date_to") or today
        date_from = _parse_date(request.query_params.get("date_from"), "date_from") or max(contract.start_date, date_to - timedelta(days=60))
        payload["gaps"] = trace.contract_gaps(contract, date_from, date_to)
        return _trace_response(request, payload)


# ================================================================ ish navbati
class WorkQueueView(AdminAPIView):
    """GET admin/work-queue/?category&priority"""

    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        items = operations_center.work_queue(scope_from_request(request), request.access)
        summary = {}
        for item in items:
            bucket = summary.setdefault(item["category"], {"count": 0, "high": 0, "amount_tiyin": 0})
            bucket["count"] += 1
            bucket["high"] += item["priority"] == "high"
            bucket["amount_tiyin"] += item["amount_tiyin"] or 0
        params = request.query_params
        if params.get("category"):
            items = [i for i in items if i["category"] == params["category"]]
        if params.get("priority"):
            items = [i for i in items if i["priority"] == params["priority"]]
        return Response({**paginate_list(request, items, default_size=50), "summary": summary,
                         "categories": operations_center.WORK_CATEGORIES})


# ================================================================ risk
class RiskOverviewView(AdminAPIView):
    """GET admin/risk/overview/?type&severity&status"""

    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        events = operations_center.with_reviews(
            operations_center.risk_events(scope_from_request(request), request.access)
        )
        summary = {
            "open": sum(1 for e in events if e["status"] == "OPEN"),
            "high_open": sum(1 for e in events if e["status"] == "OPEN" and e["severity"] == "high"),
            "acknowledged": sum(1 for e in events if e["status"] == "ACKNOWLEDGED"),
            "resolved": sum(1 for e in events if e["status"] == "RESOLVED"),
            "by_type": {},
        }
        for e in events:
            if e["status"] != "RESOLVED":
                summary["by_type"][e["type"]] = summary["by_type"].get(e["type"], 0) + 1
        params = request.query_params
        for key in ("type", "severity", "status"):
            if params.get(key):
                events = [e for e in events if e[key] == params[key]]
        return Response({**paginate_list(request, events), "summary": summary, "types": operations_center.RISK_TYPES})


class RiskReviewView(AdminAPIView):
    """
    POST admin/risk/events/<key>/review/ — {status: ACKNOWLEDGED|RESOLVED, note}

    Qaror hodisaning hozirgi barmoq izi bilan saqlanadi. Holat o'zgarsa
    (qoldiq yana oshsa va h.k.) hodisa avtomatik qayta ochiladi.
    """

    required_permission = Permission.CASH_DISPUTE_RESOLVE

    def post(self, request, key):
        status = (request.data.get("status") or "").upper()
        if status not in RiskReviewStatus.values:
            raise ValidationError("status: ACKNOWLEDGED yoki RESOLVED.")
        note = (request.data.get("note") or "").strip()
        if len(note) < 3:
            raise ValidationError("Izoh majburiy (kamida 3 belgi).")
        event = next(
            (e for e in operations_center.risk_events(scope_from_request(request), request.access) if e["key"] == key),
            None,
        )
        if event is None:
            # Qamrovdan tashqari yoki allaqachon yo'qolgan hodisa.
            raise NotFoundError("Risk hodisasi topilmadi.")
        existing = RiskReview.objects.filter(key=key).first()
        before = {"status": existing.status, "note": existing.note} if existing else None
        RiskReview.objects.update_or_create(
            key=key,
            defaults={"fingerprint": event["fingerprint"], "status": status, "note": note[:500],
                      "reviewed_by": request.user, "reviewed_at": timezone.now()},
        )
        audit.record(
            AuditAction.RISK_REVIEWED, actor=request.user, entity_type="RiskEvent", entity_id=key[:64],
            before=before, after={"status": status, "note": note[:200]},
            metadata={"type": event["type"], "severity": event["severity"], "amount_tiyin": event["amount_tiyin"]},
        )
        return Response({"key": key, "status": status})


# ================================================================ faollik
class ActivityView(AdminAPIView):
    """GET admin/activity/?type&search&date_from&date_to — audit asosidagi lenta (qamrov bilan)."""

    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        from apps.reports.views import _attach_entity_links, _scoped_audit
        from apps.users.serializers import AuditLogSerializer

        access = request.access
        allowed_types = dict(operations_center.ACTIVITY_TYPES)
        if not access.has_permission(Permission.AUDIT_VIEW):
            allowed_types.pop("security", None)
        kind = request.query_params.get("type")
        actions = allowed_types.get(kind) if kind else tuple(a for group in allowed_types.values() for a in group)
        if actions is None:
            raise ValidationError("Noma'lum faollik turi.")
        qs = _scoped_audit(AuditLog.objects.filter(action__in=actions), access,
                           include_system=bool(access.roles & {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}))
        params = request.query_params
        if params.get("search"):
            qs = qs.filter(actor_label__icontains=params["search"])
        date_from = _parse_date(params.get("date_from"), "date_from")
        date_to = _parse_date(params.get("date_to"), "date_to")
        if date_from:
            qs = qs.filter(created_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(created_at__date__lte=date_to)
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(qs.order_by("-created_at"), request, view=self)
        rows = list(AuditLogSerializer(page, many=True).data)
        _attach_entity_links(rows, access)
        category_of = {a: k for k, group in allowed_types.items() for a in group}
        from apps.audit.constants import AuditAction as A

        labels = dict(A.choices)
        for row in rows:
            row["category"] = category_of.get(row["action"])
            row["label"] = labels.get(row["action"], row["action"])
        response = paginator.get_paginated_response(rows)
        response.data["types"] = list(allowed_types)
        return response


# ================================================================ provayder operatsiyalari
SENSITIVE_KEYS = ("sign", "token", "key", "secret", "password", "card", "pan", "cvv", "authorization")


def _redact(value):
    if isinstance(value, dict):
        return {k: ("***" if any(s in k.lower() for s in SENSITIVE_KEYS) else _redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


class ProviderOverviewView(AdminAPIView):
    """GET admin/providers/overview/ — Payme/Click holati, callback kodlari, takrorlar."""

    required_permission = Permission.PAYMENT_VIEW

    def get(self, request):
        now = timezone.now()
        week = now - timedelta(days=7)
        day = now - timedelta(hours=24)
        visible = metrics.payments(scope_from_request(request)).values("id")
        org_level = bool(request.access.roles & {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR})
        hooks = PaymentWebhookEvent.objects.filter(Q(payment_id__in=visible) | (Q(payment__isnull=True) if org_level else Q(pk__in=[])))
        providers = []
        for code, enabled, env in (("PAYME", settings.PAYME_ENABLED, settings.PAYME_ENV), ("CLICK", settings.CLICK_ENABLED, settings.CLICK_ENV)):
            pays = Payment.objects.filter(id__in=visible, provider=code)
            stats = pays.filter(created_at__gte=week).aggregate(
                confirmed=Count("id", filter=Q(status=PaymentStatus.CONFIRMED)),
                pending=Count("id", filter=Q(status=PaymentStatus.PENDING)),
                failed=Count("id", filter=Q(status=PaymentStatus.FAILED)),
                reversed=Count("id", filter=Q(status=PaymentStatus.REVERSED)),
            )
            ph = hooks.filter(provider=code)
            codes = list(ph.filter(received_at__gte=week).values("response_code", "processing_status").annotate(n=Count("id")).order_by("-n")[:20])
            total = sum(stats.values())
            providers.append({
                "provider": code,
                "enabled": bool(enabled),
                "environment": env,
                "stats_7d": stats,
                "success_rate": round(stats["confirmed"] * 100 / total, 1) if total else None,
                "last_success_at": iso(pays.filter(status=PaymentStatus.CONFIRMED).aggregate(t=Max("confirmed_at"))["t"]),
                "last_callback_at": iso(ph.aggregate(t=Max("received_at"))["t"]),
                "callbacks_24h": ph.filter(received_at__gte=day).count(),
                "failed_callbacks_24h": ph.filter(received_at__gte=day, processing_status__in=[WebhookProcessingStatus.REJECTED, WebhookProcessingStatus.FAILED]).count(),
                "duplicates_7d": ph.filter(received_at__gte=week, processing_status=WebhookProcessingStatus.DUPLICATE).count(),
                "response_codes_7d": codes,
            })
        return Response({
            "checked_at": now.isoformat(),
            "providers": providers,
            "settings": {
                "mock_provider_enabled": bool(settings.PAYMENT_MOCK_PROVIDER_ENABLED),
                "payme_fiscal_configured": bool(settings.PAYME_IKPU_CODE),
                "payment_session_ttl_seconds": settings.PAYMENT_SESSION_TTL_SECONDS,
                "pending_alert_minutes": settings.PAYMENT_PENDING_ALERT_MINUTES,
                "min_amount_tiyin": settings.PAYMENT_MIN_AMOUNT_TIYIN,
                "max_amount_tiyin": settings.PAYMENT_MAX_AMOUNT_TIYIN,
            },
        })


class ProviderTransactionDetailView(AdminAPIView):
    """
    GET admin/payments/provider-events/transactions/<id>/ — xom so'rov (NIQOBLANGAN).

    Imzo, token, kalit va karta ma'lumotiga o'xshash har qanday kalit `***`
    bilan almashtiriladi. Faqat tashkilot darajasidagi rol yoki to'lov qamrovda bo'lsa.
    """

    required_permission = Permission.PAYMENT_VIEW

    def get(self, request, pk):
        visible = metrics.payments(scope_from_request(request)).values("id")
        tx = ProviderTransaction.objects.select_related("payment").filter(pk=pk, payment_id__in=visible).first()
        if tx is None:
            raise NotFoundError("Tranzaksiya topilmadi.")
        return Response({
            "id": tx.id, "provider": tx.provider, "provider_event_id": tx.provider_event_id,
            "provider_reference": tx.provider_reference or None, "status": tx.status,
            "provider_state": tx.provider_state, "cancel_reason": tx.cancel_reason,
            "amount_tiyin": tx.amount_tiyin, "received_at": iso(tx.received_at),
            "performed_at": iso(tx.performed_at), "cancelled_at": iso(tx.cancelled_at),
            "payment_public_id": str(tx.payment.public_id), "payment_status": tx.payment.status,
            "raw_payload": _redact(tx.raw_payload or {}),
            "fiscal_data": _redact(tx.fiscal_data or {}),
        })


# ================================================================ zaxira va texnik xizmat
SERVICE_UNITS = (
    "boyterakpay-api", "boyterakpay-bot", "boyterakpay-notification-worker",
    "boyterakpay-billing.timer", "boyterakpay-backup.timer", "boyterakpay-reconcile.timer",
    "boyterakpay-payments-reconcile.timer", "boyterakpay-reminders.timer",
)


def _unit_status(unit: str) -> dict:
    """systemctl — faqat ro'yxatdagi nomlar, argumentlar qat'iy (in'ektsiya yo'q)."""
    if shutil.which("systemctl") is None:
        return {"unit": unit, "active": None, "since": None}
    try:
        result = subprocess.run(
            ["systemctl", "show", unit, "--property=ActiveState,SubState,ActiveEnterTimestamp"],
            capture_output=True, text=True, timeout=3, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return {"unit": unit, "active": None, "since": None}
    props = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    return {"unit": unit, "active": props.get("ActiveState"), "sub": props.get("SubState"),
            "since": props.get("ActiveEnterTimestamp") or None}


def _require_system_role(request) -> None:
    if not (request.access.roles & SYSTEM_ROLES):
        raise PermissionDeniedError("Bu amal faqat Egasi yoki Bosh administrator uchun.")


class MaintenanceView(AdminAPIView):
    """GET admin/maintenance/ — DB hajmi, kesh, zaxira ro'yxati, servislar, izohlar."""

    required_permission = Permission.BILLING_HEALTH_VIEW

    def get(self, request):
        from core.database_backup import latest_backup

        db_path = Path(settings.DATABASES["default"]["NAME"])
        sizes = {suffix or "db": (db_path.with_name(db_path.name + suffix).stat().st_size
                                  if db_path.with_name(db_path.name + suffix).exists() else 0)
                 for suffix in ("", "-wal", "-shm")}
        cache_rows = None
        location = settings.CACHES["default"].get("LOCATION", "")
        if settings.CACHES["default"]["BACKEND"].endswith("DatabaseCache") and location:
            try:
                with connection.cursor() as cursor:
                    cursor.execute(f"SELECT COUNT(*) FROM {connection.ops.quote_name(location)}")
                    cache_rows = cursor.fetchone()[0]
            except Exception:  # noqa: BLE001 — kesh jadvali yo'qligi sahifani yiqitmasin
                cache_rows = None
        backups = []
        if settings.BACKUP_DIR:
            directory = Path(settings.BACKUP_DIR).expanduser()
            if directory.is_dir():
                for path in sorted(directory.glob("*.sqlite3"), reverse=True)[:10]:
                    backups.append({"name": path.name, "size_bytes": path.stat().st_size,
                                    "checksum_file": path.with_name(path.name + ".sha256").exists()})
        latest = latest_backup(Path(settings.BACKUP_DIR).expanduser()) if settings.BACKUP_DIR else None
        return Response({
            "database": {"size_bytes": sizes["db"], "wal_bytes": sizes["-wal"], "shm_bytes": sizes["-shm"]},
            "cache": {"backend": settings.CACHES["default"]["BACKEND"].rsplit(".", 1)[-1], "entries": cache_rows,
                      "max_entries": settings.CACHES["default"].get("OPTIONS", {}).get("MAX_ENTRIES")},
            "backups": backups,
            "latest_backup_at": latest[1].isoformat() if latest else None,
            "offsite_enabled": bool(settings.OFFSITE_BACKUP_ENABLED),
            "retention_days": settings.BACKUP_RETENTION_DAYS,
            "services": [_unit_status(u) for u in SERVICE_UNITS],
            "notes": [
                {"id": n.id, "created_at": iso(n.created_at), "category": n.category, "body": n.body,
                 "author": n.created_by.full_name}
                for n in MaintenanceNote.objects.select_related("created_by")[:50]
            ],
            "can_trigger_backup": bool(request.access.roles & SYSTEM_ROLES) and bool(settings.BACKUP_DIR),
        })


class ManualBackupView(AdminAPIView):
    """
    POST admin/maintenance/backup/ — {reason}. Faqat OWNER/SUPER_ADMIN.

    Mavjud `backup_database` buyrug'i bilan AYNAN bir xil (retention, offsite).
    10 daqiqada bir martadan ko'p emas — disk to'lib ketmasin.
    """

    required_permission = Permission.BILLING_HEALTH_VIEW

    def post(self, request):
        from io import StringIO

        from django.core.management import CommandError, call_command

        _require_system_role(request)
        reason = (request.data.get("reason") or "").strip()
        if len(reason) < 3:
            raise ValidationError("Sabab majburiy.")
        if not cache.add("admin_manual_backup_lock", "1", 600):
            raise ConflictError("Oxirgi qo'lda zaxiradan 10 daqiqa o'tmagan.")
        out = StringIO()
        try:
            call_command("backup_database", stdout=out)
        except CommandError as exc:
            cache.delete("admin_manual_backup_lock")
            raise ConflictError(f"Zaxira yaratilmadi: {exc}") from exc
        line = out.getvalue().strip().splitlines()[-1] if out.getvalue().strip() else ""
        audit.record(AuditAction.MANUAL_BACKUP_CREATED, actor=request.user, entity_type="Backup",
                     metadata={"reason": reason[:200], "result": line[:300]})
        return Response({"result": line})


class MaintenanceNoteView(AdminAPIView):
    """POST admin/maintenance/notes/ — {body, category}"""

    required_permission = Permission.BILLING_HEALTH_VIEW

    def post(self, request):
        _require_system_role(request)
        body = (request.data.get("body") or "").strip()
        if len(body) < 3:
            raise ValidationError("Izoh matni majburiy.")
        category = (request.data.get("category") or "GENERAL").upper()[:24]
        note = MaintenanceNote.objects.create(body=body[:2000], category=category, created_by=request.user)
        audit.record(AuditAction.MAINTENANCE_NOTE_ADDED, actor=request.user, entity_type="MaintenanceNote",
                     entity_id=note.id, after={"category": category})
        return Response({"id": note.id}, status=201)


# ================================================================ kalendar istisnolari
def _market_or_404(request, market_id):
    from apps.markets.models import Market

    market = Market.objects.filter(pk=market_id).first()
    if market is None or market.id not in build_admin_scope(request.access).market_ids:
        raise NotFoundError("Bozor topilmadi.")
    return market


def _last_billed_in_market(market_id):
    return DailyCharge.objects.filter(market_place__sector__market_id=market_id).aggregate(d=Max("billing_date"))["d"]


class CalendarExceptionListView(AdminAPIView):
    """GET/POST admin/billing/calendar-exceptions/"""

    required_permission = Permission.BILLING_VIEW

    def get(self, request):
        scope = build_admin_scope(request.access)
        qs = BillingCalendarException.objects.filter(market_id__in=sorted(scope.market_ids)).select_related("market", "created_by")
        if request.query_params.get("market"):
            qs = qs.filter(market_id=request.query_params["market"])
        if request.query_params.get("upcoming") == "1":
            qs = qs.filter(date__gte=business_today())
        return Response(paginate_list(request, [
            {"id": e.id, "market": e.market.name, "market_id": e.market_id, "date": e.date.isoformat(), "kind": e.kind,
             "alternate_rate_tiyin": e.alternate_rate_tiyin, "reason": e.reason,
             "created_by": e.created_by.full_name if e.created_by_id else None,
             "removable": e.date > (_last_billed_in_market(e.market_id) or e.date - timedelta(days=1))}
            for e in qs.order_by("-date")
        ]))

    def post(self, request):
        if not request.access.has_permission(Permission.BILLING_RATE_MANAGE):
            raise PermissionDeniedError("billing.rate_manage ruxsati kerak.")
        market = _market_or_404(request, request.data.get("market_id"))
        day = _parse_date(request.data.get("date"), "date")
        if day is None:
            raise ValidationError("Sana majburiy.")
        last = _last_billed_in_market(market.id)
        if day <= max(business_today() - timedelta(days=1), last or day - timedelta(days=1)):
            raise ValidationError("Istisno faqat hali hisoblanmagan kelajak kunlarga qo'shiladi.")
        kind = (request.data.get("kind") or "").upper()
        if kind not in ("NO_CHARGE", "MARKET_CLOSED", "ALTERNATE_RATE"):
            raise ValidationError("Noma'lum tur.")
        rate = request.data.get("alternate_rate_tiyin") if kind == "ALTERNATE_RATE" else None
        if kind == "ALTERNATE_RATE" and (isinstance(rate, bool) or not isinstance(rate, int) or rate <= 0):
            raise ValidationError("Boshqa stavka musbat butun tiyin bo'lishi kerak.")
        reason = (request.data.get("reason") or "").strip()
        if len(reason) < 3:
            raise ValidationError("Sabab majburiy.")
        if BillingCalendarException.objects.filter(market=market, date=day).exists():
            raise ConflictError("Bu kunga istisno allaqachon bor.")
        exception = BillingCalendarException.objects.create(
            market=market, date=day, kind=kind, alternate_rate_tiyin=rate, reason=reason[:200], created_by=request.user
        )
        audit.record(AuditAction.CALENDAR_EXCEPTION_CREATED, actor=request.user, entity_type="BillingCalendarException",
                     entity_id=exception.id, after={"market": market.code, "date": str(day), "kind": kind, "alternate_rate_tiyin": rate},
                     metadata={"reason": reason[:200]})
        return Response({"id": exception.id}, status=201)


class CalendarExceptionRemoveView(AdminAPIView):
    """POST admin/billing/calendar-exceptions/<id>/remove/ — {reason}. Faqat hisoblanmagan kun."""

    required_permission = Permission.BILLING_RATE_MANAGE

    def post(self, request, pk):
        scope = build_admin_scope(request.access)
        exception = BillingCalendarException.objects.filter(pk=pk, market_id__in=sorted(scope.market_ids)).first()
        if exception is None:
            raise NotFoundError("Istisno topilmadi.")
        last = _last_billed_in_market(exception.market_id)
        if last and exception.date <= last:
            raise ConflictError("Bu kun allaqachon hisoblangan — istisnoni olib tashlab bo'lmaydi.")
        reason = (request.data.get("reason") or "").strip()
        if len(reason) < 3:
            raise ValidationError("Sabab majburiy.")
        before = {"date": str(exception.date), "kind": exception.kind, "alternate_rate_tiyin": exception.alternate_rate_tiyin}
        audit.record(AuditAction.CALENDAR_EXCEPTION_REMOVED, actor=request.user, entity_type="BillingCalendarException",
                     entity_id=exception.id, before=before, metadata={"reason": reason[:200]})
        exception.delete()
        return Response({"removed": True})


# ================================================================ ommaviy tarif
class BulkRateChangeView(AdminAPIView):
    """
    POST admin/rates/bulk-change/ — sektor yoki bozor bo'yicha tarif o'zgarishi.

    {sector_id|market_id, mode: "set"|"percent", amount_tiyin|percent, valid_from, reason, preview: bool}

    `preview=true` — hech narsa yozmaydi, har shartnoma uchun eski/yangi
    tarif va hisoblashga ta'sirini qaytaradi. Qo'llashda har shartnoma
    `change_rate()` orqali (xuddi bitta shartnomadek) — hammasi bitta
    tranzaksiyada: biri xato bo'lsa, hech biri o'zgarmaydi.
    Foiz: yangi = eski × (100 + p) / 100, butun so'mgacha yaxlitlanadi.
    """

    required_permission = Permission.BILLING_RATE_MANAGE

    def post(self, request):
        from apps.billing import services_admin as billing_admin
        from apps.billing.rates import get_effective_rate

        scope = build_admin_scope(request.access)
        data = request.data
        contracts = RentalContract.objects.filter(status=ContractStatus.ACTIVE).select_related("market_place__sector", "tenant")
        if data.get("sector_id"):
            if int(data["sector_id"]) not in scope.sector_ids:
                raise NotFoundError("Sektor topilmadi.")
            contracts = contracts.filter(market_place__sector_id=data["sector_id"])
        elif data.get("market_id"):
            if int(data["market_id"]) not in scope.market_ids:
                raise NotFoundError("Bozor topilmadi.")
            contracts = contracts.filter(market_place__sector__market_id=data["market_id"])
        else:
            raise ValidationError("sector_id yoki market_id majburiy.")
        valid_from = _parse_date(data.get("valid_from"), "valid_from")
        if valid_from is None:
            raise ValidationError("valid_from majburiy.")
        mode = data.get("mode")
        value = data.get("amount_tiyin") if mode == "set" else data.get("percent")
        if mode not in ("set", "percent") or isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError("mode=set (amount_tiyin) yoki mode=percent (percent) — butun son.")
        if mode == "set" and value <= 0:
            raise ValidationError("Tarif musbat bo'lishi kerak.")
        if mode == "percent" and not -90 <= value <= 300:
            raise ValidationError("Foiz −90…300 oralig'ida bo'lishi kerak.")

        rows = []
        for contract in contracts.order_by("market_place__code"):
            try:
                current = get_effective_rate(contract, valid_from).amount_tiyin
            except Exception:  # noqa: BLE001 — jadval xatosi preview'da ko'rsatiladi
                current = None
            if current is None:
                new = None
            elif mode == "set":
                new = value
            else:
                new = ((current * (100 + value) + 5000) // 10000) * 100
            earliest = billing_admin._first_changeable_day(contract)
            reason = None
            if current is None:
                reason = "Stavka jadvalida xato"
            elif valid_from < earliest:
                reason = f"{earliest} dan oldin o'zgartirilmaydi"
            elif new == current:
                reason = "Tarif o'zgarmaydi"
            rows.append({
                "contract_public_id": str(contract.public_id), "place": contract.market_place.code,
                "seller": contract.tenant.name, "current_tiyin": current, "new_tiyin": new,
                "delta_tiyin": (new - current) if (new is not None and current is not None) else None,
                "eligible": reason is None, "skip_reason": reason,
            })
        eligible = [r for r in rows if r["eligible"]]
        summary = {
            "contracts": len(rows), "eligible": len(eligible),
            "daily_delta_tiyin": sum(r["delta_tiyin"] for r in eligible),
            "monthly_delta_tiyin": sum(r["delta_tiyin"] for r in eligible) * 30,
        }
        if data.get("preview", True):
            return Response({"preview": True, "summary": summary, "results": rows})

        reason_text = (data.get("reason") or "").strip()
        if len(reason_text) < 3:
            raise ValidationError("Sabab majburiy.")
        if not eligible:
            raise ConflictError("O'zgartiriladigan shartnoma yo'q.")
        with transaction.atomic():
            by_id = {str(c.public_id): c for c in contracts}
            for row in eligible:
                billing_admin.change_rate(contract=by_id[row["contract_public_id"]], amount_tiyin=row["new_tiyin"],
                                          valid_from=valid_from, reason=f"Ommaviy: {reason_text}"[:200], actor=request.user)
        return Response({"preview": False, "summary": summary, "applied": len(eligible),
                         "skipped": [r for r in rows if not r["eligible"]]})

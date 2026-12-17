"""Production Admin finance/operations API.

Views are deliberately thin: scoped reads live here, while every financial
mutation delegates to the domain service. No endpoint can mark a payment paid.
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path
import shutil

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.response import Response

from core.admin_views import AdminAPIView


from apps.audit import services as audit_services
from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.cash import services as cash_services
from apps.cash.models import CashDeclaration
from apps.cashbox import services as cashbox_services
from apps.cashbox.constants import HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.collectors import services as collector_services
from apps.collectors.constants import IssueStatus
from apps.collectors.models import CollectorIssue
from apps.markets.models import Market
from apps.notifications.services import delivery_health
from apps.payments import services as payment_services
from apps.payments.constants import PaymentStatus
from apps.payments.models import Payment
from apps.payments.models import CreditEntry, PaymentAllocation
from apps.billing.models import DailyCharge
from apps.billing.selectors import billing_health
from apps.qr_payments.models import PaymentSession
from apps.reports.scope import build_admin_scope
from apps.roles.constants import Permission
from apps.roles.permissions import RequirePermission
from apps.support import services as support_services
from apps.support.constants import MessageAuthorRole, TicketStatus
from apps.support.models import SupportTicket
from core.exceptions import NotFoundError, ValidationError
from core.money import require_tiyin
from core.pagination import DefaultPagination
from core.database_backup import (
    BackupError,
    latest_backup,
    validate_database,
    verify_checksum,
)


def _csv_safe(value):
    """Yagona CSV himoyasi — `analytics_views.csv_safe` (sonlar o'zgarmaydi)."""
    from apps.reports.analytics_views import csv_safe

    return csv_safe(value)


def _date(value, field):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError(f"{field} formati noto'g'ri (YYYY-MM-DD).") from exc


def _paginate(view, request, queryset, serializer):
    paginator = DefaultPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response([serializer(item) for item in page])


def _market_ids(access):
    return build_admin_scope(access).market_ids


# Sektorga bog'langan yozuvlar sektor bo'yicha ham ko'rinadi. Sektor
# darajasidagi rol (SECTOR_MANAGER) boshqa sektorlarning yozuvlarini
# ko'rmasligi uchun bozor filtri YETARLI EMAS — `apps.reports.scope` ga qarang.
_SECTOR_PATHS = {
    Payment: "market_place__sector_id",
    CashDeclaration: "market_place__sector_id",
    PaymentSession: "market_place__sector_id",
    SupportTicket: "market_place__sector_id",
    CollectorIssue: "sector_id",
}


def _market_scope(queryset, request, field="market_id"):
    scope = build_admin_scope(request.access)
    return queryset.filter(scope.entity_q(field, _SECTOR_PATHS.get(queryset.model)))


def _common_filters(queryset, params, *, date_field="created_at"):
    start, end = (
        _date(params.get("date_from"), "date_from"),
        _date(params.get("date_to"), "date_to"),
    )
    lookup = date_field if date_field == "business_date" else f"{date_field}__date"
    if start:
        queryset = queryset.filter(**{f"{lookup}__gte": start})
    if end:
        queryset = queryset.filter(**{f"{lookup}__lte": end})
    return queryset


def _export(queryset, serializer, filename, columns):
    """Ro'yxatni joriy filtr bilan CSV ga (eng ko'pi 10 000 qator, formula injection himoyasi)."""
    from apps.reports.analytics_views import csv_response

    return csv_response(
        filename,
        columns,
        (
            [row.get(c) if row.get(c) is not None else "" for c in columns]
            for row in (serializer(item) for item in queryset[:10_000])
        ),
    )


def _audit(entity_type, entity_id):
    return [
        {
            "created_at": row.created_at.isoformat(),
            "action": row.action,
            "outcome": row.outcome,
            "actor": row.actor_label,
            "metadata": row.metadata,
        }
        for row in AuditLog.objects.filter(
            entity_type=entity_type, entity_id=str(entity_id)
        ).order_by("created_at")[:100]
    ]


class OperationsSummaryView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        stale = timezone.now() - timedelta(minutes=30)
        payments = _market_scope(Payment.objects.all(), request)
        handovers = _market_scope(CashHandover.objects.all(), request)
        cash = _market_scope(CashDeclaration.objects.all(), request)
        tickets = _market_scope(
            SupportTicket.objects.all(), request, "tenant__market_id"
        )
        issues = _market_scope(CollectorIssue.objects.all(), request)
        return Response(
            {
                "stale_payments": payments.filter(
                    status=PaymentStatus.PENDING, created_at__lt=stale
                ).count(),
                "pending_handovers": handovers.filter(
                    status=HandoverStatus.PENDING
                ).count(),
                "open_disputes": cash.filter(status="DISPUTED").count()
                + handovers.filter(status="DISPUTED").count(),
                "open_support": tickets.filter(
                    status__in=TicketStatus.open_statuses()
                ).count(),
                "open_issues": issues.filter(
                    status__in=IssueStatus.open_statuses()
                ).count(),
            }
        )


class BackupHealthView(AdminAPIView):
    """Read-only backup freshness/checksum/integrity; no filesystem path leak."""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_HEALTH_VIEW

    def get(self, request):
        raw = getattr(settings, "BACKUP_DIR", "")
        if not raw:
            return Response(
                {
                    "configured": False,
                    "healthy": False,
                    "reason": "BACKUP_DIR sozlanmagan.",
                }
            )
        row = latest_backup(Path(raw).expanduser().resolve())
        if row is None:
            return Response(
                {"configured": True, "healthy": False, "reason": "Backup topilmadi."}
            )
        path, created_at = row
        age = max(0, int((timezone.localtime() - created_at).total_seconds()))
        max_age = int(getattr(settings, "BACKUP_MAX_AGE_HOURS", 24)) * 3600
        try:
            verify_checksum(path)
            validation = validate_database(path)
            valid, reason = True, ""
        except BackupError:
            validation, valid, reason = (
                None,
                False,
                "Checksum yoki integrity tekshiruvi muvaffaqiyatsiz.",
            )
        return Response(
            {
                "configured": True,
                "healthy": bool(valid and age <= max_age),
                "created_at": created_at.isoformat(),
                "age_seconds": age,
                "size_bytes": validation.size_bytes if validation else None,
                "checksum_valid": valid,
                "fresh": age <= max_age,
                "reason": reason,
            }
        )


class NotificationHealthView(AdminAPIView):
    """Read-only aggregate health; never exposes chat IDs or message bodies."""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_HEALTH_VIEW

    def get(self, request):
        return Response(delivery_health())


class SystemHealthView(AdminAPIView):
    """Authenticated detailed health; public `/health/` stays intentionally minimal."""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_HEALTH_VIEW

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            database_ok = True
        except Exception:  # noqa: BLE001
            database_ok = False

        usage = shutil.disk_usage(settings.BASE_DIR)
        used_percent = (
            round((usage.used / usage.total) * 100, 1) if usage.total else 100.0
        )
        disk_critical = used_percent >= int(settings.DISK_CRITICAL_PERCENT)
        disk_warning = used_percent >= int(settings.DISK_WARNING_PERCENT)
        notifications = delivery_health()
        billing = billing_health()

        backup_configured = bool(settings.BACKUP_DIR)
        backup_fresh = False
        backup_valid = False
        backup_age_seconds = None
        if backup_configured:
            row = latest_backup(Path(settings.BACKUP_DIR).expanduser().resolve())
            if row:
                path, created_at = row
                backup_age_seconds = max(
                    0, int((timezone.localtime() - created_at).total_seconds())
                )
                backup_fresh = (
                    backup_age_seconds <= int(settings.BACKUP_MAX_AGE_HOURS) * 3600
                )
                try:
                    verify_checksum(path)
                    validate_database(path)
                    backup_valid = True
                except BackupError:
                    pass

        stale_before = timezone.now() - timedelta(
            minutes=int(settings.PAYMENT_PENDING_ALERT_MINUTES)
        )
        payments = _market_scope(Payment.objects.all(), request)
        payment_health = {
            "stale_pending": payments.filter(
                status=PaymentStatus.PENDING, created_at__lt=stale_before
            ).count(),
        }
        backup_healthy = backup_configured and backup_fresh and backup_valid
        healthy = all(
            [
                database_ok,
                not disk_critical,
                notifications["healthy"],
                billing["healthy"],
                backup_healthy,
                payment_health["stale_pending"] == 0,
            ]
        )
        return Response(
            {
                "healthy": healthy,
                "database": {"healthy": database_ok},
                "disk": {
                    "healthy": not disk_critical,
                    "warning": disk_warning,
                    "used_percent": used_percent,
                    "free_bytes": usage.free,
                },
                "backup": {
                    "healthy": backup_healthy,
                    "configured": backup_configured,
                    "fresh": backup_fresh,
                    "checksum_and_integrity_valid": backup_valid,
                    "age_seconds": backup_age_seconds,
                    "offsite_configured": bool(settings.OFFSITE_BACKUP_ENABLED),
                },
                "billing": {
                    "healthy": billing["healthy"],
                    "missing_charges_count": billing["missing_charges_count"],
                    "generation_errors": billing["generation_errors"],
                },
                "payments": payment_health,
                "notifications": notifications,
                "environment": _environment_flags(),
                "checked_at": timezone.now().isoformat(),
            }
        )


def _environment_flags() -> dict:
    """
    Muhit bayroqlari — FAQAT MANTIQIY qiymatlar va rejim nomlari.

    Kalit, token, merchant ID, yo'l yoki URL bu yerga HECH QACHON
    qo'shilmaydi: javob brauzerga boradi. «Sozlanganmi?» degan savolga
    `bool(...)` bilan javob beriladi, qiymatning o'zi emas.
    """
    return {
        "debug": bool(settings.DEBUG),
        "payme_enabled": bool(settings.PAYME_ENABLED),
        "payme_env": settings.PAYME_ENV,
        "payme_fiscal_configured": bool(settings.PAYME_IKPU_CODE),
        "click_enabled": bool(settings.CLICK_ENABLED),
        "click_env": settings.CLICK_ENV,
        "mock_provider_enabled": bool(settings.PAYMENT_MOCK_PROVIDER_ENABLED),
        "telegram_notifications_enabled": bool(settings.NOTIFICATIONS_TELEGRAM_ENABLED),
        "offsite_backup_enabled": bool(settings.OFFSITE_BACKUP_ENABLED),
        "backup_configured": bool(settings.BACKUP_DIR),
        "timezone": settings.TIME_ZONE,
        "app_version": getattr(settings, "APP_VERSION", "") or None,
    }


def _qr_row(item):
    status = "EXPIRED" if item.status == "PENDING" and item.is_expired else item.status
    return {
        "public_id": str(item.public_id),
        "created_at": item.created_at.isoformat(),
        "collector": item.collector.full_name,
        "shop": item.market_place.code,
        "sector": item.market_place.sector.code,
        "amount_tiyin": item.amount_tiyin,
        "status": status,
        "expires_at": item.expires_at.isoformat(),
        "first_opened_at": item.first_opened_at.isoformat()
        if item.first_opened_at
        else None,
        "open_count": item.open_count,
        "paid_at": item.paid_at.isoformat() if item.paid_at else None,
        "payment_public_id": str(item.payment.public_id) if item.payment_id else None,
    }


class QRListView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.PAYMENT_VIEW

    def get(self, request):
        qs = _market_scope(PaymentSession.objects.with_related(), request)
        p = request.query_params
        if p.get("status"):
            value = p["status"].upper()
            if value == "EXPIRED":
                qs = qs.filter(status="PENDING", expires_at__lte=timezone.now())
            elif value == "ACTIVE":
                qs = qs.filter(status="PENDING", expires_at__gt=timezone.now())
            else:
                qs = qs.filter(status=value)
        if p.get("market"):
            qs = qs.filter(market_id=p["market"])
        if p.get("sector"):
            qs = qs.filter(market_place__sector_id=p["sector"])
        if p.get("collector"):
            qs = qs.filter(collector_id=p["collector"])
        if p.get("provider"):
            qs = qs.filter(payment__provider=p["provider"].upper())
        if p.get("q"):
            qs = qs.filter(
                Q(market_place__code__icontains=p["q"])
                | Q(tenant__display_name__icontains=p["q"])
            )
        qs = _common_filters(qs, p)
        return _paginate(self, request, qs.order_by("-created_at"), _qr_row)


class QRDetailView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.PAYMENT_VIEW

    def get(self, request, public_id):
        item = (
            _market_scope(PaymentSession.objects.with_related(), request)
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("QR sessiya topilmadi.")
        return Response(
            {**_qr_row(item), "audit_timeline": _audit("PaymentSession", item.id)}
        )


def _cash_row(item):
    return {
        "public_id": str(item.public_id),
        "declared_at": item.declared_at.isoformat(),
        "business_date": item.business_date.isoformat(),
        "seller": item.tenant.name,
        "shop": item.market_place.code if item.market_place_id else None,
        "sector": item.market_place.sector.code if item.market_place_id else None,
        "collector": item.collector.full_name,
        "amount_tiyin": item.amount_tiyin,
        "status": item.status,
        "source": item.source,
        "resolved_at": item.resolved_at.isoformat() if item.resolved_at else None,
        "rejection_reason": item.rejection_reason,
        "rejection_note": item.rejection_note,
        "payment_public_id": str(item.payment.public_id) if item.payment_id else None,
    }


class CashListView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.PAYMENT_VIEW

    def get(self, request):
        qs = _market_scope(CashDeclaration.objects.with_related(), request)
        p = request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"].upper())
        if p.get("collector"):
            qs = qs.filter(collector_id=p["collector"])
        if p.get("market"):
            qs = qs.filter(market_id=p["market"])
        if p.get("sector"):
            qs = qs.filter(market_place__sector_id=p["sector"])
        if p.get("seller"):
            qs = qs.filter(tenant_id=p["seller"])
        if p.get("q"):
            qs = qs.filter(
                Q(tenant__display_name__icontains=p["q"])
                | Q(market_place__code__icontains=p["q"])
            )
        qs = _common_filters(qs, p, date_field="declared_at")
        return _paginate(self, request, qs.order_by("-declared_at"), _cash_row)


class CashDetailView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.PAYMENT_VIEW

    def get(self, request, public_id):
        item = (
            _market_scope(CashDeclaration.objects.with_related(), request)
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("Naqd e'loni topilmadi.")
        return Response(
            {**_cash_row(item), "audit_timeline": _audit("CashDeclaration", item.id)}
        )


class CashResolveView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.CASH_DISPUTE_RESOLVE

    def post(self, request, public_id):
        item = (
            _market_scope(CashDeclaration.objects.with_related(), request)
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("Naqd e'loni topilmadi.")
        if request.data.get("confirmation") != str(public_id):
            raise ValidationError("Tasdiqlash qiymati e'lon ID siga mos emas.")
        item = cash_services.resolve_dispute(
            item,
            actor=request.user,
            outcome=request.data.get("outcome", ""),
            reason=request.data.get("reason", ""),
        )
        return Response(
            _cash_row(CashDeclaration.objects.with_related().get(pk=item.pk))
        )


def _handover_row(item):
    return {
        "public_id": str(item.public_id),
        "reference": item.reference,
        "collector": item.collector.full_name,
        "cashier": item.cashier.full_name if item.cashier_id else None,
        "market": item.market.name,
        "market_id": item.market_id,
        "amount_tiyin": item.amount_tiyin,
        "counted_amount_tiyin": item.counted_amount_tiyin,
        "mismatch_tiyin": item.mismatch_tiyin,
        "status": item.status,
        "created_at": item.created_at.isoformat(),
        "business_date": item.business_date.isoformat(),
        "confirmed_at": item.confirmed_at.isoformat() if item.confirmed_at else None,
        "disputed_at": item.disputed_at.isoformat() if item.disputed_at else None,
        "dispute_note": item.dispute_note,
        "resolution_note": item.resolution_note,
        "cancel_reason": item.cancel_reason,
        "payment_count": item.payment_count_snapshot,
        "balance_snapshot_tiyin": item.balance_snapshot_tiyin,
    }


class HandoverListView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.CASHBOX_VIEW

    def get(self, request):
        qs = _market_scope(CashHandover.objects.with_related(), request)
        p = request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"].upper())
        if p.get("collector"):
            qs = qs.filter(collector_id=p["collector"])
        if p.get("cashier"):
            qs = qs.filter(cashier_id=p["cashier"])
        if p.get("market"):
            qs = qs.filter(market_id=p["market"])
        if p.get("q"):
            qs = qs.filter(reference__icontains=p["q"])
        qs = _common_filters(qs, p).order_by("-created_at")
        if p.get("export") == "csv":
            return _export(
                qs,
                _handover_row,
                "topshirishlar.csv",
                [
                    "reference",
                    "created_at",
                    "business_date",
                    "collector",
                    "cashier",
                    "market",
                    "amount_tiyin",
                    "counted_amount_tiyin",
                    "mismatch_tiyin",
                    "status",
                    "confirmed_at",
                    "dispute_note",
                    "resolution_note",
                ],
            )
        return _paginate(self, request, qs, _handover_row)


class HandoverDetailView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.CASHBOX_VIEW

    def get(self, request, public_id):
        item = (
            _market_scope(CashHandover.objects.with_related(), request)
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("Topshiriq topilmadi.")
        entries = [
            _cashbox_row(e)
            for e in item.cashbox_entries.select_related(
                "market", "created_by", "handover"
            )
        ]
        return Response(
            {
                **_handover_row(item),
                "cashbox_entries": entries,
                "audit_timeline": _audit("CashHandover", item.id),
            }
        )


class HandoverResolveView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.CASH_DISPUTE_RESOLVE

    def post(self, request, public_id):
        item = (
            _market_scope(CashHandover.objects.with_related(), request)
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("Topshiriq topilmadi.")
        if request.data.get("confirmation") != item.reference:
            raise ValidationError("Tasdiqlash qiymati topshiriq raqamiga mos emas.")
        item = cashbox_services.resolve_handover_dispute(
            item,
            actor=request.user,
            outcome=request.data.get("outcome", ""),
            reason=request.data.get("reason", ""),
        )
        return Response(
            _handover_row(CashHandover.objects.with_related().get(pk=item.pk))
        )


def _cashbox_row(item):
    return {
        "public_id": str(item.public_id),
        "created_at": item.created_at.isoformat(),
        "business_date": item.business_date.isoformat(),
        "market": item.market.name,
        "market_id": item.market_id,
        "entry_type": item.entry_type,
        "amount_tiyin": item.amount_tiyin,
        "actor": item.created_by.full_name if item.created_by_id else None,
        "reference": item.handover.reference if item.handover_id else None,
        "handover_public_id": str(item.handover.public_id)
        if item.handover_id
        else None,
        "note": item.note,
    }


class CashboxListView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.CASHBOX_VIEW

    def get(self, request):
        qs = _market_scope(
            CashboxEntry.objects.select_related("market", "created_by", "handover"),
            request,
        )
        p = request.query_params
        if p.get("market"):
            qs = qs.filter(market_id=p["market"])
        if p.get("entry_type"):
            qs = qs.filter(entry_type=p["entry_type"].upper())
        if p.get("cashier"):
            qs = qs.filter(created_by_id=p["cashier"])
        if p.get("reference"):
            qs = qs.filter(handover__reference__icontains=p["reference"])
        if p.get("q"):
            qs = qs.filter(
                Q(handover__reference__icontains=p["q"]) | Q(note__icontains=p["q"])
            )
        qs = _common_filters(qs, p)
        if p.get("export") == "csv":
            return _export(
                qs.order_by("-created_at"),
                _cashbox_row,
                "kassa-jurnali.csv",
                [
                    "created_at",
                    "business_date",
                    "market",
                    "entry_type",
                    "amount_tiyin",
                    "actor",
                    "reference",
                    "note",
                ],
            )
        totals = qs.aggregate(balance=Sum("amount_tiyin"), count=Count("id"))
        response = _paginate(self, request, qs.order_by("-created_at"), _cashbox_row)
        response.data["summary"] = {
            "balance_tiyin": totals["balance"] or 0,
            "entry_count": totals["count"],
        }
        # Bitta bozor tanlanganda — har qator uchun «keyingi qoldiq» (jurnal kumulyativi).
        if p.get("market") and response.data["results"]:
            rows = response.data["results"]
            oldest = rows[-1]
            earlier = (
                CashboxEntry.objects.filter(market_id=p["market"])
                .filter(
                    Q(created_at__lt=oldest["created_at"])
                    | Q(
                        created_at=oldest["created_at"],
                        public_id__lt=oldest["public_id"],
                    )
                )
                .aggregate(t=Sum("amount_tiyin"))["t"]
                or 0
            )
            running = earlier
            for row in reversed(rows):
                running += row["amount_tiyin"]
                row["balance_after_tiyin"] = running
        return response


class CashboxDetailView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.CASHBOX_VIEW

    def get(self, request, public_id):
        item = (
            _market_scope(
                CashboxEntry.objects.select_related("market", "created_by", "handover"),
                request,
            )
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("Kassa yozuvi topilmadi.")
        return Response(
            {**_cashbox_row(item), "audit_timeline": _audit("CashboxEntry", item.id)}
        )


class CashboxAdjustmentView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.CASHBOX_ADJUST

    def post(self, request):
        market = Market.objects.filter(pk=request.data.get("market_id")).first()
        if not market or market.id not in _market_ids(request.access):
            raise NotFoundError("Bozor topilmadi.")
        if request.data.get("confirmation") != market.code:
            raise ValidationError("Tasdiqlash qiymati bozor kodiga mos emas.")
        amount = request.data.get("amount_tiyin")
        if request.data.get("direction") == "OUT":
            # Yo'nalish belgini beradi; summa o'zi musbat butun tiyin bo'lishi shart.
            amount = -require_tiyin(amount, field="Tuzatish summasi")
        entry = cashbox_services.create_adjustment(
            market=market,
            actor=request.user,
            amount_tiyin=amount,
            reason=request.data.get("reason", ""),
            idempotency_key=request.data.get("idempotency_key", ""),
        )
        return Response(
            _cashbox_row(
                CashboxEntry.objects.select_related(
                    "market", "created_by", "handover"
                ).get(pk=entry.pk)
            ),
            status=201,
        )


class CashboxDepositView(AdminAPIView):
    """
    POST admin/cashbox/deposits/ — kassadan bankka topshirish.

    {market_id, amount_tiyin, document_reference, reason, confirmation: bozor kodi, idempotency_key}
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.CASHBOX_ADJUST

    def post(self, request):
        market = Market.objects.filter(pk=request.data.get("market_id")).first()
        if not market or market.id not in _market_ids(request.access):
            raise NotFoundError("Bozor topilmadi.")
        if request.data.get("confirmation") != market.code:
            raise ValidationError("Tasdiqlash qiymati bozor kodiga mos emas.")
        entry = cashbox_services.create_deposit(
            market=market,
            actor=request.user,
            amount_tiyin=request.data.get("amount_tiyin"),
            document_reference=request.data.get("document_reference", ""),
            reason=request.data.get("reason", ""),
            idempotency_key=request.data.get("idempotency_key", ""),
        )
        return Response(
            _cashbox_row(
                CashboxEntry.objects.select_related(
                    "market", "created_by", "handover"
                ).get(pk=entry.pk)
            ),
            status=201,
        )


def _ticket_row(item):
    return {
        "public_id": str(item.public_id),
        "reference": item.reference,
        "seller": item.tenant.name,
        "market": item.tenant.market.name,
        "shop": item.market_place.code if item.market_place_id else None,
        "category": item.category,
        "subject": item.subject,
        "status": item.status,
        "created_at": item.created_at.isoformat(),
        "last_message_at": item.last_message_at.isoformat(),
        "assigned_to": item.assigned_to.full_name if item.assigned_to_id else None,
        "priority": item.priority,
    }


class SupportListView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        qs = _market_scope(
            SupportTicket.objects.select_related(
                "tenant",
                "tenant__user",
                "tenant__market",
                "market_place",
                "assigned_to",
            ),
            request,
            "tenant__market_id",
        )
        p = request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"].upper())
        if p.get("category"):
            qs = qs.filter(category=p["category"].upper())
        if p.get("market"):
            qs = qs.filter(tenant__market_id=p["market"])
        if p.get("sector"):
            qs = qs.filter(market_place__sector_id=p["sector"])
        if p.get("seller"):
            qs = qs.filter(tenant_id=p["seller"])
        if p.get("q"):
            qs = qs.filter(
                Q(reference__icontains=p["q"])
                | Q(subject__icontains=p["q"])
                | Q(tenant__display_name__icontains=p["q"])
            )
        if p.get("priority"):
            qs = qs.filter(priority=p["priority"].upper())
        if p.get("assigned") == "none":
            qs = qs.filter(assigned_to__isnull=True)
        qs = _common_filters(qs, p).order_by("-last_message_at")
        if p.get("export") == "csv":
            return _export(
                qs,
                _ticket_row,
                "murojaatlar.csv",
                [
                    "reference",
                    "created_at",
                    "last_message_at",
                    "seller",
                    "market",
                    "shop",
                    "category",
                    "priority",
                    "subject",
                    "status",
                    "assigned_to",
                ],
            )
        return _paginate(self, request, qs, _ticket_row)


class SupportDetailView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.REPORT_VIEW

    def get(self, request, public_id):
        item = (
            _market_scope(
                SupportTicket.objects.select_related(
                    "tenant", "tenant__market", "market_place", "assigned_to"
                ),
                request,
                "tenant__market_id",
            )
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("Murojaat topilmadi.")
        messages = [
            {
                "created_at": m.created_at.isoformat(),
                "author": m.author_label,
                "author_role": m.author_role,
                "body": m.body,
            }
            for m in item.messages.all()
        ]
        return Response(
            {
                **_ticket_row(item),
                "messages": messages,
                "audit_timeline": _audit("SupportTicket", item.id),
            }
        )


class SupportActionView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.USER_UPDATE

    def post(self, request, public_id):
        item = (
            _market_scope(
                SupportTicket.objects.select_related("tenant", "tenant__market"),
                request,
                "tenant__market_id",
            )
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("Murojaat topilmadi.")
        action = request.data.get("action")
        if action == "REPLY":
            support_services.add_message(
                ticket=item,
                author=request.user,
                body=request.data.get("body", ""),
                role=MessageAuthorRole.STAFF,
            )
        elif action == "STATUS":
            support_services.transition(
                ticket=item,
                to_status=request.data.get("status", ""),
                actor=request.user,
            )
        elif action == "ASSIGN":
            _assign_ticket(item, request)
        elif action == "PRIORITY":
            _set_priority(item, request)
        else:
            raise ValidationError("Noma'lum amal.")
        return Response(
            _ticket_row(
                SupportTicket.objects.select_related(
                    "tenant", "tenant__market", "market_place", "assigned_to"
                ).get(pk=item.pk)
            )
        )


def _assign_ticket(ticket, request) -> None:
    """
    Murojaatni operatorga biriktiradi.

    `assigned_to` maydoni modelda boshidan bor edi, lekin uni O'RNATADIGAN
    amal yo'q edi — navbatni bo'lishib olish imkonsiz edi. Biriktirilgan
    xodim shu murojaatni ko'ra oladigan qamrovda bo'lishi shart.
    """
    from apps.users.views_admin import _visible_users

    raw = request.data.get("assigned_to")
    if not raw:
        before = {
            "assigned_to": ticket.assigned_to.full_name
            if ticket.assigned_to_id
            else None
        }
        ticket.assigned_to = None
        ticket.save(update_fields=["assigned_to", "updated_at"])
        audit_services.record(
            AuditAction.SUPPORT_TICKET_ASSIGNED,
            actor=request.user,
            entity_type="SupportTicket",
            entity_id=ticket.id,
            before=before,
            after={"assigned_to": None},
        )
        return

    operator = _visible_users(request.access).filter(public_id=raw).first()
    if operator is None:
        raise NotFoundError("Xodim topilmadi.")
    if not operator.is_access_allowed:
        raise ValidationError("Bloklangan hisobga murojaat biriktirib bo'lmaydi.")

    before = {
        "assigned_to": ticket.assigned_to.full_name if ticket.assigned_to_id else None
    }
    ticket.assigned_to = operator
    ticket.save(update_fields=["assigned_to", "updated_at"])
    audit_services.record(
        AuditAction.SUPPORT_TICKET_ASSIGNED,
        actor=request.user,
        entity_type="SupportTicket",
        entity_id=ticket.id,
        before=before,
        after={"assigned_to": operator.full_name},
    )


def _set_priority(ticket, request) -> None:
    from apps.support.constants import TicketPriority

    value = (request.data.get("priority") or "").upper()
    if value not in TicketPriority.values:
        raise ValidationError("Noma'lum muhimlik darajasi.")
    if value == ticket.priority:
        return
    before = {"priority": ticket.priority}
    ticket.priority = value
    ticket.save(update_fields=["priority", "updated_at"])
    audit_services.record(
        AuditAction.SUPPORT_TICKET_PRIORITY_CHANGED,
        actor=request.user,
        entity_type="SupportTicket",
        entity_id=ticket.id,
        before=before,
        after={"priority": value},
    )


def _issue_row(item):
    return {
        "public_id": str(item.public_id),
        "collector": item.collector.full_name,
        "market": item.market.name,
        "sector": item.sector.code,
        "shop": item.market_place.code if item.market_place_id else None,
        "seller": item.tenant.name if item.tenant_id else None,
        "category": item.category,
        "description": item.description,
        "status": item.status,
        "created_at": item.created_at.isoformat(),
        "resolved_at": item.resolved_at.isoformat() if item.resolved_at else None,
        "resolution_note": item.resolution_note,
    }


class IssueListView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        qs = _market_scope(CollectorIssue.objects.with_related(), request)
        p = request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"].upper())
        if p.get("category"):
            qs = qs.filter(category=p["category"].upper())
        if p.get("market"):
            qs = qs.filter(market_id=p["market"])
        if p.get("sector"):
            qs = qs.filter(sector_id=p["sector"])
        if p.get("collector"):
            qs = qs.filter(collector_id=p["collector"])
        if p.get("q"):
            qs = qs.filter(
                Q(description__icontains=p["q"])
                | Q(collector__full_name__icontains=p["q"])
                | Q(market_place__code__icontains=p["q"])
            )
        qs = _common_filters(qs, p)
        return _paginate(self, request, qs.order_by("-created_at"), _issue_row)


class IssueDetailView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.REPORT_VIEW

    def get(self, request, public_id):
        item = (
            _market_scope(CollectorIssue.objects.with_related(), request)
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("Muammo topilmadi.")
        return Response(
            {**_issue_row(item), "audit_timeline": _audit("CollectorIssue", item.id)}
        )


class IssueResolveView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.USER_UPDATE

    def post(self, request, public_id):
        item = (
            _market_scope(CollectorIssue.objects.with_related(), request)
            .filter(public_id=public_id)
            .first()
        )
        if not item:
            raise NotFoundError("Muammo topilmadi.")
        action = (request.data.get("action") or "RESOLVE").upper()
        if action == "REVIEW":
            item = collector_services.review_issue(
                item, actor=request.user, note=request.data.get("note", "")
            )
        elif action == "RESOLVE":
            item = collector_services.resolve_issue(
                item, actor=request.user, note=request.data.get("note", "")
            )
        else:
            raise ValidationError("Noma'lum amal.")
        return Response(
            _issue_row(CollectorIssue.objects.with_related().get(pk=item.pk))
        )


class DisputesView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        cash = _market_scope(
            CashDeclaration.objects.with_related().filter(status="DISPUTED"), request
        )
        handovers = _market_scope(
            CashHandover.objects.with_related().filter(status="DISPUTED"), request
        )
        # Pul bilan bog'liq eskalatsiyalar: to'lov bo'yicha ochiq murojaatlar va pattachining to'lov muammolari.
        tickets = _market_scope(
            SupportTicket.objects.select_related(
                "tenant", "tenant__market", "market_place", "assigned_to"
            ),
            request,
            "tenant__market_id",
        ).filter(category="PAYMENT", status__in=TicketStatus.open_statuses())
        issues = _market_scope(CollectorIssue.objects.with_related(), request).filter(
            category__in=["PAYMENT_PROBLEM", "QR_NOT_WORKING"],
            status__in=IssueStatus.open_statuses(),
        )
        rows = (
            [{"kind": "CASH", **_cash_row(x)} for x in cash[:100]]
            + [{"kind": "HANDOVER", **_handover_row(x)} for x in handovers[:100]]
            + [
                {
                    "kind": "SUPPORT",
                    "amount_tiyin": 0,
                    "declared_at": x.last_message_at.isoformat(),
                    **_ticket_row(x),
                }
                for x in tickets[:100]
            ]
            + [
                {"kind": "ISSUE", "amount_tiyin": 0, **_issue_row(x)}
                for x in issues[:100]
            ]
        )
        rows.sort(
            key=lambda x: x.get("declared_at") or x.get("created_at"), reverse=True
        )
        return Response({"count": len(rows), "results": rows})


class ReportsView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        p = request.query_params
        payments = _common_filters(_market_scope(Payment.objects.all(), request), p, date_field="business_date")
        cashbox = _common_filters(_market_scope(CashboxEntry.objects.all(), request), p, date_field="business_date")
        charges = DailyCharge.objects.billable()
        charges = charges.filter(build_admin_scope(request.access).sectors_q())
        start, end = (
            _date(p.get("date_from"), "date_from"),
            _date(p.get("date_to"), "date_to"),
        )
        if start:
            charges = charges.filter(billing_date__gte=start)
        if end:
            charges = charges.filter(billing_date__lte=end)
        if p.get("market"):
            payments = payments.filter(market_id=p["market"])
            cashbox = cashbox.filter(market_id=p["market"])
            charges = charges.filter(market_place__sector__market_id=p["market"])
        if p.get("sector"):
            payments = payments.filter(market_place__sector_id=p["sector"])
            charges = charges.filter(market_place__sector_id=p["sector"])
        if p.get("collector"):
            payments = payments.filter(collected_by_id=p["collector"])
        if p.get("provider"):
            payments = payments.filter(provider=p["provider"].upper())
        if p.get("source"):
            payments = payments.filter(source=p["source"].upper())

        allocations = PaymentAllocation.objects.filter(
            daily_charge_id__in=charges.values("id"),
            payment_id__in=payments.filter(status=PaymentStatus.CONFIRMED).values("id"),
        )
        billed = charges.aggregate(total=Sum("payable_amount_tiyin"), count=Count("id"))
        collected_tiyin = allocations.aggregate(total=Sum("amount_tiyin"))["total"] or 0
        billed_tiyin = billed["total"] or 0
        credits = (
            CreditEntry.objects.filter(payment_id__in=payments.values("id")).aggregate(
                total=Sum("amount_tiyin")
            )["total"]
            or 0
        )
        by_method = list(
            payments.filter(status=PaymentStatus.CONFIRMED)
            .values("method")
            .annotate(amount_tiyin=Sum("amount_tiyin"), count=Count("id"))
            .order_by("method")
        )
        by_provider = list(
            payments.filter(status=PaymentStatus.CONFIRMED)
            .values("provider")
            .annotate(amount_tiyin=Sum("amount_tiyin"), count=Count("id"))
            .order_by("provider")
        )
        by_collector = list(
            payments.filter(status=PaymentStatus.CONFIRMED)
            .values("collected_by__full_name")
            .annotate(amount_tiyin=Sum("amount_tiyin"), count=Count("id"))
            .order_by("-amount_tiyin")
        )
        by_market_sector = list(
            payments.filter(status=PaymentStatus.CONFIRMED)
            .values("market__name", "market_place__sector__code")
            .annotate(amount_tiyin=Sum("amount_tiyin"), count=Count("id"))
            .order_by("market__name", "market_place__sector__code")
        )
        by_day = list(
            payments.filter(status=PaymentStatus.CONFIRMED)
            .values("business_date")
            .annotate(amount_tiyin=Sum("amount_tiyin"), count=Count("id"))
            .order_by("business_date")
        )
        for row in by_day:
            row["business_date"] = row["business_date"].isoformat()
        return Response(
            {
                "payments": payments.aggregate(
                    count=Count("id"), amount_tiyin=Sum("amount_tiyin")
                ),
                "confirmed": payments.filter(status=PaymentStatus.CONFIRMED).aggregate(
                    count=Count("id"), amount_tiyin=Sum("amount_tiyin")
                ),
                "reversed": payments.filter(status=PaymentStatus.REVERSED).aggregate(
                    count=Count("id"), amount_tiyin=Sum("amount_tiyin")
                ),
                "cashbox": cashbox.aggregate(
                    balance_tiyin=Sum("amount_tiyin"), entries=Count("id")
                ),
                "core": {
                    "billed_tiyin": billed_tiyin,
                    "collected_tiyin": collected_tiyin,
                    "outstanding_tiyin": max(billed_tiyin - collected_tiyin, 0),
                    "collection_rate": round(collected_tiyin / billed_tiyin * 100, 1)
                    if billed_tiyin
                    else None,
                    "advance_tiyin": credits,
                    "pending_tiyin": payments.filter(
                        status=PaymentStatus.PENDING
                    ).aggregate(total=Sum("amount_tiyin"))["total"]
                    or 0,
                },
                "by_method": by_method,
                "by_provider": by_provider,
                "by_collector": by_collector,
                "by_market_sector": by_market_sector,
                "by_day": by_day,
            }
        )


#: Bitta eksport fayli uchun qator chegarasi — butun jadvalni xotiraga
#: yig'ib, ishchi jarayonni band qilib qo'ymaslik uchun (DoS).
EXPORT_MAX_ROWS = 50_000


class ReportsExportView(ReportsView):
    def get(self, request):
        qs = _common_filters(
            _market_scope(Payment.objects.with_related(), request), request.query_params, date_field="business_date"
        ).order_by("business_date", "id")[:EXPORT_MAX_ROWS]
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="payments.csv"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(["ID", "Sana", "Sotuvchi", "Usul", "Holat", "Summa (tiyin)"])
        for p in qs.iterator():
            writer.writerow(
                [
                    _csv_safe(v)
                    for v in (p.public_id, p.business_date, p.tenant.name,
                              p.method, p.status, p.amount_tiyin)
                ]
            )
        return response


class PaymentReverseView(AdminAPIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.PAYMENT_REVERSE

    def post(self, request, public_id):
        payment = (
            _market_scope(Payment.objects.with_related(), request)
            .filter(public_id=public_id)
            .first()
        )
        if not payment:
            raise NotFoundError("To'lov topilmadi.")
        if request.data.get("confirmation") != str(public_id):
            raise ValidationError("Tasdiqlash qiymati to'lov ID siga mos emas.")
        # Kassaga topshirilgan naqd: oddiy reversal pattachi qoldig'ini manfiy
        # qilardi va uning keyingi haqiqiy naqdini topshirib bo'lmas qilardi.
        # Shuning uchun (1) ONGLI tasdiq talab qilinadi, (2) pul yo'lda
        # (PENDING/DISPUTED topshiriq) bo'lsa — avval topshiriq hal qilinadi,
        # (3) reversal bilan BIR tranzaksiyada kassadan qaytarish yozuvi
        # (REVERSAL) kiritiladi — pattachi qoldig'i izchil qoladi.
        shortfall = payment_services.cash_reversal_shortfall(payment)
        if shortfall:
            from apps.cashbox.selectors import collector_cash_balance

            balance = collector_cash_balance(payment.collected_by_id, market_ids=[payment.market_id])
            if balance.pending_handover_tiyin or balance.disputed_handover_tiyin:
                raise cashbox_services.CashInTransit(
                    "Pattachining kassaga yuborilgan topshirig'i hali hal qilinmagan. Avval "
                    "topshiriqni qabul qiling, nizoni hal qiling yoki bekor qiling.",
                    details={"shortfall_tiyin": shortfall},
                )
            if request.data.get("acknowledge_handed_over_cash") is not True:
                raise payment_services.CashAlreadyHandedOver(
                    "Bu naqd allaqachon kassaga topshirilgan. Bekor qilinsa, shu summa "
                    "kassadan qaytarilgan deb yoziladi (kassa qoldig'i kamayadi). Davom etish "
                    "uchun buni alohida tasdiqlang.",
                    details={"shortfall_tiyin": shortfall},
                )
        with transaction.atomic():
            payment = payment_services.reverse_payment(
                payment, actor=request.user, reason=request.data.get("reason", ""),
                audit_metadata=(
                    {"handed_over_cash_acknowledged": True, "cashbox_return_tiyin": shortfall}
                    if shortfall else None
                ),
            )
            if shortfall:
                cashbox_services.record_reversed_cash_return(
                    payment=payment, actor=request.user, amount_tiyin=shortfall
                )
        return Response(
            {
                "public_id": str(payment.public_id),
                "status": payment.status,
                "reversed_at": payment.reversed_at.isoformat()
                if payment.reversed_at
                else None,
            }
        )

"""
Admin to'lovlar paneli — /api/v1/admin/payments/

FAQAT O'QISH. Bu yerda «Mark as paid» tugmasi YO'Q va bo'lmaydi (§46):
provayder to'lovini qo'lda PAID qilib qo'yish moliyaviy soxtalashtirish
bo'lardi. Tuzatish kerak bo'lsa — `apply_payment_correction` buyrug'i,
sabab va audit bilan.

SIR HECH QACHON ko'rsatilmaydi: salomatlik endpointi ham faqat
`configured: true|false` qaytaradi (§45, §48).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import Count, Exists, F, OuterRef, Q, Sum
from django.utils import timezone
from rest_framework.response import Response

from core.admin_views import AdminAPIView

from apps.audit.models import AuditLog
from apps.payments import providers as provider_registry
from apps.payments.constants import (
    PaymentMethod,
    PaymentStatus,
    ProviderTransactionStatus,
    WebhookProcessingStatus,
)
from apps.notifications.models import Notification
from apps.payments.models import (
    CreditEntry,
    Payment,
    PaymentAllocation,
    PaymentWebhookEvent,
    ProviderTransaction,
)
from apps.roles.constants import Permission
from apps.roles.permissions import RequirePermission
from core.exceptions import NotFoundError, ValidationError
from core.pagination import DefaultPagination


def _parse_date(value, field):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError(f"{field} formati noto'g'ri (YYYY-MM-DD).") from exc


def _scope(queryset, access):
    """
    Qamrov filtri.

    Tashkilot darajasidagi rollar hammasini ko'radi; qolganlar faqat
    biriktirilgan sektorlaridagi savdo joylarini. So'rov parametri qamrovni
    KENGAYTIRA olmaydi.
    """
    from apps.reports.scope import build_admin_scope

    # Sektorsiz to'lov faqat bozor darajasidagi rolga ko'rinadi; sektor
    # darajasidagi rol faqat o'z sektorlaridagi savdo joylari to'lovlarini.
    return queryset.filter(
        build_admin_scope(access).entity_q("market_id", "market_place__sector_id")
    )


def _row(payment: Payment) -> dict:
    return {
        "public_id": str(payment.public_id),
        "created_at": payment.created_at.isoformat(),
        "paid_at": payment.paid_at.isoformat() if payment.paid_at else None,
        "business_date": payment.business_date.isoformat(),
        "amount_tiyin": payment.amount_tiyin,
        "method": payment.method,
        "provider": payment.provider or None,
        "source": payment.source,
        "status": payment.status,
        "seller_name": payment.tenant.name if payment.tenant_id else None,
        "market_place_code": (
            payment.market_place.code if payment.market_place_id else None
        ),
        "provider_transaction_id": getattr(payment, "latest_provider_event_id", None),
    }


def _redact(value):
    """Provayder ma'lumotidagi sezgir kalitlarni niqoblaydi (center_views bilan bir xil)."""
    from apps.reports.center_views import _redact as redact

    return redact(value)


class AdminPaymentListView(AdminAPIView):
    """
    GET /api/v1/admin/payments/

    Filtrlar: `provider` · `method` · `status` · `date_from` · `date_to`
    · `market_place_id` · `tenant_id` · `q` (public_id / provayder ID).
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.PAYMENT_VIEW

    def get(self, request):
        params = request.query_params
        queryset = Payment.objects.with_related().order_by("-created_at")

        if params.get("provider"):
            value = params["provider"].upper()
            if value == "CASH":
                # «Cash» filtri — usul bo'yicha, provayder bo'yicha emas.
                queryset = queryset.filter(method=PaymentMethod.CASH)
            else:
                queryset = queryset.filter(provider=value)
        if params.get("method"):
            queryset = queryset.filter(method=params["method"].upper())
        if params.get("status"):
            queryset = queryset.filter(status=params["status"].upper())
        if params.get("source"):
            queryset = queryset.filter(source=params["source"].upper())
        if params.get("tenant_id"):
            queryset = queryset.filter(tenant_id=params["tenant_id"])
        if params.get("seller"):
            queryset = queryset.filter(tenant_id=params["seller"])
        if params.get("market_place_id"):
            queryset = queryset.filter(market_place_id=params["market_place_id"])
        if params.get("shop"):
            queryset = queryset.filter(market_place_id=params["shop"])
        if params.get("market"):
            queryset = queryset.filter(market_id=params["market"])
        if params.get("sector"):
            queryset = queryset.filter(market_place__sector_id=params["sector"])
        if params.get("collector"):
            # Pattachi SHAXSAN qabul qilgan to'lovlar (Collector 360 → Yig'imlar).
            queryset = queryset.filter(collected_by_id=params["collector"])

        for key, lookup in (("amount_min", "amount_tiyin__gte"), ("amount_max", "amount_tiyin__lte")):
            if params.get(key):
                try:
                    amount = int(params[key])
                except ValueError as exc:
                    raise ValidationError(f"{key} butun tiyinlarda bo'lishi kerak.") from exc
                queryset = queryset.filter(**{lookup: amount})

        date_from = _parse_date(params.get("date_from"), "date_from")
        date_to = _parse_date(params.get("date_to"), "date_to")
        if date_from:
            queryset = queryset.filter(business_date__gte=date_from)
        if date_to:
            queryset = queryset.filter(business_date__lte=date_to)

        search = (params.get("q") or "").strip()
        if search:
            ids = ProviderTransaction.objects.filter(
                provider_event_id__icontains=search
            ).values_list("payment_id", flat=True)[:200]
            condition = (
                Q(id__in=list(ids))
                | Q(tenant__display_name__icontains=search)
                | Q(market_place__code__icontains=search)
            )
            if len(search) >= 8:
                condition |= Q(public_id__icontains=search)
            queryset = queryset.filter(condition)

        queryset = _scope(queryset, request.access)

        if params.get("export") == "csv":
            from apps.reports.analytics_views import csv_response

            columns = ["created_at", "paid_at", "business_date", "seller_name", "market_place_code", "method",
                       "provider", "source", "amount_tiyin", "status", "public_id"]
            rows = (_row(p) for p in queryset[:10_000])
            return csv_response("tolovlar.csv", columns, ([r[c] if r[c] is not None else "" for c in columns] for r in rows))

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        # Provayder ID'sini N+1 siz olish uchun bitta qo'shimcha so'rov.
        events = _latest_events([p.id for p in page])
        for payment in page:
            payment.latest_provider_event_id = events.get(payment.id)
        return paginator.get_paginated_response([_row(p) for p in page])


def _latest_events(payment_ids) -> dict[int, str]:
    rows = ProviderTransaction.objects.filter(
        payment_id__in=list(payment_ids)
    ).order_by("payment_id", "-received_at").values(
        "payment_id", "provider_event_id"
    )
    out: dict[int, str] = {}
    for row in rows:
        out.setdefault(row["payment_id"], row["provider_event_id"])
    return out


class AdminPaymentDetailView(AdminAPIView):
    """
    GET /api/v1/admin/payments/{public_id}/

    To'liq tafsilot: taqsimot, yopilgan kunlar, provayder tranzaksiyalari
    va audit tarixi. SIR CHIQMAYDI.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.PAYMENT_VIEW

    def get(self, request, public_id):
        payment = (
            _scope(Payment.objects.with_related(), request.access)
            .filter(public_id=public_id)
            .first()
        )
        if payment is None:
            raise NotFoundError("To'lov topilmadi.")

        allocations = [
            {
                "billing_date": a.billing_date_snapshot.isoformat(),
                "amount_tiyin": a.amount_tiyin,
                "charge_public_id": str(a.daily_charge.public_id),
                "charge_status": a.daily_charge.status,
                "charge_payable_tiyin": a.daily_charge.payable_amount_tiyin,
                "created_at": a.created_at.isoformat(),
            }
            for a in payment.allocations.select_related("daily_charge").order_by(
                "billing_date_snapshot"
            )
        ]
        transactions = [
            {
                "provider": t.provider,
                "provider_event_id": t.provider_event_id,
                "provider_reference": t.provider_reference or None,
                "status": t.status,
                "provider_state": t.provider_state,
                "cancel_reason": t.cancel_reason,
                "amount_tiyin": t.amount_tiyin,
                "received_at": t.received_at.isoformat(),
                "performed_at": (
                    t.performed_at.isoformat() if t.performed_at else None
                ),
                "cancelled_at": (
                    t.cancelled_at.isoformat() if t.cancelled_at else None
                ),
                "fiscal_data": _redact(t.fiscal_data),
            }
            for t in payment.provider_transactions.order_by("received_at")
        ]
        timeline = [
            {
                "created_at": entry.created_at.isoformat(),
                "action": entry.action,
                "outcome": entry.outcome,
                "actor": entry.actor_label or None,
                "metadata": entry.metadata,
            }
            for entry in AuditLog.objects.filter(
                entity_type="Payment", entity_id=str(payment.id)
            ).order_by("created_at")[:100]
        ]
        credits = [
            {
                "kind": c.kind,
                "amount_tiyin": c.amount_tiyin,
                "created_at": c.created_at.isoformat(),
                "note": c.note,
            }
            for c in payment.credit_entries.order_by("created_at")
        ]
        webhook_events = [
            {
                "operation": event.operation,
                "event_identifier": event.event_identifier or None,
                "processing_status": event.processing_status,
                "response_code": event.response_code,
                "received_at": event.received_at.isoformat(),
                "note": event.note or None,
            }
            for event in payment.webhook_events.order_by("received_at")[:100]
        ]
        notifications = [
            {
                "kind": item.kind,
                "recipient_id": item.recipient_id,
                "telegram_status": item.telegram_status,
                "created_at": item.created_at.isoformat(),
            }
            for item in Notification.objects.filter(
                link__public_id=str(payment.public_id)
            ).order_by("created_at")[:100]
        ]
        allocated_tiyin = sum(a["amount_tiyin"] for a in allocations)
        credited_tiyin = sum(c["amount_tiyin"] for c in credits)
        financial_timeline = sorted(
            [
                {"at": row["created_at"], "event": row["action"], "source": "AUDIT", "detail": row["outcome"]}
                for row in timeline
            ]
            + [
                {"at": row["received_at"], "event": row["status"], "source": row["provider"], "detail": row["provider_event_id"]}
                for row in transactions
            ]
            + [
                {"at": row["received_at"], "event": row["operation"], "source": "WEBHOOK", "detail": row["processing_status"]}
                for row in webhook_events
            ]
            + [
                {"at": item["created_at"], "event": "NOTIFICATION", "source": item["kind"], "detail": item["telegram_status"]}
                for item in notifications
            ]
            + [
                {"at": row["created_at"], "event": "PAYMENT_ALLOCATED", "source": "ALLOCATION", "detail": row["billing_date"]}
                for row in allocations
            ],
            key=lambda item: item["at"],
        )

        session = getattr(payment, "payment_session", None)
        declaration = getattr(payment, "cash_declaration", None)

        payment.latest_provider_event_id = (
            transactions[-1]["provider_event_id"] if transactions else None
        )
        return Response(
            {
                **_row(payment),
                "note": payment.note,
                "failure_reason": payment.failure_reason or None,
                "reversal_reason": payment.reversal_reason or None,
                "reversed_at": (
                    payment.reversed_at.isoformat() if payment.reversed_at else None
                ),
                "collected_by": (
                    payment.collected_by.full_name if payment.collected_by_id else None
                ),
                "allocations": allocations,
                "allocated_tiyin": allocated_tiyin,
                "credit_entries": credits,
                "credited_tiyin": credited_tiyin,
                "provider_transactions": transactions,
                "webhook_events": webhook_events,
                "notifications": notifications,
                "audit_timeline": timeline,
                "financial_timeline": financial_timeline,
                "qr_session": ({
                    "public_id": str(session.public_id), "status": session.status,
                    "created_at": session.created_at.isoformat(),
                    "paid_at": session.paid_at.isoformat() if session.paid_at else None,
                } if session else None),
                "cash_declaration": ({
                    "public_id": str(declaration.public_id), "status": declaration.status,
                    "declared_at": declaration.declared_at.isoformat(),
                } if declaration else None),
                "conservation": {
                    "amount_tiyin": payment.amount_tiyin,
                    "allocated_tiyin": allocated_tiyin,
                    "credited_tiyin": credited_tiyin,
                    "balanced": (
                        payment.status != PaymentStatus.CONFIRMED
                        or allocated_tiyin + credited_tiyin == payment.amount_tiyin
                    ),
                },
            }
        )


class AdminPaymentHealthView(AdminAPIView):
    """
    GET /api/v1/admin/payments/health/

    Provayder salomatligi (§48). Hech qanday SIR QIYMATI qaytarilmaydi —
    faqat `configured: true|false`.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.PAYMENT_VIEW

    def get(self, request):
        now = timezone.now()
        day_ago = now - timedelta(hours=24)
        threshold_minutes = int(
            getattr(settings, "PAYMENT_PENDING_ALERT_MINUTES", 30)
        )
        stale_before = now - timedelta(minutes=threshold_minutes)

        last_success = {}
        for row in provider_registry.describe_providers():
            latest = (
                ProviderTransaction.objects.filter(
                    provider=row["provider"],
                    status=ProviderTransactionStatus.SUCCEEDED,
                )
                .order_by("-received_at")
                .values_list("received_at", flat=True)
                .first()
            )
            last_success[row["provider"]] = latest.isoformat() if latest else None

        events = PaymentWebhookEvent.objects.filter(received_at__gte=day_ago)
        counts = events.aggregate(
            failed=Count("id", filter=Q(
                processing_status__in=[
                    WebhookProcessingStatus.FAILED, WebhookProcessingStatus.REJECTED
                ]
            )),
            signature=Count("id", filter=Q(
                note__in=["auth_invalid", "sign_check_failed!"]
            )),
            total=Count("id"),
        )

        scoped_payments = _scope(
            Payment.objects.filter(method=PaymentMethod.ONLINE), request.access
        )
        pending_over = scoped_payments.filter(
            status=PaymentStatus.PENDING,
            created_at__lt=stale_before,
        ).count()

        status_counts = {
            status: scoped_payments.filter(status=status).count()
            for status in (
                PaymentStatus.PENDING,
                PaymentStatus.FAILED,
                PaymentStatus.CONFIRMED,
                PaymentStatus.REVERSED,
            )
        }
        scoped_ids = scoped_payments.values_list("id", flat=True)
        provider_rows = ProviderTransaction.objects.filter(payment_id__in=scoped_ids)
        matching_rows = ProviderTransaction.objects.filter(
            payment_id=OuterRef("pk"), provider=OuterRef("provider")
        )
        diagnostic_payments = scoped_payments.annotate(
            has_provider_row=Exists(matching_rows),
            has_provider_success=Exists(
                matching_rows.filter(status=ProviderTransactionStatus.SUCCEEDED)
            ),
        )
        confirmed = diagnostic_payments.filter(status=PaymentStatus.CONFIRMED)
        provider_mismatches = {
            "provider_success_local_not_confirmed": provider_rows.filter(
                status=ProviderTransactionStatus.SUCCEEDED
            ).exclude(payment__status=PaymentStatus.CONFIRMED).count(),
            "local_confirmed_without_provider_success": confirmed.filter(
                has_provider_success=False
            ).count(),
            "missing_provider_transaction": diagnostic_payments.filter(
                Q(status=PaymentStatus.CONFIRMED)
                | Q(status=PaymentStatus.PENDING, created_at__lt=stale_before),
                has_provider_row=False,
            ).count(),
            "local_confirmed_provider_cancelled": provider_rows.filter(
                status=ProviderTransactionStatus.CANCELLED,
                payment__status=PaymentStatus.CONFIRMED,
            ).count(),
            "amount_mismatch": provider_rows.exclude(
                amount_tiyin=F("payment__amount_tiyin")
            ).count(),
            "duplicate_provider_reference": provider_rows.exclude(
                provider_reference=""
            ).values("provider", "provider_reference").annotate(
                n=Count("id")
            ).filter(n__gt=1).count(),
        }

        confirmed_ids = list(confirmed.values_list("id", flat=True))
        allocated = dict(
            PaymentAllocation.objects.filter(payment_id__in=confirmed_ids)
            .values("payment_id")
            .annotate(total=Sum("amount_tiyin"))
            .values_list("payment_id", "total")
        )
        credited = dict(
            CreditEntry.objects.filter(payment_id__in=confirmed_ids)
            .values("payment_id")
            .annotate(total=Sum("amount_tiyin"))
            .values_list("payment_id", "total")
        )
        allocation_mismatches = sum(
            1
            for payment_id, amount in confirmed.values_list("id", "amount_tiyin")
            if allocated.get(payment_id, 0) + credited.get(payment_id, 0) != amount
        )

        # Naqd conservation diagnostikasi: jim tuzatmaydi, faqat zanjirning
        # qaysi nuqtasi farq qilayotganini operatorga ko'rsatadi.
        from apps.cashbox.constants import CashboxEntryType, HandoverStatus
        from apps.cashbox.models import CashboxEntry, CashHandover

        from apps.reports.scope import build_admin_scope

        market_ids = sorted(build_admin_scope(request.access).market_ids)
        cash_payments = Payment.objects.filter(
            method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED
        )
        handovers = CashHandover.objects.all()
        entries = CashboxEntry.objects.filter(entry_type=CashboxEntryType.HANDOVER)
        cash_payments = cash_payments.filter(market_id__in=market_ids)
        handovers = handovers.filter(market_id__in=market_ids)
        entries = entries.filter(market_id__in=market_ids)
        received_cash = cash_payments.aggregate(total=Sum("amount_tiyin"))["total"] or 0
        confirmed_handover = handovers.filter(status=HandoverStatus.CONFIRMED).aggregate(
            total=Sum("amount_tiyin")
        )["total"] or 0
        pending_reserved = handovers.filter(
            status__in=[HandoverStatus.PENDING, HandoverStatus.DISPUTED]
        ).aggregate(total=Sum("amount_tiyin"))["total"] or 0
        ledger_handover = entries.aggregate(total=Sum("amount_tiyin"))["total"] or 0
        stale_rows = list(
            scoped_payments.filter(
                status=PaymentStatus.PENDING, created_at__lt=stale_before
            ).values("public_id", "created_at", "amount_tiyin", "provider", "tenant__display_name")[:100]
        )
        for row in stale_rows:
            row["public_id"] = str(row["public_id"])
            row["created_at"] = row["created_at"].isoformat()

        return Response(
            {
                "providers": provider_registry.describe_providers(),
                "last_success": last_success,
                "callbacks_24h": counts["total"] or 0,
                "failed_callbacks_24h": counts["failed"] or 0,
                "signature_failures_24h": counts["signature"] or 0,
                "pending_over_threshold": pending_over,
                "payment_status_counts": status_counts,
                "provider_mismatches": provider_mismatches,
                "provider_mismatch_count": sum(provider_mismatches.values()),
                "allocation_mismatch_count": allocation_mismatches,
                "threshold_minutes": threshold_minutes,
                "stale_payments": stale_rows,
                "cash_conservation": {
                    "confirmed_collector_cash_tiyin": received_cash,
                    "confirmed_handovers_tiyin": confirmed_handover,
                    "pending_reservations_tiyin": pending_reserved,
                    "collector_cash_in_hand_tiyin": received_cash - confirmed_handover,
                    "cashbox_handover_entries_tiyin": ledger_handover,
                    "handover_ledger_mismatch_tiyin": confirmed_handover - ledger_handover,
                    "balanced": confirmed_handover == ledger_handover,
                },
                "checked_at": now.isoformat(),
            }
        )


class AdminProviderEventListView(AdminAPIView):
    """
    GET /api/v1/admin/payments/provider-events/?kind=transactions|webhooks

    Provayder tranzaksiyalari va callback jurnali — to'lovdan mustaqil
    ko'rinish. «Payme kecha nechta callback yubordi, qaysilari rad etildi?»
    degan savol uchun.

    XAVFSIZLIK: `raw_payload` va so'rov tanasi QAYTARILMAYDI. Callback'ning
    faqat metama'lumoti (operatsiya, holat, javob kodi, IP) ko'rinadi.
    To'lovga bog'lanmagan (rad etilgan) callback'lar faqat tashkilot
    darajasidagi rolga ko'rinadi — ularni bozorga bog'lab bo'lmaydi.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.PAYMENT_VIEW

    def get(self, request):
        from apps.roles.constants import Role

        params = request.query_params
        kind = (params.get("kind") or "transactions").lower()
        visible_payments = _scope(Payment.objects.all(), request.access).values("id")
        date_from = _parse_date(params.get("date_from"), "date_from")
        date_to = _parse_date(params.get("date_to"), "date_to")
        paginator = DefaultPagination()

        if kind == "webhooks":
            queryset = PaymentWebhookEvent.objects.select_related("payment")
            condition = Q(payment_id__in=visible_payments)
            if request.access.roles & {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}:
                condition |= Q(payment__isnull=True)
            queryset = queryset.filter(condition)
            if params.get("provider"):
                queryset = queryset.filter(provider=params["provider"].upper())
            if params.get("status"):
                queryset = queryset.filter(processing_status=params["status"].upper())
            if date_from:
                queryset = queryset.filter(received_at__date__gte=date_from)
            if date_to:
                queryset = queryset.filter(received_at__date__lte=date_to)
            page = paginator.paginate_queryset(queryset.order_by("-received_at"), request, view=self)
            return paginator.get_paginated_response([
                {
                    "id": event.id,
                    "received_at": event.received_at.isoformat(),
                    "provider": event.provider,
                    "operation": event.operation or None,
                    "event_identifier": event.event_identifier or None,
                    "processing_status": event.processing_status,
                    "response_code": event.response_code,
                    "remote_ip": event.remote_ip,
                    "note": event.note or None,
                    "payment_public_id": str(event.payment.public_id) if event.payment_id else None,
                }
                for event in page
            ])

        if kind != "transactions":
            raise ValidationError("kind: transactions yoki webhooks.")

        queryset = ProviderTransaction.objects.select_related("payment").filter(
            payment_id__in=visible_payments
        )
        if params.get("provider"):
            queryset = queryset.filter(provider=params["provider"].upper())
        if params.get("status"):
            queryset = queryset.filter(status=params["status"].upper())
        search = (params.get("q") or "").strip()
        if search:
            queryset = queryset.filter(
                Q(provider_event_id__icontains=search) | Q(provider_reference__icontains=search)
            )
        if date_from:
            queryset = queryset.filter(received_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(received_at__date__lte=date_to)
        page = paginator.paginate_queryset(queryset.order_by("-received_at"), request, view=self)
        return paginator.get_paginated_response([
            {
                "id": t.id,
                "received_at": t.received_at.isoformat(),
                "provider": t.provider,
                "provider_event_id": t.provider_event_id,
                "provider_reference": t.provider_reference or None,
                "status": t.status,
                "provider_state": t.provider_state,
                "cancel_reason": t.cancel_reason,
                "amount_tiyin": t.amount_tiyin,
                "payment_amount_tiyin": t.payment.amount_tiyin,
                "amount_matches": t.amount_tiyin == t.payment.amount_tiyin,
                "payment_status": t.payment.status,
                "payment_public_id": str(t.payment.public_id),
                "performed_at": t.performed_at.isoformat() if t.performed_at else None,
                "cancelled_at": t.cancelled_at.isoformat() if t.cancelled_at else None,
            }
            for t in page
        ])

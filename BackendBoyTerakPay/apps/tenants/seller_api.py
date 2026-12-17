"""
Sotuvchi kabineti API — /api/v1/seller/

Barcha endpointlar:
  * Mini App tokeni (aud=miniapp) talab qiladi;
  * SELLER rolini har so'rovda BAZADAN tekshiradi;
  * ma'lumotni faqat egalik zanjiridan oladi (seller_selectors).

So'rovda kelgan `contract` parametri ham egalik tekshiruvidan o'tadi —
begona ID 404 beradi.
"""

from __future__ import annotations


from django.db.models import Count, Sum
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.cash import notifications as cash_notifications
from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource, CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.collectors.scoping import collector_for_place
from apps.notifications import services as notifications
from apps.notifications.models import Notification
from apps.roles.permissions import IsSeller
from apps.support.constants import MessageAuthorRole, TicketCategory, TicketStatus
from apps.support.models import SupportTicket
from apps.support import services as support_services
from apps.tenants import seller_selectors as sel
from apps.collectors.serializers import CashDeclarationCreateSerializer
from apps.tenants.seller_serializers import (
    NotificationSerializer,
    SupportMessageCreateSerializer,
    SupportTicketCreateSerializer,
    SupportTicketDetailSerializer,
    SupportTicketListSerializer,
)
from core.dates import business_today
from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.pagination import DefaultPagination


class SellerView(APIView):
    """Sotuvchi endpointlari uchun asos."""

    permission_classes = [IsSeller]

    def contract_or_404(self, request):
        contract = sel.resolve_contract(
            request.user, request.query_params.get("contract")
        )
        if contract is None:
            raise NotFoundError("Faol savdo joyi topilmadi.")
        return contract


def _shops_payload(user) -> list[dict]:
    return [sel.describe_contract(c) for c in sel.owned_contracts(user)]


# ---------------------------------------------------------------- profil
class SellerMeView(SellerView):
    """GET /api/v1/seller/me/"""

    def get(self, request):
        user = request.user
        tenants = sel.tenants_of(user)
        return Response(
            {
                "user": {
                    "public_id": str(user.public_id),
                    "full_name": user.full_name,
                    "phone_normalized": user.phone_normalized,
                    "status": user.status,
                },
                "telegram": {
                    "linked": user.is_telegram_linked,
                    "username": user.telegram_username,
                    "linked_at": user.telegram_linked_at,
                },
                "markets": [
                    {"tenant_id": t.id, "market_name": t.market.name} for t in tenants
                ],
                "roles": sorted(request.access.roles),
                "shops": _shops_payload(user),
            }
        )


# ---------------------------------------------------------------- bosh sahifa
class SellerDashboardView(SellerView):
    """
    GET /api/v1/seller/dashboard/

    Bosh sahifa uchun BITTA so'rov — Mini App sekin tarmoqda ochilishi
    mumkin, shuning uchun 4–5 ta parallel so'rov o'rniga bitta javob.
    """

    def get(self, request):
        shops = _shops_payload(request.user)
        if not shops:
            return Response(
                {
                    "has_active_shop": False,
                    "shops": [],
                    "today": None,
                    "debt": None,
                    "recent": [],
                }
            )

        contract = self.contract_or_404(request)
        today = sel.today_state(contract)
        debt = sel.debt_summary(contract.tenant_id)

        return Response(
            {
                "has_active_shop": True,
                "as_of": business_today().isoformat(),
                "selected_contract": str(contract.public_id),
                "shops": shops,
                "shop": sel.describe_contract(contract),
                "today": {
                    "charge_public_id": today.charge_public_id,
                    "amount_tiyin": today.amount_tiyin,
                    "status": today.status,
                    "has_charge": today.has_charge,
                },
                "debt": {
                    "previous_debt_tiyin": debt["previous_debt_tiyin"],
                    "today_due_tiyin": debt["today_due_tiyin"],
                    "total_due_tiyin": debt["total_due_tiyin"],
                    "available_credit_tiyin": debt["available_credit_tiyin"],
                    "unpaid_charge_count": debt["unpaid_charge_count"],
                    "overdue_days": debt["overdue_days"],
                    "oldest_unpaid_date": debt["oldest_unpaid_date"],
                },
                "recent": sel.recent_charges(contract, limit=8),
                "unread_notifications": notifications.unread_count(request.user.id),
            }
        )


# ---------------------------------------------------------------- savdo joyi
class SellerShopsView(SellerView):
    """GET /api/v1/seller/shops/"""

    def get(self, request):
        return Response({"results": _shops_payload(request.user)})


class SellerShopDetailView(SellerView):
    """GET /api/v1/seller/shops/{contract_public_id}/"""

    def get(self, request, public_id):
        contract = sel.get_owned_contract(request.user, public_id)
        return Response(
            {
                **sel.describe_contract(contract),
                "rate_history": sel.rate_history(contract),
            }
        )


# ---------------------------------------------------------------- qarz
class SellerDebtView(SellerView):
    """GET /api/v1/seller/debt/"""

    def get(self, request):
        contract = self.contract_or_404(request)
        return Response(
            {
                "contract": str(contract.public_id),
                "summary": sel.debt_summary(contract.tenant_id),
                "unpaid_days": sel.unpaid_days(contract),
            }
        )


class SellerChargesView(SellerView):
    """GET /api/v1/seller/charges/ — sahifalangan hisoblanmalar tarixi."""

    def get(self, request):
        from apps.billing.models import DailyCharge

        contract = self.contract_or_404(request)
        queryset = DailyCharge.objects.filter(contract=contract)

        status = request.query_params.get("status")
        if status:
            queryset = queryset.filter(status=status.upper())

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(
            queryset.order_by("-billing_date"), request, view=self
        )
        return paginator.get_paginated_response(
            [
                {
                    "public_id": str(c.public_id),
                    "billing_date": c.billing_date.isoformat(),
                    "amount_tiyin": c.payable_amount_tiyin,
                    "rate_snapshot_tiyin": c.rate_snapshot_tiyin,
                    "discount_tiyin": c.discount_amount_tiyin,
                    "status": c.status,
                    "market_place_code": c.market_place_code_snapshot,
                }
                for c in page
            ]
        )


class SellerCalendarView(SellerView):
    """GET /api/v1/seller/calendar/?year=2026&month=8"""

    def get(self, request):
        contract = self.contract_or_404(request)
        today = business_today()
        try:
            year = int(request.query_params.get("year", today.year))
            month = int(request.query_params.get("month", today.month))
        except ValueError as exc:
            raise ValidationError("year va month butun son bo'lishi kerak.") from exc
        if not (1 <= month <= 12) or not (2000 <= year <= 2100):
            raise ValidationError("Sana oralig'i noto'g'ri.")

        return Response(sel.month_calendar(contract, year=year, month=month))


# ---------------------------------------------------------------- bildirishnoma
class SellerNotificationsView(SellerView):
    """GET /api/v1/seller/notifications/"""

    def get(self, request):
        queryset = Notification.objects.for_user(request.user.id)
        if request.query_params.get("unread") == "1":
            queryset = queryset.unread()

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(
            NotificationSerializer(page, many=True).data
        )
        response.data["unread_count"] = notifications.unread_count(request.user.id)
        return response


class SellerNotificationReadView(SellerView):
    """POST /api/v1/seller/notifications/{public_id}/read/"""

    def post(self, request, public_id):
        changed = notifications.mark_read(user_id=request.user.id, public_id=public_id)
        return Response(
            {
                "changed": changed,
                "unread_count": notifications.unread_count(request.user.id),
            }
        )


class SellerNotificationReadAllView(SellerView):
    """POST /api/v1/seller/notifications/read-all/"""

    def post(self, request):
        count = notifications.mark_all_read(user_id=request.user.id)
        return Response({"marked": count, "unread_count": 0})


# ---------------------------------------------------------------- murojaat
class SellerTicketsView(SellerView):
    """GET / POST /api/v1/seller/support/"""

    throttle_scope = "support_write"

    def get(self, request):
        queryset = SupportTicket.objects.for_tenant_ids(
            sel.tenant_ids_of(request.user)
        ).select_related("market_place")

        status = request.query_params.get("status")
        if status == "open":
            queryset = queryset.open()
        elif status:
            queryset = queryset.filter(status=status.upper())

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            SupportTicketListSerializer(page, many=True).data
        )

    def post(self, request):
        serializer = SupportTicketCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        contract = sel.resolve_contract(request.user, data.get("contract"))
        if contract is None:
            raise NotFoundError("Faol savdo joyi topilmadi.")

        ticket = support_services.create_ticket(
            tenant=contract.tenant,
            author=request.user,
            category=data["category"],
            subject=data["subject"],
            body=data["body"],
            market_place=contract.market_place if data.get("attach_shop") else None,
        )
        return Response(SupportTicketDetailSerializer(ticket).data, status=201)


class SellerTicketDetailView(SellerView):
    """GET /api/v1/seller/support/{public_id}/"""

    def get_ticket(self, request, public_id) -> SupportTicket:
        ticket = (
            SupportTicket.objects.for_tenant_ids(sel.tenant_ids_of(request.user))
            .filter(public_id=public_id)
            .select_related("market_place")
            .first()
        )
        if ticket is None:
            raise NotFoundError("Murojaat topilmadi.")
        return ticket

    def get(self, request, public_id):
        return Response(
            SupportTicketDetailSerializer(self.get_ticket(request, public_id)).data
        )


class SellerTicketMessageView(SellerTicketDetailView):
    """POST /api/v1/seller/support/{public_id}/messages/"""

    throttle_scope = "support_write"

    def post(self, request, public_id):
        serializer = SupportMessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ticket = self.get_ticket(request, public_id)
        support_services.add_message(
            ticket=ticket,
            author=request.user,
            body=serializer.validated_data["body"],
            role=MessageAuthorRole.SELLER,
        )
        ticket.refresh_from_db()
        return Response(SupportTicketDetailSerializer(ticket).data, status=201)


class SellerSupportMetaView(SellerView):
    """GET /api/v1/seller/support/meta/ — forma uchun ro'yxatlar."""

    def get(self, request):
        return Response(
            {
                "categories": [
                    {"value": value, "label": label}
                    for value, label in TicketCategory.choices
                ],
                "statuses": [
                    {"value": value, "label": label}
                    for value, label in TicketStatus.choices
                ],
            }
        )


# ---------------------------------------------------------------- naqd e'loni
class SellerCashDeclarationsView(SellerView):
    """
    GET · POST /api/v1/seller/cash-declarations/

    «Naqd berdim» — bu TO'LOV EMAS (F-10). Yozuv pattachi tasdig'ini
    kutadigan holatda yaratiladi va qarzni kamaytirmaydi. Sotuvchi
    ekranida ham u «tasdiq kutilmoqda» deb ko'rinadi.
    """

    throttle_scope = "payment_write"

    def get(self, request):
        queryset = (
            CashDeclaration.objects.with_related()
            .filter(tenant_id__in=sel.tenant_ids_of(request.user))
            .order_by("-declared_at")
        )
        status_param = request.query_params.get("status")
        if status_param == "open":
            queryset = queryset.filter(status__in=CashDeclarationStatus.open_statuses())
        elif status_param:
            queryset = queryset.filter(status=status_param.upper())

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(
            [_declaration_row(d) for d in page]
        )
        # Sahifalash va filtrdan qat'i nazar: kutilayotgan so'rovlar. Mini App
        # «Naqd berdim» tugmasi holatini SHUNDAN oladi (lokal holatdan emas).
        response.data["summary"] = _pending_summary(request.user)
        return response

    def post(self, request):
        serializer = CashDeclarationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        contract = sel.resolve_contract(request.user, data.get("contract"))
        if contract is None:
            raise NotFoundError("Faol savdo joyi topilmadi.")

        # Bir savdo joyida bir vaqtda bitta kutilayotgan «naqd berdim». Takroriy
        # bosish (o'sha idempotency kaliti) esa mavjud e'lonni qaytaradi.
        key = (data.get("idempotency_key") or "")[:64]
        existing = (
            CashDeclaration.objects.with_related()
            .filter(declared_by=request.user, idempotency_key=key).first()
            if key else None
        )
        if existing is not None:
            return Response(_declaration_row(existing), status=201)
        # Sotuvchi «So'rov yuborildi» oynasida «Naqd to'ladim» ni ONGLI bosib
        # qo'shimcha summa yuborsa (`additional: true`) — qabul qilinadi.
        # Belgisiz so'rov (eski ekran, bot, tasodifiy qayta bosish) — 409.
        additional = request.data.get("additional") in (True, "true", "1", 1)
        if not additional and CashDeclaration.objects.filter(
            tenant=contract.tenant, market_place=contract.market_place,
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
        ).exists():
            raise PendingCashDeclaration(
                "Avval yuborilgan naqd so'rovingiz pattachi tomonidan ko'rib chiqilmoqda."
            )

        collector = collector_for_place(contract.market_place)
        if collector is None:
            # E'lon YARATILMAYDI: egasiz e'lon hech kim tasdiqlay olmaydigan
            # "osilgan" qarz da'vosiga aylanardi. Urinish auditda qoladi va
            # bozor adminlari signal oladi (admin e'tibor panelida ham ko'rinadi).
            audit.record(
                AuditAction.CASH_DECLARED,
                actor=request.user,
                outcome=AuditOutcome.FAILURE,
                entity_type="MarketPlace",
                entity_id=contract.market_place_id,
                metadata={"reason": "collector_not_assigned", "amount_tiyin": data["amount_tiyin"],
                          "place": contract.market_place.code},
            )
            cash_notifications.notify_missing_collector(contract=contract, seller=request.user)
            raise cash_notifications.CollectorNotAssigned(
                "Sizga pattachi biriktirilmagan. Ma'muriyatga xabar berildi — pattachi "
                "biriktirilgach naqd to'lovni qayta e'lon qiling."
            )

        declaration = cash_services.declare_cash(
            tenant=contract.tenant,
            collector=collector,
            amount_tiyin=data["amount_tiyin"],
            declared_by=request.user,
            source=CashDeclarationSource.SELLER,
            market_place=contract.market_place,
            idempotency_key=data.get("idempotency_key", ""),
        )

        # Faqat mas'ul pattachiga — Telegram'da «Ilovada ko'rish / Bekor qilish /
        # Tasdiqlash» tugmalari bilan. Takroriy so'rovda (idempotency) dedupe.
        cash_notifications.notify_collector_declared(declaration)
        return Response(_declaration_row(declaration), status=201)


class SellerCashDeclarationCancelView(SellerView):
    """
    POST /api/v1/seller/cash-declarations/<uuid>/cancel/

    Sotuvchi o'z KUTILAYOTGAN so'rovini qaytarib oladi (masalan, xato summa
    yoki pul aslida berilmagan). Boshqa sotuvchining e'loni — 404.
    """

    throttle_scope = "payment_write"

    def post(self, request, public_id):
        declaration = (
            CashDeclaration.objects.with_related()
            .filter(tenant_id__in=sel.tenant_ids_of(request.user), public_id=public_id)
            .first()
        )
        if declaration is None:
            raise NotFoundError("Naqd so'rovi topilmadi.")
        declaration = cash_services.cancel_declaration(declaration, seller=request.user)
        return Response(_declaration_row(declaration))


class SellerCashDeclarationCancelPendingView(SellerView):
    """
    POST /api/v1/seller/cash-declarations/cancel-pending/

    Barcha kutilayotgan so'rovlarni birdan qaytarib olish (`contract` berilsa
    — faqat o'sha savdo joyi). Har biri alohida audit yozuvi bilan.
    """

    throttle_scope = "payment_write"

    def post(self, request):
        queryset = CashDeclaration.objects.filter(
            tenant_id__in=sel.tenant_ids_of(request.user),
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
        )
        contract_id = request.data.get("contract")
        if contract_id:
            contract = sel.resolve_contract(request.user, contract_id)
            if contract is None:
                raise NotFoundError("Faol savdo joyi topilmadi.")
            queryset = queryset.filter(market_place=contract.market_place)
        cancelled = 0
        for declaration in queryset.order_by("id"):
            try:
                cash_services.cancel_declaration(declaration, seller=request.user)
                cancelled += 1
            except cash_services.DeclarationTransitionNotAllowed:
                # Shu orada pattachi tasdiqladi — u to'g'ri holatda qoladi.
                continue
        return Response({"cancelled": cancelled, "summary": _pending_summary(request.user)})


#: Sotuvchi tilidagi uch holat (+ sotuvchi o'zi bekor qilgani).
_DECLARATION_STATE = {
    CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION: "pending",
    CashDeclarationStatus.COLLECTOR_CONFIRMED: "confirmed",
    # Pattachi «olmadim» dedi — sotuvchi uchun «bekor qilindi», admin nizoni ko'radi.
    CashDeclarationStatus.DISPUTED: "rejected",
    CashDeclarationStatus.REJECTED: "rejected",
    CashDeclarationStatus.CANCELLED: "cancelled",
}


class PendingCashDeclaration(ConflictError):
    code = "cash_declaration_pending"


def _pending_summary(user) -> dict:
    pending = (
        CashDeclaration.objects.with_related()
        .filter(tenant_id__in=sel.tenant_ids_of(user),
                status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION)
        .order_by("-declared_at")
    )
    totals = pending.aggregate(n=Count("id"), t=Sum("amount_tiyin"))
    # Oxirgi hal qilinganlar — «So'rov yuborildi» oynasida kutilayotganlar
    # yonida ko'rsatiladi: tasdiqlangan so'rov «kutilmoqda» ro'yxatidagi
    # (boshqa, eski) so'rov bilan adashtirilmasin.
    resolved = (
        CashDeclaration.objects.with_related()
        .filter(tenant_id__in=sel.tenant_ids_of(user))
        .exclude(status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION)
        .order_by("-resolved_at", "-declared_at")[:3]
    )
    return {
        "pending_count": totals["n"] or 0,
        "pending_amount_tiyin": totals["t"] or 0,
        "pending": [_declaration_row(d) for d in pending[:5]],
        "recent_resolved": [_declaration_row(d) for d in resolved],
    }


def _declaration_row(declaration: CashDeclaration) -> dict:
    return {
        "public_id": str(declaration.public_id),
        "status": declaration.status,
        "state": _DECLARATION_STATE.get(declaration.status, "pending"),
        "amount_tiyin": declaration.amount_tiyin,
        "market_place_code": (
            declaration.market_place.code if declaration.market_place_id else None
        ),
        "collector_name": declaration.collector.full_name,
        "declared_at": declaration.declared_at.isoformat(),
        "resolved_at": (
            declaration.resolved_at.isoformat() if declaration.resolved_at else None
        ),
        "rejection_reason": declaration.rejection_reason,
        "rejection_reason_label": (
            declaration.get_rejection_reason_display() if declaration.rejection_reason else None
        ),
        "rejection_note": declaration.rejection_note or None,
    }

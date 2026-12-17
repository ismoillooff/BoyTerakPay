"""
Pattachi paneli API — /api/v1/collector/

Har bir endpoint uchun uchta darvoza:

  1. Mini App tokeni (aud=miniapp) — `core.authentication`.
  2. COLLECTOR roli — har so'rovda BAZADAN tekshiriladi (eski token yaramaydi).
  3. Hudud — `CollectorAssignment` jadvalidan. So'rovdagi ID doiradan tashqarida
     bo'lsa 404 (IDOR himoyasi, 51-bo'lim).

Moliyaviy amallar (QR yaratish, naqd tasdiqlash, kassaga topshirish)
qo'shimcha ravishda `Permission` tekshiruvidan ham o'tadi.
"""

from __future__ import annotations

from datetime import datetime

from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.constants import DailyChargeStatus
from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.cashbox import selectors as cashbox_selectors
from apps.cashbox import services as cashbox_services
from apps.cashbox.constants import HandoverStatus
from apps.cashbox.models import CashHandover
from apps.collectors import selectors as sel
from apps.collectors import services as collector_services
from apps.collectors.constants import IssueCategory, IssueStatus, VisitResult
from apps.collectors.models import CollectorIssue
from apps.collectors.scoping import (
    active_contract_for_place,
    get_place,
    require_scope,
)
from apps.collectors.serializers import (
    CashCollectSerializer,
    CashRejectSerializer,
    DayCloseSerializer,
    HandoverCreateSerializer,
    IssueCreateSerializer,
    QrSessionCreateSerializer,
    VisitSerializer,
)
from apps.markets.models import Market
from apps.notifications import services as notifications
from apps.notifications.models import Notification
from apps.payments import providers as provider_registry
from apps.payments.exceptions import NothingToPay
from apps.payments.models import Payment
from apps.qr_payments import services as qr_services
from apps.qr_payments.constants import PaymentSessionStatus
from apps.qr_payments.models import PaymentSession
from apps.roles.constants import Permission
from apps.roles.permissions import IsCollector, RequirePermission
from apps.tenants.seller_serializers import NotificationSerializer
from core.dates import business_today
from core.exceptions import NotFoundError, ValidationError
from core.pagination import DefaultPagination


def _parse_date(value, field: str):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError(f"{field} formati noto'g'ri (YYYY-MM-DD).") from exc


class CollectorView(APIView):
    """Pattachi endpointlari uchun asos."""

    permission_classes = [IsCollector]

    def scope(self, request):
        """Doira HAR SO'ROVDA qaytadan o'qiladi — bekor qilingan biriktirma darhol ta'sir qiladi."""
        return require_scope(
            request.user, sector_public_id=request.query_params.get("sector")
        )

    def as_of(self, request):
        return _parse_date(request.query_params.get("as_of"), "as_of") or business_today()


class FinancialCollectorView(CollectorView):
    """Moliyaviy amal — rol + ruxsat ikkalasi ham tekshiriladi."""

    permission_classes = [IsCollector, RequirePermission]


# ================================================================= profil
class CollectorMeView(CollectorView):
    """GET /api/v1/collector/me/"""

    def get(self, request):
        scope = self.scope(request)
        user = request.user
        as_of = self.as_of(request)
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
                },
                "roles": sorted(request.access.roles),
                "sectors": scope.describe(),
                "shops_count": sel.scoped_contracts(scope).count(),
                "today": sel.collection_summary(scope, as_of=as_of),
                "unread_notifications": notifications.unread_count(user.id),
                # Online provayder ulanmagan bo'lsa, QR tugmasi mijozda
                # o'chiriladi. Ishlamaydigan tugma ko'rsatishdan ko'ra
                # sababni aytish to'g'riroq (79-bo'lim).
                "online_payment_available": bool(
                    provider_registry.available_providers()
                ),
            }
        )


class CollectorAssignmentsView(CollectorView):
    """GET /api/v1/collector/assignments/ — sektor almashtirgich uchun."""

    def get(self, request):
        scope = require_scope(request.user)
        return Response({"results": scope.describe()})


# ================================================================= bosh sahifa
class CollectorDashboardView(CollectorView):
    """
    GET /api/v1/collector/dashboard/

    Bosh sahifaning HAMMA raqami bitta javobda: bozorda internet sust
    bo'lishi mumkin, 6 ta parallel so'rov esa ekranni bo'lak-bo'lak
    yuklardi (47-bo'lim).
    """

    def get(self, request):
        scope = self.scope(request)
        payload = sel.dashboard(request.user, scope, as_of=self.as_of(request))
        payload["online_payment_available"] = bool(
            provider_registry.available_providers()
        )
        return Response(payload)


# ================================================================= savdo joylari
class CollectorShopsView(CollectorView):
    """
    GET /api/v1/collector/shops/

    Parametrlar: search · status · sort · sector · include_vacant
    """

    def get(self, request):
        scope = self.scope(request)
        params = request.query_params

        rows = sel.shop_rows(
            scope,
            as_of=self.as_of(request),
            search=params.get("search", ""),
            status_filter=params.get("status", "all"),
            sort=params.get("sort", "route"),
            # Bo'sh savdo joylari SUKUT BO'YICHA ko'rsatilmaydi: sektorda
            # o'nlab bo'sh joy bo'lishi mumkin va ular pattachining ish
            # ro'yxatini ko'mib yuborardi. Ular «Bo'sh» filtri orqali
            # ochiladi.
            include_vacant=params.get("include_vacant", "0") == "1"
            or params.get("status") == "vacant",
        )

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        response = paginator.get_paginated_response(page)
        response.data["filters"] = list(sel.SHOP_FILTERS)
        response.data["sorts"] = list(sel.SHOP_SORTS)
        return response


class CollectorShopDetailView(CollectorView):
    """GET /api/v1/collector/shops/{market_place_public_id}/"""

    def get(self, request, public_id):
        scope = self.scope(request)
        place = get_place(scope, public_id)
        return Response(sel.shop_detail(scope, place, as_of=self.as_of(request)))


def _paginate_results(request, view, payload: dict) -> dict:
    """
    Ixtiyoriy sahifalash (Bot 2.0).

    `page` parametri BERILMASA javob avvalgidek to'liq qaytadi — Mini App
    shartnomasi o'zgarmaydi. Berilsa, `results` sahifalanadi va umumiy
    ko'rsatkichlar (count, total, buckets, current_index) saqlanadi.
    """
    if "page" not in request.query_params:
        return payload
    paginator = DefaultPagination()
    page = paginator.paginate_queryset(payload["results"], request, view=view)
    return {
        **payload,
        "results": page,
        "page": paginator.page.number,
        "num_pages": paginator.page.paginator.num_pages,
        "page_size": paginator.get_page_size(request),
        "next": paginator.get_next_link(),
        "previous": paginator.get_previous_link(),
    }


class CollectorDebtorsView(CollectorView):
    """GET /api/v1/collector/debtors/?age=2-3&sort=debt[&page=1]"""

    def get(self, request):
        scope = self.scope(request)
        payload = sel.debtor_rows(
            scope,
            as_of=self.as_of(request),
            age_bucket=request.query_params.get("age", ""),
            sort=request.query_params.get("sort", "debt"),
        )
        return Response(_paginate_results(request, self, payload))


class CollectorRouteView(CollectorView):
    """GET /api/v1/collector/route/ — yig'im marshruti (23-bo'lim)[&page=1]."""

    def get(self, request):
        scope = self.scope(request)
        payload = sel.route_rows(scope, as_of=self.as_of(request))
        return Response(_paginate_results(request, self, payload))


class CollectorVisitView(CollectorView):
    """POST /api/v1/collector/shops/{public_id}/visit/ — operatsion holat."""

    def post(self, request, public_id):
        scope = self.scope(request)
        place = get_place(scope, public_id)

        serializer = VisitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        visit = collector_services.record_visit(
            collector=request.user,
            market_place=place,
            result=serializer.validated_data["result"],
            note=serializer.validated_data.get("note", ""),
        )
        return Response(
            {
                "market_place_public_id": str(place.public_id),
                "result": visit.result,
                "visited_at": visit.visited_at.isoformat(),
            },
            status=201,
        )


# ================================================================= summa tanlash
def _resolve_amount(scope, place, *, preset: str, requested: int, as_of):
    """
    To'lov summasini SERVERDA aniqlaydi.

    Mijoz «bugungi» yoki «jami qarz» desa, summa qaytadan hisoblanadi.
    Ixtiyoriy summa esa jami qarzdan oshib keta olmaydi — aks holda
    ortiqcha pul avansga tushib, pattachi buni bilmay qolardi.
    """
    contract = active_contract_for_place(scope, place)
    if contract is None:
        raise NotFoundError("Bu savdo joyida amaldagi shartnoma yo'q.")

    money = sel.money_by_contract([contract.id], as_of=as_of).get(contract.id)
    if money is None or money.total_due_tiyin <= 0:
        raise NothingToPay(
            f"{place.code} bo'yicha to'lanmagan qarz yo'q."
        )

    if preset == "today":
        amount = money.today_due_tiyin
    elif preset == "total":
        amount = money.total_due_tiyin
    else:
        amount = requested

    amount = collector_services.validate_amount(
        amount, maximum=money.total_due_tiyin
    )
    return contract, amount, money


# ================================================================= QR
class CollectorQrSessionsView(FinancialCollectorView):
    """
    GET · POST /api/v1/collector/payment-sessions/

    QR ichida summa ham, ID ham YO'Q — faqat bir martalik token.
    """

    throttle_scope = "payment_write"

    required_permission = Permission.QR_CREATE

    def get(self, request):
        queryset = (
            PaymentSession.objects.with_related()
            .filter(collector=request.user)
            .order_by("-created_at")
        )
        status_param = request.query_params.get("status")
        if status_param:
            queryset = queryset.filter(status=status_param.upper())

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            [_session_row(s) for s in page]
        )

    def post(self, request):
        scope = self.scope(request)
        serializer = QrSessionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        existing = _existing_session(request.user, data.get("idempotency_key", ""))
        if existing is not None:
            # Xom token qaytarilmaydi — u bazada saqlanmaydi. Mijoz
            # sessiyani `public_id` bo'yicha kuzatadi.
            return Response(_session_row(existing), status=200)

        place = get_place(scope, data["market_place"])
        contract, amount, _ = _resolve_amount(
            scope,
            place,
            preset=data["preset"],
            requested=data["amount_tiyin"],
            as_of=business_today(),
        )

        session, token = qr_services.create_session(
            collector=request.user,
            tenant=contract.tenant,
            market_place=place,
            amount_tiyin=amount,
            ttl_seconds=data.get("ttl_seconds")
            or qr_services.DEFAULT_SESSION_TTL_SECONDS,
            idempotency_key=data.get("idempotency_key", ""),
        )
        return Response(_session_row(session, token=token), status=201)


class CollectorQrSessionDetailView(CollectorView):
    """
    GET /api/v1/collector/payment-sessions/{public_id}/

    QR ekrani shu endpointni so'rab turadi. Frontend to'lovni O'ZI
    tasdiqlangan deb hisoblamaydi — holat faqat shu yerdan keladi (F-9).
    """

    def get_session(self, request, public_id) -> PaymentSession:
        session = (
            PaymentSession.objects.with_related()
            .filter(collector=request.user, public_id=public_id)
            .first()
        )
        if session is None:
            raise NotFoundError("QR sessiyasi topilmadi.")
        return qr_services.expire_if_due(session)

    def get(self, request, public_id):
        return Response(_session_row(self.get_session(request, public_id)))


class CollectorQrSessionCancelView(CollectorQrSessionDetailView):
    """POST /api/v1/collector/payment-sessions/{public_id}/cancel/"""

    def post(self, request, public_id):
        session = self.get_session(request, public_id)
        qr_services.cancel_session(session, actor=request.user)
        session.refresh_from_db()
        return Response(_session_row(session))


def _existing_session(collector, idempotency_key: str) -> PaymentSession | None:
    if not idempotency_key:
        return None
    return (
        PaymentSession.objects.with_related()
        .filter(collector=collector, idempotency_key=idempotency_key[:64])
        .first()
    )


def _existing_declaration(collector, idempotency_key: str) -> CashDeclaration | None:
    if not idempotency_key:
        return None
    return (
        CashDeclaration.objects.with_related()
        .filter(declared_by=collector, idempotency_key=idempotency_key[:64])
        .first()
    )


def _session_row(session: PaymentSession, *, token: str = "") -> dict:
    row = {
        "public_id": str(session.public_id),
        "status": session.status,
        "amount_tiyin": session.amount_tiyin,
        "market_place_code": session.market_place.code,
        "tenant_name": session.tenant.name,
        "expires_at": session.expires_at.isoformat(),
        "seconds_left": session.seconds_left,
        "created_at": session.created_at.isoformat(),
        "paid_at": session.paid_at.isoformat() if session.paid_at else None,
        "opened": session.open_count > 0,
        "payment": None,
    }
    if session.payment_id and session.status == PaymentSessionStatus.PAID:
        payment = session.payment
        provider = payment.provider_transactions.order_by("-received_at").first()
        row["payment"] = {
            "public_id": str(payment.public_id),
            "amount_tiyin": payment.amount_tiyin,
            "confirmed_at": (
                payment.confirmed_at.isoformat() if payment.confirmed_at else None
            ),
            "provider": provider.provider if provider else None,
        }
    if token:
        base = (settings.QR_PUBLIC_BASE_URL or "").rstrip("/")
        row["token"] = token
        row["qr_url"] = f"{base}/{token}" if base else token
    return row


# ================================================================= naqd
class CollectorCashCollectView(FinancialCollectorView):
    """
    POST /api/v1/collector/cash-payments/

    Pattachi sotuvchidan naqd oldi. Ikki marta bosishdan `idempotency_key`
    himoya qiladi (48-bo'lim).
    """

    required_permission = Permission.CASH_CONFIRM

    def post(self, request):
        scope = self.scope(request)
        serializer = CashCollectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Takroriy so'rov MAVJUD yozuvni qaytaradi va bu tekshiruv summani
        # qayta hisoblashdan OLDIN bo'ladi: birinchi so'rov qarzni yopgani
        # uchun ikkinchisi «qarz yo'q» degan chalg'ituvchi xato berardi
        # (48-bo'lim).
        existing = _existing_declaration(request.user, data.get("idempotency_key", ""))
        if existing is not None:
            return Response(_declaration_row(existing), status=200)

        place = get_place(scope, data["market_place"])
        contract, amount, _ = _resolve_amount(
            scope,
            place,
            preset=data["preset"],
            requested=data["amount_tiyin"],
            as_of=business_today(),
        )

        declaration = cash_services.collect_cash(
            tenant=contract.tenant,
            collector=request.user,
            amount_tiyin=amount,
            market_place=place,
            idempotency_key=data.get("idempotency_key", ""),
            note=data.get("note", ""),
        )
        return Response(_declaration_row(declaration), status=201)


class CollectorCashConfirmationsView(CollectorView):
    """
    GET /api/v1/collector/cash-confirmations/

    Sotuvchi «naqd berdim» degan, pattachi tasdig'ini kutayotgan e'lonlar.
    """

    def get(self, request):
        queryset = (
            CashDeclaration.objects.with_related()
            .filter(collector=request.user)
            .order_by("-declared_at")
        )
        status_param = request.query_params.get("status", "waiting")
        if status_param == "waiting":
            queryset = queryset.filter(
                status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION
            )
        elif status_param and status_param != "all":
            queryset = queryset.filter(status=status_param.upper())

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(
            [_declaration_row(d) for d in page]
        )
        response.data["waiting_count"] = CashDeclaration.objects.filter(
            collector=request.user,
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
        ).count()
        return response


class _DeclarationActionView(FinancialCollectorView):
    required_permission = Permission.CASH_CONFIRM

    def get_declaration(self, request, public_id) -> CashDeclaration:
        declaration = (
            CashDeclaration.objects.with_related()
            .filter(collector=request.user, public_id=public_id)
            .first()
        )
        if declaration is None:
            raise NotFoundError("Naqd e'loni topilmadi.")
        return declaration


class CollectorCashDeclarationDetailView(CollectorView):
    """
    GET /api/v1/collector/cash-confirmations/{public_id}/

    Bitta e'lon (bildirishnoma chuqur havolasi uchun). Faqat shu pattachiga
    yo'naltirilgan e'lon ochiladi — begona ID 404.
    """

    def get(self, request, public_id):
        declaration = (
            CashDeclaration.objects.with_related()
            .filter(collector=request.user, public_id=public_id)
            .first()
        )
        if declaration is None:
            raise NotFoundError("Naqd e'loni topilmadi.")
        return Response(_declaration_row(declaration))


class CollectorCashConfirmView(_DeclarationActionView):
    """POST /api/v1/collector/cash-confirmations/{public_id}/confirm/"""

    def post(self, request, public_id):
        declaration = self.get_declaration(request, public_id)
        declaration = cash_services.confirm_declaration(
            declaration, collector=request.user
        )
        declaration.refresh_from_db()
        return Response(_declaration_row(declaration))


class CollectorCashRejectView(_DeclarationActionView):
    """POST /api/v1/collector/cash-confirmations/{public_id}/reject/"""

    def post(self, request, public_id):
        serializer = CashRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        declaration = self.get_declaration(request, public_id)
        declaration = cash_services.reject_declaration(
            declaration,
            collector=request.user,
            reason=serializer.validated_data["reason"],
            note=serializer.validated_data.get("note", ""),
        )
        declaration.refresh_from_db()
        return Response(_declaration_row(declaration))


def _declaration_row(declaration: CashDeclaration) -> dict:
    return {
        "public_id": str(declaration.public_id),
        "status": declaration.status,
        "source": declaration.source,
        "amount_tiyin": declaration.amount_tiyin,
        "market_place_code": (
            declaration.market_place.code if declaration.market_place_id else None
        ),
        "tenant_name": declaration.tenant.name,
        "declared_by": declaration.declared_by.full_name,
        "declared_at": declaration.declared_at.isoformat(),
        "resolved_at": (
            declaration.resolved_at.isoformat() if declaration.resolved_at else None
        ),
        "rejection_reason": declaration.rejection_reason,
        "rejection_note": declaration.rejection_note,
        "payment_public_id": (
            str(declaration.payment.public_id) if declaration.payment_id else None
        ),
    }


# ================================================================= yig'im tarixi
class CollectorCollectionsView(CollectorView):
    """
    GET /api/v1/collector/collections/

    Parametrlar: date_from · date_to · period=today|yesterday|week|month
    · method=CASH|ONLINE · status
    """

    PERIODS = ("today", "yesterday", "week", "month")

    def get(self, request):
        params = request.query_params
        today = business_today()
        date_from = _parse_date(params.get("date_from"), "date_from")
        date_to = _parse_date(params.get("date_to"), "date_to")

        period = params.get("period")
        if period in self.PERIODS and not (date_from or date_to):
            date_from, date_to = self._period_range(period, today)

        queryset = sel.collection_history(
            request.user.id,
            date_from=date_from,
            date_to=date_to,
            method=params.get("method", ""),
            status=params.get("status", ""),
        )

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response([sel.payment_row(p) for p in page])
        response.data["totals"] = self._totals(queryset)
        return response

    @staticmethod
    def _period_range(period: str, today):
        from datetime import timedelta

        if period == "today":
            return today, today
        if period == "yesterday":
            day = today - timedelta(days=1)
            return day, day
        if period == "week":
            return today - timedelta(days=today.weekday()), today
        return today.replace(day=1), today

    @staticmethod
    def _totals(queryset) -> dict:
        from django.db.models import Count, Q, Sum

        from apps.payments.constants import PaymentMethod, PaymentStatus

        aggregate = queryset.aggregate(
            total=Sum("amount_tiyin", filter=Q(status=PaymentStatus.CONFIRMED)),
            cash=Sum(
                "amount_tiyin",
                filter=Q(status=PaymentStatus.CONFIRMED, method=PaymentMethod.CASH),
            ),
            online=Sum(
                "amount_tiyin",
                filter=Q(status=PaymentStatus.CONFIRMED, method=PaymentMethod.ONLINE),
            ),
            count=Count("id"),
        )
        return {
            "total_tiyin": aggregate["total"] or 0,
            "cash_tiyin": aggregate["cash"] or 0,
            "online_tiyin": aggregate["online"] or 0,
            "count": aggregate["count"] or 0,
        }


class CollectorCollectionDetailView(CollectorView):
    """GET /api/v1/collector/collections/{public_id}/"""

    def get(self, request, public_id):
        payment = (
            Payment.objects.with_related()
            .filter(collected_by=request.user, public_id=public_id)
            .first()
        )
        if payment is None:
            raise NotFoundError("To'lov topilmadi.")
        return Response(sel.payment_detail(payment))


# ================================================================= kassa
class CollectorCashBalanceView(CollectorView):
    """
    GET /api/v1/collector/cash-balance/

    Qoldiq SERVERDA hisoblanadi (F-5). Frontend uni hech qachon o'zi
    hisoblamaydi va tahrirlay olmaydi.
    """

    def get(self, request):
        scope = self.scope(request)
        as_of = self.as_of(request)
        balance = cashbox_selectors.collector_cash_balance(
            request.user.id, market_ids=scope.market_ids, today=as_of
        )
        return Response(
            {
                "as_of": as_of.isoformat(),
                **balance.as_dict(),
                "markets": [
                    {"public_id": str(m.public_id), "name": m.name}
                    for m in Market.objects.filter(id__in=scope.market_ids)
                ],
            }
        )


class CollectorHandoversView(FinancialCollectorView):
    """GET · POST /api/v1/collector/handovers/"""

    required_permission = Permission.HANDOVER_CREATE

    def get(self, request):
        queryset = (
            CashHandover.objects.with_related()
            .filter(collector=request.user)
            .order_by("-created_at")
        )
        status_param = request.query_params.get("status")
        if status_param == "open":
            queryset = queryset.filter(status__in=HandoverStatus.open_statuses())
        elif status_param:
            queryset = queryset.filter(status=status_param.upper())

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response([_handover_row(h) for h in page])

    def post(self, request):
        scope = self.scope(request)
        serializer = HandoverCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        market = self._resolve_market(scope, data.get("market"))
        handover = cashbox_services.create_handover(
            collector=request.user,
            market=market,
            amount_tiyin=data["amount_tiyin"],
            note=data.get("note", ""),
            idempotency_key=data.get("idempotency_key", ""),
        )
        return Response(_handover_row(handover), status=201)

    @staticmethod
    def _resolve_market(scope, public_id) -> Market:
        markets = Market.objects.filter(id__in=scope.market_ids)
        if public_id:
            market = markets.filter(public_id=public_id).first()
            if market is None:
                raise NotFoundError("Bozor topilmadi yoki sizga biriktirilmagan.")
            return market
        market = markets.first()
        if market is None:
            raise NotFoundError("Biriktirilgan bozor topilmadi.")
        return market


class CollectorHandoverDetailView(CollectorView):
    """GET /api/v1/collector/handovers/{public_id}/"""

    def get(self, request, public_id):
        handover = (
            CashHandover.objects.with_related()
            .filter(collector=request.user, public_id=public_id)
            .first()
        )
        if handover is None:
            raise NotFoundError("Topshiriq topilmadi.")
        return Response(_handover_row(handover, detailed=True))


def _handover_row(handover: CashHandover, *, detailed: bool = False) -> dict:
    row = {
        "public_id": str(handover.public_id),
        "reference": handover.reference,
        "status": handover.status,
        "amount_tiyin": handover.amount_tiyin,
        "market_name": handover.market.name,
        "business_date": handover.business_date.isoformat(),
        "created_at": handover.created_at.isoformat(),
        "confirmed_at": (
            handover.confirmed_at.isoformat() if handover.confirmed_at else None
        ),
        "cashier_name": handover.cashier.full_name if handover.cashier_id else None,
        "counted_amount_tiyin": handover.counted_amount_tiyin,
        "mismatch_tiyin": handover.mismatch_tiyin,
        "dispute_note": handover.dispute_note,
        "payment_count": handover.payment_count_snapshot,
    }
    if detailed:
        row["balance_snapshot_tiyin"] = handover.balance_snapshot_tiyin
        row["note"] = handover.note
        row["cancel_reason"] = handover.cancel_reason
        row["resolution_note"] = handover.resolution_note
    return row


# ================================================================= muammolar
class CollectorIssuesView(CollectorView):
    """GET · POST /api/v1/collector/issues/"""

    throttle_scope = "support_write"

    def get(self, request):
        queryset = CollectorIssue.objects.with_related().filter(collector=request.user)
        status_param = request.query_params.get("status")
        if status_param == "open":
            queryset = queryset.filter(status__in=IssueStatus.open_statuses())
        elif status_param:
            queryset = queryset.filter(status=status_param.upper())

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset.order_by("-created_at"), request, view=self)
        return paginator.get_paginated_response(sel.issue_rows(page))

    def post(self, request):
        scope = self.scope(request)
        serializer = IssueCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        place = None
        tenant = None
        sector = None
        if data.get("market_place"):
            place = get_place(scope, data["market_place"])
            sector = place.sector
            contract = active_contract_for_place(scope, place)
            tenant = contract.tenant if contract else None
        else:
            sector = self._resolve_sector(scope, data.get("sector"))

        issue = collector_services.create_issue(
            collector=request.user,
            sector=sector,
            category=data["category"],
            description=data.get("description", ""),
            market_place=place,
            tenant=tenant,
            idempotency_key=data.get("idempotency_key", ""),
        )
        return Response(sel.issue_rows([issue])[0], status=201)

    @staticmethod
    def _resolve_sector(scope, public_id):
        if public_id:
            for sector in scope.sectors:
                if str(sector.public_id) == str(public_id):
                    return sector
            raise NotFoundError("Sektor topilmadi yoki sizga biriktirilmagan.")
        if not scope.sectors:
            raise NotFoundError("Biriktirilgan sektor topilmadi.")
        return scope.sectors[0]


class CollectorIssueDetailView(CollectorView):
    """GET /api/v1/collector/issues/{public_id}/"""

    def get(self, request, public_id):
        issue = (
            CollectorIssue.objects.with_related()
            .filter(collector=request.user, public_id=public_id)
            .first()
        )
        if issue is None:
            raise NotFoundError("Muammo topilmadi.")
        return Response(sel.issue_rows([issue])[0])


class CollectorIssueMetaView(CollectorView):
    """GET /api/v1/collector/issues/meta/ — forma uchun ro'yxatlar."""

    def get(self, request):
        return Response(
            {
                "categories": [
                    {"value": v, "label": label} for v, label in IssueCategory.choices
                ],
                "statuses": [
                    {"value": v, "label": label} for v, label in IssueStatus.choices
                ],
                "visit_results": [
                    {"value": v, "label": label} for v, label in VisitResult.choices
                ],
                "charge_statuses": [
                    {"value": v, "label": label}
                    for v, label in DailyChargeStatus.choices
                ],
            }
        )


# ================================================================= bildirishnoma
class CollectorNotificationsView(CollectorView):
    """GET /api/v1/collector/notifications/"""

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


class CollectorNotificationReadView(CollectorView):
    """POST /api/v1/collector/notifications/{public_id}/read/"""

    def post(self, request, public_id):
        changed = notifications.mark_read(user_id=request.user.id, public_id=public_id)
        return Response(
            {"changed": changed, "unread_count": notifications.unread_count(request.user.id)}
        )


class CollectorNotificationReadAllView(CollectorView):
    """POST /api/v1/collector/notifications/read-all/"""

    def post(self, request):
        return Response(
            {
                "marked": notifications.mark_all_read(user_id=request.user.id),
                "unread_count": 0,
            }
        )


# ================================================================= KPI va kun yakuni
class CollectorPerformanceView(CollectorView):
    """GET /api/v1/collector/performance/"""

    def get(self, request):
        scope = self.scope(request)
        return Response(
            sel.performance(
                scope, collector_id=request.user.id, as_of=self.as_of(request)
            )
        )


class CollectorDayCloseView(CollectorView):
    """
    GET · POST /api/v1/collector/day-close/

    Kunni yakunlash MOLIYAVIY amal emas (67-bo'lim): hech qanday to'lov,
    qarz yoki kassa yozuvi o'zgarmaydi. Bu faqat pattachining tasdig'i.
    """

    def get(self, request):
        scope = self.scope(request)
        as_of = self.as_of(request)
        summary = sel.day_close_summary(request.user, scope, as_of=as_of)
        existing = collector_services.day_close_for(request.user.id, as_of)
        summary["closed"] = existing is not None
        summary["closed_at"] = existing.closed_at.isoformat() if existing else None
        return Response(summary)

    def post(self, request):
        scope = self.scope(request)
        as_of = self.as_of(request)

        serializer = DayCloseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        summary = sel.day_close_summary(request.user, scope, as_of=as_of)
        close = collector_services.close_day(
            collector=request.user,
            snapshot=summary,
            note=serializer.validated_data.get("note", ""),
            day=as_of,
        )
        return Response(
            {
                **summary,
                "closed": True,
                "closed_at": close.closed_at.isoformat(),
            },
            status=201,
        )

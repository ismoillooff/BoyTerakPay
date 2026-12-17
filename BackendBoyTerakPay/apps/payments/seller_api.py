"""
Sotuvchi online to'lovi — /api/v1/seller/payments/

QAT'IY QOIDA (§9, §10): so'rovdagi `tenant_id` ga ISHONILMAYDI. Backend
egalik zanjirini o'zi quradi:

    request.user → Tenant → RentalContract → MarketPlace

Mijoz faqat «qaysi savdo joyi» va «qancha» deb aytadi; qolganini server
aniqlaydi va tekshiradi.

To'lov BU YERDA tasdiqlanmaydi — bu yerda faqat PENDING yozuv va provayder
checkout URL'i yaratiladi. Tasdiq faqat provayder callback'idan keladi (F-9).
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from core.money import MAX_AMOUNT_TIYIN
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.debt import compute_debt
from apps.contracts.models import ContractStatus, RentalContract
from apps.payments import providers as provider_registry
from apps.payments.constants import (
    ONLINE_PROVIDERS,
    PaymentMethod,
    PaymentSource,
    PaymentStatus,
)
from apps.payments.models import Payment
from apps.payments import services as payment_services
from apps.roles.permissions import IsSeller
from apps.tenants.models import TenantStatus
from core.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from core.pagination import DefaultPagination

logger = logging.getLogger("boyterakpay.payments")


class PaymentCreateSerializer(serializers.Serializer):
    """
    Kirish MINIMAL.

    `tenant_id` ATAYLAB YO'Q — u serverda aniqlanadi (§9).
    """

    market_place_id = serializers.IntegerField(required=False)
    contract = serializers.UUIDField(required=False)
    amount_tiyin = serializers.IntegerField(min_value=1, max_value=MAX_AMOUNT_TIYIN)
    provider = serializers.CharField(max_length=12)
    # Ixtiyoriy: ikki marta bosish / tarmoq qayta urinishidan himoya (Bot 2.0).
    # Kalitsiz eski mijozlar avvalgidek ishlaydi.
    idempotency_key = serializers.CharField(
        max_length=64, required=False, allow_blank=True
    )


def _payment_row(payment: Payment, *, checkout_url: str = "") -> dict:
    """Javob. Sir yoki ichki ID chiqmaydi (§11)."""
    row = {
        "payment_id": str(payment.public_id),
        "provider": payment.provider,
        "amount_tiyin": payment.amount_tiyin,
        "status": payment.status,
        "display_status": _display_status(payment),
        "created_at": payment.created_at.isoformat(),
        "paid_at": payment.paid_at.isoformat() if payment.paid_at else None,
        "expires_at": (
            payment.checkout_expires_at.isoformat()
            if payment.checkout_expires_at else None
        ),
    }
    if checkout_url:
        row["checkout_url"] = checkout_url
    return row


def _display_status(payment: Payment) -> str:
    """
    Frontend ko'rsatadigan holat.

    Ichki holat bilan ARALASHTIRILMAYDI: moliyaviy haqiqat manbai —
    `status`, bu esa faqat ko'rinish
    (DocsBoyTerakPay/payment-state-machine.md).
    """
    if payment.status == PaymentStatus.CONFIRMED:
        return "PAID"
    if payment.status == PaymentStatus.REVERSED:
        return "CANCELLED"
    if payment.status == PaymentStatus.FAILED:
        return "FAILED"
    if payment.is_checkout_expired:
        return "EXPIRED"
    return "PENDING"


class SellerPaymentCreateView(APIView):
    """
    POST /api/v1/seller/payments/create/

    Kirish: `market_place_id` (yoki `contract`), `amount_tiyin`, `provider`.
    """

    permission_classes = [IsSeller]
    throttle_scope = "payment_write"

    def post(self, request):
        serializer = PaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        provider_name = data["provider"].upper()
        if provider_name not in ONLINE_PROVIDERS:
            raise ValidationError("Bu provayder online to'lov uchun mos emas.")
        # Yoqilmagan provayder bo'lsa shu yerda aniq xato beriladi.
        adapter = provider_registry.get_provider(provider_name)

        idempotency_key = (data.get("idempotency_key") or "")[:64]
        if idempotency_key:
            existing = Payment.objects.filter(
                created_by=request.user, idempotency_key=idempotency_key
            ).first()
            if existing is not None:
                # Takroriy so'rov — YANGI to'lov yaratilmaydi. Checkout URL
                # deterministik (public_id dan quriladi), shuning uchun faqat
                # hali ochiq to'lov uchun qayta beriladi.
                url = ""
                if existing.status == PaymentStatus.PENDING and not existing.is_checkout_expired:
                    try:
                        url = provider_registry.get_provider(
                            existing.provider
                        ).create_intent(payment=existing).checkout_url
                    except ValidationError:
                        url = ""  # provayder o'chirilgan — havola berilmaydi
                return Response(_payment_row(existing, checkout_url=url), status=200)

        contract = self._resolve_contract(request.user, data)
        amount = self._validate_amount(contract, data["amount_tiyin"])

        payment = payment_services.create_payment(
            tenant=contract.tenant,
            amount_tiyin=amount,
            method=PaymentMethod.ONLINE,
            source=PaymentSource.SELLER_ONLINE,
            market_place=contract.market_place,
            created_by=request.user,
            idempotency_key=idempotency_key,
            note=f"Online · {provider_name} · {contract.market_place.code}",
        )
        ttl = int(getattr(settings, "PAYMENT_SESSION_TTL_SECONDS", 600))
        payment.provider = provider_name
        payment.checkout_expires_at = timezone.now() + timedelta(seconds=ttl)
        payment.save(update_fields=["provider", "checkout_expires_at", "updated_at"])

        intent = adapter.create_intent(payment=payment)
        logger.info(
            "online_payment_created",
            extra={
                "payment_public_id": str(payment.public_id),
                "provider": provider_name,
                "event": "payment_created",
                "status": payment.status,
            },
        )
        return Response(
            _payment_row(payment, checkout_url=intent.checkout_url), status=201
        )

    # ------------------------------------------------------------ tekshiruv
    @staticmethod
    def _resolve_contract(user, data) -> RentalContract:
        """
        Egalik zanjiri — YAGONA manba.

        Begona savdo joyi ID si berilsa 404 qaytadi: obyekt mavjudligining
        o'zi ham ma'lumot.
        """
        queryset = RentalContract.objects.filter(
            tenant__user=user, status=ContractStatus.ACTIVE
        ).select_related(
            "tenant", "tenant__user", "market_place", "market_place__sector"
        )
        if data.get("contract"):
            contract = queryset.filter(public_id=data["contract"]).first()
        elif data.get("market_place_id"):
            contract = queryset.filter(
                market_place_id=data["market_place_id"]
            ).first()
        else:
            contract = queryset.order_by("market_place__code").first()

        if contract is None:
            raise NotFoundError("Faol savdo joyi topilmadi.")

        if contract.tenant.status != TenantStatus.ACTIVE:
            raise PermissionDeniedError("Ijarachi profili faol emas.")
        if not getattr(user, "is_access_allowed", False):
            raise PermissionDeniedError("Hisobingiz bloklangan.")
        return contract

    @staticmethod
    def _validate_amount(contract: RentalContract, amount_tiyin: int) -> int:
        """
        Summa biznes qoidasi ichida bo'lishi shart (§10).

        Yuqori chegara qarzdan ham cheklanadi: qarzdan ko'p to'lash mumkin,
        lekin cheksiz emas — avans ham nazorat ostida bo'lishi kerak.
        """
        minimum = int(getattr(settings, "PAYMENT_MIN_AMOUNT_TIYIN", 100_000))
        maximum = int(getattr(settings, "PAYMENT_MAX_AMOUNT_TIYIN", 5_000_000_00))
        if amount_tiyin <= 0:
            raise ValidationError("To'lov summasi musbat bo'lishi kerak.")
        if amount_tiyin < minimum:
            raise ValidationError(
                f"Eng kam to'lov summasi {minimum // 100} so'm."
            )
        if amount_tiyin > maximum:
            raise ValidationError(
                f"Eng ko'p to'lov summasi {maximum // 100} so'm."
            )
        return amount_tiyin


class SellerPaymentListView(APIView):
    """GET /api/v1/seller/payments/ — sotuvchining online to'lovlari tarixi."""

    permission_classes = [IsSeller]

    def get(self, request):
        queryset = (
            Payment.objects.filter(tenant__user=request.user)
            .select_related("market_place")
            .order_by("-created_at")
        )
        if request.query_params.get("method"):
            queryset = queryset.filter(method=request.query_params["method"].upper())

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            [
                {
                    **_payment_row(p),
                    "method": p.method,
                    "market_place_code": (
                        p.market_place.code if p.market_place_id else None
                    ),
                }
                for p in page
            ]
        )


class SellerPaymentDetailView(APIView):
    """
    GET /api/v1/seller/payments/{public_id}/

    Sotuvchi natija sahifasi shu endpointdan HAQIQIY holatni oladi.
    Return URL orqali kelgani PAID degani EMAS (F-9).
    """

    permission_classes = [IsSeller]

    def get(self, request, public_id):
        payment = (
            Payment.objects.filter(tenant__user=request.user, public_id=public_id)
            .select_related("market_place")
            .first()
        )
        if payment is None:
            raise NotFoundError("To'lov topilmadi.")

        allocations = [
            {
                "billing_date": a.billing_date_snapshot.isoformat(),
                "amount_tiyin": a.amount_tiyin,
            }
            for a in payment.allocations.order_by("billing_date_snapshot")
        ]
        debt = compute_debt(payment.tenant_id).as_dict()
        return Response(
            {
                **_payment_row(payment),
                "method": payment.method,
                "market_place_code": (
                    payment.market_place.code if payment.market_place_id else None
                ),
                "allocations": allocations,
                "allocated_tiyin": sum(a["amount_tiyin"] for a in allocations),
                "debt_after": debt["total_due_tiyin"],
            }
        )


class PublicPaymentStatusView(APIView):
    """
    GET /api/v1/payments/public/{public_id}/status/

    Natija sahifasi uchun — autentifikatsiyasiz, chunki foydalanuvchi
    provayderdan brauzerga qaytadi va Mini App tokeni bo'lmasligi mumkin.

    Xavfsizlik: `public_id` — taxmin qilib bo'lmaydigan UUID, va bu yerda
    FAQAT holat bilan summa qaytariladi. Ijarachi, shartnoma, savdo joyi
    yoki qarz ma'lumoti CHIQMAYDI.
    """

    authentication_classes = []
    permission_classes = []
    # `payment_write` (30/min) EMAS: natija sahifasi tasdiq kutayotganda
    # 2 soniyada bir so'raydi va 30 martagacha takrorlaydi
    # (PaymentResultPage: POLL_INTERVAL_MS=2000, MAX_POLLS=30). Bu bir
    # daqiqada roppa-rosa 30 ta so'rov — ya'ni yozuv limiti bilan bir xil,
    # va oxirgi so'rovlar 429 olardi. Bu FAQAT O'QISH endpointi, shuning
    # uchun unga o'z, kengroq chelagi berilgan.
    throttle_scope = "payment_status"

    def get(self, request, public_id):
        payment = Payment.objects.filter(public_id=public_id).first()
        if payment is None:
            raise NotFoundError("To'lov topilmadi.")
        return Response(
            {
                "payment_id": str(payment.public_id),
                "status": payment.status,
                "display_status": _display_status(payment),
                "amount_tiyin": payment.amount_tiyin,
                "provider": payment.provider,
                "paid_at": payment.paid_at.isoformat() if payment.paid_at else None,
            }
        )


class PaymentProvidersView(APIView):
    """
    GET /api/v1/seller/payments/providers/

    Qaysi provayder tugmalari ko'rsatilishi kerak. Sozlanmagan provayder
    ro'yxatga tushmaydi — ishlamaydigan tugma ko'rsatilmaydi.
    """

    permission_classes = [IsSeller]

    def get(self, request):
        providers = provider_registry.available_providers()
        return Response(
            {
                "providers": providers,
                "online_available": bool(providers),
                "min_amount_tiyin": int(
                    getattr(settings, "PAYMENT_MIN_AMOUNT_TIYIN", 100_000)
                ),
                "max_amount_tiyin": int(
                    getattr(settings, "PAYMENT_MAX_AMOUNT_TIYIN", 5_000_000_00)
                ),
            }
        )

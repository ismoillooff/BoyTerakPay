"""
Pattachi paneli sxemalari.

Qoida: summalar HAR DOIM `*_tiyin` qo'shimchasi bilan, butun son sifatida
uzatiladi. Mijoz tomonda float konvertatsiyasi bo'lmasligi kerak (53-bo'lim).
"""

from rest_framework import serializers

from core.money import MAX_AMOUNT_TIYIN

from apps.cash.constants import CashRejectionReason
from apps.collectors.constants import IssueCategory, VisitResult
from apps.payments.constants import PaymentMethod


class QrSessionCreateSerializer(serializers.Serializer):
    """QR yaratish. Summa serverda qarzga nisbatan tekshiriladi."""

    market_place = serializers.UUIDField()
    amount_tiyin = serializers.IntegerField(min_value=1, max_value=MAX_AMOUNT_TIYIN)
    # `today` / `total` — mijoz «qaysi variant» tanlaganini bildiradi;
    # summani baribir server qayta hisoblaydi.
    preset = serializers.ChoiceField(
        choices=("today", "total", "custom"), default="custom"
    )
    ttl_seconds = serializers.IntegerField(required=False, min_value=60, max_value=1800)
    idempotency_key = serializers.CharField(max_length=64, required=False, allow_blank=True)


class CashCollectSerializer(serializers.Serializer):
    """Pattachi sotuvchidan naqd oldi."""

    market_place = serializers.UUIDField()
    amount_tiyin = serializers.IntegerField(min_value=1, max_value=MAX_AMOUNT_TIYIN)
    preset = serializers.ChoiceField(
        choices=("today", "total", "custom"), default="custom"
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)
    idempotency_key = serializers.CharField(max_length=64, required=False, allow_blank=True)


class CashRejectSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=CashRejectionReason.choices)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class HandoverCreateSerializer(serializers.Serializer):
    amount_tiyin = serializers.IntegerField(min_value=1, max_value=MAX_AMOUNT_TIYIN)
    market = serializers.UUIDField(required=False, allow_null=True)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)
    idempotency_key = serializers.CharField(max_length=64, required=False, allow_blank=True)


class IssueCreateSerializer(serializers.Serializer):
    category = serializers.ChoiceField(choices=IssueCategory.choices)
    description = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    market_place = serializers.UUIDField(required=False, allow_null=True)
    sector = serializers.UUIDField(required=False, allow_null=True)
    idempotency_key = serializers.CharField(max_length=64, required=False, allow_blank=True)


class VisitSerializer(serializers.Serializer):
    result = serializers.ChoiceField(choices=VisitResult.choices)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class DayCloseSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class CashDeclarationCreateSerializer(serializers.Serializer):
    """Sotuvchi «naqd berdim» deydi (18-bo'lim)."""

    amount_tiyin = serializers.IntegerField(min_value=1, max_value=MAX_AMOUNT_TIYIN)
    contract = serializers.UUIDField(required=False, allow_null=True)
    idempotency_key = serializers.CharField(max_length=64, required=False, allow_blank=True)


PAYMENT_METHODS = [
    {"value": value, "label": label} for value, label in PaymentMethod.choices
]

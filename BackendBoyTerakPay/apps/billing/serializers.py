"""Billing API sxemalari."""

from rest_framework import serializers

from core.money import MAX_AMOUNT_TIYIN

from apps.billing.models import DailyCharge


class DailyChargeSerializer(serializers.ModelSerializer):
    """
    Hisoblanma ko'rinishi.

    Summalar TIYINda uzatiladi (`*_tiyin` qo'shimchasi bilan) — mijoz tomonda
    float konvertatsiyasi bo'lmasligi uchun. Formatlash frontendda.
    """

    market_place_code = serializers.CharField(
        source="market_place_code_snapshot", read_only=True
    )
    tenant_name = serializers.CharField(source="tenant_name_snapshot", read_only=True)
    sector_code = serializers.CharField(
        source="market_place.sector.code", read_only=True
    )

    class Meta:
        model = DailyCharge
        fields = (
            "public_id", "billing_date",
            "market_place_code", "sector_code", "tenant_name",
            "rate_snapshot_tiyin", "original_amount_tiyin",
            "discount_amount_tiyin", "payable_amount_tiyin",
            "status", "source", "created_at",
        )
        read_only_fields = fields


class ManualChargeCreateSerializer(serializers.Serializer):
    contract_public_id = serializers.UUIDField()
    billing_date = serializers.DateField()
    reason = serializers.CharField(max_length=300, allow_blank=False)
    amount_tiyin = serializers.IntegerField(required=False, min_value=1, max_value=MAX_AMOUNT_TIYIN)
    discount_tiyin = serializers.IntegerField(required=False, min_value=0, max_value=MAX_AMOUNT_TIYIN, default=0)
    replaces_public_id = serializers.UUIDField(required=False, allow_null=True)


class ChargeActionSerializer(serializers.Serializer):
    """Bekor qilish va ozod qilish uchun — sabab MAJBURIY."""

    reason = serializers.CharField(max_length=300, allow_blank=False)


class DebtSummarySerializer(serializers.Serializer):
    tenant_id = serializers.IntegerField()
    as_of = serializers.DateField()
    total_payable_tiyin = serializers.IntegerField()
    total_paid_tiyin = serializers.IntegerField()
    total_remaining_tiyin = serializers.IntegerField()
    today_due_tiyin = serializers.IntegerField()
    previous_debt_tiyin = serializers.IntegerField()
    total_due_tiyin = serializers.IntegerField()
    available_credit_tiyin = serializers.IntegerField()
    unpaid_charge_count = serializers.IntegerField()
    oldest_unpaid_date = serializers.DateField(allow_null=True)
    overdue_days = serializers.IntegerField()

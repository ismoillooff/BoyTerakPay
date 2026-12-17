"""
Qarz hisoblash xizmati.

QAT'IY QOIDA (F-4 invarianti): hech qanday o'zgaruvchan `debt` maydoni YO'Q.
Qarz har doim hisoblanadi:

    qarz = Σ(hisoblanma payable) − Σ(taqsimlangan to'lov) − Σ(qo'llanilgan avans)

CANCELLED va EXEMPT hisoblanmalar hisobga KIRMAYDI.

Samaradorlik hiylasi: holat allaqachon to'lov haqidagi ma'lumotni saqlaydi —
PAID = to'liq to'langan, UNPAID = 0 to'langan. Shuning uchun to'lov manbasiga
faqat PARTIAL hisoblanmalar uchun murojaat qilinadi, ular esa har doim juda oz.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from django.db.models import Count, Min, Q, Sum

from apps.billing.allocations import get_allocation_source
from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from core.dates import business_today


@dataclass(frozen=True)
class DebtSummary:
    """Ijarachining berilgan sanadagi moliyaviy holati. Barcha summalar TIYINda."""

    tenant_id: int
    as_of: date

    total_payable_tiyin: int
    total_paid_tiyin: int
    total_remaining_tiyin: int

    # 12-talab: bugungi va oldingi qarz ATALYAN ajratilgan —
    # Sotuvchi Mini App aynan shu uchtasini ko'rsatadi.
    today_due_tiyin: int
    previous_debt_tiyin: int
    total_due_tiyin: int

    available_credit_tiyin: int

    unpaid_charge_count: int
    oldest_unpaid_date: date | None
    overdue_days: int

    def as_dict(self) -> dict:
        return {
            "tenant_id": self.tenant_id,
            "as_of": self.as_of.isoformat(),
            "total_payable_tiyin": self.total_payable_tiyin,
            "total_paid_tiyin": self.total_paid_tiyin,
            "total_remaining_tiyin": self.total_remaining_tiyin,
            "today_due_tiyin": self.today_due_tiyin,
            "previous_debt_tiyin": self.previous_debt_tiyin,
            "total_due_tiyin": self.total_due_tiyin,
            "available_credit_tiyin": self.available_credit_tiyin,
            "unpaid_charge_count": self.unpaid_charge_count,
            "oldest_unpaid_date": (
                self.oldest_unpaid_date.isoformat() if self.oldest_unpaid_date else None
            ),
            "overdue_days": self.overdue_days,
        }


def compute_debt(tenant_id: int, *, as_of: date | None = None) -> DebtSummary:
    """Bitta ijarachi uchun qarz xulosasi."""
    as_of = as_of or business_today()

    charges = DailyCharge.objects.billable().filter(
        tenant_id=tenant_id, billing_date__lte=as_of
    )

    totals = charges.aggregate(
        payable=Sum("payable_amount_tiyin"),
        paid_full=Sum(
            "payable_amount_tiyin", filter=Q(status=DailyChargeStatus.PAID)
        ),
        unpaid_amount=Sum(
            "payable_amount_tiyin", filter=Q(status=DailyChargeStatus.UNPAID)
        ),
        partial_amount=Sum(
            "payable_amount_tiyin", filter=Q(status=DailyChargeStatus.PARTIAL)
        ),
        open_count=Count("id", filter=Q(status__in=DailyChargeStatus.open_statuses())),
        oldest_open=Min(
            "billing_date", filter=Q(status__in=DailyChargeStatus.open_statuses())
        ),
    )

    total_payable = totals["payable"] or 0
    paid_full = totals["paid_full"] or 0

    # Faqat PARTIAL hisoblanmalar uchun to'lov manbasiga murojaat.
    partial_ids = list(
        charges.filter(status=DailyChargeStatus.PARTIAL).values_list("id", flat=True)
    )
    source = get_allocation_source()
    partial_paid_map = source.paid_amounts(partial_ids) if partial_ids else {}
    partial_paid = sum(partial_paid_map.values())

    total_paid = paid_full + partial_paid
    total_remaining = total_payable - total_paid

    # Bugungi / oldingi ajratish
    today_remaining = _remaining_for(
        charges.filter(billing_date=as_of), partial_paid_map
    )
    previous_remaining = _remaining_for(
        charges.filter(billing_date__lt=as_of), partial_paid_map
    )

    oldest_open = totals["oldest_open"]
    overdue_days = (as_of - oldest_open).days if oldest_open else 0

    return DebtSummary(
        tenant_id=tenant_id,
        as_of=as_of,
        total_payable_tiyin=total_payable,
        total_paid_tiyin=total_paid,
        total_remaining_tiyin=total_remaining,
        today_due_tiyin=today_remaining,
        previous_debt_tiyin=previous_remaining,
        total_due_tiyin=today_remaining + previous_remaining,
        available_credit_tiyin=source.available_credit(tenant_id),
        unpaid_charge_count=totals["open_count"] or 0,
        oldest_unpaid_date=oldest_open,
        overdue_days=max(overdue_days, 0),
    )


def _remaining_for(queryset, partial_paid_map: dict[int, int]) -> int:
    """Berilgan to'plamdagi qoldiq — UNPAID to'liq, PARTIAL qisman."""
    aggregate = queryset.aggregate(
        unpaid=Sum("payable_amount_tiyin", filter=Q(status=DailyChargeStatus.UNPAID)),
        partial=Sum("payable_amount_tiyin", filter=Q(status=DailyChargeStatus.PARTIAL)),
    )
    remaining = aggregate["unpaid"] or 0
    if aggregate["partial"]:
        partial_rows = queryset.filter(status=DailyChargeStatus.PARTIAL).values_list(
            "id", "payable_amount_tiyin"
        )
        for charge_id, payable in partial_rows:
            remaining += payable - partial_paid_map.get(charge_id, 0)
    return remaining


def debt_for_user(user, *, as_of: date | None = None) -> list[DebtSummary]:
    """
    Foydalanuvchining barcha ijarachi profillari bo'yicha qarz.

    Bir shaxs turli bozorlarda alohida ijarachi bo'lishi mumkin, shuning
    uchun ro'yxat qaytariladi.
    """
    tenant_ids = user.tenants.values_list("id", flat=True)
    return [compute_debt(tenant_id, as_of=as_of) for tenant_id in tenant_ids]


def debtors(
    *,
    market_id: int | None = None,
    as_of: date | None = None,
    limit: int = 100,
    sector_ids=None,
):
    """
    Qarzdorlar ro'yxati — bitta agregat so'rov bilan (N+1 yo'q).

    Admin panelidagi «kim qarzdor?» savoliga javob.
    """
    as_of = as_of or business_today()
    queryset = DailyCharge.objects.filter(
        status__in=DailyChargeStatus.open_statuses(), billing_date__lte=as_of
    )
    if market_id:
        queryset = queryset.filter(market_place__sector__market_id=market_id)
    if sector_ids is not None:
        # Chaqiruvchining qamrovi — boshqa bozor/sektor qarzdorlari ko'rinmaydi.
        queryset = queryset.filter(market_place__sector_id__in=list(sector_ids))

    rows = list(
        queryset.values("tenant_id", "tenant__display_name", "tenant__user__full_name")
        .annotate(
            outstanding_tiyin=Sum("payable_amount_tiyin"),
            unpaid_charge_count=Count("id"),
            oldest_unpaid_date=Min("billing_date"),
        )
        .order_by("-outstanding_tiyin")[: limit * 2]
    )
    if not rows:
        return []

    # PARTIAL hisoblanmalar yuqoridagi Sum() da TO'LIQ sanaladi — ularga
    # tushgan to'lovni ayirmasak, qarzdorlar ro'yxati qarzni oshirib
    # ko'rsatardi. Ayirish bitta qo'shimcha agregat so'rov bilan bajariladi
    # (ijarachi boshiga so'rov YO'Q).
    partial_charges = queryset.filter(status=DailyChargeStatus.PARTIAL)
    partial_ids = list(partial_charges.values_list("id", flat=True))
    if partial_ids:
        source = get_allocation_source()
        paid_map = source.paid_amounts(partial_ids)
        paid_by_tenant: dict[int, int] = {}
        for charge_id, tenant_id in partial_charges.values_list("id", "tenant_id"):
            paid_by_tenant[tenant_id] = paid_by_tenant.get(tenant_id, 0) + paid_map.get(
                charge_id, 0
            )
        for row in rows:
            row["outstanding_tiyin"] = max(
                row["outstanding_tiyin"] - paid_by_tenant.get(row["tenant_id"], 0), 0
            )
        rows.sort(key=lambda r: -r["outstanding_tiyin"])

    return [row for row in rows if row["outstanding_tiyin"] > 0][:limit]

"""
Billing o'qish so'rovlari.

Barcha ro'yxat so'rovlari `with_related()` bilan keladi — N+1 ni oldini olish
uchun. Cheksiz javob qaytaradigan so'rov yo'q: chegara yo pagination qatlamida,
yo `limit` argumentida.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from django.db.models import Count, F, Q, Sum

from apps.billing.constants import BillingRunStatus, DailyChargeStatus
from apps.billing.models import BillingRun, DailyCharge
from apps.contracts.models import ContractStatus, RentalContract
from core.dates import business_today


# ---------------------------------------------------------------- ro'yxatlar
def charges_for_date(billing_date: date, *, market_id: int | None = None):
    queryset = DailyCharge.objects.with_related().filter(billing_date=billing_date)
    if market_id:
        queryset = queryset.filter(market_place__sector__market_id=market_id)
    return queryset.order_by("market_place_code_snapshot")


def charges_for_tenant(tenant_id: int, *, date_from=None, date_to=None):
    queryset = DailyCharge.objects.with_related().filter(tenant_id=tenant_id)
    if date_from:
        queryset = queryset.filter(billing_date__gte=date_from)
    if date_to:
        queryset = queryset.filter(billing_date__lte=date_to)
    return queryset.order_by("-billing_date")


def charges_for_market_place(market_place_id: int, *, date_from=None, date_to=None):
    """
    Savdo joyi bo'yicha tarix.

    DIQQAT: bu yerda turli ijarachilarning hisoblanmalari birga chiqadi
    (savdo joyi egasi almashgan bo'lsa). Ular `tenant` va `contract` bo'yicha
    ajratilgan bo'lib qoladi — moliyaviy jihatdan ARALASHMAYDI, chunki har bir
    hisoblanma o'z shartnomasiga bog'langan.
    """
    queryset = DailyCharge.objects.with_related().filter(market_place_id=market_place_id)
    if date_from:
        queryset = queryset.filter(billing_date__gte=date_from)
    if date_to:
        queryset = queryset.filter(billing_date__lte=date_to)
    return queryset.order_by("-billing_date")


def unpaid_charges(*, market_id=None, sector_id=None, as_of: date | None = None):
    as_of = as_of or business_today()
    queryset = DailyCharge.objects.with_related().filter(
        status__in=DailyChargeStatus.open_statuses(), billing_date__lte=as_of
    )
    if market_id:
        queryset = queryset.filter(market_place__sector__market_id=market_id)
    if sector_id:
        queryset = queryset.filter(market_place__sector_id=sector_id)
    return queryset.order_by("billing_date", "market_place_code_snapshot")


# ---------------------------------------------------------------- nazorat
@dataclass(frozen=True)
class MissingCharge:
    contract_id: int
    market_place_code: str
    tenant_name: str
    billing_date: date


def find_missing_charges(
    billing_date: date, *, market_id=None, sector_ids=None
) -> list[MissingCharge]:
    """
    Faol shartnoma bor, lekin kerakli kunda hisoblanma yo'q.

    Bu moliyaviy nazoratning asosiy tekshiruvi: scheduler jim qolib ishlamay
    qolsa, hech kim xato ko'rmaydi — daromad shunchaki YO'QOLADI. Shu sabab
    «yo'qligini» aniq izlaydigan tekshiruv kerak.

    Kalendar bo'yicha hisoblanmasligi kerak bo'lgan kunlar chiqarib tashlanadi.
    """
    from apps.billing import billing_calendar

    contracts = (
        RentalContract.objects.filter(
            status=ContractStatus.ACTIVE, start_date__lte=billing_date
        )
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=billing_date))
        .select_related("tenant", "tenant__user", "market_place",
                        "market_place__sector", "market_place__sector__market")
    )
    if market_id:
        contracts = contracts.filter(market_place__sector__market_id=market_id)
    if sector_ids is not None:
        contracts = contracts.filter(market_place__sector_id__in=sorted(sector_ids))
    contracts = list(contracts)

    existing = set(
        DailyCharge.objects.filter(billing_date=billing_date)
        .exclude(status=DailyChargeStatus.CANCELLED)
        .values_list("contract_id", flat=True)
    )

    contract_ids = [c.id for c in contracts]
    market_ids = {c.market_place.sector.market_id for c in contracts}
    policies = billing_calendar.load_policies(market_ids)
    exceptions = billing_calendar.load_calendar_exceptions(market_ids, billing_date)
    pauses = billing_calendar.load_pauses(contract_ids)

    missing: list[MissingCharge] = []
    for contract in contracts:
        if contract.id in existing:
            continue
        market_id_of = contract.market_place.sector.market_id
        decision = billing_calendar.evaluate(
            contract,
            billing_date,
            policy=policies.get(market_id_of),
            calendar_exception=exceptions.get(market_id_of),
            pauses=pauses.get(contract.id, []),
        )
        if not decision.should_charge:
            continue  # ataylab hisoblanmagan — yo'qolgan emas
        missing.append(
            MissingCharge(
                contract_id=contract.id,
                market_place_code=contract.market_place.code,
                tenant_name=contract.tenant.name,
                billing_date=billing_date,
            )
        )
    return missing


def find_duplicate_anomalies(billing_date: date) -> list[dict]:
    """
    Bir shartnoma + kun uchun bir nechta AMALDAGI hisoblanma.

    DB yagona indeksi buni bloklaydi, shuning uchun natija normal holatda
    doim bo'sh bo'ladi. Tekshiruv baribir kerak: indeks migratsiyadan oldin
    kiritilgan ma'lumot yoki qo'lda aralashuv izini topish uchun.
    """
    return list(
        DailyCharge.objects.filter(billing_date=billing_date)
        .exclude(status=DailyChargeStatus.CANCELLED)
        .values("contract_id", "billing_date")
        .annotate(count=Count("id"))
        .filter(count__gt=1)
    )


def find_invalid_rate_snapshots(billing_date: date | None = None) -> list[dict]:
    """
    Arifmetikasi yoki stavkasi buzilgan hisoblanmalar.

    DB CHECK constraint'lari buni bloklaydi — bu tekshiruv ular ishlayotganini
    tasdiqlaydigan ikkinchi qatlam.
    """
    queryset = DailyCharge.objects.all()
    if billing_date:
        queryset = queryset.filter(billing_date=billing_date)
    broken = queryset.filter(
        Q(rate_snapshot_tiyin__lte=0)
        | Q(payable_amount_tiyin__lt=0)
        | ~Q(
            payable_amount_tiyin=(
                F("original_amount_tiyin") - F("discount_amount_tiyin")
            )
        )
    )
    return list(
        broken.values(
            "id", "billing_date", "market_place_code_snapshot",
            "rate_snapshot_tiyin", "original_amount_tiyin",
            "discount_amount_tiyin", "payable_amount_tiyin",
        )[:200]
    )


def find_unexpected_statuses() -> list[dict]:
    """Bekor qilingan, lekin sababi yo'q — yoki teskarisi."""
    return list(
        DailyCharge.objects.filter(
            Q(status=DailyChargeStatus.CANCELLED)
            & (Q(cancel_reason="") | Q(cancelled_at__isnull=True))
            | Q(status=DailyChargeStatus.EXEMPT) & Q(exempt_reason="")
        ).values("id", "billing_date", "status", "cancel_reason", "exempt_reason")[:200]
    )


# ---------------------------------------------------------------- salomatlik
def billing_health(*, as_of: date | None = None, market_id=None, sector_ids=None) -> dict:
    """
    Admin dashboard uchun hisoblash salomatligi.

    «Bugun hisoblash ishladimi va hamma narsa yaratildimi?» degan savolga
    bitta javob.
    """
    as_of = as_of or business_today()

    last_success = (
        BillingRun.objects.filter(status=BillingRunStatus.COMPLETED, dry_run=False)
        .order_by("-finished_at")
        .first()
    )
    today_runs = BillingRun.objects.filter(billing_date=as_of, dry_run=False)

    expected = (
        RentalContract.objects.filter(
            status=ContractStatus.ACTIVE, start_date__lte=as_of
        )
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=as_of))
    )
    if market_id:
        expected = expected.filter(market_place__sector__market_id=market_id)

    generated = DailyCharge.objects.filter(billing_date=as_of).exclude(
        status=DailyChargeStatus.CANCELLED
    )
    if market_id:
        generated = generated.filter(market_place__sector__market_id=market_id)
    if sector_ids is not None:
        # Qamrov: bozor/sektor darajasidagi admin faqat o'z sektorlarini ko'radi.
        expected = expected.filter(market_place__sector_id__in=sorted(sector_ids))
        generated = generated.filter(market_place__sector_id__in=sorted(sector_ids))

    missing = find_missing_charges(as_of, market_id=market_id, sector_ids=sector_ids)
    totals = generated.aggregate(
        total_payable=Sum("payable_amount_tiyin"), count=Count("id")
    )

    return {
        "as_of": as_of.isoformat(),
        "last_successful_run": (
            {
                "run_id": str(last_success.run_id),
                "billing_date": last_success.billing_date.isoformat(),
                "finished_at": last_success.finished_at.isoformat()
                if last_success.finished_at else None,
                "charges_created": last_success.charges_created,
            }
            if last_success else None
        ),
        "today_expected_contracts": expected.count(),
        "today_generated_charges": totals["count"] or 0,
        "today_total_payable_tiyin": totals["total_payable"] or 0,
        "missing_charges_count": len(missing),
        "missing_charges": [
            {
                "contract_id": m.contract_id,
                "market_place_code": m.market_place_code,
                "tenant_name": m.tenant_name,
            }
            for m in missing[:50]
        ],
        "runs_today": today_runs.count(),
        "generation_errors": sum(run.errors_count for run in today_runs),
        "healthy": len(missing) == 0 and today_runs.filter(
            status__in=[BillingRunStatus.COMPLETED,
                        BillingRunStatus.COMPLETED_WITH_ERRORS]
        ).exists(),
    }

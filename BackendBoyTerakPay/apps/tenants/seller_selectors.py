"""
Sotuvchi kabineti uchun o'qish qatlami.

EGALIK QOIDASI (42-bo'lim): so'rovdagi `shop_id` yoki `tenant_id` HECH
QACHON ishonchli emas. Har bir so'rov autentifikatsiya qilingan
foydalanuvchidan boshlanadi:

    User → Tenant → RentalContract → MarketPlace

va faqat shu zanjirdan chiqqan obyektlar qaytariladi. Boshqa sotuvchining
savdo joyi ID si berilsa — natija bo'sh yoki 404, hech qachon ma'lumot emas.
"""

from __future__ import annotations

import calendar as py_calendar
from dataclasses import dataclass
from datetime import date


from apps.billing.constants import DailyChargeStatus
from apps.billing.debt import compute_debt
from apps.billing.models import DailyCharge, RentalRate
from apps.collectors.scoping import collector_for_place
from apps.contracts.models import ContractStatus, RentalContract
from apps.tenants.models import Tenant
from core.dates import business_today
from core.exceptions import NotFoundError


# ---------------------------------------------------------------- egalik
def tenants_of(user) -> list[Tenant]:
    """Foydalanuvchining ijarachi profillari (bozor bo'yicha alohida)."""
    return list(
        Tenant.objects.filter(user=user).select_related("market", "user").order_by("id")
    )


def tenant_ids_of(user) -> list[int]:
    return [t.id for t in tenants_of(user)]


def owned_contracts(user, *, only_active: bool = True):
    """
    Foydalanuvchiga tegishli shartnomalar.

    Bu YAGONA nuqta orqali savdo joylari aniqlanadi — boshqa hech qayerda
    `MarketPlace.objects.filter(...)` to'g'ridan-to'g'ri ishlatilmaydi.
    """
    queryset = RentalContract.objects.filter(tenant__user=user).select_related(
        "tenant", "tenant__user", "market_place", "market_place__sector",
        "market_place__sector__market",
    )
    if only_active:
        queryset = queryset.filter(status=ContractStatus.ACTIVE)
    return queryset.order_by("market_place__code")


def get_owned_contract(user, public_id) -> RentalContract:
    """
    Berilgan shartnomani FAQAT egasi uchun qaytaradi.

    Begona ID berilsa `NotFoundError` — «ruxsat yo'q» emas, chunki
    obyekt mavjudligining o'zi ham ma'lumot.
    """
    contract = owned_contracts(user, only_active=False).filter(
        public_id=public_id
    ).first()
    if contract is None:
        raise NotFoundError("Savdo joyi topilmadi.")
    return contract


def resolve_contract(user, public_id=None) -> RentalContract | None:
    """
    Ishlanadigan shartnomani aniqlaydi.

    `public_id` berilmasa — birinchi faol shartnoma (bitta savdo joyi
    bo'lgan keng tarqalgan holat).
    """
    if public_id:
        return get_owned_contract(user, public_id)
    return owned_contracts(user).first()


# ---------------------------------------------------------------- savdo joyi
def describe_contract(contract: RentalContract) -> dict:
    """Savdo joyi + shartnoma kartasi uchun ma'lumot."""
    place = contract.market_place
    sector = place.sector

    # Joyning aniq pattachisi sektordan ustun — naqd e'loni ham unga boradi.
    collector_user = collector_for_place(place)

    return {
        "contract_public_id": str(contract.public_id),
        "market_place_id": place.id,
        "market_place_code": place.code,
        "market_place_status": place.status,
        "sector_code": sector.code,
        "sector_name": sector.name,
        "market_name": sector.market.name,
        "daily_rate_tiyin": contract.daily_rate,
        "start_date": contract.start_date.isoformat(),
        "end_date": contract.end_date.isoformat() if contract.end_date else None,
        "contract_status": contract.status,
        "collector": (
            {
                "full_name": collector_user.full_name,
                "phone": collector_user.phone_normalized,
            }
            if collector_user else None
        ),
    }


def rate_history(contract: RentalContract) -> list[dict]:
    """
    Tarif tarixi.

    Stavka davri jadvali bo'lmasa, shartnomaning bazaviy stavkasi bitta
    davr sifatida ko'rsatiladi — sotuvchi «hozirgi tarif qanday» degan
    savolga baribir javob olishi kerak.
    """
    periods = list(
        RentalRate.objects.filter(contract=contract).order_by("-valid_from")
    )
    if not periods:
        return [
            {
                "amount_tiyin": contract.daily_rate,
                "valid_from": contract.start_date.isoformat(),
                "valid_to": contract.end_date.isoformat() if contract.end_date else None,
                "is_current": True,
                "reason": "",
            }
        ]

    today = business_today()
    return [
        {
            "amount_tiyin": period.amount_tiyin,
            "valid_from": period.valid_from.isoformat(),
            "valid_to": period.valid_to.isoformat() if period.valid_to else None,
            "is_current": period.covers(today),
            "reason": period.reason,
        }
        for period in periods
    ]


# ---------------------------------------------------------------- moliya
@dataclass(frozen=True)
class TodayState:
    charge_public_id: str | None
    amount_tiyin: int
    status: str
    has_charge: bool


TODAY_NO_CHARGE = "NO_CHARGE"


def today_state(contract: RentalContract, *, day: date | None = None) -> TodayState:
    """
    Bugungi to'lov holati.

    Hisoblanma yo'q bo'lsa `NO_CHARGE` — bu «to'lov talab qilinmaydi»
    degani (dam olish kuni, pauza yoki shartnoma oralig'idan tashqarida).
    Nol summa ko'rsatish chalg'itardi.
    """
    day = day or business_today()
    charge = (
        DailyCharge.objects.filter(contract=contract, billing_date=day)
        .exclude(status=DailyChargeStatus.CANCELLED)
        .first()
    )
    if charge is None:
        return TodayState(None, 0, TODAY_NO_CHARGE, False)
    return TodayState(
        str(charge.public_id), charge.payable_amount_tiyin, charge.status, True
    )


def debt_summary(tenant_id: int, *, as_of: date | None = None) -> dict:
    """Qarz xulosasi — hisoblash `apps.billing.debt` da, bu yerda takrorlanmaydi."""
    return compute_debt(tenant_id, as_of=as_of).as_dict()


def unpaid_days(contract: RentalContract, *, limit: int = 100) -> list[dict]:
    """Qaysi kunlar to'lanmagan — sotuvchi aniq ko'rishi kerak (17-bo'lim)."""
    rows = (
        DailyCharge.objects.filter(
            contract=contract, status__in=DailyChargeStatus.open_statuses()
        )
        .order_by("billing_date")
        .values("public_id", "billing_date", "payable_amount_tiyin", "status")[:limit]
    )
    return [
        {
            "public_id": str(row["public_id"]),
            "billing_date": row["billing_date"].isoformat(),
            "amount_tiyin": row["payable_amount_tiyin"],
            "status": row["status"],
        }
        for row in rows
    ]


def recent_charges(contract: RentalContract, *, limit: int = 10) -> list[dict]:
    """So'nggi operatsiyalar — hozircha hisoblanmalar (to'lovlar 8-fazada)."""
    rows = (
        DailyCharge.objects.filter(contract=contract)
        .order_by("-billing_date")
        .values("public_id", "billing_date", "payable_amount_tiyin", "status")[:limit]
    )
    return [
        {
            "public_id": str(row["public_id"]),
            "billing_date": row["billing_date"].isoformat(),
            "amount_tiyin": row["payable_amount_tiyin"],
            "status": row["status"],
        }
        for row in rows
    ]


def month_calendar(contract: RentalContract, *, year: int, month: int) -> dict:
    """
    Oylik kalendar.

    Har bir kun uchun holat qaytariladi. Hisoblanma yo'q kunlar `NO_CHARGE`
    bo'ladi — bu «to'lov olinmaydi» degani va u to'lanmagandan FARQ QILADI.
    """
    first = date(year, month, 1)
    last = date(year, month, py_calendar.monthrange(year, month)[1])

    charges = {
        row["billing_date"]: row
        for row in DailyCharge.objects.filter(
            contract=contract, billing_date__gte=first, billing_date__lte=last
        )
        .exclude(status=DailyChargeStatus.CANCELLED)
        .values("public_id", "billing_date", "payable_amount_tiyin", "status")
    }

    today = business_today()
    days = []
    for offset in range((last - first).days + 1):
        day = date(year, month, offset + 1)
        row = charges.get(day)
        days.append(
            {
                "date": day.isoformat(),
                "is_today": day == today,
                "is_future": day > today,
                "status": row["status"] if row else TODAY_NO_CHARGE,
                "amount_tiyin": row["payable_amount_tiyin"] if row else 0,
                "public_id": str(row["public_id"]) if row else None,
            }
        )

    totals = {
        "charged_tiyin": sum(d["amount_tiyin"] for d in days),
        "unpaid_tiyin": sum(
            d["amount_tiyin"] for d in days
            if d["status"] in DailyChargeStatus.open_statuses()
        ),
        "paid_tiyin": sum(
            d["amount_tiyin"] for d in days if d["status"] == DailyChargeStatus.PAID
        ),
        "charged_days": sum(1 for d in days if d["status"] != TODAY_NO_CHARGE),
    }
    return {"year": year, "month": month, "days": days, "totals": totals}

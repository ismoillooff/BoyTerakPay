"""
Pattachi paneli uchun o'qish qatlami.

Ikkita qat'iy qoida:

  1. SO'ROVLAR SONI SAVDO JOYLARI SONIGA BOG'LIQ EMAS. Sektorda 500 ta joy
     bo'lsa ham ro'yxat o'zgarmas sondagi agregat so'rov bilan yig'iladi —
     N+1 pattachining telefonida bir necha soniyalik kechikish demakdir.

  2. FRONTEND HECH NARSA HISOBLAMAYDI. «Yig'ilishi kerak», «yig'ildi»,
     «qoldi», «qo'ldagi naqd» — hammasi shu yerda hisoblanadi va bitta
     javobda beriladi (53-bo'lim).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Count, Min, Q, Sum, Value
from django.db.models.functions import Replace, Upper

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.cash.constants import CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.cashbox import selectors as cashbox_selectors
from apps.collectors.constants import IssueStatus
from apps.collectors.models import CollectionVisit, CollectorIssue
from apps.collectors.scoping import CollectorScope, scoped_contracts
from apps.payments.constants import PaymentMethod, PaymentStatus
from apps.payments.models import Payment, PaymentAllocation
from apps.qr_payments.constants import PaymentSessionStatus
from apps.qr_payments.models import PaymentSession
from apps.shops.models import MarketPlace
from core.dates import business_today

# Savdo joyida amaldagi shartnoma bo'lmasa — «to'lanmagan» emas, «bo'sh».
# Bu ikkisini aralashtirish bo'sh joylarni qarzdor qilib ko'rsatardi.
STATUS_VACANT = "VACANT"
STATUS_NO_CHARGE = "NO_CHARGE"


# ================================================================= pul
@dataclass(frozen=True)
class ContractMoney:
    """Bitta shartnoma bo'yicha pattachi ko'radigan raqamlar (TIYINda)."""

    today_due_tiyin: int
    previous_debt_tiyin: int
    total_due_tiyin: int
    today_status: str
    today_charge_public_id: str | None
    today_amount_tiyin: int
    unpaid_charge_count: int
    oldest_unpaid_date: date | None
    overdue_days: int


def money_by_contract(contract_ids, *, as_of: date) -> dict[int, ContractMoney]:
    """
    Shartnomalar bo'yicha qarz — O'ZGARMAS sondagi so'rov bilan.

    Qarz saqlanmaydi, hisoblanadi (F-4):
        qoldiq = Σ(ochiq hisoblanma payable) − Σ(tasdiqlangan taqsimot)

    PARTIAL hisoblanmalar uchungina taqsimot so'raladi — ular har doim juda
    oz, UNPAID esa ta'rifiga ko'ra 0 to'langan.
    """
    contract_ids = list(contract_ids)
    if not contract_ids:
        return {}

    open_statuses = DailyChargeStatus.open_statuses()

    # 1 — bugungi hisoblanma (holat + summa).
    today_rows = {
        row["contract_id"]: row
        for row in DailyCharge.objects.filter(
            contract_id__in=contract_ids, billing_date=as_of
        )
        .exclude(status=DailyChargeStatus.CANCELLED)
        .values("contract_id", "public_id", "payable_amount_tiyin", "status")
    }

    # 2 — ochiq hisoblanmalar: bugungi va oldingi ALOHIDA.
    today_open = _sum_open(contract_ids, Q(billing_date=as_of), open_statuses)
    previous_open = _sum_open(contract_ids, Q(billing_date__lt=as_of), open_statuses)

    # 3 — PARTIAL hisoblanmalarga tushgan to'lovlar.
    today_paid = _sum_partial_allocations(contract_ids, Q(daily_charge__billing_date=as_of))
    previous_paid = _sum_partial_allocations(
        contract_ids, Q(daily_charge__billing_date__lt=as_of)
    )

    result: dict[int, ContractMoney] = {}
    for contract_id in contract_ids:
        today_row = today_rows.get(contract_id)
        t_open = today_open.get(contract_id, _EMPTY_OPEN)
        p_open = previous_open.get(contract_id, _EMPTY_OPEN)

        today_due = max(t_open["total"] - today_paid.get(contract_id, 0), 0)
        previous_debt = max(p_open["total"] - previous_paid.get(contract_id, 0), 0)

        oldest = p_open["oldest"] or t_open["oldest"]
        result[contract_id] = ContractMoney(
            today_due_tiyin=today_due,
            previous_debt_tiyin=previous_debt,
            total_due_tiyin=today_due + previous_debt,
            today_status=today_row["status"] if today_row else STATUS_NO_CHARGE,
            today_charge_public_id=str(today_row["public_id"]) if today_row else None,
            today_amount_tiyin=today_row["payable_amount_tiyin"] if today_row else 0,
            unpaid_charge_count=t_open["count"] + p_open["count"],
            oldest_unpaid_date=oldest,
            overdue_days=(as_of - oldest).days if oldest else 0,
        )
    return result


_EMPTY_OPEN = {"total": 0, "count": 0, "oldest": None}


def _sum_open(contract_ids, date_filter: Q, open_statuses) -> dict[int, dict]:
    rows = (
        DailyCharge.objects.filter(
            contract_id__in=contract_ids, status__in=open_statuses
        )
        .filter(date_filter)
        .values("contract_id")
        .annotate(
            total=Sum("payable_amount_tiyin"),
            count=Count("id"),
            oldest=Min("billing_date"),
        )
    )
    return {
        row["contract_id"]: {
            "total": row["total"] or 0,
            "count": row["count"] or 0,
            "oldest": row["oldest"],
        }
        for row in rows
    }


def _sum_partial_allocations(contract_ids, date_filter: Q) -> dict[int, int]:
    rows = (
        PaymentAllocation.objects.filter(
            daily_charge__contract_id__in=contract_ids,
            daily_charge__status=DailyChargeStatus.PARTIAL,
            payment__status=PaymentStatus.CONFIRMED,
        )
        .filter(date_filter)
        .values("daily_charge__contract_id")
        .annotate(total=Sum("amount_tiyin"))
    )
    return {row["daily_charge__contract_id"]: row["total"] or 0 for row in rows}


# ================================================================= bosh sahifa
def collection_summary(scope: CollectorScope, *, as_of: date) -> dict:
    """
    «Bugun qancha yig'ilishi kerak / yig'ildi / qoldi» — bosh sahifaning yuragi.

    `collected` bugungi hisoblanmalarga TUSHGAN to'lovlar yig'indisi, ya'ni
    `expected − collected = remaining` arifmetikasi har doim to'g'ri.
    Bugun kelgan, lekin ESKI kunlarni yopgan pul bu yerda emas — u
    `debt_recovered` da ko'rsatiladi, aks holda «qoldi» raqami yolg'on
    bo'lardi.
    """
    charges = DailyCharge.objects.billable().filter(
        billing_date=as_of, market_place_id__in=scope.place_ids()
    )
    totals = charges.aggregate(
        expected=Sum("payable_amount_tiyin"),
        charge_count=Count("id"),
        paid_count=Count("id", filter=Q(status=DailyChargeStatus.PAID)),
        unpaid_count=Count("id", filter=Q(status=DailyChargeStatus.UNPAID)),
        partial_count=Count("id", filter=Q(status=DailyChargeStatus.PARTIAL)),
    )
    expected = totals["expected"] or 0

    by_method = _collected_by_method(scope, Q(daily_charge__billing_date=as_of))
    collected = by_method["cash"] + by_method["online"]

    return {
        "expected_tiyin": expected,
        "collected_tiyin": collected,
        "remaining_tiyin": max(expected - collected, 0),
        "collection_rate": round(collected / expected * 100, 1) if expected else None,
        "cash_tiyin": by_method["cash"],
        "online_tiyin": by_method["online"],
        "charge_count": totals["charge_count"] or 0,
        "paid_count": totals["paid_count"] or 0,
        "unpaid_count": totals["unpaid_count"] or 0,
        "partial_count": totals["partial_count"] or 0,
    }


def _collected_by_method(scope: CollectorScope, date_filter: Q) -> dict[str, int]:
    rows = (
        PaymentAllocation.objects.filter(
            daily_charge__market_place_id__in=scope.place_ids(),
            payment__status=PaymentStatus.CONFIRMED,
        )
        .filter(date_filter)
        .values("payment__method")
        .annotate(total=Sum("amount_tiyin"))
    )
    result = {"cash": 0, "online": 0}
    for row in rows:
        key = "cash" if row["payment__method"] == PaymentMethod.CASH else "online"
        result[key] += row["total"] or 0
    return result


def debt_recovered(scope: CollectorScope, *, as_of: date) -> int:
    """Bugun kelgan pulning ESKI kunlarni yopgan qismi."""
    total = (
        PaymentAllocation.objects.filter(
            daily_charge__market_place_id__in=scope.place_ids(),
            daily_charge__billing_date__lt=as_of,
            payment__status=PaymentStatus.CONFIRMED,
            payment__business_date=as_of,
        ).aggregate(total=Sum("amount_tiyin"))["total"]
        or 0
    )
    return total


def outstanding_debt(scope: CollectorScope, *, as_of: date) -> dict:
    """Sektor bo'yicha umumiy qarzdorlik (bugungisi bilan birga)."""
    open_statuses = DailyChargeStatus.open_statuses()
    charges = DailyCharge.objects.filter(
        market_place_id__in=scope.place_ids(),
        status__in=open_statuses,
        billing_date__lte=as_of,
    )
    totals = charges.aggregate(
        total=Sum("payable_amount_tiyin"),
        contracts=Count("contract_id", distinct=True),
    )
    gross = totals["total"] or 0

    partial_paid = (
        PaymentAllocation.objects.filter(
            daily_charge__market_place_id__in=scope.place_ids(),
            daily_charge__status=DailyChargeStatus.PARTIAL,
            daily_charge__billing_date__lte=as_of,
            payment__status=PaymentStatus.CONFIRMED,
        ).aggregate(total=Sum("amount_tiyin"))["total"]
        or 0
    )
    return {
        "total_tiyin": max(gross - partial_paid, 0),
        "debtor_count": totals["contracts"] or 0,
    }


def pending_counts(scope: CollectorScope, collector_id: int) -> dict:
    """Pattachidan HARAKAT kutayotgan ishlar."""
    return {
        "cash_confirmations": CashDeclaration.objects.filter(
            collector_id=collector_id,
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
        ).count(),
        "open_qr_sessions": PaymentSession.objects.filter(
            collector_id=collector_id, status=PaymentSessionStatus.PENDING
        ).count(),
        "open_issues": CollectorIssue.objects.filter(
            collector_id=collector_id, status__in=IssueStatus.open_statuses()
        ).count(),
        "disputed_handovers": _disputed_handover_count(collector_id, scope),
    }


def _disputed_handover_count(collector_id: int, scope: CollectorScope) -> int:
    from apps.cashbox.constants import HandoverStatus
    from apps.cashbox.models import CashHandover

    return CashHandover.objects.filter(
        collector_id=collector_id, status=HandoverStatus.DISPUTED
    ).count()


def recent_activity(scope: CollectorScope, *, collector_id: int, limit: int = 10) -> list[dict]:
    """
    So'nggi operatsiyalar (10-bo'lim).

    Tasdiqlangan to'lovlar va hali kutilayotgan naqd e'lonlari birga
    ko'rsatiladi — pattachi «nima bo'ldi» ni bir joydan ko'rishi kerak.
    """
    payments = list(
        Payment.objects.with_related()
        .filter(collected_by_id=collector_id, status=PaymentStatus.CONFIRMED)
        .order_by("-confirmed_at")[:limit]
    )
    rows = [
        {
            "kind": "PAYMENT",
            "public_id": str(p.public_id),
            "at": (p.confirmed_at or p.created_at).isoformat(),
            "market_place_code": p.market_place.code if p.market_place_id else None,
            "tenant_name": p.tenant.name,
            "amount_tiyin": p.amount_tiyin,
            "method": p.method,
            "status": p.status,
        }
        for p in payments
    ]

    waiting = list(
        CashDeclaration.objects.with_related()
        .filter(
            collector_id=collector_id,
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
        )
        .order_by("-declared_at")[:limit]
    )
    rows.extend(
        {
            "kind": "CASH_DECLARATION",
            "public_id": str(d.public_id),
            "at": d.declared_at.isoformat(),
            "market_place_code": d.market_place.code if d.market_place_id else None,
            "tenant_name": d.tenant.name,
            "amount_tiyin": d.amount_tiyin,
            "method": PaymentMethod.CASH,
            "status": d.status,
        }
        for d in waiting
    )

    rows.sort(key=lambda r: r["at"], reverse=True)
    return rows[:limit]


def dashboard(user, scope: CollectorScope, *, as_of: date | None = None) -> dict:
    """Bosh sahifa uchun BITTA javob — sekin tarmoqda bir necha so'rov o'rniga."""
    as_of = as_of or business_today()
    summary = collection_summary(scope, as_of=as_of)
    balance = cashbox_selectors.collector_cash_balance(
        user.id, market_ids=scope.market_ids, today=as_of
    )
    shops = _shop_counts(scope, as_of=as_of)

    return {
        "as_of": as_of.isoformat(),
        "sectors": scope.describe(),
        "collection": summary,
        "shops": shops,
        "route": route_progress(scope, as_of=as_of),
        "debt": outstanding_debt(scope, as_of=as_of),
        "debt_recovered_today_tiyin": debt_recovered(scope, as_of=as_of),
        "cash": balance.as_dict(),
        "pending": pending_counts(scope, user.id),
        "recent": recent_activity(scope, collector_id=user.id, limit=8),
    }


def _shop_counts(scope: CollectorScope, *, as_of: date) -> dict:
    """Savdo joylari statistikasi — bo'sh joylar alohida sanaladi."""
    total_places = MarketPlace.objects.filter(
        scope.places_q()
    ).count()
    active_contracts = scoped_contracts(scope).count()
    charges = DailyCharge.objects.billable().filter(
        billing_date=as_of, market_place_id__in=scope.place_ids()
    )
    paid = charges.filter(status=DailyChargeStatus.PAID).count()
    partial = charges.filter(status=DailyChargeStatus.PARTIAL).count()
    unpaid = charges.filter(status=DailyChargeStatus.UNPAID).count()

    visited = CollectionVisit.objects.filter(
        market_place_id__in=scope.place_ids(), billing_date=as_of
    ).count()

    return {
        "total_places": total_places,
        "active_contracts": active_contracts,
        "vacant_places": max(total_places - active_contracts, 0),
        "paid_today": paid,
        "partial_today": partial,
        "unpaid_today": unpaid,
        "visited_today": visited,
    }


def route_progress(scope: CollectorScope, *, as_of: date) -> dict:
    """
    Marshrut bo'yicha «nechtasi bajarildi» — bosh sahifadagi karta uchun.

    «Bajarildi» = bugun to'langan YOKI tashrif belgilangan. Ikkalasi ham
    hisobga olinadi: yopiq do'kon ham aylanib chiqilgan hisoblanadi, aks
    holda marshrut hech qachon yakunlanmasdi.

    To'liq ro'yxatni yuklamaydi — faqat identifikatorlar to'plami, shuning
    uchun sektorda 500 ta joy bo'lsa ham arzon.
    """
    total = scoped_contracts(scope).count()
    if not total:
        return {"total": 0, "done": 0, "percent": None}

    paid_places = set(
        DailyCharge.objects.filter(
            billing_date=as_of,
            status=DailyChargeStatus.PAID,
            market_place_id__in=scope.place_ids(),
        ).values_list("market_place_id", flat=True)
    )
    visited_places = set(
        CollectionVisit.objects.filter(
            market_place_id__in=scope.place_ids(), billing_date=as_of
        ).values_list("market_place_id", flat=True)
    )
    done = len(paid_places | visited_places)
    return {
        "total": total,
        "done": min(done, total),
        "percent": round(min(done, total) / total * 100, 1),
    }


# ================================================================= savdo joylari
SHOP_FILTERS = ("all", "paid", "unpaid", "partial", "pending", "vacant")
SHOP_SORTS = ("route", "code", "debt", "oldest", "name", "status")


def normalize_code_query(raw: str) -> str:
    """
    «A024», «A-024», «024» — bittasi ham ishlashi kerak (45-bo'lim).

    Pattachi bozorda tez yozadi va chiziqchani ko'pincha qo'ymaydi. Shu
    sabab qidiruv kodni ikkala tomonda ham chiziqchasiz solishtiradi.
    """
    return "".join(ch for ch in (raw or "").upper() if ch.isalnum())


def shop_rows(
    scope: CollectorScope,
    *,
    as_of: date,
    search: str = "",
    status_filter: str = "all",
    sort: str = "route",
    include_vacant: bool = True,
) -> list[dict]:
    """
    Savdo joylari ro'yxati — pul raqamlari bilan.

    Bo'sh (shartnomasiz) joylar ham chiqadi, lekin ular QARZDOR EMAS:
    ularning holati `VACANT`. Bu ajratish pattachining «kim to'lamadi»
    ro'yxatini toza saqlaydi.
    """
    contracts = list(scoped_contracts(scope).order_by("market_place__code"))
    money = money_by_contract([c.id for c in contracts], as_of=as_of)
    by_place = {c.market_place_id: c for c in contracts}

    places = MarketPlace.objects.filter(
        scope.places_q()
    ).select_related("sector", "sector__market")

    if search:
        places = _apply_search(places, search, by_place)

    visits = {
        v.market_place_id: v
        for v in CollectionVisit.objects.filter(
            market_place_id__in=scope.place_ids(), billing_date=as_of
        )
    }
    open_sessions = set(
        PaymentSession.objects.filter(
            market_place_id__in=scope.place_ids(),
            status=PaymentSessionStatus.PENDING,
        ).values_list("market_place_id", flat=True)
    )
    waiting_cash = set(
        CashDeclaration.objects.filter(
            market_place_id__in=scope.place_ids(),
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
        ).values_list("market_place_id", flat=True)
    )

    rows: list[dict] = []
    for place in places:
        contract = by_place.get(place.id)
        if contract is None:
            if not include_vacant:
                continue
            rows.append(_vacant_row(place))
            continue
        rows.append(
            _shop_row(
                place=place,
                contract=contract,
                money=money.get(contract.id),
                visit=visits.get(place.id),
                has_open_session=place.id in open_sessions,
                has_waiting_cash=place.id in waiting_cash,
            )
        )

    rows = _filter_rows(rows, status_filter)
    return _sort_rows(rows, sort)


def _apply_search(places, search: str, by_place: dict):
    """Kod · ism · telefon bo'yicha qidiruv (45-bo'lim tartibida)."""
    normalized = normalize_code_query(search)
    raw = (search or "").strip()

    code_match = Q()
    if normalized:
        code_match = Q(code_plain__contains=normalized)

    people_match = Q()
    if len(raw) >= 2:
        contract_ids = [
            c.market_place_id
            for c in by_place.values()
            if raw.lower() in c.tenant.name.lower()
            or raw.replace(" ", "") in (c.tenant.user.phone_normalized or "")
        ]
        if contract_ids:
            people_match = Q(id__in=contract_ids)

    return places.annotate(
        code_plain=Replace(Upper("code"), Value("-"), Value(""))
    ).filter(code_match | people_match)


def _vacant_row(place: MarketPlace) -> dict:
    return {
        "market_place_public_id": str(place.public_id),
        "market_place_code": place.code,
        "collection_order": place.collection_order,
        "sector_code": place.sector.code,
        "sector_name": place.sector.name,
        "market_name": place.sector.market.name,
        "contract_public_id": None,
        "tenant_name": None,
        "tenant_phone": None,
        "daily_rate_tiyin": 0,
        "today_amount_tiyin": 0,
        "today_due_tiyin": 0,
        "previous_debt_tiyin": 0,
        "total_due_tiyin": 0,
        "today_status": STATUS_VACANT,
        "today_charge_public_id": None,
        "unpaid_charge_count": 0,
        "oldest_unpaid_date": None,
        "overdue_days": 0,
        "visit_result": None,
        "has_open_qr": False,
        "has_waiting_cash": False,
        "place_status": place.status,
    }


def _shop_row(*, place, contract, money, visit, has_open_session, has_waiting_cash) -> dict:
    money = money or ContractMoney(
        0, 0, 0, STATUS_NO_CHARGE, None, 0, 0, None, 0
    )
    return {
        "market_place_public_id": str(place.public_id),
        "market_place_code": place.code,
        "collection_order": place.collection_order,
        "sector_code": place.sector.code,
        "sector_name": place.sector.name,
        "market_name": place.sector.market.name,
        "contract_public_id": str(contract.public_id),
        "tenant_name": contract.tenant.name,
        "tenant_phone": contract.tenant.user.phone_normalized,
        "daily_rate_tiyin": contract.daily_rate,
        "today_amount_tiyin": money.today_amount_tiyin,
        "today_due_tiyin": money.today_due_tiyin,
        "previous_debt_tiyin": money.previous_debt_tiyin,
        "total_due_tiyin": money.total_due_tiyin,
        "today_status": money.today_status,
        "today_charge_public_id": money.today_charge_public_id,
        "unpaid_charge_count": money.unpaid_charge_count,
        "oldest_unpaid_date": (
            money.oldest_unpaid_date.isoformat() if money.oldest_unpaid_date else None
        ),
        "overdue_days": money.overdue_days,
        "visit_result": visit.result if visit else None,
        "has_open_qr": has_open_session,
        "has_waiting_cash": has_waiting_cash,
        "place_status": place.status,
    }


def _filter_rows(rows: list[dict], status_filter: str) -> list[dict]:
    status_filter = (status_filter or "all").lower()
    if status_filter in ("", "all"):
        return rows
    if status_filter == "paid":
        return [r for r in rows if r["today_status"] == DailyChargeStatus.PAID]
    if status_filter == "partial":
        return [r for r in rows if r["today_status"] == DailyChargeStatus.PARTIAL]
    if status_filter == "unpaid":
        # «Qarzdor» = bugun yoki oldin to'lanmagan puli bor.
        return [r for r in rows if r["total_due_tiyin"] > 0]
    if status_filter == "pending":
        return [r for r in rows if r["has_open_qr"] or r["has_waiting_cash"]]
    if status_filter == "vacant":
        return [r for r in rows if r["today_status"] == STATUS_VACANT]
    return rows


_STATUS_ORDER = {
    DailyChargeStatus.UNPAID: 0,
    DailyChargeStatus.PARTIAL: 1,
    STATUS_NO_CHARGE: 2,
    DailyChargeStatus.PAID: 3,
    DailyChargeStatus.EXEMPT: 4,
    STATUS_VACANT: 5,
}


def _sort_rows(rows: list[dict], sort: str) -> list[dict]:
    sort = (sort or "route").lower()
    if sort == "debt":
        return sorted(rows, key=lambda r: -r["total_due_tiyin"])
    if sort == "oldest":
        return sorted(
            rows,
            key=lambda r: (r["oldest_unpaid_date"] or "9999-12-31", r["market_place_code"]),
        )
    if sort == "name":
        return sorted(rows, key=lambda r: (r["tenant_name"] or "яяя").lower())
    if sort == "status":
        return sorted(
            rows,
            key=lambda r: (_STATUS_ORDER.get(r["today_status"], 9), r["market_place_code"]),
        )
    if sort == "code":
        return sorted(rows, key=lambda r: _code_key(r["market_place_code"]))
    # `route` — marshrut tartibi; tartibi yo'q joylar oxirida, kod bo'yicha.
    return sorted(
        rows,
        key=lambda r: (
            r["collection_order"] if r["collection_order"] > 0 else 10**9,
            _code_key(r["market_place_code"]),
        ),
    )


def _code_key(code: str) -> tuple:
    """«A-9» «A-10» dan OLDIN chiqishi uchun raqamli qism son sifatida."""
    prefix = "".join(ch for ch in code if not ch.isdigit())
    digits = "".join(ch for ch in code if ch.isdigit())
    return (prefix, int(digits) if digits else 0, code)


# ================================================================= qarzdorlar
DEBT_AGE_BUCKETS = {
    "1": (1, 1),
    "2-3": (2, 3),
    "4-7": (4, 7),
    "7+": (8, 10_000),
}


def debtor_rows(
    scope: CollectorScope, *, as_of: date, age_bucket: str = "", sort: str = "debt"
) -> dict:
    """
    Qarzdorlar (21-bo'lim).

    «Qarzdor» — jami to'lanmagan puli bor savdo joyi. Bo'sh joylar va
    bugun hisoblanma olmagan joylar bu ro'yxatga TUSHMAYDI.
    """
    rows = [
        r
        for r in shop_rows(scope, as_of=as_of, sort=sort, include_vacant=False)
        if r["total_due_tiyin"] > 0
    ]

    if age_bucket in DEBT_AGE_BUCKETS:
        low, high = DEBT_AGE_BUCKETS[age_bucket]
        rows = [r for r in rows if low <= r["overdue_days"] <= high]

    return {
        "total_tiyin": sum(r["total_due_tiyin"] for r in rows),
        "count": len(rows),
        "buckets": _age_histogram(
            shop_rows(scope, as_of=as_of, include_vacant=False)
        ),
        "results": rows,
    }


def _age_histogram(rows: list[dict]) -> dict[str, int]:
    histogram = {key: 0 for key in DEBT_AGE_BUCKETS}
    for row in rows:
        if row["total_due_tiyin"] <= 0:
            continue
        days = row["overdue_days"]
        for key, (low, high) in DEBT_AGE_BUCKETS.items():
            if low <= days <= high:
                histogram[key] += 1
                break
    return histogram


# ================================================================= marshrut
def route_rows(scope: CollectorScope, *, as_of: date) -> dict:
    """
    Yig'im marshruti (23-bo'lim).

    Tartib `MarketPlace.collection_order` bo'yicha. Tartib berilmagan bo'lsa
    kod bo'yicha — pattachi baribir izchil yo'l bilan yuradi.

    Bo'sh savdo joylari marshrutga KIRMAYDI: ularda yig'ib olinadigan pul
    yo'q, lekin ular ro'yxatni uzaytirib «10 tadan 1 tasi bajarildi» kabi
    yolg'on nisbat berardi.
    """
    rows = shop_rows(scope, as_of=as_of, sort="route", include_vacant=False)

    current_index = None
    for index, row in enumerate(rows):
        row["is_done"] = bool(row["visit_result"]) or (
            row["today_status"] == DailyChargeStatus.PAID
        )
        if current_index is None and not row["is_done"]:
            current_index = index
    for index, row in enumerate(rows):
        row["is_current"] = index == current_index

    return {
        "as_of": as_of.isoformat(),
        "total": len(rows),
        "done": sum(1 for r in rows if r["is_done"]),
        "current_index": current_index,
        "results": rows,
    }


# ================================================================= savdo joyi kartasi
def shop_detail(scope: CollectorScope, place: MarketPlace, *, as_of: date) -> dict:
    """Bitta savdo joyining to'liq kartasi (13-bo'lim)."""
    from apps.collectors.scoping import active_contract_for_place

    contract = active_contract_for_place(scope, place)
    base = {
        "market_place_public_id": str(place.public_id),
        "market_place_code": place.code,
        "collection_order": place.collection_order,
        "place_status": place.status,
        "description": place.description,
        "sector_code": place.sector.code,
        "sector_name": place.sector.name,
        "market_name": place.sector.market.name,
        "as_of": as_of.isoformat(),
    }

    if contract is None:
        return {
            **base,
            "has_contract": False,
            "tenant": None,
            "money": None,
            "charges": [],
            "payments": [],
            "open_issues": [],
        }

    money = money_by_contract([contract.id], as_of=as_of).get(contract.id)
    visit = CollectionVisit.objects.filter(
        market_place=place, billing_date=as_of
    ).first()

    return {
        **base,
        "has_contract": True,
        "contract_public_id": str(contract.public_id),
        "contract_status": contract.status,
        "daily_rate_tiyin": contract.daily_rate,
        "start_date": contract.start_date.isoformat(),
        "end_date": contract.end_date.isoformat() if contract.end_date else None,
        "tenant": {
            "tenant_id": contract.tenant_id,
            "name": contract.tenant.name,
            "phone": contract.tenant.user.phone_normalized,
            "status": contract.tenant.status,
        },
        "money": {
            "today_amount_tiyin": money.today_amount_tiyin,
            "today_due_tiyin": money.today_due_tiyin,
            "previous_debt_tiyin": money.previous_debt_tiyin,
            "total_due_tiyin": money.total_due_tiyin,
            "today_status": money.today_status,
            "today_charge_public_id": money.today_charge_public_id,
            "unpaid_charge_count": money.unpaid_charge_count,
            "oldest_unpaid_date": (
                money.oldest_unpaid_date.isoformat()
                if money.oldest_unpaid_date else None
            ),
            "overdue_days": money.overdue_days,
        },
        "visit_result": visit.result if visit else None,
        "charges": unpaid_charge_rows(contract.id, as_of=as_of),
        "payments": payment_rows_for_contract(contract, limit=15),
        "open_issues": issue_rows(
            CollectorIssue.objects.with_related()
            .filter(market_place=place, status__in=IssueStatus.open_statuses())
            .order_by("-created_at")[:5]
        ),
    }


def unpaid_charge_rows(contract_id: int, *, as_of: date, limit: int = 60) -> list[dict]:
    """Qaysi kunlar to'lanmagan — eng eskisidan boshlab."""
    charges = list(
        DailyCharge.objects.filter(
            contract_id=contract_id,
            status__in=DailyChargeStatus.open_statuses(),
            billing_date__lte=as_of,
        ).order_by("billing_date")[:limit]
    )
    paid = _paid_map([c.id for c in charges])
    return [
        {
            "public_id": str(c.public_id),
            "billing_date": c.billing_date.isoformat(),
            "amount_tiyin": c.payable_amount_tiyin,
            "paid_tiyin": paid.get(c.id, 0),
            "due_tiyin": c.payable_amount_tiyin - paid.get(c.id, 0),
            "status": c.status,
        }
        for c in charges
    ]


def _paid_map(charge_ids) -> dict[int, int]:
    from apps.payments.allocation import paid_amounts

    return paid_amounts(charge_ids)


def payment_rows_for_contract(contract, *, limit: int = 15) -> list[dict]:
    """Savdo joyi bo'yicha so'nggi to'lovlar (ijarachi kesimida)."""
    payments = (
        Payment.objects.with_related()
        .filter(tenant_id=contract.tenant_id)
        .order_by("-created_at")[:limit]
    )
    return [payment_row(p) for p in payments]


def payment_row(payment: Payment) -> dict:
    return {
        "public_id": str(payment.public_id),
        "amount_tiyin": payment.amount_tiyin,
        "method": payment.method,
        "source": payment.source,
        "status": payment.status,
        "market_place_code": (
            payment.market_place.code if payment.market_place_id else None
        ),
        "tenant_name": payment.tenant.name,
        "collector_name": (
            payment.collected_by.full_name if payment.collected_by_id else None
        ),
        "business_date": payment.business_date.isoformat(),
        "created_at": payment.created_at.isoformat(),
        "confirmed_at": (
            payment.confirmed_at.isoformat() if payment.confirmed_at else None
        ),
    }


# ================================================================= yig'im tarixi
def collection_history(
    collector_id: int,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    method: str = "",
    status: str = "",
):
    """Pattachi amalga oshirgan yig'imlar (29-bo'lim) — sahifalanadigan queryset."""
    queryset = Payment.objects.with_related().filter(collected_by_id=collector_id)
    if date_from:
        queryset = queryset.filter(business_date__gte=date_from)
    if date_to:
        queryset = queryset.filter(business_date__lte=date_to)
    if method:
        queryset = queryset.filter(method=method.upper())
    if status:
        queryset = queryset.filter(status=status.upper())
    return queryset.order_by("-created_at")


def payment_detail(payment: Payment) -> dict:
    """To'lov kartasi — taqsimot bilan (30-bo'lim)."""
    allocations = (
        payment.allocations.select_related("daily_charge")
        .order_by("billing_date_snapshot")
    )
    provider = payment.provider_transactions.order_by("-received_at").first()
    return {
        **payment_row(payment),
        "note": payment.note,
        "reversal_reason": payment.reversal_reason,
        "allocations": [
            {
                "billing_date": a.billing_date_snapshot.isoformat(),
                "amount_tiyin": a.amount_tiyin,
                "charge_public_id": str(a.daily_charge.public_id),
                "charge_status": a.daily_charge.status,
            }
            for a in allocations
        ],
        "allocated_tiyin": sum(a.amount_tiyin for a in allocations),
        "provider": (
            {
                "name": provider.provider,
                "status": provider.status,
                "received_at": provider.received_at.isoformat(),
            }
            if provider else None
        ),
    }


# ================================================================= KPI
def performance(scope: CollectorScope, *, collector_id: int, as_of: date) -> dict:
    """
    Pattachi ko'rsatkichlari (40-bo'lim).

    Ataylab reyting/liderlar jadvali YO'Q (41-bo'lim) — panel operatsion
    quroldir, o'yin emas. Taqqoslash kerak bo'lsa admin panelida bo'ladi.
    """
    week_start = as_of - timedelta(days=as_of.weekday())
    month_start = as_of.replace(day=1)

    return {
        "as_of": as_of.isoformat(),
        "today": _period_stats(scope, collector_id, as_of, as_of),
        "week": _period_stats(scope, collector_id, week_start, as_of),
        "month": _period_stats(scope, collector_id, month_start, as_of),
    }


def _period_stats(scope: CollectorScope, collector_id: int, start: date, end: date) -> dict:
    charges = DailyCharge.objects.billable().filter(
        market_place_id__in=scope.place_ids(),
        billing_date__gte=start,
        billing_date__lte=end,
    )
    expected = charges.aggregate(total=Sum("payable_amount_tiyin"))["total"] or 0

    by_method = _collected_by_method(
        scope,
        Q(daily_charge__billing_date__gte=start) & Q(daily_charge__billing_date__lte=end),
    )
    collected = by_method["cash"] + by_method["online"]

    mine = Payment.objects.filter(
        collected_by_id=collector_id,
        status=PaymentStatus.CONFIRMED,
        business_date__gte=start,
        business_date__lte=end,
    ).aggregate(
        total=Sum("amount_tiyin"),
        count=Count("id"),
        cash=Sum("amount_tiyin", filter=Q(method=PaymentMethod.CASH)),
    )

    visits = CollectionVisit.objects.filter(
        collector_id=collector_id, billing_date__gte=start, billing_date__lte=end
    )

    return {
        "date_from": start.isoformat(),
        "date_to": end.isoformat(),
        "expected_tiyin": expected,
        "collected_tiyin": collected,
        "remaining_tiyin": max(expected - collected, 0),
        "collection_rate": round(collected / expected * 100, 1) if expected else None,
        "cash_tiyin": by_method["cash"],
        "online_tiyin": by_method["online"],
        "my_collected_tiyin": mine["total"] or 0,
        "my_payment_count": mine["count"] or 0,
        "my_cash_tiyin": mine["cash"] or 0,
        "shops_visited": visits.count(),
        "shops_unpaid": charges.filter(
            status__in=DailyChargeStatus.open_statuses()
        ).values("contract_id").distinct().count(),
    }


# ================================================================= kunni yakunlash
def day_close_summary(user, scope: CollectorScope, *, as_of: date) -> dict:
    """
    Kun yakuni (67, 68-bo'limlar).

    Bu OPERATSION xulosa: hech qanday moliyaviy yozuvni o'zgartirmaydi.
    Maqsad — pattachi kun oxirida qo'lida pul qolib ketganini yoki
    tasdiqlanmagan e'lon borligini KO'RISHI.
    """
    summary = collection_summary(scope, as_of=as_of)
    balance = cashbox_selectors.collector_cash_balance(
        user.id, market_ids=scope.market_ids, today=as_of
    )
    pending = pending_counts(scope, user.id)

    warnings: list[dict] = []
    if balance.in_hand_tiyin > 0:
        warnings.append(
            {
                "code": "cash_in_hand",
                "amount_tiyin": balance.in_hand_tiyin,
                "message": "Kunni yakunlashdan oldin naqd pulni kassaga topshirish "
                           "tavsiya etiladi.",
            }
        )
    if pending["cash_confirmations"]:
        warnings.append(
            {
                "code": "pending_cash_confirmations",
                "count": pending["cash_confirmations"],
                "message": "Tasdiqlanmagan naqd e'lonlari bor.",
            }
        )
    if pending["disputed_handovers"]:
        warnings.append(
            {
                "code": "disputed_handovers",
                "count": pending["disputed_handovers"],
                "message": "Kassa topshirishda nizo mavjud.",
            }
        )
    if summary["remaining_tiyin"] > 0:
        warnings.append(
            {
                "code": "remaining_collection",
                "amount_tiyin": summary["remaining_tiyin"],
                "message": "Bugungi yig'im to'liq yakunlanmagan.",
            }
        )

    return {
        "as_of": as_of.isoformat(),
        "collection": summary,
        "cash": balance.as_dict(),
        "pending": pending,
        "debt_recovered_today_tiyin": debt_recovered(scope, as_of=as_of),
        "warnings": warnings,
    }


# ================================================================= muammolar
def issue_rows(queryset) -> list[dict]:
    return [
        {
            "public_id": str(issue.public_id),
            "category": issue.category,
            "status": issue.status,
            "description": issue.description,
            "market_place_code": (
                issue.market_place.code if issue.market_place_id else None
            ),
            "tenant_name": issue.tenant.name if issue.tenant_id else None,
            "created_at": issue.created_at.isoformat(),
            "resolved_at": issue.resolved_at.isoformat() if issue.resolved_at else None,
            "resolution_note": issue.resolution_note,
        }
        for issue in queryset
    ]

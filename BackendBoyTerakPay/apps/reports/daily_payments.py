"""
Kunlik to'lov — bitta kun ijarasi qanday yopilgani.

Uch savolga javob beradi:
  1. Shu kun uchun hisoblangan ijaraning qancha qismi undirildi va kim
     to'lamadi (savdo joyi kesimida, har bir hisoblanma — bitta qator).
  2. Shu kuni tushgan pul nimaga ketdi: shu kun ijarasiga, eski qarzga yoki
     avansga.
  3. Kunlik hisobot — shu kuni kim qancha to'lagani (qog'oz hisobot shakli):
     savdogar kesimida, naqd va online alohida, `day_report`.

Formulalar `metrics` bilan bir xil (HISOBLANDI / UNDIRILDI / TUSHUM): jami
raqamlar o'sha funksiyalardan olinadi, qatorlardagi «to'landi» esa xuddi
o'sha taqsimotlarning hisoblanma kesimi. Shuning uchun billable qatorlar
yig'indisi jami bilan TIYINMA-TIYIN teng (test bilan qulflangan).

`CANCELLED` hisoblanma ko'rsatilmaydi — u yo'q hisoblanadi. `EXEMPT`
ko'rsatiladi (joy shu kun ozod qilingani ham ma'lumot), lekin jamiga
kirmaydi va qoldig'i doim 0.

So'rovlar soni qatorlar soniga BOG'LIQ EMAS. Hech narsa yozilmaydi.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from django.db.models import Q, Sum

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.billing.selectors import find_missing_charges
from apps.contracts.models import RentalContract
from apps.markets.models import Market
from apps.payments.constants import PaymentMethod, PaymentStatus
from apps.payments.models import PaymentAllocation
from apps.reports import metrics
from apps.reports.analytics.common import iso, phone_for
from apps.reports.analytics.people import _portfolios
from apps.reports.periods import rate_pct
from apps.reports.scope import AdminScope
from apps.users.models import User
from core.dates import business_today
from core.exceptions import ValidationError

# `OPEN` — UNPAID + PARTIAL (yig'ilishi kerak bo'lganlar).
STATUS_FILTERS = ("OPEN", *(s for s in DailyChargeStatus.values if s != DailyChargeStatus.CANCELLED))
SORTS = ("place", "remaining", "paid", "name", "last_paid")
REPORT_CHANNELS = ("CASH", "ONLINE")
REPORT_SORTS = ("place", "total", "name")
# Qog'oz hisobotlardan import qilingan to'lovlar (`import_daily_reports`) —
# ularning izohi texnik iz, hisobotdagi «Izoh» emas.
IMPORT_KEY_PREFIX = "report-"


# ---------------------------------------------------------------- jami
def day_summary(scope: AdminScope, day: date) -> dict:
    charged = metrics.charged_total(scope, day, day)
    collected = metrics.collected_total(scope, day, day)
    received = metrics.received_mix(scope, day, day)

    # Shu kuni tushgan pulning taqsimoti: qaysi kun hisoblanmalarini yopdi.
    # Qamrov to'lov bo'yicha (TUSHUM bilan bir xil), hisoblanma bo'yicha emas.
    split = PaymentAllocation.objects.filter(
        payment__in=metrics.payments(scope).filter(status=PaymentStatus.CONFIRMED, business_date=day),
        daily_charge__status__in=metrics.BILLABLE,
    ).aggregate(
        same_day=Sum("amount_tiyin", filter=Q(daily_charge__billing_date=day)),
        earlier=Sum("amount_tiyin", filter=Q(daily_charge__billing_date__lt=day)),
    )
    for_day = split["same_day"] or 0
    old_debt = split["earlier"] or 0
    return {
        "charged_tiyin": charged,
        "collected_tiyin": collected,
        "remaining_tiyin": charged - collected,
        "collection_rate": rate_pct(collected, charged),
        "received": {
            **received,
            "for_day_tiyin": for_day,
            "old_debt_tiyin": old_debt,
            # Taqsimlanmagan qoldiq (avans jurnali) va keyingi kunlarga
            # qo'llangan qism — ikkalasi ham to'lov paytida avans edi.
            "advance_tiyin": received["total_tiyin"] - for_day - old_debt,
        },
    }


def missing_charge_count(scope: AdminScope, day: date) -> int:
    """Faol shartnoma bor, lekin hisoblanma yaratilmagan (scheduler jim qolgan)."""
    if day > business_today() or not scope.sector_ids:
        return 0
    return len(find_missing_charges(day, sector_ids=scope.sector_ids))


# ---------------------------------------------------------------- qatorlar
def day_rows(scope: AdminScope, day: date, access) -> list[dict]:
    charges = list(
        DailyCharge.objects.filter(billing_date=day)
        .exclude(status=DailyChargeStatus.CANCELLED)
        .filter(scope.sectors_q())
        .values(
            "id", "public_id", "status", "payable_amount_tiyin",
            "market_place_id", "market_place_code_snapshot", "tenant_name_snapshot",
            "market_place__sector_id", "market_place__sector__code",
            "market_place__sector__market__name",
            "tenant__user__public_id", "tenant__user__phone_normalized",
        )
    )

    # EXEMPT qatorida ham to'langan qism ko'rinsin — shu sabab hisoblanma
    # holati bo'yicha emas, faqat to'lov holati bo'yicha olinadi.
    paid: dict[int, dict] = defaultdict(
        lambda: {"amount": 0, "channels": set(), "collectors": set(), "payments": set(), "last": None}
    )
    for row in (
        PaymentAllocation.objects.filter(
            daily_charge_id__in=[c["id"] for c in charges],
            payment__status=PaymentStatus.CONFIRMED,
        )
        .annotate(channel=metrics.channel_expression("payment__"))
        .values(
            "daily_charge_id", "amount_tiyin", "channel", "payment_id",
            "payment__collected_by_id", "payment__paid_at", "payment__confirmed_at",
        )
    ):
        bucket = paid[row["daily_charge_id"]]
        bucket["amount"] += row["amount_tiyin"]
        bucket["channels"].add(row["channel"])
        bucket["payments"].add(row["payment_id"])
        if row["channel"] == "CASH" and row["payment__collected_by_id"]:
            bucket["collectors"].add(row["payment__collected_by_id"])
        moment = row["payment__paid_at"] or row["payment__confirmed_at"]
        if moment and (bucket["last"] is None or moment > bucket["last"]):
            bucket["last"] = moment

    portfolios = _portfolios(scope)
    collector_ids = set(portfolios) | {cid for b in paid.values() for cid in b["collectors"]}
    people = {
        u["id"]: {"id": u["id"], "public_id": str(u["public_id"]), "full_name": u["full_name"]}
        for u in User.objects.filter(id__in=sorted(collector_ids)).values("id", "public_id", "full_name")
    }

    rows = []
    for charge in charges:
        bucket = paid.get(charge["id"])
        amount = bucket["amount"] if bucket else 0
        status = charge["status"]
        payable = charge["payable_amount_tiyin"]
        place_id, sector_id = charge["market_place_id"], charge["market_place__sector_id"]
        assigned = sorted(
            (people[cid] for cid, p in portfolios.items() if cid in people and p.covers(place_id, sector_id)),
            key=lambda person: person["full_name"],
        )
        rows.append({
            "charge_public_id": str(charge["public_id"]),
            "market_place_id": place_id,
            "market_place_code": charge["market_place_code_snapshot"],
            "sector_id": sector_id,
            "sector_code": charge["market_place__sector__code"],
            "market_name": charge["market_place__sector__market__name"],
            "tenant_name": charge["tenant_name_snapshot"],
            "user_public_id": str(charge["tenant__user__public_id"]),
            "phone": phone_for(access, charge["tenant__user__phone_normalized"]),
            "status": status,
            "payable_tiyin": payable,
            "paid_tiyin": amount,
            "remaining_tiyin": max(payable - amount, 0) if status in metrics.OPEN else 0,
            "channels": [c for c in metrics.CHANNELS if bucket and c in bucket["channels"]],
            "payment_count": len(bucket["payments"]) if bucket else 0,
            "last_paid_at": iso(bucket["last"]) if bucket else None,
            "cash_collectors": sorted(
                (people[cid] for cid in (bucket["collectors"] if bucket else ()) if cid in people),
                key=lambda person: person["full_name"],
            ),
            "assigned_collectors": assigned,
        })
    return rows


def status_counts(rows: list[dict]) -> dict[str, int]:
    counts = {key: 0 for key in STATUS_FILTERS}
    for row in rows:
        counts[row["status"]] += 1
        if row["status"] in metrics.OPEN:
            counts["OPEN"] += 1
    counts["ALL"] = len(rows)
    return counts


def filter_rows(rows: list[dict], params) -> list[dict]:
    """q (joy kodi / sotuvchi / sektor) · collector (id: biriktirilgan yoki naqdni olgan)."""
    q = (params.get("q") or "").strip().lower()
    if q:
        rows = [
            r for r in rows
            if q in r["market_place_code"].lower() or q in r["tenant_name"].lower() or q in r["sector_code"].lower()
        ]
    collector = params.get("collector")
    if collector:
        try:
            collector_id = int(collector)
        except ValueError as exc:
            raise ValidationError("collector butun son bo'lishi kerak.") from exc
        rows = [
            r for r in rows
            if any(p["id"] == collector_id for p in (*r["assigned_collectors"], *r["cash_collectors"]))
        ]
    return rows


def by_status(rows: list[dict], status: str | None) -> list[dict]:
    if not status:
        return rows
    if status not in STATUS_FILTERS:
        raise ValidationError("status noto'g'ri.")
    if status == "OPEN":
        return [r for r in rows if r["status"] in metrics.OPEN]
    return [r for r in rows if r["status"] == status]


def sort_rows(rows: list[dict], sort: str | None) -> list[dict]:
    key = (sort or "place").lstrip("-")
    if key not in SORTS:
        raise ValidationError("sort noto'g'ri.")
    place = lambda r: (r["market_place_code"].lower(), r["sector_code"].lower())  # noqa: E731
    if key == "remaining":
        return sorted(rows, key=lambda r: (-r["remaining_tiyin"], place(r)))
    if key == "paid":
        return sorted(rows, key=lambda r: (-r["paid_tiyin"], place(r)))
    if key == "name":
        return sorted(rows, key=lambda r: (r["tenant_name"].lower(), place(r)))
    if key == "last_paid":
        # Eng so'nggi to'lov yuqorida; to'lovsizlar oxirida.
        paid = sorted((r for r in rows if r["last_paid_at"]), key=lambda r: r["last_paid_at"], reverse=True)
        return paid + sorted((r for r in rows if not r["last_paid_at"]), key=place)
    return sorted(rows, key=place)


# ---------------------------------------------------------------- kunlik hisobot
def place_sort_key(code: str) -> tuple:
    """
    Joy kodlari tabiiy tartibda: 1, 2, …, 54 → A-001, A-024, B-001 → Rasta-1… →
    raqamsiz kodlar. Prefiksli kodlar avval prefiks, keyin raqam bo'yicha.
    """
    text = code.strip().lower()
    match = re.match(r"^(\D*?)(\d+)", text)
    if match is None:
        return (2, text, 0, text)
    prefix, number = match.groups()
    return (0 if not prefix else 1, prefix, int(number), text)


def day_report(scope: AdminScope, day: date, params) -> dict:
    """
    Shu kuni (business_date) tasdiqlangan to'lovlar SAVDOGAR kesimida.

    Bitta qator — bitta ijarachi: to'lov ijarachi darajasida yuritiladi (FIFO),
    shuning uchun bir nechta joyli sotuvchi bitta qatorda, barcha joylari bilan.
    Jami — `metrics.received_mix` (TUSHUM) bilan aynan teng (filtrsiz holatda).

    Qator ichida pul qayerga ketgani ham beriladi: shu kun ijarasiga, eski
    qarzga yoki avansga (`day_summary` bilan bir xil ta'rif).

    Filtrlar: q (savdogar / joy / savdo turi) · channel (CASH | ONLINE) ·
    sort (place | total | name).
    """
    channel = (params.get("channel") or "").upper()
    if channel and channel not in REPORT_CHANNELS:
        raise ValidationError("channel noto'g'ri.")
    sort = params.get("sort") or "place"
    if sort not in REPORT_SORTS:
        raise ValidationError("sort noto'g'ri.")

    payments_qs = metrics.payments(scope).filter(status=PaymentStatus.CONFIRMED, business_date=day)
    if channel == "CASH":
        payments_qs = payments_qs.filter(method=PaymentMethod.CASH)
    elif channel == "ONLINE":
        payments_qs = payments_qs.exclude(method=PaymentMethod.CASH)
    payments = list(
        payments_qs.annotate(channel=metrics.channel_expression()).values(
            "id", "tenant_id", "market_id", "market_place__code", "amount_tiyin", "channel",
            "collected_by_id", "paid_at", "confirmed_at", "note", "idempotency_key",
            "tenant__display_name", "tenant__user__full_name", "tenant__user__public_id",
        )
    )
    ids = [p["id"] for p in payments]
    tenant_ids = sorted({p["tenant_id"] for p in payments})

    split = {
        row["payment_id"]: row
        for row in PaymentAllocation.objects.filter(payment_id__in=ids, daily_charge__status__in=metrics.BILLABLE)
        .values("payment_id")
        .annotate(
            same_day=Sum("amount_tiyin", filter=Q(daily_charge__billing_date=day)),
            earlier=Sum("amount_tiyin", filter=Q(daily_charge__billing_date__lt=day)),
        )
    }

    # Joylar va savdo turi — shu kuni amalda bo'lgan shartnomalardan (qamrov ichida).
    places: dict[int, set[str]] = defaultdict(set)
    trade_types: dict[int, list[str]] = defaultdict(list)
    for tenant_id, code, trade_type in (
        RentalContract.objects.filter(tenant_id__in=tenant_ids, start_date__lte=day)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=day))
        .filter(scope.sectors_q())
        .values_list("tenant_id", "market_place__code", "trade_type")
    ):
        places[tenant_id].add(code)
        if trade_type and trade_type not in trade_types[tenant_id]:
            trade_types[tenant_id].append(trade_type)

    collector_ids = {p["collected_by_id"] for p in payments if p["channel"] == "CASH" and p["collected_by_id"]}
    people = {
        u["id"]: u for u in User.objects.filter(id__in=sorted(collector_ids)).values("id", "public_id", "full_name")
    }

    rows: dict[int, dict] = {}
    for p in payments:
        tenant_id = p["tenant_id"]
        row = rows.get(tenant_id)
        if row is None:
            row = rows[tenant_id] = {
                "tenant_id": tenant_id,
                "user_public_id": str(p["tenant__user__public_id"]),
                "name": p["tenant__display_name"] or p["tenant__user__full_name"],
                "places": set(places.get(tenant_id, ())),
                "trade_types": trade_types.get(tenant_id, []),
                "cash_tiyin": 0, "online_tiyin": 0, "total_tiyin": 0,
                "for_day_tiyin": 0, "old_debt_tiyin": 0, "advance_tiyin": 0,
                "channels": set(), "payment_count": 0, "notes": [], "collectors": set(),
                "first_paid_at": None, "last_paid_at": None,
                "_cash_by_collector": defaultdict(lambda: [0, 0]),
            }
        amount = p["amount_tiyin"]
        if p["market_place__code"]:
            row["places"].add(p["market_place__code"])
        if p["channel"] == "CASH":
            row["cash_tiyin"] += amount
            if p["collected_by_id"] in people:
                row["collectors"].add(p["collected_by_id"])
                bucket = row["_cash_by_collector"][p["collected_by_id"]]
                bucket[0] += amount
                bucket[1] += 1
        else:
            row["online_tiyin"] += amount
        row["total_tiyin"] += amount
        parts = split.get(p["id"], {})
        same_day, earlier = parts.get("same_day") or 0, parts.get("earlier") or 0
        row["for_day_tiyin"] += same_day
        row["old_debt_tiyin"] += earlier
        row["advance_tiyin"] += amount - same_day - earlier
        row["channels"].add(p["channel"])
        row["payment_count"] += 1
        note = (p["note"] or "").strip()
        if note and not (p["idempotency_key"] or "").startswith(IMPORT_KEY_PREFIX) and note not in row["notes"]:
            row["notes"].append(note)
        moment = p["paid_at"] or p["confirmed_at"]
        if moment:
            if row["first_paid_at"] is None or moment < row["first_paid_at"]:
                row["first_paid_at"] = moment
            if row["last_paid_at"] is None or moment > row["last_paid_at"]:
                row["last_paid_at"] = moment

    result = []
    for row in rows.values():
        codes = sorted(row["places"], key=place_sort_key)
        result.append({
            **row,
            "places": codes,
            "channels": [c for c in metrics.CHANNELS if c in row["channels"]],
            "collectors": sorted((people[c]["full_name"] for c in row["collectors"]), key=str.lower),
            "first_paid_at": iso(row["first_paid_at"]),
            "last_paid_at": iso(row["last_paid_at"]),
            "_order": place_sort_key(codes[0]) if codes else (3, "", 0, row["name"].lower()),
        })

    q = (params.get("q") or "").strip().lower()
    if q:
        result = [
            r for r in result
            if q in r["name"].lower()
            or any(q in code.lower() for code in r["places"])
            or any(q in t.lower() for t in r["trade_types"])
        ]
    if sort == "total":
        result.sort(key=lambda r: (-r["total_tiyin"], r["_order"]))
    elif sort == "name":
        result.sort(key=lambda r: r["name"].lower())
    else:
        result.sort(key=lambda r: (r["_order"], r["name"].lower()))
    # Pattachilar jami — ko'rsatilgan qatorlardan (chop etilgan hisobot o'zaro mos bo'lsin).
    collectors: dict[int, dict] = {}
    for number, row in enumerate(result, start=1):
        row.pop("_order")
        row["n"] = number
        for cid, (amount, count) in row.pop("_cash_by_collector").items():
            bucket = collectors.setdefault(cid, {"cash_tiyin": 0, "payment_count": 0})
            bucket["cash_tiyin"] += amount
            bucket["payment_count"] += count

    market_ids = sorted({p["market_id"] for p in payments}) or sorted(scope.visible_market_ids)
    return {
        "markets": list(Market.objects.filter(id__in=market_ids).order_by("name").values_list("name", flat=True)),
        "results": result,
        "count": len(result),
        "totals": {
            "cash_tiyin": sum(r["cash_tiyin"] for r in result),
            "online_tiyin": sum(r["online_tiyin"] for r in result),
            "total_tiyin": sum(r["total_tiyin"] for r in result),
            "payment_count": sum(r["payment_count"] for r in result),
            "payer_count": len(result),
        },
        "collectors": sorted(
            (
                {"id": cid, "public_id": str(people[cid]["public_id"]), "full_name": people[cid]["full_name"], **values}
                for cid, values in collectors.items()
            ),
            key=lambda c: -c["cash_tiyin"],
        ),
    }

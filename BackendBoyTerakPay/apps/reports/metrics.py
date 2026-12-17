"""
Moliyaviy ko'rsatkichlar — formulalarning YAGONA manbai.

Dashboard, Analytics, Pattachi/Kassir 360, Finance Control va Hisobotlar
raqamlarni SHU modul orqali oladi. Bir raqam ikki joyda ikki xil formula bilan
hisoblanmasligi kerak (71-bo'lim). Ta'riflar `DocsBoyTerakPay/kpi-definitions.md`
da hujjatlangan.

Asosiy ta'riflar (barchasi TIYIN, butun son):

  HISOBLANDI (charged)
      Σ DailyCharge.payable_amount_tiyin, holati UNPAID/PARTIAL/PAID,
      billing_date davr ichida. EXEMPT/CANCELLED kirmaydi.

  UNDIRILDI (collected)
      Σ PaymentAllocation.amount_tiyin — faqat CONFIRMED to'lovlar,
      hisoblanmaning billing_date'i davr ichida. Ya'ni «shu davr uchun
      hisoblangan pulning qancha qismi yopildi». Qisman to'lov va avansdan
      qo'llangan summa ham shu yerda (avans taqsimoti uni hosil qilgan
      to'lovga bog'lanadi). REVERSED to'lov taqsimoti sanalmaydi.

  QOLDIQ (remaining) = charged − collected (o'sha davr kogortasi).

  UNDIRISH DARAJASI = collected / charged × 100. charged = 0 → null.

  TUSHUM (received)
      Σ Payment.amount_tiyin, CONFIRMED, business_date (pul kelgan kun)
      davr ichida. Bu kassa asosidagi raqam: eski qarzni yopgan yoki avansga
      tushgan pul ham kiradi. Kanal: CASH (method), CLICK, PAYME, OTHER
      (boshqa online, masalan test provayderi).

  QARZ (debt) sana D holatiga
      Σ payable (billable, billing_date ≤ D)
      − Σ taqsimot (CONFIRMED, hisoblanma billing_date ≤ D, taqsimot D kuni
        oxirigacha yaratilgan).
      D = bugun bo'lsa bu joriy qarz bilan aynan teng (test bilan himoyalangan).

  PATTACHI QO'LIDAGI NAQD — `apps.cashbox.selectors.collector_cash_balance`
      bilan bir xil formula (F-5): Σ tasdiqlangan naqd − Σ tasdiqlangan
      topshiriq. PENDING/DISPUTED topshiriq qo'ldagi naqdni kamaytirmaydi,
      lekin «topshirish mumkin» summasidan ayriladi.

  KASSA QOLDIG'I = Σ CashboxEntry.amount_tiyin (append-only jurnal).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from django.db.models import Case, CharField, Count, Max, Q, Sum, Value, When
from django.db.models.functions import TruncDate

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.cashbox.constants import HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.payments.constants import PaymentMethod, PaymentProvider, PaymentStatus
from apps.payments.models import CreditEntry, Payment, PaymentAllocation
from apps.reports.scope import AdminScope

BILLABLE = tuple(sorted(DailyChargeStatus.counts_toward_debt()))
OPEN = tuple(sorted(DailyChargeStatus.open_statuses()))
CHANNELS = ("CLICK", "PAYME", "CASH", "OTHER")

# Qarz yoshi bo'laklari: (kalit, min_kun, max_kun). Yosh = as_of − billing_date.
AGING_BUCKETS = (
    ("today", 0, 0),
    ("d1_3", 1, 3),
    ("d4_7", 4, 7),
    ("d8_30", 8, 30),
    ("d30_plus", 31, None),
)


# ---------------------------------------------------------------- querysetlar
def charges(scope: AdminScope):
    return DailyCharge.objects.filter(status__in=BILLABLE).filter(scope.sectors_q())


def payments(scope: AdminScope):
    return Payment.objects.filter(scope.entity_q("market_id", "market_place__sector_id"))


def confirmed_allocations(scope: AdminScope):
    return PaymentAllocation.objects.filter(
        payment__status=PaymentStatus.CONFIRMED,
        daily_charge__status__in=BILLABLE,
    ).filter(scope.sectors_q("daily_charge__market_place__sector_id"))


def channel_expression(prefix: str = ""):
    """To'lov kanali; `prefix` — Payment'gacha yo'l (taqsimotdan: `"payment__"`)."""
    return Case(
        When(**{f"{prefix}method": PaymentMethod.CASH}, then=Value("CASH")),
        When(**{f"{prefix}provider": PaymentProvider.CLICK}, then=Value("CLICK")),
        When(**{f"{prefix}provider": PaymentProvider.PAYME}, then=Value("PAYME")),
        default=Value("OTHER"),
        output_field=CharField(),
    )


# ---------------------------------------------------------------- kunlik qatorlar
def charged_by_day(scope, start: date, end: date, *, extra: Q | None = None) -> dict[date, int]:
    qs = charges(scope).filter(billing_date__gte=start, billing_date__lte=end)
    if extra is not None:
        qs = qs.filter(extra)
    return {
        row["billing_date"]: row["total"] or 0
        for row in qs.values("billing_date").annotate(total=Sum("payable_amount_tiyin"))
    }


def collected_by_day(scope, start: date, end: date, *, extra: Q | None = None) -> dict[date, int]:
    """Hisoblanma kuni bo'yicha undirilgan (taqsimot) summa."""
    qs = confirmed_allocations(scope).filter(
        daily_charge__billing_date__gte=start, daily_charge__billing_date__lte=end
    )
    if extra is not None:
        qs = qs.filter(extra)
    return {
        row["daily_charge__billing_date"]: row["total"] or 0
        for row in qs.values("daily_charge__billing_date").annotate(total=Sum("amount_tiyin"))
    }


def received_by_day(scope, start: date, end: date, *, extra: Q | None = None) -> dict[date, dict[str, int]]:
    """{kun: {CLICK, PAYME, CASH, OTHER, total, count}} — tasdiqlangan to'lovlar."""
    qs = payments(scope).filter(
        status=PaymentStatus.CONFIRMED, business_date__gte=start, business_date__lte=end
    )
    if extra is not None:
        qs = qs.filter(extra)
    out: dict[date, dict[str, int]] = defaultdict(lambda: {c: 0 for c in (*CHANNELS, "total", "count")})
    for row in (
        qs.annotate(channel=channel_expression())
        .values("business_date", "channel")
        .annotate(total=Sum("amount_tiyin"), n=Count("id"))
    ):
        bucket = out[row["business_date"]]
        bucket[row["channel"]] += row["total"] or 0
        bucket["total"] += row["total"] or 0
        bucket["count"] += row["n"]
    return out


def sum_range(by_day: dict, start: date, end: date, key: str | None = None) -> int:
    total = 0
    for day, value in by_day.items():
        if start <= day <= end:
            total += value[key] if key else value
    return total


# ---------------------------------------------------------------- davr jami
def charged_total(scope, start, end, *, extra=None) -> int:
    qs = charges(scope).filter(billing_date__gte=start, billing_date__lte=end)
    if extra is not None:
        qs = qs.filter(extra)
    return qs.aggregate(t=Sum("payable_amount_tiyin"))["t"] or 0


def collected_total(scope, start, end, *, extra=None) -> int:
    qs = confirmed_allocations(scope).filter(
        daily_charge__billing_date__gte=start, daily_charge__billing_date__lte=end
    )
    if extra is not None:
        qs = qs.filter(extra)
    return qs.aggregate(t=Sum("amount_tiyin"))["t"] or 0


def received_mix(scope, start, end, *, extra=None) -> dict:
    """Davrdagi tushum kanallar bo'yicha: summa va to'lovlar soni."""
    qs = payments(scope).filter(
        status=PaymentStatus.CONFIRMED, business_date__gte=start, business_date__lte=end
    )
    if extra is not None:
        qs = qs.filter(extra)
    mix = {c: {"amount_tiyin": 0, "count": 0} for c in CHANNELS}
    for row in qs.annotate(channel=channel_expression()).values("channel").annotate(
        total=Sum("amount_tiyin"), n=Count("id")
    ):
        mix[row["channel"]] = {"amount_tiyin": row["total"] or 0, "count": row["n"]}
    total = sum(v["amount_tiyin"] for v in mix.values())
    return {
        "total_tiyin": total,
        "count": sum(v["count"] for v in mix.values()),
        "online_tiyin": total - mix["CASH"]["amount_tiyin"],
        "cash_tiyin": mix["CASH"]["amount_tiyin"],
        "channels": mix,
    }


# ---------------------------------------------------------------- qarz
def debt_series(scope, ends: list[date], *, extra_charge: Q | None = None) -> dict[date, int]:
    """
    Har bir `end` sanasi holatidagi qarz (modul hujjatidagi ta'rif).

    Ikki agregat so'rov: payable (billing_date bo'yicha) va taqsimot
    ((yaratilgan kun, billing_date) juftligi bo'yicha). Taqsimot D ga
    kiradi ⟺ max(yaratilgan_kun, billing_date) ≤ D.
    """
    if not ends:
        return {}
    last = max(ends)
    charge_qs = charges(scope).filter(billing_date__lte=last)
    alloc_qs = confirmed_allocations(scope).filter(daily_charge__billing_date__lte=last)
    if extra_charge is not None:
        charge_qs = charge_qs.filter(extra_charge)
        alloc_qs = alloc_qs.filter(
            daily_charge__in=DailyCharge.objects.filter(extra_charge).values("id")
        )

    payable_by_day = {
        row["billing_date"]: row["t"] or 0
        for row in charge_qs.values("billing_date").annotate(t=Sum("payable_amount_tiyin"))
    }
    effective: dict[date, int] = defaultdict(int)
    for row in (
        alloc_qs.annotate(created_day=TruncDate("created_at"))
        .values("created_day", "daily_charge__billing_date")
        .annotate(t=Sum("amount_tiyin"))
    ):
        created = row["created_day"]
        billed = row["daily_charge__billing_date"]
        key = max(created, billed) if created else billed
        effective[key] += row["t"] or 0

    result = {}
    for end in ends:
        payable = sum(v for d, v in payable_by_day.items() if d <= end)
        paid = sum(v for d, v in effective.items() if d <= end)
        result[end] = payable - paid
    return result


def _open_charges(scope, as_of: date, extra: Q | None = None):
    qs = DailyCharge.objects.filter(status__in=OPEN, billing_date__lte=as_of).filter(scope.sectors_q())
    if extra is not None:
        qs = qs.filter(extra)
    return qs


def outstanding_by(scope, as_of: date, group: str | None, *, extra: Q | None = None) -> dict:
    """
    JORIY qoldiq qarz guruh bo'yicha (holat asosida, as_of gacha bo'lgan kunlar).

    group: None | "tenant_id" | "market_place__sector_id"
           | "market_place__sector__market_id" | "billing_date"
    PARTIAL hisoblanmaning to'langan qismi ayriladi — ikki marta sanalmaydi.
    """
    open_qs = _open_charges(scope, as_of, extra)
    if group:
        payable_rows = open_qs.values(group).annotate(t=Sum("payable_amount_tiyin"), n=Count("id"))
    else:
        payable_rows = [open_qs.aggregate(t=Sum("payable_amount_tiyin"), n=Count("id"))]
    result: dict = {}
    for row in payable_rows:
        k = row[group] if group else "_all"
        result[k] = {"outstanding_tiyin": row["t"] or 0, "open_charges": row["n"] or 0}

    alloc_qs = PaymentAllocation.objects.filter(
        payment__status=PaymentStatus.CONFIRMED,
        daily_charge__in=open_qs.filter(status=DailyChargeStatus.PARTIAL).values("id"),
    )
    if group:
        rows = alloc_qs.values(f"daily_charge__{group}").annotate(t=Sum("amount_tiyin"))
        for row in rows:
            k = row[f"daily_charge__{group}"]
            if k in result:
                result[k]["outstanding_tiyin"] -= row["t"] or 0
    else:
        paid = alloc_qs.aggregate(t=Sum("amount_tiyin"))["t"] or 0
        if "_all" in result:
            result["_all"]["outstanding_tiyin"] -= paid
    return result


def debtor_count(scope, as_of: date, *, extra: Q | None = None) -> int:
    return _open_charges(scope, as_of, extra).values("tenant_id").distinct().count()


def _age_case(as_of: date, field: str = "billing_date"):
    whens = []
    for key, low, high in AGING_BUCKETS:
        latest = as_of - timedelta(days=low)
        cond = {f"{field}__lte": latest}
        if high is not None:
            cond[f"{field}__gte"] = as_of - timedelta(days=high)
        whens.append(When(then=Value(key), **cond))
    return Case(*whens, default=Value("future"), output_field=CharField())


def debt_aging(scope, as_of: date, *, extra: Q | None = None) -> list[dict]:
    """Qarz yoshi bo'laklari: summa, qarzdorlar soni, jami qarzdagi ulush."""
    open_qs = _open_charges(scope, as_of, extra)
    buckets = {key: {"amount_tiyin": 0, "debtor_count": 0, "charge_count": 0} for key, *_ in AGING_BUCKETS}
    for row in open_qs.annotate(bucket=_age_case(as_of)).values("bucket").annotate(
        t=Sum("payable_amount_tiyin"), n=Count("id"), debtors=Count("tenant_id", distinct=True)
    ):
        if row["bucket"] in buckets:
            buckets[row["bucket"]].update(
                amount_tiyin=row["t"] or 0, debtor_count=row["debtors"], charge_count=row["n"]
            )
    paid_rows = (
        PaymentAllocation.objects.filter(
            payment__status=PaymentStatus.CONFIRMED,
            daily_charge__in=open_qs.filter(status=DailyChargeStatus.PARTIAL).values("id"),
        )
        .annotate(bucket=_age_case(as_of, "daily_charge__billing_date"))
        .values("bucket")
        .annotate(t=Sum("amount_tiyin"))
    )
    for row in paid_rows:
        if row["bucket"] in buckets:
            buckets[row["bucket"]]["amount_tiyin"] -= row["t"] or 0

    total = sum(b["amount_tiyin"] for b in buckets.values())
    result = []
    for key, low, high in AGING_BUCKETS:
        bucket = buckets[key]
        date_to = as_of - timedelta(days=low)
        date_from = as_of - timedelta(days=high) if high is not None else None
        result.append({
            "key": key,
            "min_days": low,
            "max_days": high,
            "billing_date_from": date_from.isoformat() if date_from else None,
            "billing_date_to": date_to.isoformat(),
            **bucket,
            "share_pct": round(bucket["amount_tiyin"] / total * 100, 1) if total else None,
        })
    return result


def available_credit_total(scope) -> int:
    """
    Qamrovdagi ijarachilarning ishlatilmagan avansi yig'indisi.

    Har bir ijarachining avans qoldig'i manfiy bo'lolmaydi (max(Σ, 0)) — shu
    sabab ijarachi kesimida yig'ilib, keyin jamlanadi.
    """
    from apps.tenants.models import Tenant

    entries = CreditEntry.objects.filter(tenant__market_id__in=sorted(scope.visible_market_ids))
    if scope.market_ids != scope.visible_market_ids:
        # Sektor darajasidagi qamrov: faqat qamrovdagi sektorlarda shartnomasi
        # bor ijarachilar. Subquery — JOIN yig'indini ko'paytirib yubormasin.
        entries = entries.filter(
            tenant_id__in=Tenant.objects.filter(
                contracts__market_place__sector_id__in=sorted(scope.sector_ids)
            ).values("id")
        )
    rows = entries.values("tenant_id").annotate(t=Sum("amount_tiyin"))
    return sum(max(row["t"] or 0, 0) for row in rows)


# ---------------------------------------------------------------- naqd zanjiri
def cash_chain_totals(scope) -> dict | None:
    """
    Naqd zanjiri jami (joriy holat). Faqat to'liq ko'rinadigan bozorlar
    bo'yicha — kassaga topshirish va kassa sektorga bog'lanmagan. Sektor
    darajasidagi qamrovda `None` (ma'lumot ataylab yashiriladi, nol emas).
    """
    market_ids = sorted(scope.market_ids)
    if not market_ids:
        return None
    received = Payment.objects.filter(
        method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED, market_id__in=market_ids
    ).aggregate(t=Sum("amount_tiyin"))["t"] or 0
    handovers = CashHandover.objects.filter(market_id__in=market_ids).aggregate(
        confirmed=Sum("amount_tiyin", filter=Q(status=HandoverStatus.CONFIRMED)),
        pending=Sum("amount_tiyin", filter=Q(status=HandoverStatus.PENDING)),
        pending_n=Count("id", filter=Q(status=HandoverStatus.PENDING)),
        disputed=Sum("amount_tiyin", filter=Q(status=HandoverStatus.DISPUTED)),
        disputed_n=Count("id", filter=Q(status=HandoverStatus.DISPUTED)),
    )
    confirmed = handovers["confirmed"] or 0
    in_hand = received - confirmed
    pending = handovers["pending"] or 0
    disputed = handovers["disputed"] or 0
    return {
        "collector_cash_received_tiyin": received,
        "handed_over_confirmed_tiyin": confirmed,
        "collector_cash_in_hand_tiyin": in_hand,
        "pending_handovers_tiyin": pending,
        "pending_handovers_count": handovers["pending_n"] or 0,
        "disputed_handovers_tiyin": disputed,
        "disputed_handovers_count": handovers["disputed_n"] or 0,
        "available_to_hand_over_tiyin": max(in_hand - pending - disputed, 0),
        "cashbox_balance_tiyin": cashbox_balance(market_ids),
    }


def cashbox_balance(market_ids) -> int:
    return CashboxEntry.objects.filter(market_id__in=list(market_ids)).aggregate(
        t=Sum("amount_tiyin")
    )["t"] or 0


def collector_cash_balances(collector_ids, market_ids) -> dict[int, dict]:
    """
    Ko'p pattachi uchun naqd holati — `collector_cash_balance` bilan AYNAN bir
    xil formula, lekin pattachi soniga bog'liq bo'lmagan 2 ta so'rov bilan.
    """
    collector_ids = list(collector_ids)
    market_ids = sorted(market_ids)
    base = {
        cid: {
            "received_tiyin": 0, "payment_count": 0, "handed_over_tiyin": 0,
            "pending_handover_tiyin": 0, "pending_handover_count": 0,
            "disputed_handover_tiyin": 0, "disputed_handover_count": 0,
        }
        for cid in collector_ids
    }
    if not collector_ids:
        return base
    for row in (
        Payment.objects.filter(
            collected_by_id__in=collector_ids, method=PaymentMethod.CASH,
            status=PaymentStatus.CONFIRMED, market_id__in=market_ids,
        )
        .values("collected_by_id")
        .annotate(t=Sum("amount_tiyin"), n=Count("id"))
    ):
        base[row["collected_by_id"]].update(received_tiyin=row["t"] or 0, payment_count=row["n"])
    for row in (
        CashHandover.objects.filter(collector_id__in=collector_ids, market_id__in=market_ids)
        .values("collector_id")
        .annotate(
            confirmed=Sum("amount_tiyin", filter=Q(status=HandoverStatus.CONFIRMED)),
            pending=Sum("amount_tiyin", filter=Q(status=HandoverStatus.PENDING)),
            pending_n=Count("id", filter=Q(status=HandoverStatus.PENDING)),
            disputed=Sum("amount_tiyin", filter=Q(status=HandoverStatus.DISPUTED)),
            disputed_n=Count("id", filter=Q(status=HandoverStatus.DISPUTED)),
        )
    ):
        base[row["collector_id"]].update(
            handed_over_tiyin=row["confirmed"] or 0,
            pending_handover_tiyin=row["pending"] or 0,
            pending_handover_count=row["pending_n"] or 0,
            disputed_handover_tiyin=row["disputed"] or 0,
            disputed_handover_count=row["disputed_n"] or 0,
        )
    # Bekor qilingan naqdning kassadan qaytishi (REVERSAL, manfiy) — `collector_cash_balance` bilan bir xil.
    from apps.cashbox.constants import CashboxEntryType
    from apps.cashbox.models import CashboxEntry

    for row in (
        CashboxEntry.objects.filter(
            entry_type=CashboxEntryType.REVERSAL, handover__collector_id__in=collector_ids,
            market_id__in=market_ids,
        )
        .values("handover__collector_id")
        .annotate(t=Sum("amount_tiyin"))
    ):
        base[row["handover__collector_id"]]["handed_over_tiyin"] += row["t"] or 0
    for value in base.values():
        in_hand = value["received_tiyin"] - value["handed_over_tiyin"]
        value["in_hand_tiyin"] = in_hand
        value["available_to_hand_over_tiyin"] = max(
            in_hand - value["pending_handover_tiyin"] - value["disputed_handover_tiyin"], 0
        )
    return base


def last_activity(model, field: str, time_field: str, ids) -> dict[int, object]:
    return {
        row[field]: row["at"]
        for row in model.objects.filter(**{f"{field}__in": list(ids)})
        .values(field)
        .annotate(at=Max(time_field))
    }

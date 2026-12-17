"""
Operatsion markaz: ish navbati, risk monitoringi va faollik lentasi.

Uchalasi ham FAQAT bazadagi dalildan hisoblanadi (hech narsa keshlanmaydi,
soxta signal yo'q). Farqi:
  * ish navbati — «bugun kim nimani qilishi kerak» (element darajasida);
  * risk — «qayerda pul yo'qolishi/suiiste'mol ehtimoli bor» (qaror saqlanadi);
  * faollik — «nima bo'ldi» (audit jurnalidan, qamrov bilan).
"""

from __future__ import annotations

import hashlib
from datetime import timedelta

from django.db.models import Count, Max, Min, Q, Sum
from django.utils import timezone

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.constants import BillingRunStatus
from apps.billing.models import BillingRun
from apps.cash.constants import CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.cashbox.constants import HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.contracts.models import ContractStatus, RentalContract
from apps.notifications.constants import TelegramDeliveryStatus
from apps.notifications.models import Notification
from apps.payments.constants import PaymentStatus, WebhookProcessingStatus
from apps.payments.models import PaymentWebhookEvent
from apps.reports import metrics
from apps.reports.analytics import finance
from apps.reports.analytics.common import age_seconds, iso
from apps.reports.scope import AdminScope
from apps.roles.constants import Permission
from apps.support.constants import TicketStatus
from apps.support.models import SupportTicket
from core.dates import business_today

PER_CATEGORY = 50
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _money(amount: int | None) -> str:
    return f"{(amount or 0) // 100:,}".replace(",", " ") + " so'm"


# ================================================================ ish navbati
def _item(category, priority, title, *, obj, link, role, action, at=None, amount=None, detail=""):
    return {
        "category": category, "priority": priority, "title": title, "object": obj,
        "detail": detail, "amount_tiyin": amount, "created_at": iso(at),
        "age_seconds": age_seconds(at), "responsible_role": role,
        "action": action, "link": link,
    }


def work_queue(scope: AdminScope, access) -> list[dict]:
    now = timezone.now()
    items: list[dict] = []
    market_ids = sorted(scope.market_ids)
    decl_q = scope.entity_q("market_id", "market_place__sector_id")

    for d in CashDeclaration.objects.filter(decl_q, status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION).select_related(
        "tenant", "collector", "market_place"
    ).order_by("declared_at")[:PER_CATEGORY]:
        old = d.declared_at < now - timedelta(hours=finance.waiting_cash_hours())
        items.append(_item("cash_declaration", "medium" if old else "low",
                           f"{d.tenant.name} → {d.collector.full_name}: naqd e'loni tasdiq kutmoqda",
                           obj=d.market_place.code if d.market_place_id else d.tenant.name,
                           link=f"/cash/{d.public_id}", role="COLLECTOR", action="Pattachi tasdiqlashi kerak",
                           at=d.declared_at, amount=d.amount_tiyin))

    for d in CashDeclaration.objects.filter(decl_q, status=CashDeclarationStatus.DISPUTED).select_related("tenant", "collector").order_by("declared_at")[:PER_CATEGORY]:
        items.append(_item("cash_dispute", "high", f"Naqd nizosi: {d.tenant.name} ↔ {d.collector.full_name}",
                           obj=d.tenant.name, link=f"/cash/{d.public_id}", role="FINANCE_ADMIN",
                           action="Nizoni hal qilish", at=d.resolved_at or d.declared_at, amount=d.amount_tiyin))

    if market_ids and access.has_permission(Permission.CASHBOX_VIEW):
        for h in CashHandover.objects.filter(market_id__in=market_ids, status=HandoverStatus.PENDING).select_related("collector").order_by("created_at")[:PER_CATEGORY]:
            old = h.created_at < now - timedelta(hours=finance.pending_handover_hours())
            items.append(_item("pending_handover", "medium" if old else "low",
                               f"{h.reference}: {h.collector.full_name} kassaga topshirmoqda", obj=h.reference,
                               link=f"/handovers/{h.public_id}", role="CASHIER", action="Sanab qabul qilish",
                               at=h.created_at, amount=h.amount_tiyin))
        for h in CashHandover.objects.filter(market_id__in=market_ids, status=HandoverStatus.DISPUTED).select_related("collector").order_by("disputed_at")[:PER_CATEGORY]:
            items.append(_item("handover_dispute", "high", f"{h.reference}: topshirish nizosi ({h.collector.full_name})",
                               obj=h.reference, link=f"/handovers/{h.public_id}", role="FINANCE_ADMIN",
                               action="Nizoni hal qilish", at=h.disputed_at, amount=h.amount_tiyin,
                               detail=h.dispute_note))
        from apps.reports.analytics.people import _portfolios
        from apps.users.models import User

        balances = metrics.collector_cash_balances(list(_portfolios(scope)), market_ids)
        limit = finance.collector_cash_limit_tiyin()
        heavy = {cid: b for cid, b in balances.items() if b["in_hand_tiyin"] >= limit}
        users = {u.id: u for u in User.objects.filter(id__in=list(heavy))}
        for cid, b in sorted(heavy.items(), key=lambda x: -x[1]["in_hand_tiyin"]):
            user = users[cid]
            items.append(_item("collector_balance", "medium", f"{user.full_name} qo'lida {_money(b['in_hand_tiyin'])}",
                               obj=user.full_name, link=f"/collectors/{user.public_id}?tab=ledger", role="COLLECTOR",
                               action="Kassaga topshirishni talab qilish", amount=b["in_hand_tiyin"],
                               detail=f"Chegara {_money(limit)}"))

    if access.has_permission(Permission.PAYMENT_VIEW):
        stale_before = now - timedelta(minutes=finance.pending_payment_minutes())
        for p in metrics.payments(scope).filter(status=PaymentStatus.PENDING, created_at__lt=stale_before).select_related("tenant").order_by("created_at")[:PER_CATEGORY]:
            items.append(_item("payment_anomaly", "high", f"To'lov PENDING da osilgan ({p.provider or p.method})",
                               obj=p.tenant.name if p.tenant_id else str(p.public_id)[:8], link=f"/payments/{p.public_id}",
                               role="FINANCE_ADMIN", action="Provayder holatini tekshirish", at=p.created_at,
                               amount=p.amount_tiyin))

    for t in SupportTicket.objects.filter(
        scope.entity_q("tenant__market_id", "market_place__sector_id"), status__in=TicketStatus.open_statuses()
    ).select_related("tenant", "assigned_to").order_by("last_message_at")[:PER_CATEGORY]:
        stale = t.last_message_at < now - timedelta(hours=24)
        priority = "high" if t.priority == "URGENT" else "medium" if (stale or t.priority == "HIGH") else "low"
        items.append(_item("support", priority, f"{t.reference}: {t.subject}", obj=t.tenant.name,
                           link=f"/support/{t.public_id}", role="MARKET_ADMIN",
                           action="Javob berish" if t.assigned_to_id else "Operator biriktirish",
                           at=t.last_message_at, detail=t.assigned_to.full_name if t.assigned_to_id else "biriktirilmagan"))

    if access.has_permission(Permission.BILLING_VIEW):
        from apps.reports.analytics.domains import debtor_rows

        for row in [r for r in debtor_rows(scope, business_today(), {"sort": "oldest"}, access) if r["overdue_days"] >= 7][:PER_CATEGORY]:
            items.append(_item("overdue_debtor", "high" if row["overdue_days"] >= 30 else "medium",
                               f"{row['name']}: {row['overdue_days']} kun qarz", obj=", ".join(row["places"]),
                               link=f"/sellers/{row['user_public_id']}?tab=debt", role="COLLECTOR",
                               action="Undirish", amount=row["outstanding_tiyin"]))

        soon = business_today() + timedelta(days=14)
        for c in RentalContract.objects.filter(scope.sectors_q(), status=ContractStatus.ACTIVE, end_date__isnull=False,
                                               end_date__lte=soon).select_related("tenant", "market_place")[:PER_CATEGORY]:
            items.append(_item("contract_ending", "low", f"{c.market_place.code}: shartnoma {c.end_date} da tugaydi",
                               obj=c.tenant.name, link=f"/contracts/{c.public_id}", role="MARKET_ADMIN",
                               action="Uzaytirish yoki yakunlash"))

    if access.has_permission(Permission.BILLING_HEALTH_VIEW):
        from apps.billing.selectors import billing_health

        health = billing_health()
        if health["missing_charges_count"]:
            items.append(_item("billing_anomaly", "high", f"{health['missing_charges_count']} ta hisoblanma yaratilmagan",
                               obj=health["as_of"], link="/settings", role="FINANCE_ADMIN",
                               action="Hisoblashni qayta ishga tushirish"))
        for run in BillingRun.objects.filter(status=BillingRunStatus.FAILED, dry_run=False,
                                            started_at__gte=now - timedelta(days=3)).order_by("-started_at")[:10]:
            items.append(_item("billing_anomaly", "high", f"Hisoblash yugurishi muvaffaqiyatsiz ({run.billing_date})",
                               obj=str(run.billing_date), link="/billing?status=FAILED", role="FINANCE_ADMIN",
                               action="Xatoni ko'rish", at=run.started_at))
        dead = Notification.objects.filter(telegram_status=TelegramDeliveryStatus.DEAD).aggregate(n=Count("id"), oldest=Min("created_at"))
        if dead["n"]:
            items.append(_item("notification", "low", f"{dead['n']} ta Telegram xabar yetkazilmadi",
                               obj="Bildirishnoma navbati", link="/notifications?tab=queue&status=DEAD",
                               role="SUPER_ADMIN", action="Qayta yuborish", at=dead["oldest"]))

    if access.has_permission(Permission.AUDIT_VIEW):
        locks = AuditLog.objects.filter(action=AuditAction.ADMIN_LOGIN_LOCKED, created_at__gte=now - timedelta(hours=24)).aggregate(n=Count("id"), last=Max("created_at"))
        if locks["n"]:
            items.append(_item("security", "high", f"24 soatda {locks['n']} ta admin hisobi qulflandi",
                               obj="Kirish urinishlari", link="/security", role="SUPER_ADMIN",
                               action="Monitoringni ko'rish", at=locks["last"]))

    items.sort(key=lambda i: (SEVERITY_ORDER[i["priority"]], -(i["age_seconds"] or 0)))
    return items


WORK_CATEGORIES = {
    "cash_declaration": "Naqd e'loni", "cash_dispute": "Naqd nizosi", "pending_handover": "Topshiriq",
    "handover_dispute": "Topshirish nizosi", "collector_balance": "Pattachi qoldig'i",
    "payment_anomaly": "To'lov anomaliyasi", "support": "Murojaat", "overdue_debtor": "Qarzdor",
    "contract_ending": "Shartnoma", "billing_anomaly": "Hisoblash", "notification": "Bildirishnoma",
    "security": "Xavfsizlik",
}


# ================================================================ risk
def _fingerprint(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:32]


def _risk(key, type_, severity, title, reason, *, entity, link, amount=None, first=None, last=None, fingerprint="", score=50):
    return {
        "key": key, "type": type_, "severity": severity, "title": title, "reason": reason,
        "entity": entity, "link": link, "amount_tiyin": amount,
        "first_seen": iso(first), "last_seen": iso(last),
        "fingerprint": fingerprint or _fingerprint(key, amount, iso(last)), "score": score,
    }


def risk_events(scope: AdminScope, access) -> list[dict]:
    now = timezone.now()
    events: list[dict] = []
    market_ids = sorted(scope.market_ids)

    if market_ids and access.has_permission(Permission.CASHBOX_VIEW):
        from apps.reports.analytics.people import _portfolios
        from apps.users.models import User

        limit = finance.collector_cash_limit_tiyin()
        balances = metrics.collector_cash_balances(list(_portfolios(scope)), market_ids)
        users = {u.id: u for u in User.objects.filter(id__in=list(balances))}
        for cid, b in balances.items():
            if b["in_hand_tiyin"] >= limit:
                u = users[cid]
                ratio = b["in_hand_tiyin"] / limit
                events.append(_risk(f"collector_balance:{cid}", "COLLECTOR_BALANCE_HIGH", "high" if ratio >= 2 else "medium",
                                    f"{u.full_name}: qo'lida {_money(b['in_hand_tiyin'])}",
                                    f"Chegara {_money(limit)} dan {ratio:.1f} baravar", entity=u.full_name,
                                    link=f"/collectors/{u.public_id}?tab=ledger", amount=b["in_hand_tiyin"],
                                    fingerprint=_fingerprint(cid, b["in_hand_tiyin"] // limit), score=min(100, int(50 * ratio))))
            if b["in_hand_tiyin"] < 0:
                u = users[cid]
                events.append(_risk(f"collector_negative:{cid}", "COLLECTOR_BALANCE_NEGATIVE", "high",
                                    f"{u.full_name}: qoldiq manfiy", "Topshirilgan summa qabul qilingandan ko'p — reversal yoki xato tasdiq",
                                    entity=u.full_name, link=f"/collectors/{u.public_id}?tab=ledger", amount=b["in_hand_tiyin"], score=95))

        hours = finance.pending_handover_hours()
        for h in CashHandover.objects.filter(market_id__in=market_ids, status=HandoverStatus.PENDING,
                                             created_at__lt=now - timedelta(hours=hours)).select_related("collector"):
            events.append(_risk(f"handover_pending:{h.id}", "HANDOVER_PENDING_LONG", "medium",
                                f"{h.reference} {hours} soatdan ortiq kutmoqda", f"{h.collector.full_name} → kassa",
                                entity=h.reference, link=f"/handovers/{h.public_id}", amount=h.amount_tiyin,
                                first=h.created_at, last=h.created_at, fingerprint=_fingerprint(h.id), score=55))

        for row in CashboxEntry.objects.filter(market_id__in=market_ids).values("market_id", "market__name").annotate(t=Sum("amount_tiyin")):
            if (row["t"] or 0) < 0:
                events.append(_risk(f"cashbox_negative:{row['market_id']}", "CASHBOX_NEGATIVE", "high",
                                    f"{row['market__name']} kassasi manfiy", "Jurnal yig'indisi noldan past — jismoniy imkonsiz holat",
                                    entity=row["market__name"], link=f"/cashbox?market={row['market_id']}", amount=row["t"], score=100))

    since = now - timedelta(days=30)
    decl = (
        CashDeclaration.objects.filter(scope.entity_q("market_id", "market_place__sector_id"), declared_at__gte=since)
        .values("collector_id", "collector__full_name", "collector__public_id")
        .annotate(
            total=Count("id"),
            rejected=Count("id", filter=Q(status__in=[CashDeclarationStatus.REJECTED, CashDeclarationStatus.DISPUTED])),
            cancelled=Count("id", filter=Q(status=CashDeclarationStatus.CANCELLED)),
        )
    )
    for row in decl:
        # Sotuvchilar so'rovni ko'p qaytarib olyapti — pattachi «keyinroq
        # bering» deb bosim qilayotgani yoki naqdni e'lonsiz olayotgani belgisi.
        if row["total"] >= 5 and row["cancelled"] * 100 >= row["total"] * 40:
            events.append(_risk(f"cancel_rate:{row['collector_id']}", "HIGH_CANCELLATION_RATE", "medium",
                                f"{row['collector__full_name']}: so'rovlarning {row['cancelled']}/{row['total']} i bekor qilingan",
                                "30 kunda sotuvchilar «Naqd berdim» so'rovini 40% dan ko'p qaytarib olgan",
                                entity=row["collector__full_name"], link=f"/collectors/{row['collector__public_id']}?tab=declarations",
                                fingerprint=_fingerprint(row["collector_id"], row["cancelled"]), score=58))
        if row["total"] >= 5 and row["rejected"] * 100 >= row["total"] * 25:
            events.append(_risk(f"reject_rate:{row['collector_id']}", "HIGH_REJECTION_RATE", "medium",
                                f"{row['collector__full_name']}: e'lonlarning {row['rejected']}/{row['total']} i rad/nizo",
                                "30 kunda rad etilgan yoki nizoli naqd e'lonlari ulushi 25% dan yuqori",
                                entity=row["collector__full_name"], link=f"/collectors/{row['collector__public_id']}?tab=declarations",
                                fingerprint=_fingerprint(row["collector_id"], row["rejected"]), score=60))

    if access.has_permission(Permission.PAYMENT_VIEW):
        from apps.reports.analytics.finance import reconciliation

        for anomaly in reconciliation(scope, access):
            if anomaly["section"] != "provider":
                continue
            events.append(_risk(f"provider:{anomaly['type']}:{anomaly['entity_public_id']}", "PROVIDER_MISMATCH", anomaly["severity"],
                                anomaly["label"], f"{anomaly.get('provider') or ''} {anomaly.get('reference') or ''}".strip() or anomaly["type"],
                                entity=anomaly["entity_type"], link=anomaly["link"], amount=anomaly["amount_tiyin"],
                                last=None, fingerprint=_fingerprint(anomaly["type"], anomaly["entity_public_id"]), score=80))
        visible = metrics.payments(scope).values("id")
        for row in (PaymentWebhookEvent.objects.filter(processing_status=WebhookProcessingStatus.DUPLICATE, payment_id__in=visible,
                                                       received_at__gte=since)
                    .values("payment_id", "payment__public_id", "provider").annotate(n=Count("id"), last=Max("received_at"), first=Min("received_at"))):
            if row["n"] >= 3:
                events.append(_risk(f"duplicate:{row['payment_id']}", "DUPLICATE_PROVIDER_EVENT", "low",
                                    f"{row['provider']}: {row['n']} ta takroriy callback", "Provayder bir hodisani qayta-qayta yubormoqda (idempotentlik ushlab qoldi)",
                                    entity=str(row["payment__public_id"])[:8], link=f"/payments/{row['payment__public_id']}",
                                    first=row["first"], last=row["last"], fingerprint=_fingerprint(row["payment_id"], row["n"] // 3), score=30))

    if access.has_permission(Permission.AUDIT_VIEW):
        week = now - timedelta(days=7)
        org_level = bool(access.roles & ORG_LEVEL_ROLES)
        audit_rows = AuditLog.objects.all()
        if not org_level:
            from apps.reports.views import _scoped_audit

            audit_rows = _scoped_audit(audit_rows, access)
        for row in (audit_rows.filter(action=AuditAction.PAYMENT_REVERSED, created_at__gte=week, actor_user_id__isnull=False)
                    .values("actor_user_id", "actor_label").annotate(n=Count("id"), first=Min("created_at"), last=Max("created_at"))):
            if row["n"] >= 3:
                events.append(_risk(f"reversals:{row['actor_user_id']}", "REPEATED_REVERSAL", "high" if row["n"] >= 6 else "medium",
                                    f"{row['actor_label']}: 7 kunda {row['n']} ta reversal", "Tez-tez to'lov bekor qilish — tekshirish tavsiya etiladi",
                                    entity=row["actor_label"], link=f"/audit?action=PAYMENT_REVERSED&search={row['actor_label']}",
                                    first=row["first"], last=row["last"], fingerprint=_fingerprint(row["actor_user_id"], row["n"]), score=70))
        day = now - timedelta(hours=24)
        # Login urinishlari tashkilot darajasidagi hodisa — faqat tashkilot rollariga.
        login_rows = AuditLog.objects.all() if org_level else AuditLog.objects.none()
        for row in (login_rows.filter(action=AuditAction.ADMIN_LOGIN_FAILED, created_at__gte=day, ip_address__isnull=False)
                    .values("ip_address").annotate(n=Count("id"), first=Min("created_at"), last=Max("created_at"))):
            if row["n"] >= 5:
                events.append(_risk(f"login_burst:{row['ip_address']}", "FAILED_LOGIN_BURST", "high" if row["n"] >= 20 else "medium",
                                    f"{row['ip_address']}: 24 soatda {row['n']} ta muvaffaqiyatsiz kirish", "Parol tanlash (brute-force) ehtimoli",
                                    entity=row["ip_address"], link="/security", first=row["first"], last=row["last"],
                                    fingerprint=_fingerprint(row["ip_address"], row["n"] // 5), score=75))

    if access.has_permission(Permission.BILLING_VIEW):
        from apps.reports.analytics.domains import debtor_rows

        for row in debtor_rows(scope, business_today(), {"sort": "oldest"}, access):
            if row["overdue_days"] < 30:
                break
            events.append(_risk(f"overdue:{row['tenant_id']}", "SELLER_HIGH_OVERDUE", "medium" if row["overdue_days"] < 60 else "high",
                                f"{row['name']}: {row['overdue_days']} kunlik qarz", f"{_money(row['outstanding_tiyin'])} · {', '.join(row['places'])}",
                                entity=row["name"], link=f"/sellers/{row['user_public_id']}?tab=debt", amount=row["outstanding_tiyin"],
                                fingerprint=_fingerprint(row["tenant_id"], row["overdue_days"] // 30), score=min(100, row["overdue_days"])))

    if access.has_permission(Permission.BILLING_VIEW):
        events.extend(_debt_spike_events(scope))
        events.extend(_rate_outlier_events(scope))

    if access.has_permission(Permission.BILLING_HEALTH_VIEW):
        for run in BillingRun.objects.filter(status=BillingRunStatus.FAILED, dry_run=False, started_at__gte=now - timedelta(days=7)):
            events.append(_risk(f"billing_run:{run.run_id}", "BILLING_RUN_FAILED", "high", f"Hisoblash muvaffaqiyatsiz: {run.billing_date}",
                                f"{run.errors_count} ta xato", entity=str(run.billing_date), link="/billing?status=FAILED",
                                first=run.started_at, last=run.started_at, fingerprint=_fingerprint(run.run_id), score=90))
    return events


ORG_LEVEL_ROLES = frozenset({"OWNER", "SUPER_ADMIN", "AUDITOR"})

#: Qarz keskin oshishi: 7 kunda yangi to'lanmagan qarz shu summadan kam bo'lmasin
#: (200 000 so'm) va avvalgi qarzdan kam bo'lmasin (ya'ni kamida ikki barobar o'sish).
DEBT_SPIKE_WINDOW_DAYS = 7
DEBT_SPIKE_MIN_TIYIN = 200_000 * 100
#: Patta summasi sektor medianasidan shuncha barobar farq qilsa — shubhali.
RATE_OUTLIER_FACTOR = 3
RATE_OUTLIER_MIN_PEERS = 4


def _debt_spike_events(scope: AdminScope) -> list[dict]:
    """
    Qarz keskin oshgan sotuvchilar.

    `outstanding_by(as_of=D)` — D gacha hisoblangan va HOZIR ochiq qolgan
    hisoblanmalar. Demak farq (bugun − 7 kun oldin) = so'nggi 7 kunda
    yig'ilgan va to'lanmagan yangi qarz. Tarixiy snapshot kerak emas.
    """
    from apps.tenants.models import Tenant

    today = business_today()
    now_rows = metrics.outstanding_by(scope, today, "tenant_id")
    before_rows = metrics.outstanding_by(scope, today - timedelta(days=DEBT_SPIKE_WINDOW_DAYS), "tenant_id")
    spikes = {}
    for tenant_id, row in now_rows.items():
        current = max(row["outstanding_tiyin"], 0)
        before = max(before_rows.get(tenant_id, {}).get("outstanding_tiyin", 0), 0)
        growth = current - before
        if growth >= DEBT_SPIKE_MIN_TIYIN and growth >= before:
            spikes[tenant_id] = (current, before, growth)
    if not spikes:
        return []
    events = []
    for tenant in Tenant.objects.filter(id__in=list(spikes)).select_related("user"):
        current, before, growth = spikes[tenant.id]
        events.append(_risk(
            f"debt_spike:{tenant.id}", "DEBT_SPIKE", "high" if before == 0 else "medium",
            f"{tenant.name}: {DEBT_SPIKE_WINDOW_DAYS} kunda qarz {_money(growth)} ga oshdi",
            f"Avval {_money(before)}, hozir {_money(current)} — to'lov to'xtagan bo'lishi mumkin",
            entity=tenant.name, link=f"/sellers/{tenant.user.public_id}?tab=debt", amount=current,
            fingerprint=_fingerprint(tenant.id, growth // DEBT_SPIKE_MIN_TIYIN), score=65 if before else 72,
        ))
    return events


def _rate_outlier_events(scope: AdminScope) -> list[dict]:
    """Faol shartnoma patta summasi sektor medianasidan keskin farq qiladi (xato kiritish belgisi)."""
    from statistics import median

    by_sector: dict[int, list] = {}
    for contract in (
        RentalContract.objects.filter(scope.sectors_q(), status=ContractStatus.ACTIVE)
        .select_related("market_place__sector", "tenant__user")
    ):
        by_sector.setdefault(contract.market_place.sector_id, []).append(contract)

    events = []
    for contracts in by_sector.values():
        if len(contracts) < RATE_OUTLIER_MIN_PEERS:
            continue
        mid = median(c.daily_rate for c in contracts)
        if mid <= 0:
            continue
        for c in contracts:
            ratio = c.daily_rate / mid
            if ratio >= RATE_OUTLIER_FACTOR or ratio <= 1 / RATE_OUTLIER_FACTOR:
                events.append(_risk(
                    f"rate_outlier:{c.id}", "RATE_OUTLIER", "medium",
                    f"{c.market_place.code}: patta {_money(c.daily_rate)} (sektor medianasi {_money(int(mid))})",
                    f"Summa medianadan {ratio:.1f} baravar farq qiladi — kiritishda xato bo'lishi mumkin",
                    entity=c.market_place.code, link=f"/contracts/{c.public_id}", amount=c.daily_rate,
                    fingerprint=_fingerprint(c.id, c.daily_rate, int(mid)), score=45,
                ))
    return events


def with_reviews(events: list[dict]) -> list[dict]:
    from apps.reports.models import RiskReview

    reviews = {r.key: r for r in RiskReview.objects.filter(key__in=[e["key"] for e in events]).select_related("reviewed_by")}
    for event in events:
        review = reviews.get(event["key"])
        # Holat o'zgargan bo'lsa (fingerprint boshqa) — qaror eskirgan, hodisa qayta ochiladi.
        if review and review.fingerprint == event["fingerprint"]:
            event["status"] = review.status
            event["review"] = {"note": review.note, "by": review.reviewed_by.full_name, "at": iso(review.reviewed_at)}
        else:
            event["status"] = "OPEN"
            event["review"] = None
    events.sort(key=lambda e: (e["status"] == "RESOLVED", SEVERITY_ORDER[e["severity"]], -e["score"]))
    return events


RISK_TYPES = {
    "COLLECTOR_BALANCE_HIGH": "Pattachi qoldig'i chegaradan yuqori",
    "COLLECTOR_BALANCE_NEGATIVE": "Pattachi qoldig'i manfiy",
    "HANDOVER_PENDING_LONG": "Topshiriq uzoq kutmoqda",
    "CASHBOX_NEGATIVE": "Kassa manfiy",
    "HIGH_REJECTION_RATE": "Ko'p rad etilgan e'lonlar",
    "PROVIDER_MISMATCH": "Provayder nomuvofiqligi",
    "DUPLICATE_PROVIDER_EVENT": "Takroriy provayder hodisasi",
    "REPEATED_REVERSAL": "Takroriy reversal",
    "FAILED_LOGIN_BURST": "Ko'p muvaffaqiyatsiz kirish",
    "SELLER_HIGH_OVERDUE": "Uzoq muddatli qarz",
    "BILLING_RUN_FAILED": "Hisoblash yugurishi xato",
    "HIGH_CANCELLATION_RATE": "Ko'p bekor qilingan naqd so'rovlar",
    "DEBT_SPIKE": "Qarz keskin oshdi",
    "RATE_OUTLIER": "Patta summasi shubhali",
}


# ================================================================ faollik
ACTIVITY_TYPES: dict[str, tuple[str, ...]] = {
    "payments": ("PAYMENT_CREATED", "PAYMENT_CONFIRMED", "PAYMENT_REVERSED", "PAYMENT_ALLOCATED", "PAYME_PAYMENT_PERFORMED",
                 "PAYME_PAYMENT_CANCELLED", "CLICK_COMPLETED", "CLICK_FAILED", "PAYMENT_CORRECTION_APPLIED"),
    "cash": ("CASH_DECLARED", "CASH_CONFIRMED", "CASH_DISPUTED", "CASH_DISPUTE_RESOLVED", "QR_SESSION_CREATED", "QR_SESSION_USED"),
    "handovers": ("HANDOVER_CREATED", "HANDOVER_CONFIRMED", "HANDOVER_DISPUTED", "HANDOVER_RESOLVED", "CASHBOX_ADJUSTED", "CASHBOX_DEPOSITED"),
    "admin": ("SELLER_CREATED", "COLLECTOR_CREATED", "CASHIER_CREATED", "USER_SUSPENDED", "USER_REACTIVATED", "ROLE_GRANTED", "ROLE_REVOKED",
              "COLLECTOR_ASSIGNED", "COLLECTOR_UNASSIGNED", "CONTRACT_ENDED", "CONTRACT_UPDATED", "STRUCTURE_CREATED", "STRUCTURE_UPDATED",
              "RENTAL_RATE_CREATED", "RENTAL_RATE_CLOSED", "BILLING_PAUSE_CREATED", "BILLING_PAUSE_ENDED", "DAILY_CHARGE_CANCELLED",
              "DAILY_CHARGE_EXEMPTED", "DAILY_CHARGE_MANUAL_CREATED", "RISK_REVIEWED", "CALENDAR_EXCEPTION_CREATED",
              "CALENDAR_EXCEPTION_REMOVED", "MANUAL_BACKUP_CREATED", "MAINTENANCE_NOTE_ADDED", "NOTIFICATION_RETRY_REQUESTED"),
    "security": ("ADMIN_LOGIN_OK", "ADMIN_LOGIN_FAILED", "ADMIN_LOGIN_LOCKED", "ADMIN_LOGOUT", "ADMIN_SESSION_REVOKED",
                 "ACCESS_DENIED_SUSPENDED", "ACCOUNT_REBIND_ATTEMPT", "TELEGRAM_UNLINKED", "MINI_APP_AUTH_FAILED"),
    "support": ("SELLER_SUPPORT_CREATED", "SELLER_SUPPORT_MESSAGE_SENT", "SUPPORT_STAFF_REPLY_SENT", "SUPPORT_TICKET_STATUS_CHANGED",
                "SUPPORT_TICKET_ASSIGNED", "SUPPORT_TICKET_PRIORITY_CHANGED", "COLLECTOR_ISSUE_CREATED", "COLLECTOR_ISSUE_RESOLVED"),
}

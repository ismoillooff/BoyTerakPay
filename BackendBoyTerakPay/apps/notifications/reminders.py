"""Idempotent Asia/Tashkent business reminders."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.cash.constants import CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.cashbox.constants import HandoverStatus
from apps.cashbox.models import CashHandover
from apps.collectors.models import CollectorAssignment
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.models import Market
from apps.notifications.constants import NotificationKind
from apps.notifications.services import notify
from apps.payments.constants import PaymentStatus
from apps.payments.models import Payment
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.tenants import seller_selectors
from apps.users.constants import UserStatus
from apps.users.models import User
from core.dates import business_today


def _money(tiyin: int) -> str:
    return f"{tiyin // 100:,}".replace(",", " ") + " so'm"


def seller_reminders(day) -> int:
    tenants_by_user: dict[int, set[int]] = defaultdict(set)
    users = {}
    contracts = RentalContract.objects.filter(status=ContractStatus.ACTIVE).select_related("tenant__user")
    for contract in contracts:
        user = contract.tenant.user
        if user.status != UserStatus.ACTIVE:
            continue
        users[user.id] = user
        tenants_by_user[user.id].add(contract.tenant_id)

    created = 0
    for user_id, tenant_ids in tenants_by_user.items():
        totals = [seller_selectors.debt_summary(tenant_id, as_of=day) for tenant_id in tenant_ids]
        today_due = sum(row["today_due_tiyin"] for row in totals)
        previous = sum(row["previous_debt_tiyin"] for row in totals)
        if today_due > 0:
            created += notify(
                recipient=users[user_id], kind=NotificationKind.CHARGE,
                title="Bugungi ijara to'lovi",
                body=f"Bugun to'lanishi kerak: {_money(today_due)}.",
                link={"screen": "charge"},
                dedupe_key=f"reminder:seller_due:{day.isoformat()}",
            ) is not None
        if previous > 0:
            created += notify(
                recipient=users[user_id], kind=NotificationKind.DEBT,
                title="Qarzdorlik eslatmasi",
                body=f"Oldingi kunlardan qarz: {_money(previous)}.",
                link={"screen": "debt"},
                dedupe_key=f"reminder:seller_debt:{day.isoformat()}",
            ) is not None
    return created


def collector_reminders(day) -> int:
    # Doira pattachining o'z qoidasi bilan (sektor + joy biriktirmalari) —
    # eslatmadagi son Mini App'dagi ro'yxat bilan bir xil bo'lsin.
    from apps.collectors.models import PlaceCollectorAssignment
    from apps.collectors.scoping import build_scope

    collector_ids = set(CollectorAssignment.objects.active().values_list("collector_id", flat=True))
    collector_ids |= set(PlaceCollectorAssignment.objects.active().values_list("collector_id", flat=True))
    users = {
        u.id: u
        for u in User.objects.filter(id__in=collector_ids, status=UserStatus.ACTIVE)
    }

    created = 0
    for user_id, user in users.items():
        scope = build_scope(user)
        unpaid = DailyCharge.objects.filter(
            market_place_id__in=scope.place_ids(),
            billing_date=day,
            status__in=DailyChargeStatus.open_statuses(),
        ).count()
        waiting_cash = CashDeclaration.objects.filter(
            collector_id=user_id,
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
        ).count()
        pending_handover = CashHandover.objects.filter(
            collector_id=user_id, status=HandoverStatus.PENDING
        ).count()
        if unpaid or waiting_cash or pending_handover:
            created += notify(
                recipient=users[user_id], kind=NotificationKind.SYSTEM,
                title="Bugungi yig'im vazifalari",
                body=(f"To'lanmagan joylar: {unpaid}. Naqd tasdiqlar: {waiting_cash}. "
                      f"Kutilayotgan topshiriqlar: {pending_handover}."),
                link={"screen": "debt"},
                dedupe_key=f"reminder:collector_daily:{day.isoformat()}",
            ) is not None
    return created


def cashier_reminders(day) -> int:
    markets_by_user: dict[int, set[int]] = defaultdict(set)
    users = {}
    assignments = RoleAssignment.objects.active().filter(role=Role.CASHIER).select_related("user")
    for assignment in assignments:
        if assignment.market_id and assignment.user.status == UserStatus.ACTIVE:
            users[assignment.user_id] = assignment.user
            markets_by_user[assignment.user_id].add(assignment.market_id)
    created = 0
    for user_id, market_ids in markets_by_user.items():
        pending = CashHandover.objects.filter(market_id__in=market_ids, status=HandoverStatus.PENDING).count()
        if pending:
            created += notify(
                recipient=users[user_id], kind=NotificationKind.CASH,
                title="Kassir tasdig'i kutilmoqda",
                body=f"Tasdiqlanishi kerak bo'lgan topshiriqlar: {pending} ta.",
                link={"screen": "cashier_handovers"},
                dedupe_key=f"reminder:cashier_handovers:{day.isoformat()}",
            ) is not None
    return created


def finance_alerts(day) -> int:
    cutoff = timezone.now() - timedelta(minutes=int(settings.PAYMENT_PENDING_ALERT_MINUTES))
    stale = Payment.objects.filter(status=PaymentStatus.PENDING, created_at__lt=cutoff)
    if not stale.exists():
        return 0
    all_market_ids = set(Market.objects.values_list("id", flat=True))
    roles = {Role.OWNER, Role.SUPER_ADMIN, Role.MARKET_ADMIN, Role.FINANCE_ADMIN}
    markets_by_user: dict[int, set[int]] = defaultdict(set)
    users = {}
    for assignment in RoleAssignment.objects.active().filter(role__in=roles).select_related("user"):
        if assignment.user.status != UserStatus.ACTIVE:
            continue
        users[assignment.user_id] = assignment.user
        if assignment.role in {Role.OWNER, Role.SUPER_ADMIN}:
            markets_by_user[assignment.user_id].update(all_market_ids)
        elif assignment.market_id:
            markets_by_user[assignment.user_id].add(assignment.market_id)
    created = 0
    for user_id, market_ids in markets_by_user.items():
        count = stale.filter(market_id__in=market_ids).count()
        if count:
            created += notify(
                recipient=users[user_id], kind=NotificationKind.SYSTEM,
                title="To'lov nazorati talab qilinadi",
                body=f"Uzoq vaqt PENDING holatida qolgan to'lovlar: {count} ta.",
                link={"screen": "reconciliation"},
                dedupe_key=f"alert:stale_payments:{day.isoformat()}",
            ) is not None
    return created


def run_all(*, day=None) -> dict[str, int]:
    day = day or business_today()
    return {
        "seller": seller_reminders(day),
        "collector": collector_reminders(day),
        "cashier": cashier_reminders(day),
        "finance": finance_alerts(day),
    }

"""
Sotuvchi 360° — admin nazorat bloki.

Bir sahifada «bu sotuvchi bilan hozir nima bo'layapti?» savoliga javob:
bugungi hisoblanma, har savdo joyining mas'ul pattachisi, to'lovlar usul
bo'yicha (naqd / QR / online / bekor qilingan) va «Naqd berdim» so'rovlari
holat bo'yicha.

QAMROV: tashkilot darajasidan past admin faqat o'z qamrovidagi ijara
profillarini ko'radi — bir odam boshqa bozorda ham ijarachi bo'lsa, o'sha
bozor raqamlari bu yerga qo'shilmaydi.
"""

from __future__ import annotations

from django.db.models import Count, Q, Sum

from apps.roles.constants import Role

ORG_LEVEL = frozenset({Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR})


def scoped_tenant_ids(user, access) -> list[int]:
    from apps.reports.scope import build_admin_scope
    from apps.tenants.models import Tenant

    tenants = Tenant.objects.filter(user=user)
    if not (access.roles & ORG_LEVEL):
        scope = build_admin_scope(access)
        tenants = tenants.filter(
            Q(market_id__in=sorted(scope.market_ids))
            | Q(contracts__market_place__sector_id__in=sorted(scope.sector_ids))
        )
    return sorted(set(tenants.values_list("id", flat=True)))


def _payment_channel(method: str, source: str) -> str:
    from apps.payments.constants import PaymentMethod, PaymentSource

    if method == PaymentMethod.CASH:
        return "cash"
    if source == PaymentSource.QR_SESSION:
        return "qr"
    return "online"


def seller_control(user, access) -> dict | None:
    from apps.billing.models import DailyCharge
    from apps.cash.constants import CashDeclarationStatus
    from apps.cash.models import CashDeclaration
    from apps.collectors.scoping import collector_for_place
    from apps.contracts.models import ContractStatus, RentalContract
    from apps.payments.constants import PaymentStatus
    from apps.payments.models import Payment
    from core.dates import business_today

    tenant_ids = scoped_tenant_ids(user, access)
    if not tenant_ids:
        return None

    today = business_today()
    contracts = list(
        RentalContract.objects.select_related("market_place__sector__market")
        .filter(tenant_id__in=tenant_ids, status=ContractStatus.ACTIVE)
        .order_by("market_place__code")
    )

    today_charges = (
        DailyCharge.objects.filter(contract__tenant_id__in=tenant_ids, billing_date=today)
        .exclude(status="CANCELLED")
        .aggregate(total=Sum("payable_amount_tiyin"), count=Count("id"))
    )

    places = []
    for contract in contracts:
        collector = collector_for_place(contract.market_place)
        places.append({
            "contract_public_id": str(contract.public_id),
            "market_place": contract.market_place.code,
            "sector": contract.market_place.sector.code,
            "market": contract.market_place.sector.market.name,
            "trade_type": contract.trade_type or None,
            "daily_rate_tiyin": contract.daily_rate,
            "collector": (
                {"public_id": str(collector.public_id), "full_name": collector.full_name}
                if collector else None
            ),
        })

    channels = {
        key: {"confirmed_count": 0, "confirmed_tiyin": 0} for key in ("cash", "qr", "online")
    }
    reversed_total = {"count": 0, "tiyin": 0}
    pending_total = {"count": 0, "tiyin": 0}
    for row in (
        Payment.objects.filter(tenant_id__in=tenant_ids)
        .values("method", "source", "status")
        .annotate(count=Count("id"), total=Sum("amount_tiyin"))
    ):
        if row["status"] == PaymentStatus.CONFIRMED:
            bucket = channels[_payment_channel(row["method"], row["source"])]
            bucket["confirmed_count"] += row["count"]
            bucket["confirmed_tiyin"] += row["total"] or 0
        elif row["status"] == PaymentStatus.REVERSED:
            reversed_total["count"] += row["count"]
            reversed_total["tiyin"] += row["total"] or 0
        elif row["status"] == PaymentStatus.PENDING:
            pending_total["count"] += row["count"]
            pending_total["tiyin"] += row["total"] or 0

    declarations = {
        status: {"count": 0, "tiyin": 0} for status in CashDeclarationStatus.values
    }
    for row in (
        CashDeclaration.objects.filter(tenant_id__in=tenant_ids)
        .values("status")
        .annotate(count=Count("id"), total=Sum("amount_tiyin"))
    ):
        declarations[row["status"]] = {"count": row["count"], "tiyin": row["total"] or 0}

    return {
        "as_of": today.isoformat(),
        "today_charge_tiyin": today_charges["total"] or 0,
        "today_charge_count": today_charges["count"] or 0,
        "places": places,
        "payments": {
            "by_channel": channels,
            "reversed": reversed_total,
            "pending": pending_total,
        },
        "cash_declarations": declarations,
    }

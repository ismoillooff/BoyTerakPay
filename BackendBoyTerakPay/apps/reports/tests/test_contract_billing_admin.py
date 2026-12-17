"""Shartnoma: tarif o'zgarishi va hisoblash pauzasi (admin panel)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.models import ContractBillingPause, RentalRate
from apps.billing.rates import get_effective_rate
from apps.billing.services import generate_charges_for_date
from core.dates import business_today

pytestmark = pytest.mark.django_db


def url(contract, tail=""):
    return f"/api/v1/admin/contracts/{contract.public_id}/{tail}"


# ---------------------------------------------------------------- tarif
def test_rate_change_keeps_base_history_without_gap(authed_client, finance_admin, contract):
    """Jadval bo'sh bo'lsa: bazaviy stavka eski davrga yoziladi — teshik yo'q."""
    start = business_today() + timedelta(days=5)
    response = authed_client(finance_admin).post(
        url(contract, "rates/"),
        {"amount_tiyin": 6_000_000, "valid_from": start.isoformat(), "reason": "Yangi tarif"},
        format="json",
    )
    assert response.status_code == 201

    periods = list(RentalRate.objects.filter(contract=contract).order_by("valid_from"))
    assert [p.amount_tiyin for p in periods] == [5_000_000, 6_000_000]
    assert periods[0].valid_to == start - timedelta(days=1)
    assert get_effective_rate(contract, start - timedelta(days=1)).amount_tiyin == 5_000_000
    assert get_effective_rate(contract, start).amount_tiyin == 6_000_000


def test_rate_change_closes_open_period(authed_client, finance_admin, contract):
    client = authed_client(finance_admin)
    first = business_today() + timedelta(days=3)
    second = business_today() + timedelta(days=10)
    client.post(url(contract, "rates/"), {"amount_tiyin": 6_000_000, "valid_from": first.isoformat(), "reason": "bir"}, format="json")
    response = client.post(url(contract, "rates/"), {"amount_tiyin": 7_000_000, "valid_from": second.isoformat(), "reason": "ikki"}, format="json")

    assert response.status_code == 201
    assert get_effective_rate(contract, second - timedelta(days=1)).amount_tiyin == 6_000_000
    assert get_effective_rate(contract, second).amount_tiyin == 7_000_000
    assert AuditLog.objects.filter(action=AuditAction.RENTAL_RATE_CLOSED).exists()


def test_rate_change_rejects_already_billed_days(authed_client, finance_admin, contract):
    """Hisoblangan kunning stavkasi o'zgarmaydi — hisoblanmada nusxa bor."""
    day = date(2026, 6, 15)
    generate_charges_for_date(day)
    response = authed_client(finance_admin).post(
        url(contract, "rates/"),
        {"amount_tiyin": 6_000_000, "valid_from": day.isoformat(), "reason": "orqaga"},
        format="json",
    )
    assert response.status_code == 400


def test_rate_change_requires_integer_tiyin(authed_client, finance_admin, contract):
    response = authed_client(finance_admin).post(
        url(contract, "rates/"),
        {"amount_tiyin": "60000.5", "valid_from": (business_today() + timedelta(days=1)).isoformat(), "reason": "x x x"},
        format="json",
    )
    assert response.status_code == 400


def test_rate_change_requires_permission(authed_client, market_admin, contract):
    """MARKET_ADMIN da billing.rate_manage yo'q."""
    response = authed_client(market_admin).post(
        url(contract, "rates/"),
        {"amount_tiyin": 6_000_000, "valid_from": (business_today() + timedelta(days=1)).isoformat(), "reason": "sabab"},
        format="json",
    )
    assert response.status_code == 403


# ---------------------------------------------------------------- pauza
def test_pause_and_resume(authed_client, market_admin, contract):
    client = authed_client(market_admin)
    start = business_today() + timedelta(days=1)
    created = client.post(
        url(contract, "pauses/"), {"start_date": start.isoformat(), "reason": "Ta'mir"}, format="json"
    )
    assert created.status_code == 201
    pause_id = created.json()["id"]

    end = start + timedelta(days=3)
    ended = client.post(url(contract, f"pauses/{pause_id}/end/"), {"end_date": end.isoformat()}, format="json")
    assert ended.status_code == 200
    assert ContractBillingPause.objects.get(pk=pause_id).end_date == end

    detail = client.get(url(contract)).json()
    assert detail["billing_pauses"][0]["id"] == pause_id
    assert AuditLog.objects.filter(action=AuditAction.BILLING_PAUSE_CREATED).exists()
    assert AuditLog.objects.filter(action=AuditAction.BILLING_PAUSE_ENDED).exists()


def test_pause_cannot_cover_billed_days(authed_client, market_admin, contract):
    day = date(2026, 6, 15)
    generate_charges_for_date(day)
    response = authed_client(market_admin).post(
        url(contract, "pauses/"), {"start_date": day.isoformat(), "reason": "orqaga"}, format="json"
    )
    assert response.status_code == 400


def test_overlapping_pause_conflicts(authed_client, market_admin, contract):
    client = authed_client(market_admin)
    start = business_today() + timedelta(days=1)
    client.post(url(contract, "pauses/"), {"start_date": start.isoformat(), "reason": "bir"}, format="json")
    response = client.post(
        url(contract, "pauses/"), {"start_date": (start + timedelta(days=2)).isoformat(), "reason": "ikki"}, format="json"
    )
    assert response.status_code == 409


def test_pause_end_cannot_go_to_past(authed_client, market_admin, contract):
    client = authed_client(market_admin)
    start = business_today() + timedelta(days=1)
    pause_id = client.post(url(contract, "pauses/"), {"start_date": start.isoformat(), "reason": "bir"}, format="json").json()["id"]
    response = client.post(
        url(contract, f"pauses/{pause_id}/end/"), {"end_date": (start - timedelta(days=5)).isoformat()}, format="json"
    )
    assert response.status_code == 400


def test_contract_outside_scope_is_404(authed_client, market_admin, contract):
    from apps.markets.models import Market, Organization
    from apps.roles.constants import Role
    from apps.roles.models import RoleAssignment
    from apps.users.constants import UserStatus
    from apps.users.models import User

    other = Market.objects.create(organization=Organization.objects.create(name="B", slug="b"), name="B", code="B")
    stranger = User.objects.create_user(phone="+998901112233", full_name="Begona", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=stranger, role=Role.MARKET_ADMIN, market=other)

    assert authed_client(stranger).get(url(contract)).status_code == 404

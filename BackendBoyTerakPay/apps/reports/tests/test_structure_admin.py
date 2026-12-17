"""Tuzilma CRUD: qamrov, audit, o'chirmaslik va shartnoma yakunlash qoidalari."""

from __future__ import annotations

from datetime import timedelta

import pytest

from apps.audit.models import AuditLog
from apps.billing.models import DailyCharge
from apps.billing.services import generate_charges_for_date
from apps.collectors.models import CollectorAssignment
from apps.contracts.models import RentalContract
from apps.markets.models import Market
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace
from apps.users.constants import UserStatus
from conftest import make_user
from core.dates import business_today

pytestmark = pytest.mark.django_db
BASE = "/api/v1/admin"
TODAY = business_today()


@pytest.fixture
def owner(organization):
    user = make_user("+998901230020", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.OWNER, organization=organization)
    return user


def test_structure_create_update_and_audit(authed_client, owner, market):
    client = authed_client(owner)
    sector = client.post(f"{BASE}/structure/sectors/", {"market_id": market.id, "name": "C sektor", "code": "c"},
                         format="json")
    assert sector.status_code == 201 and sector.json()["code"] == "C"
    place = client.post(f"{BASE}/structure/places/", {"sector_id": sector.json()["id"], "code": "c-001"},
                        format="json").json()
    assert place["code"] == "C-001"
    assert client.post(f"{BASE}/structure/places/", {"sector_id": sector.json()["id"], "code": "C-001"},
                       format="json").status_code == 409
    closed = client.patch(f"{BASE}/structure/places/{place['public_id']}/", {"status": "CLOSED"}, format="json")
    assert closed.json()["status"] == "CLOSED"
    assert client.patch(f"{BASE}/structure/places/{place['public_id']}/", {"status": "OCCUPIED"},
                        format="json").status_code == 400
    assert AuditLog.objects.filter(action="STRUCTURE_CREATED").count() == 2
    assert AuditLog.objects.filter(action="STRUCTURE_UPDATED", entity_type="MarketPlace").exists()
    overview = client.get(f"{BASE}/structure/overview/").json()
    assert overview["can_create_market"] is True
    assert {s["code"] for s in overview["markets"][0]["sectors"]} >= {"C"}


def test_cannot_deactivate_sector_with_active_contracts(authed_client, owner, contract, sector_a):
    response = authed_client(owner).patch(
        f"{BASE}/structure/sectors/{sector_a.public_id}/", {"is_active": False}, format="json"
    )
    assert response.status_code == 409
    sector_a.refresh_from_db()
    assert sector_a.is_active is True


def test_market_admin_cannot_touch_foreign_market(authed_client, market_admin, organization):
    other = Market.objects.create(organization=organization, name="Boshqa", code="ot")
    client = authed_client(market_admin)
    assert client.post(f"{BASE}/structure/sectors/", {"market_id": other.id, "name": "X", "code": "X"},
                       format="json").status_code == 404
    assert client.patch(f"{BASE}/structure/markets/{other.public_id}/", {"name": "Hack"},
                        format="json").status_code == 404
    # Bozor yaratish faqat tashkilot darajasida.
    assert client.post(f"{BASE}/structure/markets/", {"name": "Yangi", "code": "new"},
                       format="json").status_code == 403


def test_finance_admin_cannot_manage_structure(authed_client, finance_admin, market):
    assert authed_client(finance_admin).post(
        f"{BASE}/structure/sectors/", {"market_id": market.id, "name": "Z", "code": "Z"}, format="json"
    ).status_code == 403


def test_contract_end_must_match_last_billed_day(authed_client, owner, contract):
    for offset in (2, 1, 0):
        generate_charges_for_date(TODAY - timedelta(days=offset))
    client = authed_client(owner)
    url = f"{BASE}/contracts/{contract.public_id}/end/"
    code = contract.market_place.code
    assert client.post(url, {"reason": "Ko'chib ketdi", "confirmation": "WRONG"}, format="json").status_code == 400
    early = client.post(url, {"reason": "Ko'chib ketdi", "confirmation": code,
                              "end_date": (TODAY - timedelta(days=1)).isoformat()}, format="json")
    assert early.status_code == 409
    done = client.post(url, {"reason": "Ko'chib ketdi", "confirmation": code}, format="json")
    assert done.status_code == 200
    assert done.json() == {"public_id": str(contract.public_id), "status": "ENDED", "end_date": TODAY.isoformat()}
    contract.market_place.refresh_from_db()
    assert contract.market_place.status == "AVAILABLE"
    # Keyingi kun hisoblanmaydi, ammo o'tgan hisoblanmalar joyida (o'chirilmagan).
    generate_charges_for_date(TODAY + timedelta(days=1))
    assert DailyCharge.objects.filter(contract=contract).count() == 3
    detail = client.get(f"{BASE}/contracts/{contract.public_id}/").json()
    assert detail["status"] == "ENDED"
    assert detail["recent_charges"] and len(detail["recent_charges"]) == 3


def test_started_but_unbilled_contract_cannot_be_ended(authed_client, owner, contract):
    response = authed_client(owner).post(
        f"{BASE}/contracts/{contract.public_id}/end/",
        {"reason": "Test sabab", "confirmation": contract.market_place.code}, format="json",
    )
    assert response.status_code == 409
    contract.refresh_from_db()
    assert contract.status == "ACTIVE"


def test_future_unbilled_contract_is_cancelled(authed_client, owner, contract):
    RentalContract.objects.filter(pk=contract.pk).update(start_date=TODAY + timedelta(days=5))
    response = authed_client(owner).post(
        f"{BASE}/contracts/{contract.public_id}/end/",
        {"reason": "Kelmadi", "confirmation": contract.market_place.code}, format="json",
    )
    assert response.json()["status"] == "CANCELLED"


def test_rates_list_is_read_only_and_matches_billing(authed_client, finance_admin, contract):
    data = authed_client(finance_admin).get(f"{BASE}/rates/").json()
    row = data["results"][0]
    assert row["effective_today"] == {"amount_tiyin": 5_000_000, "source": "CONTRACT_BASE", "error": None}
    assert authed_client(finance_admin).post(f"{BASE}/rates/", {}, format="json").status_code == 405


def test_collector_assignment_lifecycle(authed_client, market_admin, collector, sector_b):
    client = authed_client(market_admin)
    url = f"{BASE}/collectors/{collector.public_id}/assignments/"
    assert client.post(url, {"sector_id": sector_b.id}, format="json").status_code == 201
    assert CollectorAssignment.objects.active().filter(collector=collector, sector=sector_b).exists()
    assert client.post(f"{url}revoke/", {"sector_id": sector_b.id, "reason": ""}, format="json").status_code == 400
    assert client.post(f"{url}revoke/", {"sector_id": sector_b.id, "reason": "Almashtirildi"},
                       format="json").status_code == 200
    # Yozuv o'chirilmaydi — tarix saqlanadi.
    assert CollectorAssignment.objects.filter(collector=collector, sector=sector_b, status="REVOKED").exists()
    assert AuditLog.objects.filter(action="COLLECTOR_UNASSIGNED").exists()


def test_cashier_creation(authed_client, market_admin, market):
    response = authed_client(market_admin).post(
        f"{BASE}/cashiers/", {"full_name": "Yangi Kassir", "phone": "+998901119988", "market_id": market.id},
        format="json",
    )
    assert response.status_code == 201
    assert RoleAssignment.objects.filter(role=Role.CASHIER, market=market,
                                         user__phone_normalized="+998901119988").exists()


def test_places_and_contracts_lists_are_scoped(authed_client, market_admin, contract, organization):
    other = Market.objects.create(organization=organization, name="Boshqa", code="oth")
    foreign = Sector.objects.create(market=other, name="F", code="F")
    MarketPlace.objects.create(sector=foreign, code="F-001")
    places = authed_client(market_admin).get(f"{BASE}/market-places/?page_size=100").json()["results"]
    assert "F-001" not in {p["code"] for p in places}
    contracts = authed_client(market_admin).get(f"{BASE}/contracts/").json()["results"]
    assert contracts[0]["current_debt_tiyin"] == 0

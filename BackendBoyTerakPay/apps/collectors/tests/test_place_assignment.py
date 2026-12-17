"""
Joy biriktirmasi sektordan ustun: doira, naqd e'loni yo'nalishi, admin API.

A sektor — Javlon (`collector`), B sektor — Begona (`collector_b`).
A-024 ni B pattachiga aniq biriktiramiz: u Javlon doirasidan chiqadi va
B pattachining doirasiga kiradi (sektori boshqa bo'lsa ham).
"""

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.collectors.models import PlaceCollectorAssignment
from apps.collectors.scoping import build_scope, collector_for_place, scoped_places
from apps.collectors.services_places import assign_places, unassign_place
from apps.reports.analytics.people import _portfolios
from apps.reports.scope import build_admin_scope
from apps.roles.selectors import build_access_context
from core.exceptions import ValidationError

pytestmark = pytest.mark.django_db


def _place_codes(user):
    return set(scoped_places(build_scope(user)).values_list("code", flat=True))


def test_place_assignment_overrides_sector(collector, collector_b, place_a024, other_place, market_admin):
    assert _place_codes(collector) == {"A-024", "A-025"}
    assert _place_codes(collector_b) == set()

    assign_places(collector=collector_b, places=[place_a024], actor=market_admin)

    assert _place_codes(collector) == {"A-025"}
    assert _place_codes(collector_b) == {"A-024"}
    assert collector_for_place(place_a024) == collector_b
    assert collector_for_place(other_place) == collector
    # B pattachining ko'rinadigan sektorlari ichida A ham bor (faqat joy orqali).
    assert {s["sector_code"] for s in build_scope(collector_b).describe()} == {"B", "A"}


def test_place_only_collector_is_not_empty(user_factory, place_a024, market_admin):
    newcomer = user_factory("+998900000123", "Yangi Pattachi")
    assert build_scope(newcomer).is_empty
    assign_places(collector=newcomer, places=[place_a024], actor=market_admin)
    assert not build_scope(newcomer).is_empty
    assert _place_codes(newcomer) == {"A-024"}


def test_move_requires_reason_and_keeps_history(collector, collector_b, place_a024, market_admin):
    assign_places(collector=collector, places=[place_a024], actor=market_admin)
    with pytest.raises(ValidationError):
        assign_places(collector=collector_b, places=[place_a024], actor=market_admin)

    result = assign_places(collector=collector_b, places=[place_a024], actor=market_admin, reason="Qayta taqsimlash")
    assert result["moved"] == ["A-024"]
    rows = PlaceCollectorAssignment.objects.filter(market_place=place_a024)
    assert rows.count() == 2
    assert rows.active().get().collector == collector_b
    audit = AuditLog.objects.filter(action=AuditAction.PLACE_COLLECTOR_ASSIGNED).order_by("-id").first()
    assert audit.before["collector_id"] == collector.id
    assert audit.after["collector_id"] == collector_b.id


def test_assign_is_idempotent(collector, place_a024, market_admin):
    assign_places(collector=collector, places=[place_a024], actor=market_admin)
    result = assign_places(collector=collector, places=[place_a024], actor=market_admin)
    assert result == {"assigned": [], "moved": [], "unchanged": ["A-024"]}
    assert PlaceCollectorAssignment.objects.filter(market_place=place_a024).count() == 1


def test_unassign_returns_place_to_sector(collector, collector_b, place_a024, market_admin):
    assign_places(collector=collector_b, places=[place_a024], actor=market_admin)
    unassign_place(collector=collector_b, place=place_a024, actor=market_admin, reason="Xato biriktirilgan")
    assert collector_for_place(place_a024) == collector
    assert "A-024" in _place_codes(collector)


def test_admin_portfolio_follows_place_rule(collector, collector_b, place_a024, market_admin):
    assign_places(collector=collector_b, places=[place_a024], actor=market_admin)
    portfolios = _portfolios(build_admin_scope(build_access_context(market_admin)))
    assert not portfolios[collector.id].covers(place_a024.id, place_a024.sector_id)
    assert portfolios[collector_b.id].covers(place_a024.id, place_a024.sector_id)


def test_seller_cash_declaration_goes_to_place_collector(
    seller, collector, collector_b, place_a024, market_admin, miniapp_client
):
    assign_places(collector=collector_b, places=[place_a024], actor=market_admin)
    response = miniapp_client(seller).post(
        "/api/v1/seller/cash-declarations/", {"amount_tiyin": 5_000_000}, format="json"
    )
    assert response.status_code == 201, response.content
    from apps.cash.models import CashDeclaration

    assert CashDeclaration.objects.get().collector == collector_b


# ---------------------------------------------------------------- admin API
def test_admin_list_shows_source(collector, collector_b, seller, place_a024, other_place, market_admin, authed_client):
    assign_places(collector=collector_b, places=[place_a024], actor=market_admin)
    response = authed_client(market_admin).get("/api/v1/admin/place-assignments/?occupancy=all")
    assert response.status_code == 200
    rows = {r["code"]: r for r in response.data["results"]}
    assert rows["A-024"]["source"] == "PLACE"
    assert rows["A-024"]["collector"]["full_name"] == collector_b.full_name
    assert rows["A-024"]["seller_name"] == seller.full_name
    assert rows["A-025"]["source"] == "SECTOR"

    other = authed_client(market_admin).get(
        f"/api/v1/admin/place-assignments/?occupancy=all&relation=other&collector={collector.public_id}"
    )
    assert [r["code"] for r in other.data["results"]] == ["A-024"]


def test_admin_assign_move_and_revoke(collector, collector_b, place_a024, market_admin, authed_client):
    client = authed_client(market_admin)
    url = f"/api/v1/admin/collectors/{collector_b.public_id}/places/"
    created = client.post(url, {"place_ids": [str(place_a024.public_id)]}, format="json")
    assert created.status_code == 201, created.content
    assert created.data["assigned"] == ["A-024"]

    # Boshqa pattachiga ko'chirish — sababsiz rad etiladi.
    move_url = f"/api/v1/admin/collectors/{collector.public_id}/places/"
    assert client.post(move_url, {"place_ids": [str(place_a024.public_id)]}, format="json").status_code == 400
    moved = client.post(move_url, {"place_ids": [str(place_a024.public_id)], "reason": "Almashtirildi"}, format="json")
    assert moved.data["moved"] == ["A-024"]

    listing = client.get(f"{move_url}?history=1")
    assert [r["code"] for r in listing.data["results"]] == ["A-024"]

    revoked = client.post(f"{move_url}revoke/", {"place_id": str(place_a024.public_id), "reason": "Tugadi"}, format="json")
    assert revoked.status_code == 200
    assert not PlaceCollectorAssignment.objects.active().exists()


def test_admin_assign_rejects_bad_input_and_permissions(collector, place_a024, finance_admin, market_admin, authed_client):
    url = f"/api/v1/admin/collectors/{collector.public_id}/places/"
    # FINANCE_ADMIN rol bera olmaydi → joy ham biriktira olmaydi.
    assert authed_client(finance_admin).post(url, {"place_ids": [str(place_a024.public_id)]}, format="json").status_code == 403
    client = authed_client(market_admin)
    assert client.post(url, {"place_ids": ["not-a-uuid"]}, format="json").status_code == 400
    assert client.post(url, {"place_ids": ["00000000-0000-0000-0000-000000000000"]}, format="json").status_code == 404

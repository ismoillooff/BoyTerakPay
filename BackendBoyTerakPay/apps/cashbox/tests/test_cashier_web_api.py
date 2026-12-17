"""Kassir veb-paneli (/kassir) endpointlari — admin auditoriyali token bilan."""

from datetime import timedelta

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.services import generate_charges_for_date
from apps.cash import services as cash_services
from apps.cashbox import selectors, services
from apps.cashbox.constants import CashboxEntryType, HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover, CashierDayClose
from apps.markets.models import Market
from apps.notifications.models import Notification
from apps.tenants.models import Tenant
from core.dates import business_today

pytestmark = pytest.mark.django_db
BASE = "/api/v1/cashier"
TODAY = business_today()


@pytest.fixture
def handover(seller, collector, cashier, contract, market, place_a024):
    for offset in range(2, -1, -1):
        generate_charges_for_date(TODAY - timedelta(days=offset))
    cash_services.collect_cash(
        tenant=Tenant.objects.get(user=seller), collector=collector,
        amount_tiyin=10_000_000, market_place=place_a024,
    )
    return services.create_handover(
        collector=collector, market=market, amount_tiyin=10_000_000, idempotency_key="web-fixture",
    )


@pytest.fixture
def web(authed_client, cashier):
    return authed_client(cashier)


def test_non_cashier_is_forbidden(authed_client, finance_admin, collector):
    for user in (finance_admin, collector):
        assert authed_client(user).get(f"{BASE}/dashboard/").status_code in (401, 403)
        assert authed_client(user).get(f"{BASE}/cashbox/entries/").status_code in (401, 403)


def test_accept_creates_entry_reduces_collector_balance_and_audits(web, handover, collector, market):
    before = selectors.collector_cash_balance(collector.id, market_ids=[market.id]).in_hand_tiyin
    response = web.post(f"{BASE}/handovers/{handover.public_id}/accept/", {"cashier_note": "Sanab olindi"}, format="json")
    assert response.status_code == 200, response.content
    data = response.json()
    assert data["status"] == HandoverStatus.CONFIRMED
    assert data["cashier_note"] == "Sanab olindi"
    assert data["cashbox_entry"]["amount_tiyin"] == 10_000_000
    assert [e["action"] for e in data["audit_timeline"]][-1] == AuditAction.HANDOVER_CONFIRMED
    assert CashboxEntry.objects.filter(handover=handover, entry_type=CashboxEntryType.HANDOVER).count() == 1
    assert selectors.cashbox_balance(market.id) == 10_000_000
    after = selectors.collector_cash_balance(collector.id, market_ids=[market.id]).in_hand_tiyin
    assert before - after == 10_000_000
    log = AuditLog.objects.get(action=AuditAction.HANDOVER_CONFIRMED)
    assert log.metadata["cashier_note"] == "Sanab olindi"


def test_confirmed_handover_cannot_be_accepted_again(web, handover):
    assert web.post(f"{BASE}/handovers/{handover.public_id}/accept/", {}, format="json").status_code == 200
    again = web.post(f"{BASE}/handovers/{handover.public_id}/accept/", {"cashier_note": "x"}, format="json")
    assert again.status_code == 409
    assert CashboxEntry.objects.filter(handover=handover).count() == 1
    handover.refresh_from_db()
    assert handover.cashier_note == ""  # birinchi qabul izohsiz edi — qayta yozilmadi


def test_dispute_requires_reason_and_notifies(web, handover, market_admin):
    url = f"{BASE}/handovers/{handover.public_id}/dispute/"
    assert web.post(url, {"counted_amount_tiyin": 9_000_000}, format="json").status_code == 400
    response = web.post(url, {"counted_amount_tiyin": 9_000_000, "reason": "AMOUNT_MISMATCH", "note": "1 mln kam"}, format="json")
    assert response.status_code == 200, response.content
    assert response.json()["status"] == HandoverStatus.DISPUTED
    assert AuditLog.objects.filter(action=AuditAction.HANDOVER_DISPUTED).exists()
    assert Notification.objects.filter(recipient=market_admin, title="Kassada yangi nizo").exists()
    disputes = web.get(f"{BASE}/disputes/").json()["results"]
    assert disputes[0]["difference_tiyin"] == -1_000_000
    assert disputes[0]["reason_code"] == "AMOUNT_MISMATCH"
    assert disputes[0]["reason_text"] == "1 mln kam"


def test_out_of_scope_handover_is_404(web, collector, organization):
    other_market = Market.objects.create(organization=organization, name="Boshqa bozor", code="BB")
    foreign = CashHandover.objects.create(
        reference="HX-FOREIGN", collector=collector, market=other_market,
        amount_tiyin=1_000, business_date=TODAY,
    )
    assert web.get(f"{BASE}/handovers/{foreign.public_id}/").status_code == 404
    assert web.post(f"{BASE}/handovers/{foreign.public_id}/accept/", {}, format="json").status_code == 404
    assert web.post(f"{BASE}/handovers/{foreign.public_id}/dispute/",
                    {"counted_amount_tiyin": 0, "reason": "OTHER", "note": "x"}, format="json").status_code == 404


def test_bank_deposit_cannot_exceed_balance_and_is_audited(web, handover, market):
    web.post(f"{BASE}/handovers/{handover.public_id}/accept/", {}, format="json")
    base = {"document_reference": "PKO-17", "recipient": "Xalq banki", "note": "Kunlik inkassatsiya"}
    too_much = web.post(f"{BASE}/bank-deposits/", {**base, "amount_tiyin": 10_000_001, "idempotency_key": "d1"}, format="json")
    assert too_much.status_code == 409
    ok = web.post(f"{BASE}/bank-deposits/", {**base, "amount_tiyin": 4_000_000, "idempotency_key": "d2"}, format="json")
    assert ok.status_code == 201, ok.content
    assert ok.json()["out_tiyin"] == 4_000_000
    assert ok.json()["balance_after_tiyin"] == 6_000_000
    assert selectors.cashbox_balance(market.id) == 6_000_000
    log = AuditLog.objects.get(action=AuditAction.CASHBOX_DEPOSITED)
    assert log.metadata["recipient"] == "Xalq banki"
    # float emas — butun tiyin talab qilinadi
    bad = web.post(f"{BASE}/bank-deposits/", {**base, "amount_tiyin": "12.5", "idempotency_key": "d3"}, format="json")
    assert bad.status_code == 400


def test_bank_deposit_is_web_panel_only(miniapp_client, cashier, handover):
    client = miniapp_client(cashier, telegram_user_id=701)
    response = client.post(f"{BASE}/bank-deposits/", {"amount_tiyin": 1, "document_reference": "X1",
                                                       "recipient": "Bank", "idempotency_key": "m1"}, format="json")
    assert response.status_code == 403


def test_ledger_running_balance_and_filters(web, handover, collector):
    web.post(f"{BASE}/handovers/{handover.public_id}/accept/", {}, format="json")
    web.post(f"{BASE}/bank-deposits/", {"amount_tiyin": 3_000_000, "document_reference": "PKO-1",
                                        "recipient": "Bank", "idempotency_key": "k1"}, format="json")
    rows = web.get(f"{BASE}/cashbox/entries/").json()["results"]
    assert [(r["entry_type"], r["in_tiyin"], r["out_tiyin"], r["balance_after_tiyin"]) for r in rows] == [
        ("DEPOSIT", 0, 3_000_000, 7_000_000),
        ("HANDOVER", 10_000_000, 0, 10_000_000),
    ]
    only_handover = web.get(f"{BASE}/cashbox/entries/?type=HANDOVER&collector={collector.public_id}").json()["results"]
    assert len(only_handover) == 1 and only_handover[0]["source"]["collector_name"] == collector.full_name
    assert web.get(f"{BASE}/cashbox/entries/?amount_min=5000000").json()["count"] == 1


def test_day_close_warns_on_open_and_is_immutable(web, handover):
    summary = web.get(f"{BASE}/day-close/").json()
    assert summary["summary"]["pending_count"] == 1 and summary["closed"] is None
    assert web.post(f"{BASE}/day-close/", {}, format="json").status_code == 400
    closed = web.post(f"{BASE}/day-close/", {"acknowledge_open": True, "note": "Bitta kutilmoqda"}, format="json")
    assert closed.status_code == 201, closed.content
    assert closed.json()["acknowledged_open"] is True
    assert web.post(f"{BASE}/day-close/", {"acknowledge_open": True}, format="json").status_code == 409
    assert CashierDayClose.objects.count() == 1
    assert AuditLog.objects.filter(action=AuditAction.CASHIER_DAY_CLOSED).count() == 1
    assert web.get(f"{BASE}/day-close/").json()["closed"]["note"] == "Bitta kutilmoqda"


def test_collectors_profile_and_dashboard(web, handover, cashier):
    rows = web.get(f"{BASE}/collectors/").json()["results"]
    assert rows[0]["pending_tiyin"] == 10_000_000 and rows[0]["pending_count"] == 1
    assert "phone_masked" in rows[0] and "phone" not in rows[0]
    profile = web.get(f"{BASE}/profile/").json()
    assert profile["roles"] == ["CASHIER"] and profile["markets"][0]["code"] == "BT"
    dash = web.get(f"{BASE}/dashboard/").json()
    assert dash["pending"]["count"] == 1
    assert {"deposited_today_tiyin", "recent_confirmed", "recent_disputes"} <= set(dash)


def test_existing_miniapp_confirm_contract_unchanged(miniapp_client, cashier, handover):
    client = miniapp_client(cashier, telegram_user_id=702)
    response = client.post(f"{BASE}/handovers/{handover.public_id}/confirm/", {"counted_amount_tiyin": 10_000_000})
    assert response.status_code == 200
    # takroriy `confirm/` avvalgidek idempotent (409 emas) — Mini App/Bot shunga tayanadi
    assert client.post(f"{BASE}/handovers/{handover.public_id}/confirm/", {}).status_code == 200

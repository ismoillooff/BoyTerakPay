"""Isolated real-socket HTTP proof for the complete seller→cashbox chain."""
import json
from datetime import timedelta
from urllib.request import Request, urlopen

import pytest
from django.conf import settings

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.debt import compute_debt
from apps.billing.services import generate_charges_for_date
from apps.cashbox import selectors
from apps.cashbox.models import CashboxEntry
from apps.notifications.models import Notification
from apps.tenants.models import Tenant
from apps.users.constants import TelegramLinkStatus, UserStatus
from core.dates import business_today
from core.tokens import AUDIENCE_MINIAPP, issue_token

pytestmark = pytest.mark.django_db(transaction=True)


def _token(user, telegram_id):
    user.telegram_user_id = telegram_id
    user.telegram_link_status = TelegramLinkStatus.LINKED
    user.status = UserStatus.ACTIVE
    user.save()
    return issue_token(user_id=user.id, audience=AUDIENCE_MINIAPP,
                       ttl_seconds=settings.JWT_MINIAPP_ACCESS_TTL_SECONDS)


def _http(live_server, method, path, token, body=None):
    request = Request(
        f"{live_server.url}{path}", method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        data=None if body is None else json.dumps(body).encode(),
    )
    with urlopen(request, timeout=5) as response:
        return response.status, json.loads(response.read())


def test_real_http_cash_chain(
    live_server, seller, collector, cashier, contract, market, place_a024
):
    today = business_today()
    for offset in range(2, -1, -1):
        generate_charges_for_date(today - timedelta(days=offset))
    seller_token = _token(seller, 81001)
    collector_token = _token(collector, 81002)
    cashier_token = _token(cashier, 81003)

    status, declaration = _http(live_server, "POST", "/api/v1/seller/cash-declarations/",
        seller_token, {"amount_tiyin": 10_000_000, "idempotency_key": "http-seller-cash"})
    assert status == 201
    status, confirmed = _http(live_server, "POST",
        f"/api/v1/collector/cash-confirmations/{declaration['public_id']}/confirm/", collector_token, {})
    assert status == 200 and confirmed["status"] == "COLLECTOR_CONFIRMED"
    debt_after_collection = compute_debt(Tenant.objects.get(user=seller).id).total_due_tiyin

    status, handover = _http(live_server, "POST", "/api/v1/collector/handovers/",
        collector_token, {"amount_tiyin": 10_000_000, "idempotency_key": "http-handover"})
    assert status == 201 and handover["status"] == "PENDING"
    status, pending = _http(live_server, "GET", "/api/v1/cashier/handovers/", cashier_token)
    assert status == 200 and pending["results"][0]["public_id"] == handover["public_id"]
    status, result = _http(live_server, "POST",
        f"/api/v1/cashier/handovers/{handover['public_id']}/confirm/", cashier_token,
        {"counted_amount_tiyin": 10_000_000, "idempotency_key": "http-confirm"})
    assert status == 200 and result["status"] == "CONFIRMED"

    assert CashboxEntry.objects.count() == 1
    assert selectors.cashbox_balance(market.id) == 10_000_000
    assert selectors.collector_cash_balance(collector.id, market_ids=[market.id]).in_hand_tiyin == 0
    assert compute_debt(Tenant.objects.get(user=seller).id).total_due_tiyin == debt_after_collection
    assert AuditLog.objects.filter(action=AuditAction.HANDOVER_CONFIRMED).exists()
    assert Notification.objects.filter(recipient=collector, title="Kassaga topshirildi").exists()

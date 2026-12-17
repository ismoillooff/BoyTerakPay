"""Real-socket Admin finance/operations workflow (no provider call)."""

import json
from urllib.request import Request, urlopen

import pytest

from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource
from apps.collectors import services as collector_services
from apps.payments import services as payment_services
from apps.payments.constants import PaymentSource
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.support import services as support_services
from apps.support.constants import TicketCategory
from apps.users.constants import UserStatus
from apps.users.services_admin_auth import issue_session_tokens

pytestmark = pytest.mark.django_db(transaction=True)


def _http(server, method, path, token, body=None):
    request = Request(
        f"{server.url}{path}", method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        data=None if body is None else json.dumps(body).encode(),
    )
    with urlopen(request, timeout=5) as response:
        payload = response.read()
        return response.status, json.loads(payload) if payload else None


def test_real_http_admin_payment_cash_support_issue(
    live_server, organization, user_factory, seller, collector, sector_a, place_a024
):
    owner = user_factory("+998909990001", "HTTP Owner", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=owner, role=Role.OWNER, organization=organization)
    token = issue_session_tokens(owner)["access_token"]
    tenant = seller.tenants.get()

    payment = payment_services.create_confirmed_cash_payment(
        tenant=tenant, collector=collector, market_place=place_a024,
        amount_tiyin=100_000, source=PaymentSource.COLLECTOR_CASH,
    )
    declaration = cash_services.declare_cash(
        tenant=tenant, collector=collector, declared_by=seller,
        market_place=place_a024, amount_tiyin=100_000,
        source=CashDeclarationSource.SELLER,
    )
    cash_services.reject_declaration(declaration, collector=collector, reason="NOT_RECEIVED")
    ticket = support_services.create_ticket(
        tenant=tenant, author=seller, category=TicketCategory.PAYMENT,
        subject="HTTP test", body="Yordam",
    )
    issue = collector_services.create_issue(
        collector=collector, sector=sector_a, category="OTHER", description="HTTP test",
    )

    status, listed = _http(live_server, "GET", "/api/v1/admin/payments/", token)
    assert status == 200 and listed["count"] == 1
    status, reversed_payment = _http(live_server, "POST", f"/api/v1/admin/payments/{payment.public_id}/reverse/", token, {"reason": "HTTP reversal", "confirmation": str(payment.public_id)})
    assert status == 200 and reversed_payment["status"] == "REVERSED"
    status, cash = _http(live_server, "POST", f"/api/v1/admin/cash/{declaration.public_id}/resolve/", token, {"outcome": "REJECT", "reason": "HTTP review", "confirmation": str(declaration.public_id)})
    assert status == 200 and cash["status"] == "REJECTED"
    status, _ = _http(live_server, "POST", f"/api/v1/admin/support/{ticket.public_id}/action/", token, {"action": "REPLY", "body": "Javob berildi"})
    assert status == 200
    status, resolved = _http(live_server, "POST", f"/api/v1/admin/issues/{issue.public_id}/resolve/", token, {"note": "HTTP orqali hal qilindi"})
    assert status == 200 and resolved["status"] == "RESOLVED"
    status, report = _http(live_server, "GET", "/api/v1/admin/reports/", token)
    assert status == 200 and report["payments"]["count"] == 1

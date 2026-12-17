"""Phase 4 finance/operations console contracts."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError as DjangoValidationError

from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource, CashDeclarationStatus
from apps.cashbox.models import CashboxEntry
from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.collectors import services as collector_services
from apps.collectors.models import CollectorIssue
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.models import Market, Organization
from apps.payments import services as payment_services
from apps.payments.constants import PaymentMethod, PaymentSource, PaymentStatus
from apps.payments.models import Payment
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.support import services as support_services
from apps.support.constants import TicketCategory
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(organization, user_factory):
    user = user_factory("+998901110001", "Owner", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.OWNER, organization=organization)
    return user


@pytest.fixture
def auditor(organization, user_factory):
    user = user_factory("+998901110002", "Auditor", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.AUDITOR, organization=organization)
    return user


def test_operations_lists_are_real_and_paginated(authed_client, owner):
    client = authed_client(owner)
    for path in ("qr", "cash", "handovers", "cashbox", "support", "issues"):
        response = client.get(f"/api/v1/admin/{path}/")
        assert response.status_code == 200, path
        assert {"count", "results"} <= set(response.json())


def test_operations_summary(authed_client, owner):
    body = authed_client(owner).get("/api/v1/admin/operations/summary/").json()
    assert {"stale_payments", "pending_handovers", "open_disputes", "open_support", "open_issues"} == set(body)


def test_payment_reversal_uses_service_and_is_idempotent(
    authed_client, finance_admin, seller, collector, place_a024
):
    tenant = seller.tenants.get()
    payment = payment_services.create_confirmed_cash_payment(
        tenant=tenant, collector=collector, market_place=place_a024,
        amount_tiyin=100_000, source=PaymentSource.COLLECTOR_CASH,
    )
    url = f"/api/v1/admin/payments/{payment.public_id}/reverse/"
    payload = {"reason": "Operator tekshiruvi", "confirmation": str(payment.public_id)}
    client = authed_client(finance_admin)
    assert client.post(url, payload, format="json").status_code == 200
    assert client.post(url, payload, format="json").status_code == 200
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.REVERSED


def test_auditor_can_read_but_cannot_reverse(authed_client, auditor, seller, collector, place_a024):
    payment = payment_services.create_confirmed_cash_payment(
        tenant=seller.tenants.get(), collector=collector, market_place=place_a024,
        amount_tiyin=100_000, source=PaymentSource.COLLECTOR_CASH,
    )
    client = authed_client(auditor)
    assert client.get("/api/v1/admin/payments/").status_code == 200
    assert client.post(f"/api/v1/admin/payments/{payment.public_id}/reverse/", {
        "reason": "yo'q", "confirmation": str(payment.public_id),
    }, format="json").status_code == 403


def test_cash_dispute_admin_resolution(authed_client, market_admin, seller, collector, place_a024):
    declaration = cash_services.declare_cash(
        tenant=seller.tenants.get(), collector=collector, amount_tiyin=100_000,
        declared_by=seller, source=CashDeclarationSource.SELLER, market_place=place_a024,
    )
    cash_services.reject_declaration(declaration, collector=collector, reason="NOT_RECEIVED")
    response = authed_client(market_admin).post(
        f"/api/v1/admin/cash/{declaration.public_id}/resolve/",
        {"outcome": "REJECT", "reason": "Dalillar tasdiqlamadi", "confirmation": str(declaration.public_id)}, format="json",
    )
    assert response.status_code == 200
    declaration.refresh_from_db()
    assert declaration.status == CashDeclarationStatus.REJECTED
    assert declaration.payment_id is None


def test_cashbox_adjustment_is_append_only_and_idempotent(authed_client, finance_admin, market):
    payload = {"market_id": market.id, "amount_tiyin": 125_000, "direction": "IN", "reason": "Sanash farqi", "confirmation": market.code, "idempotency_key": "adj-001"}
    client = authed_client(finance_admin)
    assert client.post("/api/v1/admin/cashbox/adjustments/", payload, format="json").status_code == 201
    assert client.post("/api/v1/admin/cashbox/adjustments/", payload, format="json").status_code == 201
    assert CashboxEntry.objects.filter(idempotency_key="adj-001").count() == 1


def test_support_reply_notifies_and_changes_status(authed_client, market_admin, seller):
    ticket = support_services.create_ticket(
        tenant=seller.tenants.get(), author=seller, category=TicketCategory.PAYMENT,
        subject="To'lov", body="Tekshirib bering",
    )
    response = authed_client(market_admin).post(
        f"/api/v1/admin/support/{ticket.public_id}/action/",
        {"action": "REPLY", "body": "Tekshirildi"}, format="json",
    )
    assert response.status_code == 200
    ticket.refresh_from_db()
    assert ticket.messages.filter(author_role="STAFF").count() == 1
    assert seller.notifications.exists()
    assert AuditLog.objects.filter(
        action=AuditAction.SUPPORT_STAFF_REPLY_SENT,
        entity_type="SupportTicket",
        entity_id=str(ticket.id),
    ).exists()


def test_issue_resolution_visible_in_source_model(authed_client, market_admin, collector, sector_a):
    issue = collector_services.create_issue(
        collector=collector, sector=sector_a, category="OTHER", description="Sinov",
    )
    response = authed_client(market_admin).post(
        f"/api/v1/admin/issues/{issue.public_id}/resolve/", {"note": "Hal qilindi"}, format="json",
    )
    assert response.status_code == 200
    assert CollectorIssue.objects.get(pk=issue.pk).status == "RESOLVED"
    assert collector.notifications.exists()


def test_issue_review_then_resolve_preserves_operator_history(
    authed_client, market_admin, collector, sector_a
):
    issue = collector_services.create_issue(
        collector=collector, sector=sector_a, category="OTHER", description="Sinov",
    )
    client = authed_client(market_admin)
    url = f"/api/v1/admin/issues/{issue.public_id}/resolve/"
    assert client.post(url, {"action": "REVIEW", "note": "Tekshirilmoqda"}, format="json").status_code == 200
    assert client.post(url, {"action": "RESOLVE", "note": "Hal qilindi"}, format="json").status_code == 200
    assert set(AuditLog.objects.filter(
        entity_type="CollectorIssue", entity_id=str(issue.id)
    ).values_list("action", flat=True)) >= {
        AuditAction.COLLECTOR_ISSUE_REVIEWED,
        AuditAction.COLLECTOR_ISSUE_RESOLVED,
    }


def test_reports_return_operational_metrics_and_csv(authed_client, owner):
    client = authed_client(owner)
    report = client.get("/api/v1/admin/reports/")
    assert report.status_code == 200
    assert {"core", "by_method", "by_provider", "by_collector", "by_market_sector", "by_day"} <= set(report.json())
    exported = client.get("/api/v1/admin/reports/export.csv")
    assert exported.status_code == 200
    assert exported["Content-Type"].startswith("text/csv")


def test_report_csv_neutralizes_spreadsheet_formula(
    authed_client, owner, seller, collector, place_a024
):
    tenant = seller.tenants.get()
    seller.full_name = "=HYPERLINK(\"https://invalid.example\")"
    seller.save(update_fields=["full_name"])
    payment_services.create_confirmed_cash_payment(
        tenant=tenant,
        collector=collector,
        market_place=place_a024,
        amount_tiyin=100_000,
        source=PaymentSource.COLLECTOR_CASH,
    )

    exported = authed_client(owner).get("/api/v1/admin/reports/export.csv")

    assert exported.status_code == 200
    assert "'=HYPERLINK" in exported.content.decode("utf-8-sig")


def test_organization_scope_blocks_foreign_payment_idor(
    authed_client, owner, user_factory
):
    foreign_org = Organization.objects.create(name="Foreign", slug="foreign")
    foreign_market = Market.objects.create(
        organization=foreign_org, name="Foreign market", code="FR"
    )
    foreign_sector = Sector.objects.create(
        market=foreign_market, name="Foreign sector", code="F"
    )
    foreign_place = MarketPlace.objects.create(sector=foreign_sector, code="F-001")
    foreign_seller = user_factory("+998901110099", "Foreign seller")
    foreign_tenant = Tenant.objects.create(user=foreign_seller, market=foreign_market)
    foreign_payment = Payment.objects.create(
        tenant=foreign_tenant, market=foreign_market, market_place=foreign_place,
        amount_tiyin=100_000, method=PaymentMethod.ONLINE, provider="CLICK",
        source=PaymentSource.SELLER_ONLINE, status=PaymentStatus.PENDING,
        business_date=date(2026, 9, 15),
    )
    client = authed_client(owner)
    assert client.get("/api/v1/admin/payments/").json()["count"] == 0
    assert client.get(
        f"/api/v1/admin/payments/{foreign_payment.public_id}/"
    ).status_code == 404
    assert client.get("/api/v1/admin/reports/").json()["payments"]["count"] == 0


def test_qr_response_never_contains_token(authed_client, owner):
    text = authed_client(owner).get("/api/v1/admin/qr/").content.decode()
    assert "token_hash" not in text


def test_contract_overlap_validation_inclusive_boundaries(contract, seller):
    contract.status = ContractStatus.ENDED
    contract.end_date = date(2026, 1, 31)
    contract.save(update_fields=["status", "end_date"])
    overlapping = RentalContract(
        tenant=seller.tenants.get(), market_place=contract.market_place,
        daily_rate=100_000, start_date=date(2026, 1, 31), end_date=date(2026, 2, 10),
        status=ContractStatus.ENDED,
    )
    with pytest.raises(DjangoValidationError):
        overlapping.full_clean()
    valid = RentalContract(
        tenant=seller.tenants.get(), market_place=contract.market_place,
        daily_rate=100_000, start_date=date(2026, 2, 1), end_date=date(2026, 2, 10),
        status=ContractStatus.ENDED,
    )
    valid.full_clean()


def test_historical_report_and_export_use_business_date(authed_client, owner, seller):
    """Receipts entered today remain visible in their actual historical day."""
    payment = payment_services.create_payment(
        tenant=seller.tenants.get(), amount_tiyin=20_000_000,
        method=PaymentMethod.CASH, source=PaymentSource.ADMIN_MANUAL,
        created_by=owner, business_date=date(2026, 10, 3),
        idempotency_key="historical-report-test",
    )
    from datetime import datetime
    from django.utils import timezone
    payment = payment_services.confirm_payment(payment, actor=owner,
        paid_at=timezone.make_aware(datetime(2026, 10, 3, 12)))
    client = authed_client(owner)
    query = {"date_from": "2026-10-03", "date_to": "2026-10-03"}
    response = client.get("/api/v1/admin/reports/", query)
    assert response.status_code == 200
    assert response.json()["confirmed"] == {"count": 1, "amount_tiyin": 20_000_000}
    exported = client.get("/api/v1/admin/reports/export.csv", query)
    assert exported.status_code == 200
    assert str(payment.public_id) in exported.content.decode()
    outside = {"date_from": "2026-10-04", "date_to": "2026-10-04"}
    assert client.get("/api/v1/admin/reports/", outside).json()["confirmed"]["count"] == 0
    assert str(payment.public_id) not in client.get("/api/v1/admin/reports/export.csv", outside).content.decode()

"""
Release gate (2026-09-23, G-M1): rad etilgan xavfli urinishlarning audit izi.

Oldin `audit.record()` chaqiruvchi tranzaksiyasida yozilardi: servis
`@transaction.atomic` ichida FAILURE audit yozib, keyin istisno ko'tarsa,
audit yozuvi ham rollback bo'lardi. Endi `audit.record_denied()` yozuvni
navbatga qo'yadi va biznes-tranzaksiya tugagach (rollbackdan keyin) yozadi.
"""

import pytest
from django.db import transaction

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource, CashDeclarationStatus
from apps.cashbox import services as cashbox_services
from apps.cashbox.constants import HandoverStatus
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.users.constants import UserStatus
from core.exceptions import ConflictError

pytestmark = pytest.mark.django_db


def _failures(entity_type: str, entity_id) -> list[AuditLog]:
    return list(
        AuditLog.objects.filter(
            entity_type=entity_type, entity_id=str(entity_id), outcome="FAILURE"
        )
    )


def _pending_handover(seller, collector, market, place, key):
    cash_services.collect_cash(
        tenant=seller.tenants.get(), collector=collector, amount_tiyin=100_000,
        market_place=place, idempotency_key=f"aud-{key}",
    )
    return cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=100_000, idempotency_key=f"aud-h{key}"
    )


# ---------------------------------------------------------------- servis darajasi
def test_foreign_collector_confirm_attempt_is_audited(seller, collector, collector_b, place_a024, contract):
    declaration = cash_services.declare_cash(
        tenant=seller.tenants.get(), collector=collector, amount_tiyin=100_000,
        declared_by=seller, source=CashDeclarationSource.SELLER,
        market_place=place_a024, idempotency_key="aud-1",
    )
    with pytest.raises(ConflictError):
        cash_services.confirm_declaration(declaration, collector=collector_b)

    rows = _failures("CashDeclaration", declaration.id)
    assert len(rows) == 1
    assert rows[0].actor_user_id == collector_b.id
    assert rows[0].metadata["reason"] == "not_assigned_collector"
    # Moliyaviy holat o'zgarmagan — faqat iz qoldi.
    declaration.refresh_from_db()
    assert declaration.status == CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION
    assert declaration.payment_id is None


def test_own_handover_confirm_attempt_is_audited(seller, collector, market, place_a024, contract):
    handover = _pending_handover(seller, collector, market, place_a024, "2")
    with pytest.raises(cashbox_services.OwnHandoverNotAllowed):
        cashbox_services.confirm_handover(handover, cashier=collector)

    rows = _failures("CashHandover", handover.id)
    assert len(rows) == 1
    assert rows[0].metadata["reason"] == "segregation_of_duties"
    assert rows[0].metadata["operation"] == "confirm"
    handover.refresh_from_db()
    assert handover.status == HandoverStatus.PENDING


def test_nested_resolve_attempt_is_audited_exactly_once(
    seller, collector, cashier, market, place_a024, contract
):
    """`resolve_handover_dispute` → ichki chegara flush qilmaydi, tashqi bitta yozadi."""
    handover = _pending_handover(seller, collector, market, place_a024, "3")
    cashbox_services.dispute_handover(
        handover, cashier=cashier, counted_amount_tiyin=50_000, note="kam chiqdi"
    )
    with pytest.raises(cashbox_services.OwnHandoverNotAllowed):
        cashbox_services.resolve_handover_dispute(
            handover, actor=collector, outcome="CONFIRM_DECLARED", reason="o'zim"
        )

    rows = [r for r in _failures("CashHandover", handover.id)
            if r.metadata.get("reason") == "segregation_of_duties"]
    assert [r.metadata["operation"] for r in rows] == ["resolve_dispute"]
    handover.refresh_from_db()
    assert handover.status == HandoverStatus.DISPUTED


# ---------------------------------------------------------------- HTTP (403)
def test_http_403_own_handover_accept_keeps_audit(
    authed_client, seller, collector, market, place_a024, contract
):
    collector.status = UserStatus.ACTIVE
    collector.save(update_fields=["status"])
    RoleAssignment.objects.create(user=collector, role=Role.CASHIER, market=market)
    handover = _pending_handover(seller, collector, market, place_a024, "4")

    response = authed_client(collector).post(
        f"/api/v1/cashier/handovers/{handover.public_id}/accept/", {}, format="json"
    )

    assert response.status_code == 403
    rows = _failures("CashHandover", handover.id)
    assert len(rows) == 1
    assert rows[0].metadata["channel"] == "admin"
    assert rows[0].request_id  # so'rov bilan bog'langan
    assert response["X-Request-ID"] == rows[0].request_id
    handover.refresh_from_db()
    assert handover.status == HandoverStatus.PENDING


# ---------------------------------------------------------------- mexanizm
def test_denied_audit_survives_business_rollback():
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            audit.record_denied(AuditAction.CASH_CONFIRMED, entity_type="Probe", entity_id=1)
            # Tranzaksiya ichida hali yozilmagan — navbatda.
            assert not AuditLog.objects.filter(entity_type="Probe").exists()
            raise RuntimeError("rollback")
    assert audit.flush_denied() == 1
    assert AuditLog.objects.filter(entity_type="Probe", outcome="FAILURE").count() == 1


def test_denied_audit_outside_transaction_is_written_immediately():
    audit.record_denied(AuditAction.CASH_CONFIRMED, entity_type="Probe", entity_id=2)
    assert AuditLog.objects.filter(entity_type="Probe", entity_id="2").count() == 1


def test_reset_drops_stale_queue():
    """Oqim qayta ishlatilganda eski so'rovning navbati keyingisiga o'tmaydi."""
    with transaction.atomic():
        audit.record_denied(AuditAction.CASH_CONFIRMED, entity_type="Probe", entity_id=3)
        audit.reset_denied()
    assert audit.flush_denied() == 0
    assert not AuditLog.objects.filter(entity_type="Probe", entity_id="3").exists()


def test_denied_audit_metadata_is_sanitized():
    audit.record_denied(
        AuditAction.CASH_CONFIRMED,
        entity_type="Probe",
        entity_id=4,
        metadata={
            "reason": "x",
            "access_token": "eyJhbGciOi.secret",
            "Authorization": "Bearer abc",
            "initData": "query_id=AAH&hash=deadbeef",
            "phone": "+998901234567",
            "nested": {"refresh_token": "r", "client_secret": "s", "note": "ok"},
            "long": "a" * 1000,
        },
    )
    meta = AuditLog.objects.get(entity_type="Probe", entity_id="4").metadata
    dumped = str(meta)
    for secret in ("eyJhbGciOi", "Bearer abc", "deadbeef", "+998901234567", "abc"):
        assert secret not in dumped
    assert meta["access_token"] == meta["Authorization"] == meta["initData"] == "[redacted]"
    assert meta["nested"] == {"refresh_token": "[redacted]", "client_secret": "[redacted]", "note": "ok"}
    assert meta["phone"] != "+998901234567" and meta["phone"].endswith("67")
    assert len(meta["long"]) == 300
    assert meta["reason"] == "x"

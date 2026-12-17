"""Pattachi o'zgarganda kutilayotgan naqd e'lonlari yangi egaga o'tadi."""

import pytest
from django.core.management import call_command

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource
from apps.cash.models import CashDeclaration
from apps.collectors.services_places import assign_places, unassign_place
from apps.notifications.models import Notification
from apps.tenants.models import Tenant
from apps.users import services_admin

pytestmark = pytest.mark.django_db


def _declare(seller, collector, place, key):
    return cash_services.declare_cash(
        tenant=Tenant.objects.get(user=seller), collector=collector, amount_tiyin=5_000_000,
        declared_by=seller, source=CashDeclarationSource.SELLER, market_place=place, idempotency_key=key,
    )


def test_place_move_reroutes_waiting_but_not_resolved(seller, collector, collector_b, place_a024, market_admin, contract):
    waiting = _declare(seller, collector, place_a024, "w1")
    confirmed = _declare(seller, collector, place_a024, "c1")
    cash_services.confirm_declaration(confirmed, collector=collector)

    assign_places(collector=collector_b, places=[place_a024], actor=market_admin)

    waiting.refresh_from_db()
    confirmed.refresh_from_db()
    assert waiting.collector == collector_b
    assert confirmed.collector == collector  # tarixiy yozuv tegilmaydi
    log = AuditLog.objects.get(action=AuditAction.CASH_DECLARATION_REROUTED)
    assert log.before["collector_id"] == collector.id and log.after["collector_id"] == collector_b.id
    assert Notification.objects.filter(recipient=collector_b, title="Sotuvchi naqd pul berganini bildirdi.").count() == 1
    # Endi yangi egasi tasdiqlay oladi, eskisi — yo'q.
    cash_services.confirm_declaration(waiting, collector=collector_b)
    waiting.refresh_from_db()
    assert waiting.status == "COLLECTOR_CONFIRMED"


def test_unassign_returns_waiting_to_sector_collector(seller, collector, collector_b, place_a024, market_admin, contract):
    assign_places(collector=collector_b, places=[place_a024], actor=market_admin)
    waiting = _declare(seller, collector_b, place_a024, "w1")
    unassign_place(collector=collector_b, place=place_a024, actor=market_admin, reason="Test tugadi")
    waiting.refresh_from_db()
    assert waiting.collector == collector


def test_sector_change_reroutes(seller, collector, collector_b, place_a024, sector_a, market_admin, contract):
    waiting = _declare(seller, collector, place_a024, "w1")
    services_admin.revoke_collector_sector(collector=collector, sector=sector_a, actor=market_admin, reason="Ishdan ketdi")
    waiting.refresh_from_db()
    assert waiting.collector == collector  # sektorda boshqa pattachi yo'q — ko'chadigan joy yo'q
    services_admin.assign_collector_sector(collector=collector_b, sector=sector_a, actor=market_admin)
    waiting.refresh_from_db()
    assert waiting.collector == collector_b


def test_bulk_reroute_sends_single_summary_and_command_dry_run(seller, collector, collector_b, place_a024, market_admin, contract, capsys):
    for i in range(5):
        _declare(seller, collector, place_a024, f"w{i}")
    from apps.collectors.models import PlaceCollectorAssignment

    # Biriktirmani servissiz yaratamiz — «osilib qolgan» holatni taqlid qilish uchun.
    PlaceCollectorAssignment.objects.create(market_place=place_a024, collector=collector_b)
    call_command("reroute_cash_declarations", "--dry-run")
    assert "DRY-RUN moved=5" in capsys.readouterr().out
    assert CashDeclaration.objects.filter(collector=collector).count() == 5

    call_command("reroute_cash_declarations", "--place", "A-024")
    assert CashDeclaration.objects.filter(collector=collector_b).count() == 5
    summary = Notification.objects.filter(recipient=collector_b, title="Sizga 5 ta naqd e'loni o'tkazildi")
    assert summary.count() == 1 and "250 000 so'm" in summary.get().body
    assert not Notification.objects.filter(recipient=collector_b, title="Sotuvchi naqd pul berganini bildirdi.").exists()

from datetime import date, timedelta

import pytest
from django.utils import timezone
from django.core.management import CommandError, call_command

from apps.billing.services import generate_charges_for_date
from apps.notifications.constants import NotificationKind, TelegramDeliveryStatus as Status
from apps.notifications.delivery import DeliveryError, SendResult, claim_next, deliver_one, process_batch
from apps.notifications.delivery import recover_stuck, send_telegram
from apps.notifications.models import Notification
from apps.notifications.reminders import run_all
from apps.notifications.services import delivery_health, notify
from apps.users.constants import TelegramLinkStatus, UserStatus
from apps.cashbox.models import CashHandover
from apps.payments import services as payment_services
from apps.payments.constants import PaymentMethod, PaymentSource

pytestmark = pytest.mark.django_db


def _link(user, telegram_id=123456):
    user.status = UserStatus.ACTIVE
    user.telegram_user_id = telegram_id
    user.telegram_link_status = TelegramLinkStatus.LINKED
    user.save(update_fields=["status", "telegram_user_id", "telegram_link_status", "updated_at"])


def test_delivery_success_uses_durable_outbox(seller):
    _link(seller)
    row = notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Sinov")

    claimed = claim_next()
    assert claimed.pk == row.pk
    assert claimed.telegram_attempt_count == 1
    assert deliver_one(claimed, sender=lambda item: SendResult(message_id=77)) == Status.SENT

    row.refresh_from_db()
    assert row.telegram_status == Status.SENT
    assert row.telegram_message_id == 77
    assert row.telegram_sent_at is not None


def test_unlinked_recipient_is_safely_skipped(seller):
    row = notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Sinov")
    assert process_batch(sender=lambda item: (_ for _ in ()).throw(
        DeliveryError("recipient_not_linked", permanent=True)
    )) == {Status.SKIPPED: 1}
    row.refresh_from_db()
    assert row.telegram_status == Status.SKIPPED


def test_rate_limit_retries_at_provider_delay(seller):
    _link(seller)
    row = notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Sinov")
    claimed = claim_next()
    before = timezone.now()
    status = deliver_one(
        claimed,
        sender=lambda item: (_ for _ in ()).throw(
            DeliveryError("telegram_rate_limited", retry_after=17)
        ),
    )
    assert status == Status.RETRYING
    row.refresh_from_db()
    assert row.telegram_available_at >= before + timedelta(seconds=17)
    assert row.telegram_error == "telegram_rate_limited"


def test_stale_backlog_is_skipped_without_calling_sender(seller, settings):
    _link(seller)
    settings.NOTIFICATION_MAX_DELIVERY_AGE_HOURS = 24
    row = notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Eski")
    Notification.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(days=2))
    claimed = claim_next()
    called = False

    def sender(item):
        nonlocal called
        called = True
        return SendResult(message_id=1)

    assert deliver_one(claimed, sender=sender) == Status.SKIPPED
    assert called is False
    row.refresh_from_db()
    assert row.telegram_error == "expired_before_delivery"


def test_max_attempts_moves_to_dead_letter(seller, settings):
    _link(seller)
    settings.NOTIFICATION_MAX_ATTEMPTS = 1
    row = notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Sinov")
    claimed = claim_next()
    assert deliver_one(
        claimed,
        sender=lambda item: (_ for _ in ()).throw(DeliveryError("telegram_network_error")),
    ) == Status.DEAD
    row.refresh_from_db()
    assert row.telegram_status == Status.DEAD


def test_health_is_aggregate_and_detects_old_pending(seller, settings):
    settings.NOTIFICATION_PENDING_ALERT_MINUTES = 1
    row = notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Sinov")
    Notification.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(minutes=2))
    health = delivery_health()
    assert health["pending"] == 1
    assert health["oldest_pending_age_seconds"] >= 120
    assert health["healthy"] is False
    assert "telegram_user_id" not in health


def test_seller_reminder_is_idempotent(seller, contract):
    day = date(2026, 6, 15)
    _link(seller)
    generate_charges_for_date(day)

    first = run_all(day=day)
    second = run_all(day=day)

    assert first["seller"] == 1
    assert second["seller"] == 0
    reminder = Notification.objects.get(recipient=seller)
    assert reminder.kind == NotificationKind.CHARGE
    assert reminder.dedupe_key == "reminder:seller_due:2026-06-15"


def test_notification_health_endpoint_is_permission_protected(
    authed_client, finance_admin, seller
):
    assert authed_client(finance_admin).get(
        "/api/v1/admin/operations/notification-health/"
    ).status_code == 200
    assert authed_client(seller).get(
        "/api/v1/admin/operations/notification-health/"
    ).status_code == 403


def test_system_health_is_detailed_but_permission_protected(
    authed_client, finance_admin, seller
):
    body = authed_client(finance_admin).get(
        "/api/v1/admin/operations/system-health/"
    ).json()
    assert set(body) >= {"database", "disk", "backup", "billing", "payments", "notifications"}
    assert "path" not in str(body).lower()
    assert authed_client(seller).get(
        "/api/v1/admin/operations/system-health/"
    ).status_code == 403


def test_sender_posts_only_backend_linked_destination(seller, monkeypatch):
    _link(seller, telegram_id=991122)
    row = notify(recipient=seller, kind=NotificationKind.SYSTEM, title="<Sinov>", body="Xabar")
    captured = {}

    class Response:
        status_code = 200
        def json(self):
            return {"ok": True, "result": {"message_id": 44}}

    def fake_post(url, *, json, timeout):
        captured.update({"url": url, "json": json, "timeout": timeout})
        return Response()

    monkeypatch.setattr("apps.notifications.delivery.httpx.post", fake_post)
    result = send_telegram(row)
    assert result.message_id == 44
    assert captured["json"]["chat_id"] == 991122
    assert "&lt;Sinov&gt;" in captured["json"]["text"]
    assert "991122" not in captured["url"]


def test_sender_honors_telegram_429(seller, monkeypatch):
    _link(seller)
    row = notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Sinov")

    class Response:
        status_code = 429
        def json(self):
            return {"ok": False, "parameters": {"retry_after": 23}}

    monkeypatch.setattr("apps.notifications.delivery.httpx.post", lambda *a, **k: Response())
    with pytest.raises(DeliveryError) as raised:
        send_telegram(row)
    assert raised.value.code == "telegram_rate_limited"
    assert raised.value.retry_after == 23


def test_recover_stuck_processing(seller, settings):
    settings.NOTIFICATION_STUCK_MINUTES = 1
    row = notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Sinov")
    Notification.objects.filter(pk=row.pk).update(
        telegram_status=Status.PROCESSING,
        telegram_processing_started_at=timezone.now() - timedelta(minutes=2),
    )
    assert recover_stuck() == 1
    row.refresh_from_db()
    assert row.telegram_status == Status.RETRYING
    assert row.telegram_error == "worker_interrupted"


def test_collector_cashier_and_finance_reminders(
    seller, collector, cashier, finance_admin, contract, market
):
    day = date(2026, 6, 15)
    for user, telegram_id in ((collector, 101), (cashier, 102), (finance_admin, 103)):
        _link(user, telegram_id)
    generate_charges_for_date(day)
    CashHandover.objects.create(
        reference="HO-RM001", collector=collector, market=market,
        amount_tiyin=100_000, business_date=day,
    )
    payment = payment_services.create_payment(
        tenant=contract.tenant,
        amount_tiyin=100_000,
        method=PaymentMethod.ONLINE,
        source=PaymentSource.SELLER_ONLINE,
        market_place=contract.market_place,
    )
    Payment = type(payment)
    Payment.objects.filter(pk=payment.pk).update(created_at=timezone.now() - timedelta(hours=2))

    totals = run_all(day=day)
    assert totals["collector"] == 1
    assert totals["cashier"] == 1
    assert totals["finance"] == 1


def test_delivery_command_fails_fast_when_disabled(settings):
    settings.NOTIFICATIONS_TELEGRAM_ENABLED = False
    with pytest.raises(CommandError, match="yoqilmagan"):
        call_command("deliver_notifications", "--once")


def test_reminder_command_is_idempotent(seller, contract, capsys):
    _link(seller)
    generate_charges_for_date(date(2026, 6, 15))
    call_command("run_reminders", "--date=2026-06-15")
    call_command("run_reminders", "--date=2026-06-15")
    assert "seller=0" in capsys.readouterr().out

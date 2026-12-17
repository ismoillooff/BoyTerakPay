"""Bildirishnomalar: dedupe, o'qish, egalik."""

import pytest

from apps.notifications import services
from apps.notifications.constants import NotificationKind
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db


def test_notify_creates_a_record(seller):
    notification = services.notify(
        recipient=seller, kind=NotificationKind.DEBT,
        title="Qarzdorlik", body="3 kunlik qarz",
        link={"screen": "debt"},
    )
    assert notification is not None
    assert notification.is_read is False
    assert services.unread_count(seller.id) == 1


def test_dedupe_key_prevents_duplicates(seller):
    """
    Scheduler qayta ishlasa yoki webhook takrorlansa ikkinchi xabar
    chiqmasligi kerak.
    """
    first = services.notify(
        recipient=seller, kind=NotificationKind.DEBT, title="Qarz",
        dedupe_key="debt:2026-08-31",
    )
    second = services.notify(
        recipient=seller, kind=NotificationKind.DEBT, title="Qarz",
        dedupe_key="debt:2026-08-31",
    )

    assert first is not None
    assert second is None
    assert Notification.objects.count() == 1


def test_empty_dedupe_key_allows_multiple(seller):
    services.notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Bir")
    services.notify(recipient=seller, kind=NotificationKind.SYSTEM, title="Ikki")
    assert Notification.objects.count() == 2


def test_mark_read_is_idempotent(seller):
    notification = services.notify(
        recipient=seller, kind=NotificationKind.SYSTEM, title="Salom"
    )
    assert services.mark_read(user_id=seller.id, public_id=notification.public_id) is True
    assert services.mark_read(user_id=seller.id, public_id=notification.public_id) is False
    assert services.unread_count(seller.id) == 0


def test_mark_all_read(seller):
    for i in range(4):
        services.notify(recipient=seller, kind=NotificationKind.SYSTEM, title=f"#{i}")

    assert services.mark_all_read(user_id=seller.id) == 4
    assert services.unread_count(seller.id) == 0


def test_cannot_mark_another_users_notification(seller, collector):
    notification = services.notify(
        recipient=collector, kind=NotificationKind.SYSTEM, title="Pattachiga"
    )
    assert services.mark_read(user_id=seller.id, public_id=notification.public_id) is False
    notification.refresh_from_db()
    assert notification.is_read is False


# ---------------------------------------------------------------- API
def test_api_lists_only_own_notifications(miniapp_client, seller, contract, collector):
    services.notify(recipient=seller, kind=NotificationKind.DEBT, title="Meniki")
    services.notify(recipient=collector, kind=NotificationKind.DEBT, title="Begona")

    body = miniapp_client(seller).get("/api/v1/seller/notifications/").json()

    assert body["count"] == 1
    assert body["results"][0]["title"] == "Meniki"
    assert body["unread_count"] == 1


def test_api_mark_read(miniapp_client, seller, contract):
    notification = services.notify(
        recipient=seller, kind=NotificationKind.SYSTEM, title="Salom"
    )
    body = miniapp_client(seller).post(
        f"/api/v1/seller/notifications/{notification.public_id}/read/", {}, format="json"
    ).json()

    assert body["changed"] is True
    assert body["unread_count"] == 0


def test_api_mark_all_read(miniapp_client, seller, contract):
    for i in range(3):
        services.notify(recipient=seller, kind=NotificationKind.SYSTEM, title=f"#{i}")

    body = miniapp_client(seller).post(
        "/api/v1/seller/notifications/read-all/", {}, format="json"
    ).json()

    assert body["marked"] == 3
    assert body["unread_count"] == 0

"""
Uchdan-uchgacha (E2E) ssenariylar — §59, §60, §61, §62.

Har bir test to'liq zanjirni haqiqiy HTTP so'rovlar orqali o'tadi:
sotuvchi/pattachi → backend → provayder callback → taqsimlash →
dashboard/bildirishnoma.

Hech qanday moslama (mock) ishlatilmaydi: provayder so'rovlari rasmiy
protokol formatida yuboriladi.
"""

from __future__ import annotations

import pytest

from apps.billing.constants import DailyChargeStatus
from apps.notifications.models import Notification
from apps.payments.constants import PaymentStatus
from apps.payments.models import Payment, PaymentAllocation
from django.utils import timezone

from apps.payments.tests.conftest import (
    click_complete_payload,
    click_prepare_payload,
    payme_account,
    payme_call,
)

pytestmark = pytest.mark.django_db


def _now_ms() -> int:
    """
    Payme `params.time` — joriy vaqt.

    O'tmishdagi qiymat 12 soatlik taymautga tushib qolardi (bu esa
    kodning to'g'ri ishlashi, lekin test ma'lumoti noto'g'ri bo'lardi).
    """
    return int(timezone.now().timestamp() * 1000)


# ================================================================= §59 Payme
def test_e2e_seller_pays_50000_with_payme(
    client, miniapp_client, seller, contract, charges, payme_settings
):
    """
    Sotuvchi A-024 · qarz 150 000 · 50 000 to'laydi · PAYME.

    Kutilgan natija: to'lov PAID, eng eski kun yopiladi, qarz 100 000 ga
    tushadi, kvitansiya (taqsimot) ko'rinadi.
    """
    seller_client = miniapp_client(seller)

    # 1. Boshlang'ich qarz — 150 000 so'm.
    debt = seller_client.get("/api/v1/seller/debt/").json()
    assert debt["summary"]["total_due_tiyin"] == 15_000_000

    # 2. Sotuvchi 50 000 so'mga Payme tanlaydi.
    created = seller_client.post(
        "/api/v1/seller/payments/create/",
        {"amount_tiyin": 5_000_000, "provider": "PAYME"},
        format="json",
    )
    assert created.status_code == 201
    body = created.json()
    payment_public_id = body["payment_id"]

    # 3. Backend PENDING yozuv yaratdi va checkout URL berdi.
    assert body["status"] == PaymentStatus.PENDING
    assert body["checkout_url"].startswith("https://test.paycom.uz/")

    payment = Payment.objects.get(public_id=payment_public_id)
    assert payment.method == "ONLINE"
    assert payment.provider == "PAYME"

    # 4. Payme tekshiradi va tranzaksiya ochadi.
    check = payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(payment),
    })
    assert check.json()["result"] == {"allow": True}

    payme_id = "e2e00000000000000000payme"[:24]
    create = payme_call(client, "CreateTransaction", {
        "id": payme_id, "time": _now_ms(), "amount": 5_000_000,
        "account": payme_account(payment),
    })
    assert create.json()["result"]["state"] == 1

    # Bu bosqichda to'lov HALI PAID EMAS.
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.PENDING
    assert not PaymentAllocation.objects.filter(payment=payment).exists()

    # 5. Payme pulni o'tkazadi — YAGONA tasdiqlash nuqtasi.
    perform = payme_call(client, "PerformTransaction", {"id": payme_id})
    assert perform.json()["result"]["state"] == 2

    # 6. To'lov PAID va 50 000 taqsimlandi (FIFO — eng eski kun).
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.CONFIRMED
    allocations = list(PaymentAllocation.objects.filter(payment=payment))
    assert len(allocations) == 1
    assert allocations[0].amount_tiyin == 5_000_000
    assert allocations[0].billing_date_snapshot == charges[0].billing_date

    charges[0].refresh_from_db()
    assert charges[0].status == DailyChargeStatus.PAID

    # 7. Dashboard yangilandi — qarz 100 000 ga tushdi.
    debt_after = seller_client.get("/api/v1/seller/debt/").json()
    assert debt_after["summary"]["total_due_tiyin"] == 10_000_000

    # 8. Kvitansiya ko'rinadi.
    receipt = seller_client.get(
        f"/api/v1/seller/payments/{payment_public_id}/"
    ).json()
    assert receipt["display_status"] == "PAID"
    assert receipt["allocated_tiyin"] == 5_000_000
    assert receipt["debt_after"] == 10_000_000

    # 9. Ochiq natija sahifasi ham AYNAN shu holatni beradi.
    public = client.get(
        f"/api/v1/payments/public/{payment_public_id}/status/"
    ).json()
    assert public["display_status"] == "PAID"


# ================================================================= §60 Click
def test_e2e_seller_pays_50000_with_click(
    client, miniapp_client, seller, contract, charges, click_settings
):
    """Sotuvchi 50 000 · CLICK · Prepare → Complete → PAID → taqsimlash."""
    seller_client = miniapp_client(seller)

    created = seller_client.post(
        "/api/v1/seller/payments/create/",
        {"amount_tiyin": 5_000_000, "provider": "CLICK"},
        format="json",
    ).json()
    payment = Payment.objects.get(public_id=created["payment_id"])
    assert created["checkout_url"].startswith("https://my.click.uz/services/pay/")

    # Prepare — moliyaviy holat O'ZGARMAYDI.
    prepare = client.post(
        "/api/v1/payments/click/prepare/",
        data=click_prepare_payload(payment),
    ).json()
    assert prepare["error"] == 0
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.PENDING

    # Complete — YAGONA tasdiqlash nuqtasi.
    complete = client.post(
        "/api/v1/payments/click/complete/",
        data=click_complete_payload(payment, prepare["merchant_prepare_id"]),
    ).json()
    assert complete["error"] == 0
    assert complete["merchant_confirm_id"] == prepare["merchant_prepare_id"]

    payment.refresh_from_db()
    assert payment.status == PaymentStatus.CONFIRMED
    assert PaymentAllocation.objects.filter(payment=payment).count() == 1

    charges[0].refresh_from_db()
    assert charges[0].status == DailyChargeStatus.PAID

    debt = seller_client.get("/api/v1/seller/debt/").json()
    assert debt["summary"]["total_due_tiyin"] == 10_000_000


# ================================================================= §61 QR
def test_e2e_collector_qr_payment(
    client, miniapp_client, seller, collector, contract, charges, payme_settings
):
    """
    Pattachi A-024 uchun 50 000 so'mlik QR yaratadi, sotuvchi Payme bilan
    to'laydi.

    Kutilgan natija: sessiya PAID, to'lov taqsimlanadi, ikkala tomonga
    bildirishnoma boradi.
    """
    from apps.qr_payments.constants import PaymentSessionStatus
    from apps.qr_payments.services import create_session

    # 1. Pattachi QR yaratadi (summani SERVER belgilaydi).
    session, token = create_session(
        collector=collector,
        tenant=contract.tenant,
        market_place=contract.market_place,
        amount_tiyin=5_000_000,
    )
    assert token, "xom token faqat yaratilganda qaytariladi"

    # 2. Sotuvchi QR ni skanerlaydi — autentifikatsiyasiz ochiladi.
    card = client.get(f"/api/v1/qr/{token}/").json()
    assert card["market_place_code"] == "A-024"
    assert card["amount_tiyin"] == 5_000_000
    assert card["is_open"] is True
    # QR kartasida ijarachi ID si yoki qarz tarixi YO'Q.
    assert "tenant_id" not in card
    assert "debt" not in card

    # 3. Payme tanlaydi — PENDING to'lov yaratiladi.
    intent = client.post(
        f"/api/v1/qr/{token}/intent/", {"provider": "PAYME"},
        content_type="application/json",
    ).json()
    assert intent["checkout_url"].startswith("https://test.paycom.uz/")

    session.refresh_from_db()
    payment = session.payment
    assert payment is not None
    assert payment.status == PaymentStatus.PENDING
    assert session.status == PaymentSessionStatus.PENDING

    # 4. Payme tranzaksiyasi.
    payme_id = "e2eqr0000000000000000000"[:24]
    payme_call(client, "CreateTransaction", {
        "id": payme_id, "time": _now_ms(), "amount": 5_000_000,
        "account": payme_account(payment),
    })
    perform = payme_call(client, "PerformTransaction", {"id": payme_id})
    assert perform.json()["result"]["state"] == 2

    # 5. To'lov PAID, sessiya yopildi, taqsimlandi.
    payment.refresh_from_db()
    session.refresh_from_db()
    assert payment.status == PaymentStatus.CONFIRMED
    assert session.status == PaymentSessionStatus.PAID
    assert PaymentAllocation.objects.filter(payment=payment).count() == 1

    charges[0].refresh_from_db()
    assert charges[0].status == DailyChargeStatus.PAID

    # 6. Sotuvchi qarzi kamaydi.
    debt = miniapp_client(seller).get("/api/v1/seller/debt/").json()
    assert debt["summary"]["total_due_tiyin"] == 10_000_000

    # 7. Ikkala tomonga bildirishnoma bordi (idempotent, dedupe_key bilan).
    assert Notification.objects.filter(recipient=collector).exists()
    assert Notification.objects.filter(recipient=seller).exists()

    # 8. QR qayta ishlatilmaydi.
    reused = client.get(f"/api/v1/qr/{token}/").json()
    assert reused["is_open"] is False


# ================================================================= §62 muvaffaqiyatsiz
def test_e2e_abandoned_checkout_stays_pending(
    client, miniapp_client, seller, contract, charges, payme_settings
):
    """
    Foydalanuvchi checkout'ni ochdi, lekin to'lovni yakunlamadi.

    Kutilgan natija: to'lov PENDING bo'lib qoladi, qarz O'ZGARMAYDI va
    frontend uni PAID qilib KO'RSATMAYDI.
    """
    seller_client = miniapp_client(seller)
    created = seller_client.post(
        "/api/v1/seller/payments/create/",
        {"amount_tiyin": 5_000_000, "provider": "PAYME"},
        format="json",
    ).json()
    payment = Payment.objects.get(public_id=created["payment_id"])

    # Payme tranzaksiya ochdi, lekin PerformTransaction KELMADI.
    payme_call(client, "CreateTransaction", {
        "id": "e2eabandoned000000000000"[:24], "time": _now_ms(),
        "amount": 5_000_000, "account": payme_account(payment),
    })

    payment.refresh_from_db()
    assert payment.status == PaymentStatus.PENDING
    assert not PaymentAllocation.objects.filter(payment=payment).exists()

    # Qarz O'ZGARMAGAN.
    debt = seller_client.get("/api/v1/seller/debt/").json()
    assert debt["summary"]["total_due_tiyin"] == 15_000_000

    # Natija sahifasi PENDING ko'rsatadi — «success» EMAS.
    public = client.get(
        f"/api/v1/payments/public/{payment.public_id}/status/"
    ).json()
    assert public["display_status"] == "PENDING"

    # Solishtirish buyrug'i uni «osilib qolgan» deb belgilaydi.
    from datetime import timedelta
    from io import StringIO

    from django.core.management import call_command
    from django.utils import timezone

    Payment.objects.filter(pk=payment.pk).update(
        created_at=timezone.now() - timedelta(hours=3)
    )
    out = StringIO()
    call_command(
        "reconcile_payments", provider="payme", as_json=True,
        no_audit=True, stdout=out,
    )
    import json as _json

    codes = [f["code"] for f in _json.loads(out.getvalue())["findings"]]
    assert "PENDING_STALE" in codes


def test_e2e_return_url_alone_never_confirms(
    client, miniapp_client, seller, contract, charges, payme_settings
):
    """
    F-9 ning eng muhim tekshiruvi.

    Foydalanuvchi return URL bilan qaytdi va frontend har qanday
    so'rov yuborishga urindi — to'lov baribir PENDING bo'lib qoladi.
    """
    seller_client = miniapp_client(seller)
    created = seller_client.post(
        "/api/v1/seller/payments/create/",
        {"amount_tiyin": 5_000_000, "provider": "PAYME"},
        format="json",
    ).json()
    public_id = created["payment_id"]

    # Frontend «to'landi» deb aytishga uringan har qanday usul:
    for method, url in (
        ("post", f"/api/v1/seller/payments/{public_id}/"),
        ("patch", f"/api/v1/seller/payments/{public_id}/"),
        ("post", f"/api/v1/payments/public/{public_id}/status/"),
    ):
        response = getattr(seller_client, method)(
            url, {"status": "CONFIRMED", "display_status": "PAID"}, format="json"
        )
        assert response.status_code in (403, 404, 405)

    payment = Payment.objects.get(public_id=public_id)
    assert payment.status == PaymentStatus.PENDING
    assert not PaymentAllocation.objects.filter(payment=payment).exists()


def test_notifications_are_idempotent_on_duplicate_callback(
    client, miniapp_client, seller, contract, charges, payme_settings
):
    """
    Takroriy callback IKKINCHI bildirishnoma yubormaydi (§32, §43).
    """
    seller_client = miniapp_client(seller)
    created = seller_client.post(
        "/api/v1/seller/payments/create/",
        {"amount_tiyin": 5_000_000, "provider": "PAYME"},
        format="json",
    ).json()
    payment = Payment.objects.get(public_id=created["payment_id"])

    payme_id = "e2edup00000000000000000"[:24]
    payme_call(client, "CreateTransaction", {
        "id": payme_id, "time": _now_ms(), "amount": 5_000_000,
        "account": payme_account(payment),
    })
    payme_call(client, "PerformTransaction", {"id": payme_id})
    payme_call(client, "PerformTransaction", {"id": payme_id})
    payme_call(client, "PerformTransaction", {"id": payme_id})

    assert Notification.objects.filter(recipient=seller).count() == 1
    assert PaymentAllocation.objects.filter(payment=payment).count() == 1
    total = sum(
        a.amount_tiyin for a in PaymentAllocation.objects.filter(payment=payment)
    )
    assert total == payment.amount_tiyin

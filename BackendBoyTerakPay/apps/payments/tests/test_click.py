"""
Click SHOP API testlari (§58).

Imzo, summa, egalik, takroriy Prepare/Complete, Prepare'siz Complete va
provayder xatosi — hammasi rasmiy xato kodlari bilan tekshiriladi.

ASOSIY TEKSHIRUV: taqsimlash FAQAT BIR MARTA bo'ladi va noto'g'ri imzo
moliyaviy holatni O'ZGARTIRMAYDI.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.billing.constants import DailyChargeStatus
from apps.payments.constants import PaymentStatus
from apps.payments.models import PaymentAllocation, ProviderTransaction
from apps.payments.providers.click import ClickError
from apps.payments.tests.conftest import (
    click_complete_payload,
    click_prepare_payload,
)

pytestmark = pytest.mark.django_db

PREPARE = "/api/v1/payments/click/prepare/"
COMPLETE = "/api/v1/payments/click/complete/"


def _post(client, url, payload):
    """Click form-urlencoded yuboradi."""
    return client.post(url, data=payload)


def _body(response) -> dict:
    assert response.status_code == 200
    return response.json()


def _prepare(client, payment, **kwargs):
    return _body(_post(client, PREPARE, click_prepare_payload(payment, **kwargs)))


# ---------------------------------------------------------------- imzo
def test_invalid_signature_is_rejected(client, click_settings, pending_payment):
    """Noto'g'ri imzo -1 beradi va HECH NARSA yaratilmaydi."""
    payload = click_prepare_payload(pending_payment)
    payload["sign_string"] = "0" * 32

    body = _body(_post(client, PREPARE, payload))
    assert body["error"] == ClickError.SIGN_CHECK_FAILED
    assert body["error_note"] == "SIGN CHECK FAILED!"
    assert not ProviderTransaction.objects.exists()
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.PENDING


def test_signature_computed_with_wrong_secret_is_rejected(
    client, click_settings, pending_payment
):
    payload = click_prepare_payload(pending_payment, secret="attacker-secret")
    body = _body(_post(client, PREPARE, payload))
    assert body["error"] == ClickError.SIGN_CHECK_FAILED


def test_secret_is_never_echoed(client, click_settings, pending_payment):
    response = _post(client, PREPARE, click_prepare_payload(pending_payment))
    assert click_settings.CLICK_SECRET_KEY not in response.content.decode()


def test_disabled_provider_endpoint_is_closed(client, settings, pending_payment):
    settings.CLICK_ENABLED = False
    body = _body(_post(client, PREPARE, click_prepare_payload(pending_payment)))
    assert body["error"] == ClickError.SIGN_CHECK_FAILED


def test_wrong_service_id_is_rejected(client, click_settings, pending_payment):
    payload = click_prepare_payload(pending_payment, service_id="99999")
    body = _body(_post(client, PREPARE, payload))
    # Imzo `service_id` ni ham qamrab oladi, shuning uchun avval imzo yiqiladi.
    assert body["error"] in (
        ClickError.SIGN_CHECK_FAILED, ClickError.ERROR_IN_REQUEST
    )
    assert not ProviderTransaction.objects.exists()


def test_wrong_service_id_with_valid_signature_is_rejected(
    client, click_settings, pending_payment
):
    """Imzo to'g'ri, lekin servis boshqa — `-8`."""
    from apps.payments.tests.conftest import CLICK_SECRET, click_sign

    payload = click_prepare_payload(pending_payment, service_id="99999")
    payload["sign_string"] = click_sign(
        payload["click_trans_id"], "99999", CLICK_SECRET,
        payload["merchant_trans_id"], payload["amount"],
        payload["action"], payload["sign_time"],
    )
    body = _body(_post(client, PREPARE, payload))
    assert body["error"] == ClickError.ERROR_IN_REQUEST


# ---------------------------------------------------------------- Prepare
def test_prepare_success_returns_merchant_prepare_id(
    client, click_settings, pending_payment
):
    body = _prepare(client, pending_payment)
    assert body["error"] == ClickError.SUCCESS
    assert body["error_note"] == "Success"
    assert body["click_trans_id"] == "900001"
    assert body["merchant_trans_id"] == str(pending_payment.public_id)

    row = ProviderTransaction.objects.get()
    assert body["merchant_prepare_id"] == row.id
    assert row.provider == "CLICK"
    assert row.amount_tiyin == 5_000_000

    # Prepare moliyaviy holatni O'ZGARTIRMAYDI.
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.PENDING
    assert pending_payment.provider == "CLICK"


def test_duplicate_prepare_returns_same_id(client, click_settings, pending_payment):
    first = _prepare(client, pending_payment)
    second = _prepare(client, pending_payment)
    assert first["merchant_prepare_id"] == second["merchant_prepare_id"]
    assert ProviderTransaction.objects.count() == 1


def test_prepare_wrong_amount(client, click_settings, pending_payment):
    body = _prepare(client, pending_payment, amount="40000.00")
    assert body["error"] == ClickError.INCORRECT_AMOUNT
    assert body["error_note"] == "Incorrect parameter amount"
    assert not ProviderTransaction.objects.exists()


def test_prepare_unknown_merchant_trans_id(client, click_settings, pending_payment):
    from apps.payments.tests.conftest import CLICK_SECRET, CLICK_SERVICE_ID, click_sign

    unknown = "11111111-1111-1111-1111-111111111111"
    payload = click_prepare_payload(pending_payment)
    payload["merchant_trans_id"] = unknown
    payload["sign_string"] = click_sign(
        payload["click_trans_id"], CLICK_SERVICE_ID, CLICK_SECRET, unknown,
        payload["amount"], payload["action"], payload["sign_time"],
    )
    body = _body(_post(client, PREPARE, payload))
    assert body["error"] == ClickError.USER_NOT_FOUND
    assert body["error_note"] == "User does not exist"


def test_prepare_wrong_action(client, click_settings, pending_payment):
    """Prepare endpointiga action=1 kelsa `-3`."""
    from apps.payments.tests.conftest import CLICK_SECRET, CLICK_SERVICE_ID, click_sign

    payload = click_prepare_payload(pending_payment)
    payload["action"] = "1"
    payload["sign_string"] = click_sign(
        payload["click_trans_id"], CLICK_SERVICE_ID, CLICK_SECRET,
        payload["merchant_trans_id"], payload["amount"], "1", payload["sign_time"],
    )
    body = _body(_post(client, PREPARE, payload))
    assert body["error"] == ClickError.ACTION_NOT_FOUND


def test_prepare_with_provider_error_cancels_payment(
    client, click_settings, pending_payment
):
    """So'rovda `error < 0` — to'lov bekor qilinadi, javob `-9` (rasmiy qoida)."""
    body = _prepare(client, pending_payment, error="-5")
    assert body["error"] == ClickError.TRANSACTION_CANCELLED
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.FAILED


def test_prepare_rejects_expired_payment(client, click_settings, pending_payment):
    pending_payment.checkout_expires_at = timezone.now() - timedelta(minutes=1)
    pending_payment.save(update_fields=["checkout_expires_at"])
    body = _prepare(client, pending_payment)
    assert body["error"] == ClickError.USER_NOT_FOUND


def test_prepare_rejects_already_paid(client, click_settings, pending_payment, charges):
    from apps.payments import services

    services.confirm_payment(pending_payment)
    body = _prepare(client, pending_payment)
    assert body["error"] == ClickError.ALREADY_PAID


# ---------------------------------------------------------------- Complete
def test_complete_success_confirms_and_allocates(
    client, click_settings, pending_payment, charges
):
    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]
    body = _body(_post(
        client, COMPLETE, click_complete_payload(pending_payment, prepare_id)
    ))

    assert body["error"] == ClickError.SUCCESS
    assert body["merchant_confirm_id"] == prepare_id

    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.CONFIRMED
    assert pending_payment.paid_at is not None

    allocations = list(PaymentAllocation.objects.filter(payment=pending_payment))
    assert len(allocations) == 1
    assert allocations[0].amount_tiyin == 5_000_000
    # FIFO — eng eski kun.
    assert allocations[0].billing_date_snapshot == charges[0].billing_date
    charges[0].refresh_from_db()
    assert charges[0].status == DailyChargeStatus.PAID


def test_duplicate_complete_returns_already_paid_and_allocates_once(
    client, click_settings, pending_payment, charges
):
    """Takroriy Complete → `-4`, IKKINCHI taqsimlash YO'Q (F-8)."""
    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]
    payload = click_complete_payload(pending_payment, prepare_id)

    first = _body(_post(client, COMPLETE, payload))
    second = _body(_post(client, COMPLETE, payload))

    assert first["error"] == ClickError.SUCCESS
    assert second["error"] == ClickError.ALREADY_PAID
    assert second["error_note"] == "Already paid"
    assert PaymentAllocation.objects.filter(payment=pending_payment).count() == 1


def test_complete_without_prepare(client, click_settings, pending_payment):
    body = _body(_post(
        client, COMPLETE, click_complete_payload(pending_payment, 999_999)
    ))
    assert body["error"] == ClickError.TRANSACTION_NOT_FOUND
    assert body["error_note"] == "Transaction does not exist"
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.PENDING


def test_complete_wrong_amount(client, click_settings, pending_payment, charges):
    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]
    body = _body(_post(
        client, COMPLETE,
        click_complete_payload(pending_payment, prepare_id, amount="10000.00"),
    ))
    assert body["error"] == ClickError.INCORRECT_AMOUNT
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.PENDING


def test_complete_with_foreign_click_trans_id(client, click_settings, pending_payment):
    """`merchant_prepare_id` boshqa Click to'loviga tegishli bo'lsa `-6`."""
    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]
    body = _body(_post(
        client, COMPLETE,
        click_complete_payload(pending_payment, prepare_id, click_trans_id="900999"),
    ))
    assert body["error"] == ClickError.TRANSACTION_NOT_FOUND


def test_complete_with_provider_error_cancels(
    client, click_settings, pending_payment, charges
):
    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]
    body = _body(_post(
        client, COMPLETE,
        click_complete_payload(pending_payment, prepare_id, error="-31"),
    ))
    assert body["error"] == ClickError.TRANSACTION_CANCELLED
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.FAILED
    assert not PaymentAllocation.objects.filter(payment=pending_payment).exists()


def test_complete_allocation_failure_rolls_back_provider_and_payment(
    client, click_settings, pending_payment, monkeypatch
):
    """DB/yadro xatosida Click'ka yolg'on success qaytarilmaydi."""
    from apps.payments.providers import click as click_module

    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]

    def fail_confirmation(*args, **kwargs):
        raise RuntimeError("forced allocation failure")

    monkeypatch.setattr(
        click_module.payment_services, "confirm_payment", fail_confirmation
    )
    body = _body(_post(
        client, COMPLETE, click_complete_payload(pending_payment, prepare_id)
    ))
    assert body["error"] == ClickError.FAILED_TO_UPDATE
    pending_payment.refresh_from_db()
    row = ProviderTransaction.objects.get(pk=prepare_id)
    assert pending_payment.status == PaymentStatus.PENDING
    assert row.status == "CREATED"
    assert not PaymentAllocation.objects.filter(payment=pending_payment).exists()


def test_complete_cancel_failure_rolls_back_both_states(
    client, click_settings, pending_payment, monkeypatch
):
    from apps.payments.providers import click as click_module

    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]

    def fail_payment(*args, **kwargs):
        raise RuntimeError("forced payment failure")

    monkeypatch.setattr(click_module.payment_services, "fail_payment", fail_payment)
    body = _body(_post(
        client, COMPLETE,
        click_complete_payload(pending_payment, prepare_id, error="-31"),
    ))
    assert body["error"] == ClickError.FAILED_TO_UPDATE
    pending_payment.refresh_from_db()
    row = ProviderTransaction.objects.get(pk=prepare_id)
    assert pending_payment.status == PaymentStatus.PENDING
    assert row.status == "CREATED"


def test_complete_after_cancel_returns_cancelled(
    client, click_settings, pending_payment, charges
):
    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]
    _post(client, COMPLETE,
          click_complete_payload(pending_payment, prepare_id, error="-31"))
    body = _body(_post(
        client, COMPLETE, click_complete_payload(pending_payment, prepare_id)
    ))
    assert body["error"] == ClickError.TRANSACTION_CANCELLED


def test_complete_wrong_action(client, click_settings, pending_payment):
    from apps.payments.tests.conftest import CLICK_SECRET, CLICK_SERVICE_ID, click_sign

    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]
    payload = click_complete_payload(pending_payment, prepare_id)
    payload["action"] = "0"
    # action=0 bo'lgani uchun imzo PREPARE formulasi bilan hisoblanadi —
    # shunda imzo o'tadi va rad javobi aynan action bo'yicha bo'ladi.
    payload["sign_string"] = click_sign(
        payload["click_trans_id"], CLICK_SERVICE_ID, CLICK_SECRET,
        payload["merchant_trans_id"], payload["amount"], "0", payload["sign_time"],
    )
    body = _body(_post(client, COMPLETE, payload))
    assert body["error"] == ClickError.ACTION_NOT_FOUND


# ---------------------------------------------------------------- summa
def test_amount_conversion_uses_decimal_not_float():
    """Tiyin ↔ so'm konvertatsiyasi FAQAT Decimal (§29)."""
    from apps.payments.providers.click import ClickAdapter

    assert ClickAdapter.tiyin_to_soum(5_000_000) == "50000.00"
    assert ClickAdapter.tiyin_to_soum(5_000_055) == "50000.55"
    assert ClickAdapter.soum_to_tiyin("50000.00") == 5_000_000
    assert ClickAdapter.soum_to_tiyin("50000") == 5_000_000
    assert ClickAdapter.soum_to_tiyin("50000.55") == 5_000_055
    # Float yaxlitlash siljishi bo'lmasligi kerak.
    assert ClickAdapter.soum_to_tiyin("0.07") == 7
    assert ClickAdapter.soum_to_tiyin("1234567.89") == 123_456_789


@pytest.mark.parametrize("amount", ["NaN", "Infinity", "-1", "0", ""])
def test_malformed_non_positive_amount_is_protocol_error(
    client, click_settings, pending_payment, amount
):
    body = _prepare(client, pending_payment, amount=amount)
    assert body["error"] == ClickError.INCORRECT_AMOUNT
    assert not ProviderTransaction.objects.exists()


def test_unexpected_click_fields_are_ignored(
    client, click_settings, pending_payment
):
    payload = click_prepare_payload(pending_payment)
    payload["unexpected"] = "safe-to-ignore"
    body = _body(_post(client, PREPARE, payload))
    assert body["error"] == ClickError.SUCCESS


def test_amount_accepts_integer_soum_format(client, click_settings, pending_payment, charges):
    """Click `50000` deb yuborsa ham qabul qilinadi."""
    prepare_id = _prepare(client, pending_payment, amount="50000")["merchant_prepare_id"]
    body = _body(_post(
        client, COMPLETE,
        click_complete_payload(pending_payment, prepare_id, amount="50000"),
    ))
    assert body["error"] == ClickError.SUCCESS


# ---------------------------------------------------------------- checkout
def test_checkout_url_uses_official_parameters(click_settings, pending_payment):
    from urllib.parse import parse_qs, urlparse

    from apps.payments.providers.click import ClickAdapter

    intent = ClickAdapter().create_intent(payment=pending_payment)
    parsed = urlparse(intent.checkout_url)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == (
        "https://my.click.uz/services/pay/"
    )
    params = parse_qs(parsed.query)
    assert params["service_id"] == [click_settings.CLICK_SERVICE_ID]
    assert params["merchant_id"] == [click_settings.CLICK_MERCHANT_ID]
    assert params["amount"] == ["50000.00"]          # SO'MDA, N.NN
    assert params["transaction_param"] == [str(pending_payment.public_id)]
    # Sir yoki undan hosil bo'lgan imzo URL'da BO'LMASLIGI kerak.
    assert click_settings.CLICK_SECRET_KEY not in intent.checkout_url


# ---------------------------------------------------------------- kuzatuv
def test_webhook_events_are_recorded(client, click_settings, pending_payment, charges):
    from apps.payments.constants import WebhookProcessingStatus
    from apps.payments.models import PaymentWebhookEvent

    prepare_id = _prepare(client, pending_payment)["merchant_prepare_id"]
    _post(client, COMPLETE, click_complete_payload(pending_payment, prepare_id))

    events = list(PaymentWebhookEvent.objects.order_by("received_at"))
    assert [e.operation for e in events] == ["prepare", "complete"]
    assert all(e.provider == "CLICK" for e in events)
    assert all(e.processing_status == WebhookProcessingStatus.ACCEPTED for e in events)
    assert all(len(e.request_hash) == 64 for e in events)


def test_signature_failure_is_recorded_as_rejected(
    client, click_settings, pending_payment
):
    from apps.payments.constants import WebhookProcessingStatus
    from apps.payments.models import PaymentWebhookEvent

    payload = click_prepare_payload(pending_payment)
    payload["sign_string"] = "0" * 32
    _post(client, PREPARE, payload)

    event = PaymentWebhookEvent.objects.get()
    assert event.processing_status == WebhookProcessingStatus.REJECTED
    assert event.response_code == ClickError.SIGN_CHECK_FAILED

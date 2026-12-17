"""
Payme Merchant API testlari (§57).

Ssenariylar rasmiy песочница talablariga mos: noto'g'ri avtorizatsiya,
noto'g'ri summa, mavjud bo'lmagan account, holat ruxsat bermagan amal,
takroriy chaqiruvlar va tasdiqlangan tranzaksiyani bekor qilish.

ASOSIY TEKSHIRUV: taqsimlash FAQAT BIR MARTA bo'ladi.
"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.billing.constants import DailyChargeStatus
from apps.payments.constants import PaymentStatus
from apps.payments.models import Payment, PaymentAllocation, ProviderTransaction
from apps.payments.providers.payme import PaymeErrorCode, PaymeState
from apps.payments.tests.conftest import payme_account, payme_call

pytestmark = pytest.mark.django_db

URL = "/api/v1/payments/payme/"


def _now_ms() -> int:
    return int(timezone.now().timestamp() * 1000)


def _error(response) -> int:
    return response.json()["error"]["code"]


def _result(response) -> dict:
    body = response.json()
    assert "error" not in body, body
    return body["result"]


# ---------------------------------------------------------------- auth
def test_invalid_basic_auth_returns_insufficient_privilege(
    client, payme_settings, pending_payment
):
    """Noto'g'ri kalit -32504 beradi va HTTP status 200 bo'lib qoladi."""
    response = payme_call(
        client, "CheckPerformTransaction",
        {"amount": 5_000_000, "account": payme_account(pending_payment)},
        key="wrong-key",
    )
    assert response.status_code == 200
    assert _error(response) == PaymeErrorCode.INSUFFICIENT_PRIVILEGE


def test_missing_authorization_header_is_rejected(client, payme_settings, pending_payment):
    response = client.post(
        URL,
        data=json.dumps({
            "method": "CheckPerformTransaction",
            "params": {"amount": 5_000_000, "account": payme_account(pending_payment)},
            "id": 1,
        }),
        content_type="application/json",
    )
    assert response.status_code == 200
    assert _error(response) == PaymeErrorCode.INSUFFICIENT_PRIVILEGE


def test_wrong_login_is_rejected(client, payme_settings, pending_payment):
    response = payme_call(
        client, "CheckPerformTransaction",
        {"amount": 5_000_000, "account": payme_account(pending_payment)},
        login="Attacker",
    )
    assert _error(response) == PaymeErrorCode.INSUFFICIENT_PRIVILEGE


@pytest.mark.parametrize(
    "authorization",
    ["Bearer token", "Basic !!!not-base64!!!", "Basic bm9jb2xvbg=="],
)
def test_malformed_authorization_is_rejected(
    client, payme_settings, pending_payment, authorization
):
    response = client.post(
        URL,
        data=json.dumps({
            "method": "CheckPerformTransaction",
            "params": {
                "amount": 5_000_000,
                "account": payme_account(pending_payment),
            },
            "id": 17,
        }),
        content_type="application/json",
        HTTP_AUTHORIZATION=authorization,
    )
    assert response.status_code == 200
    assert _error(response) == PaymeErrorCode.INSUFFICIENT_PRIVILEGE
    assert response.json()["id"] == 17


def test_disabled_provider_endpoint_is_closed(client, settings, pending_payment):
    """PAYME_ENABLED=false bo'lsa endpoint auth xatosidek ko'rinadi."""
    settings.PAYME_ENABLED = False
    response = payme_call(
        client, "CheckPerformTransaction",
        {"amount": 5_000_000, "account": payme_account(pending_payment)},
    )
    assert _error(response) == PaymeErrorCode.INSUFFICIENT_PRIVILEGE


def test_secret_is_never_echoed(client, payme_settings, pending_payment):
    response = payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    })
    assert payme_settings.PAYME_TEST_KEY not in response.content.decode()


# ---------------------------------------------------------------- CheckPerform
def test_check_perform_allows_valid_payment(client, payme_settings, pending_payment):
    response = payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    })
    assert _result(response) == {"allow": True}


def test_check_perform_wrong_account_returns_account_error(client, payme_settings):
    response = payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000,
        "account": {"payment_id": "00000000-0000-0000-0000-000000000000"},
    })
    assert _error(response) == PaymeErrorCode.ACCOUNT_NOT_FOUND
    assert response.json()["error"]["data"] == "payment_id"
    # Lokalizatsiya majburiy — uchala til ham bo'lishi kerak.
    assert set(response.json()["error"]["message"]) == {"uz", "ru", "en"}


def test_check_perform_malformed_account_returns_account_error(client, payme_settings):
    response = payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": {"payment_id": "not-a-uuid"},
    })
    assert _error(response) == PaymeErrorCode.ACCOUNT_NOT_FOUND


def test_check_perform_wrong_amount_returns_invalid_amount(
    client, payme_settings, pending_payment
):
    response = payme_call(client, "CheckPerformTransaction", {
        "amount": 4_000_000, "account": payme_account(pending_payment),
    })
    assert _error(response) == PaymeErrorCode.INVALID_AMOUNT


def test_check_perform_rejects_expired_payment(client, payme_settings, pending_payment):
    pending_payment.checkout_expires_at = timezone.now() - timedelta(minutes=1)
    pending_payment.save(update_fields=["checkout_expires_at"])
    response = payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    })
    assert _error(response) == PaymeErrorCode.ACCOUNT_EXPIRED


def test_check_perform_rejects_already_paid(
    client, payme_settings, pending_payment, charges
):
    from apps.payments import services

    services.confirm_payment(pending_payment)
    response = payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    })
    assert _error(response) == PaymeErrorCode.ACCOUNT_NOT_PAYABLE


def test_account_state_errors_stay_in_official_range(
    client, payme_settings, pending_payment, charges
):
    """
    HISOB holati xatolari HAR DOIM -31099 … -31050 oralig'ida.

    Rasmiy talab; `-31008` faqat TRANZAKSIYA holati uchun. Песочница
    «Состояние счета "Заблокирован"» testi aynan shu chegarani tekshiradi
    va oraliqdan chiqqan kodni yiqilish deb belgilaydi.
    """
    from apps.payments import services

    # 1) allaqachon to'langan
    services.confirm_payment(pending_payment)
    paid = _error(payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    }))

    # 2) muddati tugagan
    expired_payment = services.create_payment(
        tenant=pending_payment.tenant,
        amount_tiyin=5_000_000,
        method=pending_payment.method,
        source=pending_payment.source,
        market_place=pending_payment.market_place,
    )
    expired_payment.checkout_expires_at = timezone.now() - timedelta(minutes=1)
    expired_payment.save(update_fields=["checkout_expires_at"])
    expired = _error(payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(expired_payment),
    }))

    # 3) umuman mavjud emas
    missing = _error(payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000,
        "account": {"payment_id": "11111111-2222-3333-4444-555555555555"},
    }))

    for code in (paid, expired, missing):
        assert -31099 <= code <= -31050, f"{code} rasmiy oraliqdan tashqarida"
        assert code != PaymeErrorCode.OPERATION_NOT_ALLOWED


# ---------------------------------------------------------------- Create
def test_create_transaction_success(client, payme_settings, pending_payment):
    response = payme_call(client, "CreateTransaction", {
        "id": "aaaaaaaaaaaaaaaaaaaaaaaa",
        "time": _now_ms(),
        "amount": 5_000_000,
        "account": payme_account(pending_payment),
    })
    result = _result(response)
    assert result["state"] == PaymeState.CREATED
    assert result["transaction"]
    row = ProviderTransaction.objects.get(provider_event_id="aaaaaaaaaaaaaaaaaaaaaaaa")
    assert row.payment_id == pending_payment.id
    pending_payment.refresh_from_db()
    assert pending_payment.provider == "PAYME"
    assert pending_payment.status == PaymentStatus.PENDING


def test_duplicate_create_transaction_is_idempotent(
    client, payme_settings, pending_payment
):
    """Bir xil `id` ikki marta — BITTA yozuv, o'sha javob (§17)."""
    params = {
        "id": "bbbbbbbbbbbbbbbbbbbbbbbb",
        "time": _now_ms(),
        "amount": 5_000_000,
        "account": payme_account(pending_payment),
    }
    first = _result(payme_call(client, "CreateTransaction", params))
    second = _result(payme_call(client, "CreateTransaction", params))
    assert first == second
    assert ProviderTransaction.objects.filter(
        provider_event_id="bbbbbbbbbbbbbbbbbbbbbbbb"
    ).count() == 1


def test_second_transaction_for_same_payment_is_rejected(
    client, payme_settings, pending_payment
):
    base = {"time": _now_ms(), "amount": 5_000_000,
            "account": payme_account(pending_payment)}
    payme_call(client, "CreateTransaction", {**base, "id": "c" * 24})
    response = payme_call(client, "CreateTransaction", {**base, "id": "d" * 24})
    # Rasmiy talab: hisobda tugallanmagan tranzaksiya bo'lsa xato `account`
    # oralig'ida (-31099 … -31050) bo'ladi, `-31008` emas — песочница
    # «Состояние счета: В ожидании оплаты» testi shuni tekshiradi.
    assert _error(response) == PaymeErrorCode.ACCOUNT_BUSY
    assert -31099 <= _error(response) <= -31050


def test_create_transaction_wrong_amount(client, payme_settings, pending_payment):
    response = payme_call(client, "CreateTransaction", {
        "id": "e" * 24, "time": _now_ms(), "amount": 999,
        "account": payme_account(pending_payment),
    })
    assert _error(response) == PaymeErrorCode.INVALID_AMOUNT
    assert not ProviderTransaction.objects.exists()


# ---------------------------------------------------------------- Perform
def _create(client, payment, payme_id="f" * 24):
    payme_call(client, "CreateTransaction", {
        "id": payme_id, "time": _now_ms(), "amount": payment.amount_tiyin,
        "account": payme_account(payment),
    })
    return payme_id


def test_perform_transaction_confirms_and_allocates(
    client, payme_settings, pending_payment, charges
):
    """PerformTransaction — PAID + FIFO taqsimlash (eng eski kun birinchi)."""
    payme_id = _create(client, pending_payment)
    result = _result(payme_call(client, "PerformTransaction", {"id": payme_id}))

    assert result["state"] == PaymeState.PERFORMED
    assert result["perform_time"] > 0

    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.CONFIRMED
    assert pending_payment.paid_at is not None

    allocations = list(
        PaymentAllocation.objects.filter(payment=pending_payment)
        .order_by("billing_date_snapshot")
    )
    assert len(allocations) == 1
    assert allocations[0].amount_tiyin == 5_000_000
    # FIFO: eng eski kun yopilgan.
    assert allocations[0].billing_date_snapshot == charges[0].billing_date
    charges[0].refresh_from_db()
    assert charges[0].status == DailyChargeStatus.PAID


def test_duplicate_perform_does_not_allocate_twice(
    client, payme_settings, pending_payment, charges
):
    """Takroriy PerformTransaction ikkinchi marta TAQSIMLAMAYDI (F-8)."""
    payme_id = _create(client, pending_payment)
    first = _result(payme_call(client, "PerformTransaction", {"id": payme_id}))
    second = _result(payme_call(client, "PerformTransaction", {"id": payme_id}))

    assert first == second
    assert PaymentAllocation.objects.filter(payment=pending_payment).count() == 1
    total = sum(
        a.amount_tiyin
        for a in PaymentAllocation.objects.filter(payment=pending_payment)
    )
    assert total == pending_payment.amount_tiyin


def test_perform_allocation_failure_rolls_back_provider_and_payment(
    client, payme_settings, pending_payment, monkeypatch
):
    from apps.payments.providers import payme as payme_module

    payme_id = _create(client, pending_payment)

    def fail_confirmation(*args, **kwargs):
        raise RuntimeError("forced allocation failure")

    monkeypatch.setattr(
        payme_module.payment_services, "confirm_payment", fail_confirmation
    )
    response = payme_call(client, "PerformTransaction", {"id": payme_id})
    assert _error(response) == PaymeErrorCode.SYSTEM_ERROR
    pending_payment.refresh_from_db()
    row = ProviderTransaction.objects.get(provider_event_id=payme_id)
    assert pending_payment.status == PaymentStatus.PENDING
    assert row.status == "CREATED"
    assert row.provider_state == PaymeState.CREATED
    assert not PaymentAllocation.objects.filter(payment=pending_payment).exists()


def test_perform_unknown_transaction(client, payme_settings):
    response = payme_call(client, "PerformTransaction", {"id": "z" * 24})
    assert _error(response) == PaymeErrorCode.TRANSACTION_NOT_FOUND


def test_perform_after_timeout_is_rejected(client, payme_settings, pending_payment):
    """12 soatdan oshgan tranzaksiya taymaut bo'yicha bekor qilinadi."""
    payme_id = _create(client, pending_payment)
    row = ProviderTransaction.objects.get(provider_event_id=payme_id)
    row.provider_created_ms = _now_ms() - 43_200_001
    row.save(update_fields=["provider_created_ms"])

    response = payme_call(client, "PerformTransaction", {"id": payme_id})
    assert _error(response) == PaymeErrorCode.OPERATION_NOT_ALLOWED
    row.refresh_from_db()
    assert row.provider_state == PaymeState.CANCELLED
    assert row.cancel_reason == 4  # rasmiy "Отмена по таймауту"


def test_timeout_failure_rolls_back_provider_and_payment(
    client, payme_settings, pending_payment, monkeypatch
):
    from apps.payments.providers import payme as payme_module

    payme_id = _create(client, pending_payment)
    row = ProviderTransaction.objects.get(provider_event_id=payme_id)
    row.provider_created_ms = _now_ms() - 43_200_001
    row.save(update_fields=["provider_created_ms"])

    def fail_payment(*args, **kwargs):
        raise RuntimeError("forced payment failure")

    monkeypatch.setattr(payme_module.payment_services, "fail_payment", fail_payment)
    response = payme_call(client, "PerformTransaction", {"id": payme_id})
    assert _error(response) == PaymeErrorCode.SYSTEM_ERROR
    row.refresh_from_db()
    pending_payment.refresh_from_db()
    assert row.provider_state == PaymeState.CREATED
    assert row.status == "CREATED"
    assert pending_payment.status == PaymentStatus.PENDING


# ---------------------------------------------------------------- Cancel
def test_cancel_unperformed_transaction(client, payme_settings, pending_payment):
    payme_id = _create(client, pending_payment)
    result = _result(payme_call(client, "CancelTransaction", {"id": payme_id, "reason": 1}))
    assert result["state"] == PaymeState.CANCELLED
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.FAILED


def test_cancel_performed_transaction_reverses_payment(
    client, payme_settings, pending_payment, charges
):
    """
    Tasdiqlangandan keyin bekor qilish: state -2, to'lov REVERSED.

    Yozuv O'CHIRILMAYDI (F-3), taqsimot qatorlari qoladi, lekin hisoblanma
    qarzga qaytadi.
    """
    payme_id = _create(client, pending_payment)
    payme_call(client, "PerformTransaction", {"id": payme_id})
    charges[0].refresh_from_db()
    assert charges[0].status == DailyChargeStatus.PAID

    result = _result(payme_call(client, "CancelTransaction", {"id": payme_id, "reason": 5}))
    assert result["state"] == PaymeState.CANCELLED_AFTER_PERFORM

    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.REVERSED
    # Taqsimot qatori O'CHIRILMAGAN.
    assert PaymentAllocation.objects.filter(payment=pending_payment).exists()
    # Lekin hisoblanma qarzga qaytgan.
    charges[0].refresh_from_db()
    assert charges[0].status == DailyChargeStatus.UNPAID


def test_duplicate_cancel_is_idempotent(client, payme_settings, pending_payment, charges):
    payme_id = _create(client, pending_payment)
    payme_call(client, "PerformTransaction", {"id": payme_id})
    first = _result(payme_call(client, "CancelTransaction", {"id": payme_id, "reason": 5}))
    second = _result(payme_call(client, "CancelTransaction", {"id": payme_id, "reason": 5}))
    assert first == second
    assert Payment.objects.filter(status=PaymentStatus.REVERSED).count() == 1


def test_cancel_unknown_transaction(client, payme_settings):
    response = payme_call(client, "CancelTransaction", {"id": "q" * 24, "reason": 1})
    assert _error(response) == PaymeErrorCode.TRANSACTION_NOT_FOUND


def test_cancel_after_perform_can_be_forbidden(
    client, payme_settings, pending_payment, charges, settings
):
    settings.PAYME_ALLOW_CANCEL_AFTER_PERFORM = False
    payme_id = _create(client, pending_payment)
    payme_call(client, "PerformTransaction", {"id": payme_id})
    response = payme_call(client, "CancelTransaction", {"id": payme_id, "reason": 5})
    assert _error(response) == PaymeErrorCode.CANNOT_CANCEL


# ---------------------------------------------------------------- Check
def test_check_transaction_reports_state(client, payme_settings, pending_payment, charges):
    payme_id = _create(client, pending_payment)
    before = _result(payme_call(client, "CheckTransaction", {"id": payme_id}))
    assert before["state"] == PaymeState.CREATED
    assert before["perform_time"] == 0
    assert before["cancel_time"] == 0
    assert before["reason"] is None

    payme_call(client, "PerformTransaction", {"id": payme_id})
    after = _result(payme_call(client, "CheckTransaction", {"id": payme_id}))
    assert after["state"] == PaymeState.PERFORMED
    assert after["perform_time"] > 0


def test_check_transaction_unknown(client, payme_settings):
    response = payme_call(client, "CheckTransaction", {"id": "y" * 24})
    assert _error(response) == PaymeErrorCode.TRANSACTION_NOT_FOUND


# ---------------------------------------------------------------- Statement
def test_get_statement_returns_range_inclusive(client, payme_settings, pending_payment):
    created = _now_ms()
    payme_call(client, "CreateTransaction", {
        "id": "s" * 24, "time": created, "amount": 5_000_000,
        "account": payme_account(pending_payment),
    })
    result = _result(payme_call(client, "GetStatement", {
        "from": created, "to": created,
    }))
    assert len(result["transactions"]) == 1
    row = result["transactions"][0]
    assert row["id"] == "s" * 24
    assert row["amount"] == 5_000_000
    assert row["account"] == {"payment_id": str(pending_payment.public_id)}


def test_get_statement_excludes_outside_range(client, payme_settings, pending_payment):
    created = _now_ms()
    payme_call(client, "CreateTransaction", {
        "id": "t" * 24, "time": created, "amount": 5_000_000,
        "account": payme_account(pending_payment),
    })
    result = _result(payme_call(client, "GetStatement", {
        "from": created + 1, "to": created + 1000,
    }))
    assert result["transactions"] == []


def test_get_statement_empty_period(client, payme_settings):
    result = _result(payme_call(client, "GetStatement", {"from": 1, "to": 2}))
    assert result["transactions"] == []


# ---------------------------------------------------------------- protokol
def test_unknown_method_returns_method_not_found(client, payme_settings):
    response = payme_call(client, "NoSuchMethod", {})
    assert _error(response) == PaymeErrorCode.METHOD_NOT_FOUND
    assert response.json()["error"]["data"] == "NoSuchMethod"


def test_malformed_json_returns_parse_error(client, payme_settings):
    from apps.payments.tests.conftest import payme_auth

    response = client.post(
        URL, data="{ not json", content_type="application/json",
        HTTP_AUTHORIZATION=payme_auth(),
    )
    assert _error(response) == PaymeErrorCode.JSON_PARSE


def test_rpc_id_is_echoed(client, payme_settings, pending_payment):
    response = payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    }, rpc_id=2032)
    assert response.json()["id"] == 2032


def test_webhook_event_is_recorded_without_raw_body(
    client, payme_settings, pending_payment
):
    """Kuzatuv yozuvi bor, lekin xom tana va sir saqlanmaydi (§35)."""
    from apps.payments.models import PaymentWebhookEvent

    payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    })
    event = PaymentWebhookEvent.objects.get()
    assert event.provider == "PAYME"
    assert event.operation == "CheckPerformTransaction"
    assert len(event.request_hash) == 64
    # Modelda xom tana maydoni umuman YO'Q.
    assert not hasattr(event, "raw_body")


def test_failed_auth_is_recorded_as_rejected(client, payme_settings, pending_payment):
    from apps.payments.constants import WebhookProcessingStatus
    from apps.payments.models import PaymentWebhookEvent

    payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    }, key="wrong")
    event = PaymentWebhookEvent.objects.get()
    assert event.processing_status == WebhookProcessingStatus.REJECTED
    assert event.note == "auth_invalid"


# ---------------------------------------------------------------- checkout
def test_checkout_url_is_base64_of_official_format(payme_settings, pending_payment):
    import base64 as b64

    from apps.payments.providers.payme import PaymeAdapter

    intent = PaymeAdapter().create_intent(payment=pending_payment)
    prefix = "https://test.paycom.uz/"
    assert intent.checkout_url.startswith(prefix)
    # base64 ichida `/` bo'lishi mumkin — prefiks bo'yicha kesamiz.
    encoded = intent.checkout_url[len(prefix):]
    decoded = b64.b64decode(encoded).decode("utf-8")
    parts = dict(p.split("=", 1) for p in decoded.split(";"))
    assert parts["m"] == payme_settings.PAYME_MERCHANT_ID
    assert parts["a"] == str(pending_payment.amount_tiyin)   # TIYIN, konvertatsiyasiz
    assert parts["ac.payment_id"] == str(pending_payment.public_id)
    assert parts["l"] == "uz"


def test_production_env_uses_production_checkout(payme_settings, pending_payment):
    payme_settings.PAYME_ENV = "production"
    payme_settings.PAYME_MERCHANT_KEY = "prod-key"
    from apps.payments.providers.payme import PaymeAdapter

    intent = PaymeAdapter().create_intent(payment=pending_payment)
    assert intent.checkout_url.startswith("https://checkout.paycom.uz/")


def test_production_env_uses_production_key(payme_settings):
    """Test kaliti productionda ISHLATILMAYDI (§54)."""
    from apps.payments.providers.payme import PaymeAdapter

    payme_settings.PAYME_ENV = "production"
    payme_settings.PAYME_MERCHANT_KEY = "prod-key"
    payme_settings.PAYME_TEST_KEY = "test-key"
    assert PaymeAdapter().merchant_key == "prod-key"

    payme_settings.PAYME_ENV = "test"
    assert PaymeAdapter().merchant_key == "test-key"


def test_rpc_id_is_echoed_even_on_auth_failure(client, payme_settings, pending_payment):
    """
    Rasmiy talab: javob `id` si so'rov `id` siga mos bo'lishi kerak —
    auth xatosida ham.
    """
    response = payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    }, key="wrong-key", rpc_id=4242)
    body = response.json()
    assert body["id"] == 4242
    assert body["error"]["code"] == PaymeErrorCode.INSUFFICIENT_PRIVILEGE


def test_auth_is_checked_before_any_business_logic(client, payme_settings):
    """
    Noto'g'ri auth bilan kelgan so'rov HECH QANDAY yozuv yaratmaydi.
    """
    from apps.payments.models import ProviderTransaction

    payme_call(client, "CreateTransaction", {
        "id": "n" * 24, "time": 1, "amount": 5_000_000,
        "account": {"payment_id": "11111111-1111-1111-1111-111111111111"},
    }, key="wrong-key")
    assert not ProviderTransaction.objects.exists()


def test_check_perform_and_create_agree_on_busy_account(
    client, payme_settings, pending_payment
):
    """
    Band hisobda IKKALA metod ham bir xil rad etadi.

    Ilgari qulf faqat `CreateTransaction` da edi: `CheckPerformTransaction`
    `allow: true` deb, `CreateTransaction` esa o'sha zahoti rad etardi.
    Payme har doim avval CheckPerform chaqirgani uchun foydalanuvchi
    «to'lash mumkin» ekranini ko'rib, keyin xatoga urilardi.
    """
    base = {"time": _now_ms(), "amount": 5_000_000,
            "account": payme_account(pending_payment)}
    # Hisobni band qilamiz.
    assert _result(payme_call(client, "CreateTransaction",
                              {**base, "id": "e" * 24}))["state"] == PaymeState.CREATED

    check = _error(payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    }))
    create = _error(payme_call(client, "CreateTransaction", {**base, "id": "f" * 24}))

    # Bir xil kod — ikki metod bir manbadan oziqlanadi.
    assert check == create == PaymeErrorCode.ACCOUNT_BUSY
    assert -31099 <= check <= -31050


# ---------------------------------------------------------------- fiskalizatsiya
def test_detail_is_absent_when_ikpu_not_configured(
    client, payme_settings, pending_payment
):
    """IKPU sozlanmagan bo'lsa `detail` UMUMAN yuborilmaydi."""
    payme_settings.PAYME_IKPU_CODE = ""
    payme_settings.PAYME_PACKAGE_CODE = ""
    result = _result(payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    }))
    assert result == {"allow": True}
    assert "detail" not in result


def test_detail_is_absent_when_only_ikpu_configured(
    client, payme_settings, pending_payment
):
    """Yarim to'ldirilgan chek yuborilmaydi — noto'g'ri chek jarima keltiradi."""
    payme_settings.PAYME_IKPU_CODE = "10112001001000000"
    payme_settings.PAYME_PACKAGE_CODE = ""
    result = _result(payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    }))
    assert "detail" not in result


def test_detail_matches_official_structure(client, payme_settings, pending_payment):
    payme_settings.PAYME_IKPU_CODE = "10112001001000000"
    payme_settings.PAYME_PACKAGE_CODE = "1497132"
    payme_settings.PAYME_VAT_PERCENT = 12
    payme_settings.PAYME_FISCAL_TITLE = "Bozor savdo joyi ijarasi"
    payme_settings.PAYME_FISCAL_UNITS = 0

    result = _result(payme_call(client, "CheckPerformTransaction", {
        "amount": 5_000_000, "account": payme_account(pending_payment),
    }))
    detail = result["detail"]
    assert detail["receipt_type"] == 0
    item = detail["items"][0]
    assert item == {
        "title": "Bozor savdo joyi ijarasi",
        "price": 5_000_000,     # TIYINDA
        "count": 1,
        "code": "10112001001000000",
        "package_code": "1497132",
        "vat_percent": 12,
    }
    # price * count to'lov summasiga AYNAN teng bo'lishi shart.
    assert item["price"] * item["count"] == pending_payment.amount_tiyin


def test_set_fiscal_data_stores_receipt(client, payme_settings, pending_payment):
    payme_call(client, "CreateTransaction", {
        "id": "f" * 24, "time": _now_ms(), "amount": 5_000_000,
        "account": payme_account(pending_payment),
    })
    response = payme_call(client, "SetFiscalData", {
        "id": "f" * 24,
        "type": "PERFORM",
        "fiscal_data": {
            "receipt_id": "12345",
            "status_code": 0,
            "terminal_id": "UZ240000000001",
            "fiscal_sign": "123456789012",
            "qr_code_url": "https://ofd.soliq.uz/check?t=UZ24&r=12345",
            "date": "2026-09-01 10:00:00",
        },
    })
    assert _result(response) == {"success": True}

    row = ProviderTransaction.objects.get(provider="PAYME", provider_event_id="f" * 24)
    perform = row.fiscal_data["perform_data"]
    assert perform["fiscal_sign"] == "123456789012"
    assert perform["qr_code_url"].startswith("https://ofd.soliq.uz/")
    assert row.fiscal_data["cancel_data"] is None
    # Moliyaviy holat O'ZGARMAYDI.
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.PENDING
    assert row.provider_state == PaymeState.CREATED


def test_set_fiscal_data_preserves_perform_and_cancel_receipts(
    client, payme_settings, pending_payment
):
    payme_id = _create(client, pending_payment)
    for receipt_type, receipt_id in (("PERFORM", "p-1"), ("CANCEL", "c-1")):
        response = payme_call(client, "SetFiscalData", {
            "id": payme_id,
            "type": receipt_type,
            "fiscal_data": {"receipt_id": receipt_id, "status_code": 0},
        })
        assert _result(response) == {"success": True}
    fiscal = ProviderTransaction.objects.get(
        provider_event_id=payme_id
    ).fiscal_data
    assert fiscal["perform_data"]["receipt_id"] == "p-1"
    assert fiscal["cancel_data"]["receipt_id"] == "c-1"


@pytest.mark.parametrize(
    "params",
    [
        {"type": "UNKNOWN", "fiscal_data": {}},
        {"type": "PERFORM", "fiscal_data": "not-an-object"},
    ],
)
def test_set_fiscal_data_rejects_invalid_params(
    client, payme_settings, pending_payment, params
):
    payme_id = _create(client, pending_payment)
    response = payme_call(
        client, "SetFiscalData", {"id": payme_id, **params}
    )
    assert _error(response) == PaymeErrorCode.INVALID_PARAMS


def test_set_fiscal_data_unknown_receipt(client, payme_settings):
    response = payme_call(client, "SetFiscalData", {
        "id": "0" * 24, "type": "PERFORM", "fiscal_data": {},
    })
    assert _error(response) == PaymeErrorCode.RECEIPT_NOT_FOUND

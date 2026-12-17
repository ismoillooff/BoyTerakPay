"""PHASE 12 testlari uchun umumiy fixture'lar."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.billing.models import DailyCharge
from apps.payments import services as payment_services
from apps.payments.constants import PaymentMethod, PaymentSource

PAYME_MERCHANT_ID = "6100000000000000000000aa"
PAYME_KEY = "test-payme-key-not-a-real-secret"
CLICK_SERVICE_ID = "12345"
CLICK_MERCHANT_ID = "6789"
CLICK_SECRET = "test-click-secret-not-a-real-secret"


@pytest.fixture
def payme_settings(settings):
    settings.PAYME_ENABLED = True
    settings.PAYME_ENV = "test"
    settings.PAYME_MERCHANT_ID = PAYME_MERCHANT_ID
    settings.PAYME_TEST_KEY = PAYME_KEY
    settings.PAYME_MERCHANT_KEY = ""
    settings.PAYME_MERCHANT_LOGIN = "Paycom"
    settings.PAYME_ACCOUNT_FIELD = "payment_id"
    settings.PAYMENT_RETURN_URL = "https://boyterak.test/payment/result"
    return settings


@pytest.fixture
def click_settings(settings):
    settings.CLICK_ENABLED = True
    settings.CLICK_ENV = "test"
    settings.CLICK_SERVICE_ID = CLICK_SERVICE_ID
    settings.CLICK_MERCHANT_ID = CLICK_MERCHANT_ID
    settings.CLICK_SECRET_KEY = CLICK_SECRET
    settings.PAYMENT_RETURN_URL = "https://boyterak.test/payment/result"
    return settings


@pytest.fixture
def charges(contract):
    """Uch kunlik to'lanmagan hisoblanma — jami 150 000 so'm."""
    rows = []
    for day in (date(2026, 8, 1), date(2026, 8, 2), date(2026, 8, 3)):
        rows.append(
            DailyCharge.objects.create(
                contract=contract,
                tenant=contract.tenant,
                market_place=contract.market_place,
                market_place_code_snapshot=contract.market_place.code,
                billing_date=day,
                rate_snapshot_tiyin=5_000_000,
                original_amount_tiyin=5_000_000,
                discount_amount_tiyin=0,
                payable_amount_tiyin=5_000_000,
            )
        )
    return rows


@pytest.fixture
def pending_payment(contract):
    """50 000 so'mlik kutilayotgan online to'lov."""
    payment = payment_services.create_payment(
        tenant=contract.tenant,
        amount_tiyin=5_000_000,
        method=PaymentMethod.ONLINE,
        source=PaymentSource.SELLER_ONLINE,
        market_place=contract.market_place,
    )
    payment.checkout_expires_at = timezone.now() + timedelta(minutes=10)
    payment.save(update_fields=["checkout_expires_at"])
    return payment


# ---------------------------------------------------------------- Payme
def payme_auth(key: str = PAYME_KEY, login: str = "Paycom") -> str:
    raw = f"{login}:{key}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def payme_call(client, method: str, params: dict, *, key: str = PAYME_KEY,
               rpc_id: int = 1, login: str = "Paycom"):
    """Payme RPC chaqiruvi. Javob HAR DOIM HTTP 200 bo'lishi kerak."""
    return client.post(
        "/api/v1/payments/payme/",
        data=json.dumps({"method": method, "params": params, "id": rpc_id}),
        content_type="application/json",
        HTTP_AUTHORIZATION=payme_auth(key, login),
    )


def payme_account(payment) -> dict:
    return {"payment_id": str(payment.public_id)}


# ---------------------------------------------------------------- Click
def click_sign(*parts) -> str:
    return hashlib.md5("".join(str(p) for p in parts).encode("utf-8")).hexdigest()


def click_prepare_payload(payment, *, click_trans_id="900001", amount=None,
                          service_id=CLICK_SERVICE_ID, secret=CLICK_SECRET,
                          error="0", sign_time="2026-08-31 10:00:00"):
    amount = amount if amount is not None else "50000.00"
    merchant_trans_id = str(payment.public_id)
    action = "0"
    return {
        "click_trans_id": click_trans_id,
        "service_id": service_id,
        "click_paydoc_id": "77001",
        "merchant_trans_id": merchant_trans_id,
        "amount": amount,
        "action": action,
        "error": error,
        "error_note": "",
        "sign_time": sign_time,
        "sign_string": click_sign(
            click_trans_id, service_id, secret, merchant_trans_id,
            amount, action, sign_time,
        ),
    }


def click_complete_payload(payment, prepare_id, *, click_trans_id="900001",
                           amount=None, service_id=CLICK_SERVICE_ID,
                           secret=CLICK_SECRET, error="0",
                           sign_time="2026-08-31 10:05:00"):
    amount = amount if amount is not None else "50000.00"
    merchant_trans_id = str(payment.public_id)
    action = "1"
    return {
        "click_trans_id": click_trans_id,
        "service_id": service_id,
        "click_paydoc_id": "77001",
        "merchant_trans_id": merchant_trans_id,
        "merchant_prepare_id": str(prepare_id),
        "amount": amount,
        "action": action,
        "error": error,
        "error_note": "",
        "sign_time": sign_time,
        "sign_string": click_sign(
            click_trans_id, service_id, secret, merchant_trans_id,
            str(prepare_id), amount, action, sign_time,
        ),
    }

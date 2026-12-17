"""
Provayder integratsiyasining xavfsizlik va konkurentlik testlari
(§32, §33, §51, §52, §55).

Bu yerdagi har bir test bitta MOLIYAVIY INVARIANTNI himoya qiladi.
"""

from __future__ import annotations

import threading

import pytest
from django.db import connections
from django.test import TransactionTestCase

from apps.payments.constants import PaymentStatus
from apps.payments.models import CreditEntry, PaymentAllocation

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- registr
def test_half_configured_provider_is_not_available(settings):
    """
    Yoqilgan, lekin sozlanmagan provayder ro'yxatga TUSHMAYDI.

    Ishlamaydigan tugma ko'rsatilgandan ko'ra tugma umuman bo'lmagani
    yaxshiroq.
    """
    from apps.payments import providers as registry

    settings.PAYME_ENABLED = True
    settings.PAYME_MERCHANT_ID = ""
    settings.PAYME_TEST_KEY = ""
    assert "PAYME" not in registry.available_providers()

    settings.PAYME_MERCHANT_ID = "abc"
    settings.PAYME_TEST_KEY = "key"
    assert "PAYME" in registry.available_providers()


def test_get_provider_rejects_disabled(settings):
    from core.exceptions import ValidationError
    from apps.payments import providers as registry

    settings.CLICK_ENABLED = False
    with pytest.raises(ValidationError):
        registry.get_provider("CLICK")


def test_get_provider_rejects_unknown():
    from core.exceptions import ValidationError
    from apps.payments import providers as registry

    with pytest.raises(ValidationError):
        registry.get_provider("SOMEBANK")


def test_describe_providers_never_leaks_secrets(payme_settings, click_settings):
    from apps.payments import providers as registry

    rows = registry.describe_providers()
    serialized = repr(rows)
    assert payme_settings.PAYME_TEST_KEY not in serialized
    assert click_settings.CLICK_SECRET_KEY not in serialized
    assert click_settings.CLICK_MERCHANT_ID not in serialized
    for row in rows:
        assert set(row) == {
            "provider", "label", "enabled", "environment", "configured"
        }


# ---------------------------------------------------------------- system check
def test_system_check_reports_missing_payme_config(settings):
    from apps.payments.checks import PAYME_CONFIG_ERROR, check_payment_providers

    settings.PAYME_ENABLED = True
    settings.PAYME_MERCHANT_ID = ""
    settings.PAYME_TEST_KEY = ""

    issues = check_payment_providers(None)
    ids = [i.id for i in issues]
    assert PAYME_CONFIG_ERROR in ids

    problem = next(i for i in issues if i.id == PAYME_CONFIG_ERROR)
    assert "PAYME_MERCHANT_ID" in problem.hint
    assert "PAYME_TEST_KEY" in problem.hint


def test_system_check_reports_missing_click_config(settings):
    from apps.payments.checks import CLICK_CONFIG_ERROR, check_payment_providers

    settings.CLICK_ENABLED = True
    settings.CLICK_SERVICE_ID = ""
    settings.CLICK_MERCHANT_ID = ""
    settings.CLICK_SECRET_KEY = ""

    ids = [i.id for i in check_payment_providers(None)]
    assert CLICK_CONFIG_ERROR in ids


def test_system_check_never_prints_secret_values(settings):
    from apps.payments.checks import check_payment_providers

    settings.CLICK_ENABLED = True
    settings.CLICK_SERVICE_ID = "12345"
    settings.CLICK_MERCHANT_ID = "6789"
    settings.CLICK_SECRET_KEY = ""

    text = " ".join(f"{i.msg} {i.hint}" for i in check_payment_providers(None))
    # Faqat NOM chiqadi, qiymat emas.
    assert "CLICK_SECRET_KEY" in text
    assert "12345" not in text


def test_system_check_passes_when_configured(payme_settings, click_settings):
    from apps.payments.checks import check_payment_providers

    errors = [i for i in check_payment_providers(None) if i.id.startswith("payments.E")]
    assert errors == []


def test_system_check_rejects_unknown_provider_environment(
    payme_settings, click_settings
):
    from apps.payments.checks import ENV_INVALID, check_payment_providers

    payme_settings.PAYME_ENV = "staging"
    click_settings.CLICK_ENV = "live"

    ids = [issue.id for issue in check_payment_providers(None)]
    assert ids.count(ENV_INVALID) == 2


def test_production_settings_reject_test_provider_environment(
    settings, monkeypatch, payme_settings, click_settings
):
    from apps.payments.checks import (
        PRODUCTION_ENV_MISMATCH,
        check_payment_providers,
    )

    monkeypatch.setattr("apps.payments.checks._is_production_settings", lambda: True)
    payme_settings.PAYME_ENV = "test"
    click_settings.CLICK_ENV = "test"

    ids = [issue.id for issue in check_payment_providers(None)]
    assert ids.count(PRODUCTION_ENV_MISMATCH) == 2


def test_production_settings_accept_production_provider_environment(
    settings, monkeypatch, payme_settings, click_settings
):
    from apps.payments.checks import (
        PRODUCTION_ENV_MISMATCH,
        check_payment_providers,
    )

    monkeypatch.setattr("apps.payments.checks._is_production_settings", lambda: True)
    payme_settings.PAYME_ENV = "production"
    payme_settings.PAYME_MERCHANT_KEY = "production-test-key-not-real"
    click_settings.CLICK_ENV = "production"

    ids = [issue.id for issue in check_payment_providers(None)]
    assert PRODUCTION_ENV_MISMATCH not in ids


def test_test_settings_are_deterministic_and_do_not_use_process_provider_env():
    from django.conf import settings as configured

    assert configured.PAYME_ENV == "test"
    assert configured.PAYME_MERCHANT_ID == "6100000000000000000000aa"
    assert configured.PAYME_TEST_KEY == "test-payme-key-not-a-real-secret"
    assert configured.PAYME_MERCHANT_KEY == ""
    assert configured.PAYME_ACCOUNT_FIELD == "payment_id"
    assert configured.PAYME_IKPU_CODE == ""
    assert configured.PAYME_PACKAGE_CODE == ""
    assert configured.CLICK_ENV == "test"
    assert configured.CLICK_SERVICE_ID == "12345"
    assert configured.CLICK_MERCHANT_ID == "6789"
    assert configured.CLICK_SECRET_KEY == "test-click-secret-not-a-real-secret"


def test_insecure_return_url_is_flagged(settings):
    from apps.payments.checks import RETURN_URL_INSECURE, check_payment_providers

    settings.PAYMENT_RETURN_URL = "http://boyterak.myweb.uz/payment/result"
    ids = [i.id for i in check_payment_providers(None)]
    assert RETURN_URL_INSECURE in ids


# ---------------------------------------------------------------- sirlar
def test_no_provider_secret_in_frontend_env_files():
    """VITE_ prefiksli sir yaratilmagan (§52)."""
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[4] / "FrontBoyTerakPay"
    if not root.exists():  # pragma: no cover
        pytest.skip("Frontend katalogi topilmadi")

    pattern = re.compile(r"(PAYME|CLICK)_[A-Z_]*(KEY|SECRET|MERCHANT_ID|SERVICE_ID)")
    offenders = []
    for path in root.rglob(".env*"):
        if "node_modules" in path.parts:
            continue
        if pattern.search(path.read_text(encoding="utf-8", errors="ignore")):
            offenders.append(str(path))
    assert offenders == [], f"Frontend env'da provayder siri: {offenders}"


def test_public_status_endpoint_leaks_nothing_sensitive(client, pending_payment):
    """
    Ochiq status endpointi FAQAT holat va summani beradi.

    Ijarachi, shartnoma, savdo joyi va qarz ma'lumoti chiqmasligi kerak.
    """
    response = client.get(
        f"/api/v1/payments/public/{pending_payment.public_id}/status/"
    )
    assert response.status_code == 200
    assert set(response.json()) == {
        "payment_id", "status", "display_status", "amount_tiyin",
        "provider", "paid_at",
    }


def test_public_status_unknown_payment_is_404(client):
    response = client.get(
        "/api/v1/payments/public/11111111-1111-1111-1111-111111111111/status/"
    )
    assert response.status_code == 404


# ---------------------------------------------------------------- CSRF
def test_provider_endpoints_do_not_require_csrf(click_settings, pending_payment):
    """
    CSRF istisnosi provayder endpointlarida ISHLAYDI...
    """
    from django.test import Client

    from apps.payments.tests.conftest import click_prepare_payload

    enforcing = Client(enforce_csrf_checks=True)
    response = enforcing.post(
        "/api/v1/payments/click/prepare/",
        data=click_prepare_payload(pending_payment),
    )
    assert response.status_code == 200
    assert response.json()["error"] == 0


def test_csrf_is_not_globally_disabled():
    """...lekin global CSRF middleware O'CHIRILMAGAN (§31)."""
    from django.conf import settings

    assert "django.middleware.csrf.CsrfViewMiddleware" in settings.MIDDLEWARE


# ---------------------------------------------------------------- konkurentlik
class ConcurrentCallbackTests(TransactionTestCase):
    """
    Ikkita callback bir vaqtda kelganda ikki marta taqsimlash bo'lmasligi
    kerak (§33).

    SQLite `BEGIN IMMEDIATE` rejimida ishlaydi, ya'ni ikkinchi yozuvchi
    kutadi. `TransactionTestCase` kerak: oddiy `TestCase` hamma narsani
    bitta tranzaksiyaga o'raydi va parallellikni sinab bo'lmaydi.
    """

    reset_sequences = True

    def _setup_data(self):
        from datetime import date

        from apps.billing.models import DailyCharge
        from apps.contracts.models import RentalContract
        from apps.markets.models import Market, Organization
        from apps.payments import services as payment_services
        from apps.payments.constants import PaymentMethod, PaymentSource
        from apps.sectors.models import Sector
        from apps.shops.models import MarketPlace
        from apps.tenants.models import Tenant
        from apps.users.models import User

        org = Organization.objects.create(name="Boyterak", slug="bt")
        market = Market.objects.create(organization=org, name="Bozor", code="BT")
        sector = Sector.objects.create(market=market, name="A", code="A")
        place = MarketPlace.objects.create(sector=sector, code="A-024")
        user = User.objects.create_user(phone="+998901112233", full_name="Ali")
        tenant = Tenant.objects.create(user=user, market=market)
        contract = RentalContract.objects.create(
            tenant=tenant, market_place=place,
            daily_rate=5_000_000, start_date=date(2026, 1, 1),
        )
        DailyCharge.objects.create(
            contract=contract, tenant=tenant, market_place=place,
            market_place_code_snapshot=place.code,
            billing_date=date(2026, 8, 1),
            rate_snapshot_tiyin=5_000_000,
            original_amount_tiyin=5_000_000,
            discount_amount_tiyin=0,
            payable_amount_tiyin=5_000_000,
        )
        return payment_services.create_payment(
            tenant=tenant, amount_tiyin=5_000_000,
            method=PaymentMethod.ONLINE, source=PaymentSource.SELLER_ONLINE,
            market_place=place,
        )

    def test_parallel_confirm_allocates_exactly_once(self):
        payment = self._setup_data()
        from apps.payments import services as payment_services

        errors = []

        def worker():
            try:
                payment_services.confirm_payment(payment)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        payment.refresh_from_db()
        assert payment.status == PaymentStatus.CONFIRMED

        allocated = sum(
            a.amount_tiyin
            for a in PaymentAllocation.objects.filter(payment=payment)
        )
        credited = sum(
            c.amount_tiyin for c in CreditEntry.objects.filter(payment=payment)
        )
        # F-1: pul paydo bo'lmaydi — jami HECH QACHON summadan oshmaydi.
        assert allocated + credited == payment.amount_tiyin
        assert PaymentAllocation.objects.filter(payment=payment).count() == 1


# ---------------------------------------------------------------- throttling
# Payme песочница'si «Недопустимый HTTP статус … получен 429» bilan yiqilgan
# real hodisadan keyin qo'shildi. Provayder callbacki HECH QACHON 429
# olmasligi kerak: Payme 200 dan farqli statusni -32400 deb qabul qiladi.
def test_payme_callback_is_never_throttled(client, payme_settings, pending_payment):
    """60 ta ketma-ket so'rov — hammasi HTTP 200 va Payme protokolida."""
    from apps.payments.tests.conftest import payme_account, payme_call

    for i in range(60):
        response = payme_call(
            client, "CheckPerformTransaction",
            {"amount": pending_payment.amount_tiyin,
             "account": payme_account(pending_payment)},
            rpc_id=i,
        )
        assert response.status_code == 200, f"{i}-so'rov: {response.status_code}"
        body = response.json()
        # Tana Payme konvertida qoladi — DRF'ning umumiy xatosi emas.
        assert "result" in body or "error" in body
        assert body.get("id") == i


def test_click_callback_is_never_throttled(client, click_settings, pending_payment):
    """Click uchun ham: 429 tanasidagi `error` satr bo'lardi, protokol esa son kutadi."""
    from apps.payments.tests.conftest import click_prepare_payload

    for i in range(60):
        response = client.post(
            "/api/v1/payments/click/prepare/",
            data=click_prepare_payload(pending_payment, click_trans_id=str(950000 + i)),
        )
        assert response.status_code == 200, f"{i}-so'rov: {response.status_code}"
        # Rasmiy talab: `error` — BUTUN SON.
        assert isinstance(response.json()["error"], int)


def test_public_status_survives_result_page_polling(client, pending_payment):
    """
    Natija sahifasi 2 soniyada bir, 30 martagacha so'raydi (MAX_POLLS).

    Bu endpoint `payment_write` chelagida bo'lsa oxirgi so'rovlar 429 olardi.
    """
    url = f"/api/v1/payments/public/{pending_payment.public_id}/status/"
    for i in range(35):
        assert client.get(url).status_code == 200, f"{i}-so'rov throttle bo'ldi"

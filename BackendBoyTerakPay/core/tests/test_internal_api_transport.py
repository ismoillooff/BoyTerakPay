"""
Ichki bot API transporti.

REGRESSIYA: productionda `SECURE_SSL_REDIRECT=True` bo'lgani sabab, botning
loopback HTTP so'rovi (http://127.0.0.1:8102) https ga yo'naltirilardi.
gunicorn HTTPS bermaydi, natijada bot backendni umuman ko'rmay qolardi va
butun `/start` oqimi jimgina o'lardi.

Bu xato faqat DEPLOY'dan keyin ko'rinadi — birlik testlarida
SECURE_SSL_REDIRECT o'chiq. Shuning uchun himoya ikki tomonlama:
mexanizm testi + prod sozlamasining o'zini tekshirish.
"""

import re
from pathlib import Path

import pytest

INTERNAL_PATH = "/api/v1/internal/bot/start/"
PROD_SETTINGS = Path(__file__).resolve().parents[2] / "config" / "settings" / "prod.py"


def test_prod_settings_exempt_internal_api_from_ssl_redirect():
    """Prod sozlamasida istisno YO'QOLIB KETMASLIGI kerak."""
    source = PROD_SETTINGS.read_text()

    assert "SECURE_REDIRECT_EXEMPT" in source, (
        "prod.py da SECURE_REDIRECT_EXEMPT yo'q — bot backendga yeta olmaydi."
    )
    match = re.search(r"SECURE_REDIRECT_EXEMPT\s*=\s*\[(.*?)\]", source, re.S)
    assert match, "SECURE_REDIRECT_EXEMPT ro'yxat sifatida berilmagan."

    patterns = re.findall(r'r?"([^"]+)"', match.group(1))
    assert any(re.match(p, "api/v1/internal/bot/start/") for p in patterns), (
        f"Istisno namunalari ichki API yo'lini qoplamaydi: {patterns}"
    )


@pytest.mark.django_db
def test_internal_endpoint_is_reachable_over_plain_http(api_client, settings):
    """
    Mexanizm testi: SSL yo'naltirish yoqilgan holatda ham ichki yo'l
    yo'naltirilmaydi.
    """
    settings.SECURE_SSL_REDIRECT = True
    settings.SECURE_REDIRECT_EXEMPT = [r"^api/v1/internal/"]

    response = api_client.post(
        INTERNAL_PATH, {"telegram_user_id": 111111}, format="json",
        HTTP_X_INTERNAL_TOKEN=settings.BOT_INTERNAL_API_TOKEN,
    )

    assert response.status_code != 301, "Ichki API https ga yo'naltirilmasligi kerak."
    assert response.status_code == 200


@pytest.mark.django_db
def test_public_endpoint_still_redirects_to_https(api_client, settings):
    """Istisno FAQAT ichki yo'lga tegishli — qolgan hammasi yo'naltiriladi."""
    settings.SECURE_SSL_REDIRECT = True
    settings.SECURE_REDIRECT_EXEMPT = [r"^api/v1/internal/"]

    response = api_client.get("/api/v1/health/")

    assert response.status_code == 301
    assert response.headers["Location"].startswith("https://")


@pytest.mark.django_db
def test_internal_endpoint_still_requires_service_token(api_client, settings):
    """Istisno himoyani zaiflashtirmaydi — token baribir majburiy."""
    settings.SECURE_SSL_REDIRECT = True
    settings.SECURE_REDIRECT_EXEMPT = [r"^api/v1/internal/"]

    response = api_client.post(INTERNAL_PATH, {"telegram_user_id": 1}, format="json")

    assert response.status_code == 401

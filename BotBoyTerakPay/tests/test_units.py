"""Formatlagichlar, callback'lar, API mijozi va log tozalash."""

from __future__ import annotations

import logging

import httpx
import pytest

from bot.api import BackendClient, BackendError
from bot.callbacks import Nav, compact_id, expand_id, parse_deep_link
from bot.formatters import mask_phone, money, money_short, parse_amount_tiyin
from bot.logging_setup import RedactSecretsFilter
from bot.services.pending import PendingStore


def test_money_formats_tiyin_without_float():
    assert money(125_000_000) == "1 250 000 so'm"
    assert money(50) == "0,50 so'm"
    assert money(0) == "0 so'm"
    assert money(None) == "—"
    assert money_short(75_000_000) == "750k"
    assert money_short(125_000_000) == "1.25 mln"


@pytest.mark.parametrize("raw,expected", [
    ("500000", 50_000_000), ("500 000", 50_000_000), ("500.000 so'm", 50_000_000),
    ("abc", None), ("0", None), ("-5", None), ("1" * 13, None), ("12.5", 12_500),
])
def test_parse_amount(raw, expected):
    assert parse_amount_tiyin(raw) == expected


def test_mask_phone():
    assert mask_phone("+998901234567") == "+998 90 *** ** 67"
    assert mask_phone("+998 ** *** 33") == "+998 ** *** 33"
    assert mask_phone("") == "***"


def test_callback_ids_are_strict():
    uid = "12345678-1234-1234-1234-123456789abc"
    assert expand_id(compact_id(uid)) == uid
    assert expand_id("../../admin") is None
    assert expand_id("zz" * 16) is None
    assert compact_id("not-a-uuid") == ""
    packed = Nav(s="c.shop", i=compact_id(uid), p=12, f="d.2-3").pack()
    assert len(packed.encode()) <= 64


def test_deep_link_parse():
    uid = "12345678-1234-1234-1234-123456789abc"
    assert parse_deep_link(f"dl:payment:{compact_id(uid)}") == ("payment", uid)
    assert parse_deep_link("dl:cashier_handovers:") == ("cashier_handovers", None)
    assert parse_deep_link("dl:payment:../x") is None
    assert parse_deep_link("v1:x") is None


def test_pending_store_owner_and_expiry():
    store = PendingStore(ttl_seconds=900)
    item = store.put(1, "s.cash", {"amount": 1})
    assert store.get(1, item.token, "s.cash") is item
    assert store.get(2, item.token, "s.cash") is None  # boshqa foydalanuvchi
    assert store.get(1, item.token, "c.cf") is None    # boshqa amal
    store.ttl = -1
    assert store.get(1, item.token) is None            # muddati o'tgan


def test_log_filter_redacts_secrets():
    record = logging.LogRecord(
        "x", logging.WARNING, __file__, 1,
        "url=https://api.telegram.org/bot123456:TEST-BOT-TOKEN-NOT-REAL-000000/send "
        "auth=%s internal=%s initdata=%s", (
            "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcDEF12345",
            "test-internal-token-not-real",
            "query_id=AAA&user=1&auth_date=1&hash=deadbeef",
        ), None,
    )
    RedactSecretsFilter().filter(record)
    rendered = record.getMessage()
    assert "TEST-BOT-TOKEN" not in rendered
    assert "eyJ" not in rendered
    assert "test-internal-token-not-real" not in rendered
    assert "deadbeef" not in rendered


async def test_client_retries_get_but_never_post():
    calls = {"GET": 0, "POST": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls[request.method] += 1
        return httpx.Response(503, json={"error": {"code": "down", "message": "x"}})

    client = BackendClient(transport=httpx.MockTransport(handler))
    api = client.as_user("SECRET-JWT-VALUE")
    with pytest.raises(BackendError) as get_err:
        await api.get("/seller/dashboard/")
    with pytest.raises(BackendError):
        await api.post("/seller/cash-declarations/", {"amount_tiyin": 1})
    assert calls == {"GET": 2, "POST": 1}
    assert get_err.value.unreachable
    assert "SECRET-JWT-VALUE" not in repr(api)


async def test_client_sends_auth_request_id_and_structured_errors():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        seen["path"] = request.url.path
        return httpx.Response(403, json={"error": {"code": "permission_denied",
                                                   "message": "Ruxsat yo'q", "request_id": "r1"}})

    client = BackendClient(transport=httpx.MockTransport(handler))
    with pytest.raises(BackendError) as err:
        await client.as_user("tok").get("/collector/shops/")
    assert err.value.forbidden and err.value.request_id == "r1"
    assert seen["authorization"] == "Bearer tok"
    assert seen["x-internal-token"] == "test-internal-token-not-real"
    assert seen["x-request-id"].startswith("bot-")
    assert seen["path"] == "/api/v1/internal/bot/api/collector/shops/"


async def test_client_network_error_is_unreachable():
    def handler(request):
        raise httpx.ConnectError("boom")

    client = BackendClient(transport=httpx.MockTransport(handler))
    with pytest.raises(BackendError) as err:
        await client.bot_session(1)
    assert err.value.code == "unreachable"


def test_log_filter_handles_dict_args():
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "tok=%(t)s", None, None)
    record.args = {"t": "test-internal-token-not-real"}
    RedactSecretsFilter().filter(record)
    assert record.getMessage() == "tok=<REDACTED>"


def test_backend_must_be_loopback():
    from bot.config import Settings

    base = dict(TELEGRAM_BOT_TOKEN="123456:TEST-BOT-TOKEN-NOT-REAL-000000",
                BOT_INTERNAL_API_TOKEN="x", BOT_ALLOW_REMOTE_BACKEND="false")
    ok = Settings(**base, BACKEND_INTERNAL_API_URL="http://127.0.0.1:8102/api/v1/internal/bot")
    ok.assert_loopback_backend()
    assert ok.api_root == "http://127.0.0.1:8102/api/v1/internal/bot/api"
    bad = Settings(**base, BACKEND_INTERNAL_API_URL="https://evil.example/api/v1/internal/bot")
    with pytest.raises(RuntimeError):
        bad.assert_loopback_backend()


def test_greeting_escapes_backend_html():
    from bot.texts import uz

    text = uz.greet_seller('<a href="x">Ali</a>', {"primary": {
        "market_place_code": "<b>A</b>", "market_name": "M&M", "sector_code": "S"}, "places": [1]})
    assert "<a href" not in text and "&lt;a href" in text and "M&amp;M" in text

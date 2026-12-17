"""Telegram initData tekshiruvi — Mini App xavfsizlik chegarasi."""

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest
from django.core.cache import cache

from core.telegram import InitDataError, verify_init_data

BOT_TOKEN = "123456:TEST-BOT-TOKEN-FOR-UNIT-TESTS-ONLY"


def build_init_data(*, user=None, auth_date=None, token=BOT_TOKEN, tamper=None):
    user = user or {"id": 555, "first_name": "Ali", "username": "ali"}
    pairs = {
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "query_id": "AAEAAAA",
        "user": json.dumps(user, separators=(",", ":")),
    }
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if tamper:
        pairs.update(tamper)
    return urlencode(pairs)


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def test_valid_init_data_returns_user():
    result = verify_init_data(build_init_data(), bot_token=BOT_TOKEN)
    assert result["user"]["id"] == 555


def test_tampered_user_is_rejected():
    # Hujumchi user.id ni almashtiradi — imzo endi mos kelmaydi.
    forged = json.dumps({"id": 999, "first_name": "Hacker"}, separators=(",", ":"))
    data = build_init_data(tamper={"user": forged})
    with pytest.raises(InitDataError):
        verify_init_data(data, bot_token=BOT_TOKEN)


def test_wrong_bot_token_is_rejected():
    data = build_init_data(token="999999:OTHER-BOT-TOKEN")
    with pytest.raises(InitDataError):
        verify_init_data(data, bot_token=BOT_TOKEN)


def test_missing_hash_is_rejected():
    with pytest.raises(InitDataError):
        verify_init_data("auth_date=1&user=%7B%7D", bot_token=BOT_TOKEN)


def test_expired_init_data_is_rejected():
    old = int(time.time()) - 3600
    with pytest.raises(InitDataError, match="eskirgan"):
        verify_init_data(
            build_init_data(auth_date=old), bot_token=BOT_TOKEN, max_age_seconds=300 # gitleaks:allow -- synthetic test fixture
        )


def test_replay_is_rejected_on_second_use():
    data = build_init_data()
    verify_init_data(data, bot_token=BOT_TOKEN)
    with pytest.raises(InitDataError, match="ishlatilgan"):
        verify_init_data(data, bot_token=BOT_TOKEN)


def test_empty_init_data_is_rejected():
    with pytest.raises(InitDataError):
        verify_init_data("", bot_token=BOT_TOKEN)

"""
Har bir ro'yxatdagi ekran ishlaydi (UX QA, 124-bo'lim):
  * kutilmagan istisno yo'q (UNAVAILABLE matni chiqmaydi);
  * matn Telegram chegarasidan oshmaydi;
  * barcha tugmalar 64 bayt ichida va versiyalangan formatda.
"""

from __future__ import annotations

import pytest

import bot.screens  # noqa: F401
from bot.callbacks import Nav
from bot.screens.engine import REGISTRY, UNAVAILABLE
from tests.conftest import Env
from tests.fakes import buttons, hexid

CODES = sorted(code for code in REGISTRY if code != "noop")


@pytest.mark.parametrize("code", CODES)
async def test_every_screen_renders(code):
    env = Env(("seller", "collector", "cashier"))
    for i in ("", hexid("place")):
        view = await env.click(Nav(s=code, i=i).pack())
        assert view is not None, code
        assert UNAVAILABLE not in view.text, (code, i, view.text)
        assert len(view.text) <= 4096
        for item in buttons(view):
            if item.callback_data:
                assert len(item.callback_data.encode()) <= 64
                assert item.callback_data.startswith(("v1:", "dl:"))
            if item.web_app:
                assert item.web_app.url.startswith("https://miniapp.test/app")


def test_screen_count_covers_all_roles():
    prefixes = {code.split(".")[0] for code in CODES}
    assert {"s", "c", "k", "home"} <= prefixes
    assert len(CODES) >= 100

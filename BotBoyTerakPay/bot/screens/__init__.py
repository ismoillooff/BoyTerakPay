"""
Ekranlar registri. Import qilinganda barcha ekranlar ro'yxatdan o'tadi.

    bot/screens/
      engine.py      — navigatsiya dvigateli (Screen, Kb, Ctx, registr)
      runner.py      — session -> rol darvozasi -> ekran -> xatolar
      common.py      — rol tanlash, bildirishnomalar, chuqur havolalar
      seller/        — sotuvchi
      collector/     — pattachi
      cashier/       — kassir
"""

from bot.screens import common  # noqa: F401
from bot.screens import cashier, collector, seller  # noqa: F401
from bot.screens.engine import INPUTS, REGISTRY  # noqa: F401

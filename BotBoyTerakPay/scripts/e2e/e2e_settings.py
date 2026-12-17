"""Izolyatsiyalangan E2E sozlamalari: test sirlari, alohida SQLite, production .env ta'sirsiz."""
import os

from config.settings.test import *  # noqa: F401,F403

DATABASES["default"]["NAME"] = os.environ["E2E_DB"]  # noqa: F405
DATABASES["default"].pop("TEST", None)  # noqa: F405
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
DEBUG = False
NOTIFICATIONS_TELEGRAM_ENABLED = False

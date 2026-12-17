"""
Bot konfiguratsiyasi.

Bot tokeni FAQAT environmentdan olinadi. Kodda, repozitoriyda, logda yoki
xato xabarida token hech qachon ko'rinmaydi. Token yo'q bo'lsa jarayon
ishga tushmaydi (fail-fast).
"""

from __future__ import annotations

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # SecretStr — tasodifiy print()/repr() da token ochilmaydi.
    telegram_bot_token: SecretStr = Field(..., alias="TELEGRAM_BOT_TOKEN")
    telegram_bot_username: str = Field("", alias="TELEGRAM_BOT_USERNAME")

    backend_internal_api_url: str = Field(..., alias="BACKEND_INTERNAL_API_URL")
    # Rol panellari API ildizi. Backend Mini App'ning /seller/, /collector/,
    # /cashier/ view'larini AYNAN o'zini ichki prefiks ostida ham beradi:
    # .../api/v1/internal/bot/api/ (nginx tashqaridan 404, SSL redirect'dan
    # istisno). Berilmasa BACKEND_INTERNAL_API_URL + "/api" olinadi.
    backend_api_url: str = Field("", alias="BACKEND_API_URL")
    bot_internal_api_token: SecretStr = Field(..., alias="BOT_INTERNAL_API_TOKEN")

    telegram_mini_app_url: str = Field("", alias="TELEGRAM_MINI_APP_URL")

    # Faqat test/dev: backend loopback bo'lmagan manzilda bo'lsa ruxsat.
    # Productionda HECH QACHON yoqilmaydi — servis tokeni va JWT tashqariga ketardi.
    bot_allow_remote_backend: bool = Field(False, alias="BOT_ALLOW_REMOTE_BACKEND")

    bot_mode: str = Field("polling", alias="BOT_MODE")
    log_level: str = Field("INFO", alias="LOG_LEVEL")

    request_timeout_seconds: float = Field(10.0, alias="BOT_REQUEST_TIMEOUT")
    start_rate_limit_seconds: float = Field(1.5, alias="BOT_START_RATE_LIMIT")
    contact_rate_limit_seconds: float = Field(3.0, alias="BOT_CONTACT_RATE_LIMIT")
    callback_rate_limit_seconds: float = Field(0.35, alias="BOT_CALLBACK_RATE_LIMIT")
    text_rate_limit_seconds: float = Field(0.8, alias="BOT_TEXT_RATE_LIMIT")
    # Bitta xabardagi ro'yxat elementlari (Telegram 4096 belgi chegarasi).
    list_page_size: int = Field(6, alias="BOT_LIST_PAGE_SIZE")
    # Tasdiqlash oynasidagi amal qancha vaqt amal qiladi (soniya).
    pending_action_ttl_seconds: int = Field(900, alias="BOT_PENDING_ACTION_TTL")

    @field_validator("telegram_bot_token")
    @classmethod
    def _token_shape(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if ":" not in raw or len(raw) < 20:
            raise ValueError("TELEGRAM_BOT_TOKEN ko'rinishi noto'g'ri.")
        return value

    def assert_loopback_backend(self) -> None:
        """
        Ishga tushishda: servis tokeni va foydalanuvchi JWT'si faqat loopback
        manzilga yuboriladi. Noto'g'ri sozlama jarayonni to'xtatadi (fail-fast).
        """
        from urllib.parse import urlsplit

        if self.bot_allow_remote_backend:
            return
        for name, url in (("BACKEND_INTERNAL_API_URL", self.backend_internal_api_url),
                          ("BACKEND_API_URL", self.api_root)):
            host = (urlsplit(url).hostname or "").lower()
            if host not in {"127.0.0.1", "localhost", "::1"}:
                raise RuntimeError(f"{name} loopback manzil bo'lishi shart (hozir: {host or '?'}).")

    @property
    def api_root(self) -> str:
        if self.backend_api_url:
            return self.backend_api_url.rstrip("/")
        return f"{self.backend_internal_api_url.rstrip('/')}/api"

    @property
    def mini_app_url(self) -> str:
        return self.telegram_mini_app_url.rstrip("/")

    def panel_url(self, panel: str) -> str:
        """
        Panel manzili.

        DIQQAT: bu marshrut XAVFSIZLIK CHEGARASI EMAS. U faqat Mini App'ni
        to'g'ri ekranda ochadi; haqiqiy ruxsat backendda initData tekshiruvidan
        keyin qayta aniqlanadi (63-bo'lim).
        """
        return f"{self.mini_app_url}/{panel}"

    def mini_app_route(self, route: str) -> str:
        """Mini App ichidagi aniq ekran (chuqur havola), masalan `seller/payments`."""
        return f"{self.mini_app_url}/{route.lstrip('/')}"


settings = Settings()

"""
Backend xatolarining tuzilgan ko'rinishi.

Bot xato matnini foydalanuvchiga to'g'ridan-to'g'ri chiqarmaydi: HTTP holat
va `code` bo'yicha tayyor, xavfsiz matn tanlanadi. Backend yuborgan biznes
xabari (masalan «Eng kam to'lov summasi 1000 so'm») faqat 400/409 da
ko'rsatiladi — u foydalanuvchi uchun yozilgan va ichki tuzilma oshkor qilmaydi.
"""

from __future__ import annotations


class BackendError(RuntimeError):
    """Backend bilan aloqa yoki backend tomonidagi xato."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "backend_error",
        status: int = 0,
        request_id: str = "",
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status
        self.request_id = request_id

    # ------------------------------------------------------------ turlari
    @property
    def unreachable(self) -> bool:
        return self.status == 0 or self.status >= 500

    @property
    def unauthorized(self) -> bool:
        return self.status == 401

    @property
    def forbidden(self) -> bool:
        return self.status == 403

    @property
    def not_found(self) -> bool:
        return self.status == 404

    @property
    def rate_limited(self) -> bool:
        return self.status == 429

    @property
    def business(self) -> bool:
        """Foydalanuvchi uchun yozilgan biznes qoidasi xabari (400/409/422)."""
        return self.status in (400, 409, 422)

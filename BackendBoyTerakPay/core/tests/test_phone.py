"""Telefon normalizatsiyasi — identity faktori bo'lgani uchun qat'iy."""

import pytest

from core.phone import PhoneError, mask_phone, normalize_phone


@pytest.mark.parametrize(
    "raw",
    [
        "+998901234567",
        "998901234567",
        "+998 90 123 45 67",
        "90 123 45 67",
        "901234567",
        "+998-90-123-45-67",
    ],
)
def test_all_forms_normalize_to_same_number(raw):
    assert normalize_phone(raw) == "+998901234567"


@pytest.mark.parametrize("raw", ["", "   ", "abc", "123", "+9989012345671234567"])
def test_invalid_numbers_rejected(raw):
    with pytest.raises(PhoneError):
        normalize_phone(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "+998XXXXXXXXX",   # hujjatdagi shablon qiymat
        "+998YYYYYYYYY",
        "+99890123456O",   # 0 o'rniga O harfi (import faylida uchraydigan xato)
        "+998 90 ABC 45 67",
    ],
)
def test_letters_are_rejected_not_silently_mapped(raw):
    """Harf raqamga AYLANTIRILMAYDI.

    libphonenumber harflarni telefon klaviaturasi bo'yicha raqamga o'giradi
    (X->9): "+998XXXXXXXXX" -> "+998999999999". Bu YAROQLI, lekin boshqa
    odamning raqami. Telefon identity faktori bo'lgani uchun bunday jim
    "tuzatish" qabul qilinmaydi.
    """
    with pytest.raises(PhoneError, match="harf"):
        normalize_phone(raw)


def test_mask_hides_the_middle():
    assert mask_phone("+998901234567") == "+99890*****67"


def test_mask_is_safe_for_short_input():
    assert mask_phone("+99") == "***"

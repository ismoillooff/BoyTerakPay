"""Pul arifmetikasi — bir tiyin ham yo'qolmasligi kerak."""

from decimal import Decimal

import pytest

from core.money import MoneyError, format_uzs, split_evenly, to_tiyin, to_uzs


@pytest.mark.parametrize(
    "raw,expected",
    [
        (50_000, 5_000_000),
        ("50000", 5_000_000),
        ("50 000", 5_000_000),
        ("50000.55", 5_000_055),
        ("50000,55", 5_000_055),
        (Decimal("0.01"), 1),
        ("0", 0),
    ],
)
def test_to_tiyin(raw, expected):
    assert to_tiyin(raw) == expected


def test_to_tiyin_rejects_garbage():
    with pytest.raises(MoneyError):
        to_tiyin("ellik ming")


def test_round_trip_is_stable():
    assert to_uzs(to_tiyin("123456.78")) == Decimal("123456.78")


@pytest.mark.parametrize(
    "tiyin,text",
    [
        (5_000_000, "50 000 UZS"),
        (5_000_055, "50 000,55 UZS"),
        (0, "0 UZS"),
        (-5_000_000, "-50 000 UZS"),
    ],
)
def test_format_uzs(tiyin, text):
    assert format_uzs(tiyin) == text


def test_split_evenly_loses_nothing():
    # 100 tiyinni 3 ga bo'lish — yaxlitlashda qoldiq yo'qolmasligi shart.
    parts = split_evenly(100, 3)
    assert sum(parts) == 100
    assert parts == [34, 33, 33]


def test_split_evenly_rejects_zero_parts():
    with pytest.raises(MoneyError):
        split_evenly(100, 0)

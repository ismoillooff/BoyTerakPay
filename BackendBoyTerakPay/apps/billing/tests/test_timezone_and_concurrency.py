"""
Vaqt mintaqasi chegarasi va SQLite konkurentligi.

Ikkala mavzu ham «kamdan-kam, lekin qimmat» xatolar sinfiga tegishli:
bir kunlik siljish va dublikat hisoblanma.
"""

from datetime import date, datetime, timezone as dt_timezone

import pytest
from django.db import IntegrityError, transaction

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.billing.services import _create_auto_charge, generate_charges_for_date
from core.dates import business_date_of, business_today, date_range

pytestmark = pytest.mark.django_db

DAY = date(2026, 6, 15)


# ---------------------------------------------------------------- vaqt mintaqasi
def test_business_timezone_is_tashkent(settings):
    assert settings.TIME_ZONE == "Asia/Tashkent"


@pytest.mark.parametrize(
    "utc_moment,expected",
    [
        # Toshkent UTC+5. 19:00 UTC = keyingi kun 00:00 Toshkentda.
        (datetime(2026, 6, 15, 19, 0, tzinfo=dt_timezone.utc), date(2026, 6, 16)),
        (datetime(2026, 6, 15, 18, 59, tzinfo=dt_timezone.utc), date(2026, 6, 15)),
        (datetime(2026, 6, 15, 0, 0, tzinfo=dt_timezone.utc), date(2026, 6, 15)),
        (datetime(2026, 6, 15, 23, 30, tzinfo=dt_timezone.utc), date(2026, 6, 16)),
    ],
)
def test_business_date_uses_market_timezone_not_utc(utc_moment, expected):
    """
    Server UTC'da ishlasa ham billing_date bozor mintaqasidagi kun bo'lishi shart.

    19:00 UTC da `datetime.utcnow().date()` 15-iyunni beradi, lekin bozorda
    allaqachon 16-iyun. Bu bir kunlik siljish butun kunlik daromadni
    noto'g'ri kunga yozgan bo'lardi.
    """
    assert business_date_of(utc_moment) == expected


def test_business_today_returns_a_date():
    assert isinstance(business_today(), date)


def test_date_range_includes_both_ends():
    days = list(date_range(date(2026, 6, 10), date(2026, 6, 12)))

    assert days == [date(2026, 6, 10), date(2026, 6, 11), date(2026, 6, 12)]


def test_date_range_rejects_reversed_range():
    with pytest.raises(ValueError):
        list(date_range(date(2026, 6, 12), date(2026, 6, 10)))


def test_single_day_range_yields_one_day():
    assert list(date_range(DAY, DAY)) == [DAY]


# ---------------------------------------------------------------- konkurentlik
def test_duplicate_insert_is_rejected_by_database(contract):
    """
    28-talab: dublikatdan himoya DB darajasida.

    Bu servis mantig'iga BOG'LIQ EMAS — indeks har qanday yo'ldan kelgan
    ikkinchi yozuvni rad etadi.
    """
    generate_charges_for_date(DAY)
    existing = DailyCharge.objects.get()

    with pytest.raises(IntegrityError), transaction.atomic():
        DailyCharge.objects.create(
            contract=existing.contract,
            tenant=existing.tenant,
            market_place=existing.market_place,
            market_place_code_snapshot="A-024",
            billing_date=DAY,
            rate_snapshot_tiyin=5_000_000,
            original_amount_tiyin=5_000_000,
            discount_amount_tiyin=0,
            payable_amount_tiyin=5_000_000,
        )


def test_second_writer_gets_none_instead_of_crashing(contract):
    """
    Ikkinchi jarayonning ko'rinishi: IntegrityError ushlanadi va
    «allaqachon mavjud» deb hisoblanadi — yugurish yiqilmaydi.
    """
    first = _create_auto_charge(
        contract=contract, billing_date=DAY, rate_tiyin=5_000_000, billing_run=None
    )
    second = _create_auto_charge(
        contract=contract, billing_date=DAY, rate_tiyin=5_000_000, billing_run=None
    )

    assert first is not None
    assert second is None
    assert DailyCharge.objects.count() == 1


def test_failed_insert_does_not_leave_partial_audit(contract):
    """
    Tranzaksiya butunligi: dublikat urinishi audit yozuvini QOLDIRMAYDI.

    `_create_auto_charge` hisoblanma va auditni bitta atomic blokda yozadi,
    shuning uchun IntegrityError ikkalasini ham qaytaradi.
    """
    from apps.audit.constants import AuditAction
    from apps.audit.models import AuditLog

    _create_auto_charge(
        contract=contract, billing_date=DAY, rate_tiyin=5_000_000, billing_run=None
    )
    before = AuditLog.objects.filter(action=AuditAction.DAILY_CHARGE_CREATED).count()

    _create_auto_charge(
        contract=contract, billing_date=DAY, rate_tiyin=5_000_000, billing_run=None
    )
    after = AuditLog.objects.filter(action=AuditAction.DAILY_CHARGE_CREATED).count()

    assert before == 1
    assert after == 1  # ikkinchi urinish audit qoldirmadi


def test_cancelled_does_not_block_the_unique_index(contract):
    """Yagona indeks CANCELLED ni chiqarib tashlaydi."""
    from django.utils import timezone

    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()
    DailyCharge.objects.filter(pk=charge.pk).update(
        status=DailyChargeStatus.CANCELLED,
        cancelled_at=timezone.now(),
        cancel_reason="Test",
    )

    replacement = _create_auto_charge(
        contract=contract, billing_date=DAY, rate_tiyin=4_000_000, billing_run=None
    )

    assert replacement is not None
    assert DailyCharge.objects.count() == 2
    assert DailyCharge.objects.billable().count() == 1

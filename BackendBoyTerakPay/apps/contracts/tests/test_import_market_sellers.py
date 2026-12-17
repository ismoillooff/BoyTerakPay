"""import_market_sellers: parserlar, idempotentlik, needs_review, dublikat yo'qligi."""

from datetime import timedelta
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from apps.audit.models import AuditLog
from apps.contracts.importer import ReviewError, parse_phones, parse_places, parse_rent_tiyin, run_import, split_rent
from apps.contracts.models import RentalContract
from apps.roles.models import RoleAssignment
from apps.shops.models import MarketPlace, MarketPlaceStatus
from apps.tenants.models import Tenant
from apps.users.models import User
from core.dates import business_today

CSV = Path(__file__).resolve().parents[3] / "import_data" / "boyterak_eko_sellers.csv"
START = business_today() + timedelta(days=1)  # tuzatish faqat boshlanmagan shartnomalarga
HEADER = "row_no,market_name,seller_full_name,place_numbers,daily_rent_raw,trade_type,phone_numbers,note\n"


# ---------------------------------------------------------------- parserlar
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1-54", ["1", "54"]),
        ("15-16", ["15", "16"]),
        ("32-33", ["32", "33"]),
        ("9-46; 10-45", ["9", "46", "10", "45"]),
        ("24-25; 30-31", ["24", "25", "30", "31"]),
        ("26-27; 28-29", ["26", "27", "28", "29"]),
        ("13", ["13"]),
        ("Rasta-1", ["Rasta-1"]),
        ("Раста-4", ["Раста-4"]),
    ],
)
def test_parse_places(raw, expected):
    assert parse_places(raw) == expected


@pytest.mark.parametrize("raw", ["00-00", "-", "", "   ", "abc", "5-5"])
def test_parse_places_needs_review(raw):
    with pytest.raises(ReviewError):
        parse_places(raw)


@pytest.mark.parametrize(
    ("raw", "primary", "extra"),
    [
        ("88 700-31-39", "+998887003139", []),
        ("95 730-96-93", "+998957309693", []),
        ("77 002-19-93", "+998770021993", []),
        ("88 700-31-39; 95 730-96-93", "+998887003139", ["+998957309693"]),
    ],
)
def test_parse_phones(raw, primary, extra):
    assert parse_phones(raw) == (primary, extra)


@pytest.mark.parametrize("raw", ["", "12345", "00 000-00-00"])
def test_parse_phones_invalid(raw):
    with pytest.raises(ReviewError):
        parse_phones(raw)


@pytest.mark.parametrize(
    ("raw", "tiyin"),
    [("100", 10_000_000), ("200", 20_000_000), ("300", 30_000_000), ("355", 35_500_000), ("400", 40_000_000)],
)
def test_rent_thousands_to_tiyin(raw, tiyin):
    assert parse_rent_tiyin(raw) == tiyin


@pytest.mark.parametrize("raw", ["", "abc", "0", "-5"])
def test_rent_needs_review(raw):
    with pytest.raises(ReviewError):
        parse_rent_tiyin(raw)


# ---------------------------------------------------------------- to'liq import
def _counts():
    return (User.objects.count(), Tenant.objects.count(), MarketPlace.objects.count(), RentalContract.objects.count())


@pytest.mark.django_db
def test_dry_run_writes_nothing(organization):
    before = _counts()
    report = run_import(str(CSV), start_date=START, apply=False)
    assert _counts() == before
    assert report.total_rows == 33
    assert report.needs_review == 4  # 6 (00-00), 21 (summa yo'q), 22 (telefon boshqa ismda), 33 (joy "-")
    assert report.rows_ready == 29
    assert not report.errors


@pytest.mark.django_db
def test_apply_real_file(organization):
    report = run_import(str(CSV), start_date=START, apply=True)
    assert not report.errors
    assert report.contracts_to_create == 52
    assert report.rates_to_create == 0

    # 1-54 → ikki alohida joy, Rasta-1 → bitta joy
    c1 = RentalContract.objects.get(market_place__code="1")
    c54 = RentalContract.objects.get(market_place__code="54")
    assert c1.tenant_id == c54.tenant_id
    # Patta — qator uchun jami: 200 000 so'm ikki joyga → har biri 100 000
    assert c1.daily_rate == c54.daily_rate == 10_000_000 and c1.trade_type == "Шашлык"
    assert c1.status == "ACTIVE" and c1.start_date == START
    rasta = RentalContract.objects.get(market_place__code="Раста-1")
    assert rasta.daily_rate == 35_500_000 and rasta.trade_type == "Озиқ-овқат қатори"
    assert MarketPlace.objects.get(code="1").status == MarketPlaceStatus.OCCUPIED

    # Ikkinchi telefon izohda, birinchisi login
    user = User.objects.get(phone_normalized="+998887003139")
    assert "+998957309693" in Tenant.objects.get(user=user).notes
    assert RoleAssignment.objects.filter(user=user, role="SELLER", status="ACTIVE").count() == 1

    # Bir sotuvchi — bir user/tenant, turli joylarda turli savdo turi
    pavlova = Tenant.objects.get(user__phone_normalized="+998908260909")
    trades = set(RentalContract.objects.filter(tenant=pavlova).values_list("trade_type", flat=True))
    assert trades == {"Мева", "Полиз экинлари"}
    assert RentalContract.objects.filter(tenant=pavlova).count() == 8
    assert sum(RentalContract.objects.filter(tenant=pavlova).values_list("daily_rate", flat=True)) == 100_000_000
    assert RentalContract.objects.get(market_place__code="11").daily_rate == 20_000_000  # 400 / 2
    total = sum(RentalContract.objects.values_list("daily_rate", flat=True))
    assert total == 646_500_000  # tayyor qatorlar yig'indisi: 6 465 ming so'm

    # needs_review qatorlar yaratilmagan
    assert not User.objects.filter(phone_normalized="+998946698070").exists()  # 00-00
    assert not MarketPlace.objects.filter(code__in=["26", "27", "28", "29", "32", "33", "00"]).exists()
    assert AuditLog.objects.filter(action="CONTRACT_CREATED", metadata__source="import_market_sellers").count() == 52


@pytest.mark.django_db
def test_import_is_idempotent(organization):
    run_import(str(CSV), start_date=START, apply=True)
    before = _counts()
    audit_before = AuditLog.objects.count()
    report = run_import(str(CSV), start_date=START, apply=True)
    assert _counts() == before
    assert AuditLog.objects.count() == audit_before
    assert report.users_to_create == report.tenants_to_create == report.places_to_create == report.contracts_to_create == 0
    assert report.contracts_existing == 52
    assert not report.errors


@pytest.mark.django_db
def test_occupied_place_is_error_and_apply_rolls_back(organization, tmp_path):
    first = tmp_path / "a.csv"
    first.write_text(HEADER + "1,EKO,Ali Valiyev,5,200,Meva,90 111-22-33,\n", encoding="utf-8")
    run_import(str(first), start_date=START, apply=True)
    second = tmp_path / "b.csv"
    second.write_text(HEADER + "1,EKO,Vali Aliyev,5-6,200,Sabzavot,90 444-55-66,\n", encoding="utf-8")
    before = _counts()
    report = run_import(str(second), start_date=START, apply=True)
    assert report.errors and "band" in report.errors[0]
    assert _counts() == before  # 6-joy ham, yangi user ham yaratilmadi


@pytest.mark.django_db
def test_duplicate_place_in_file_needs_review(organization, tmp_path):
    path = tmp_path / "d.csv"
    path.write_text(HEADER + "1,EKO,Ali,5,200,Meva,90 111-22-33,\n2,EKO,Vali,5,200,Meva,90 444-55-66,\n", encoding="utf-8")
    report = run_import(str(path), start_date=START, apply=False)
    assert report.needs_review == 1 and "5" in report.review_rows[0]


@pytest.mark.django_db
def test_command_dry_run_and_apply(organization):
    out = StringIO()
    call_command("import_market_sellers", str(CSV), "--dry-run", "--start-date", START.isoformat(), stdout=out)
    assert "DRY-RUN" in out.getvalue() and "users_to_create" in out.getvalue()
    assert RentalContract.objects.count() == 0
    call_command("import_market_sellers", str(CSV), "--apply", "--start-date", START.isoformat(), stdout=StringIO())
    assert RentalContract.objects.count() == 52
    with pytest.raises(CommandError):
        call_command("import_market_sellers", "yoq.csv", "--dry-run")


@pytest.mark.parametrize(("total", "count", "parts"), [(20_000_000, 2, [10_000_000] * 2), (40_000_000, 4, [10_000_000] * 4), (10, 3, [4, 3, 3])])
def test_split_rent_keeps_total(total, count, parts):
    assert split_rent(total, count) == parts and sum(parts) == total


@pytest.mark.django_db
def test_correct_unbilled_rates_only_with_flag(organization, tmp_path):
    path = tmp_path / "c.csv"
    path.write_text(HEADER + "1,EKO,Ali,1-2,200,Meva,90 111-22-33,\n", encoding="utf-8")
    run_import(str(path), start_date=START, apply=True)
    RentalContract.objects.update(daily_rate=20_000_000)  # eski (noto'g'ri) import holati
    report = run_import(str(path), start_date=START, apply=True)
    assert report.contracts_rate_corrected == 0 and report.warnings
    assert set(RentalContract.objects.values_list("daily_rate", flat=True)) == {20_000_000}
    report = run_import(str(path), start_date=START, apply=True, correct_unbilled_rates=True)
    assert report.contracts_rate_corrected == 2
    assert set(RentalContract.objects.values_list("daily_rate", flat=True)) == {10_000_000}
    assert AuditLog.objects.filter(action="CONTRACT_UPDATED", before__daily_rate_tiyin=20_000_000).count() == 2

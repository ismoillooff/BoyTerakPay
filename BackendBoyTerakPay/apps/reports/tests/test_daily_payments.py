"""
Kunlik to'lov (admin/daily-payments/) — formulalar, qamrov, filtrlar va RBAC.

Ssenariy `test_analytics.world` bilan bir xil (5 kunlik hisoblanma, FIFO
taqsimot, naqd/CLICK/PAYME, reversal, avans). Barcha to'lovlar BUGUN tushgan.
Asosiy tekshiruv: jami raqamlar `metrics` bilan, qatorlar yig'indisi esa
jami bilan teng.
"""

from __future__ import annotations

import csv
import io
from datetime import timedelta

import pytest

from apps.reports import metrics
from apps.reports.scope import build_admin_scope
from apps.reports.tests.test_analytics import owner, sector_manager, world  # noqa: F401 (fixture)
from apps.roles.selectors import build_access_context
from core.dates import business_today

pytestmark = pytest.mark.django_db

TODAY = business_today()
URL = "/api/v1/admin/daily-payments/"


def _get(client, **params):
    response = client.get(URL, params)
    assert response.status_code == 200, response.content
    return response.json()


def _by_code(data) -> dict:
    return {row["market_place_code"]: row for row in data["results"]}


def test_today_summary_matches_metrics(authed_client, owner, world):  # noqa: F811
    data = _get(authed_client(owner))
    assert data["date"] == TODAY.isoformat()
    assert data["is_today"] is True

    s = data["summary"]
    # 50 000 + 30 000 + 40 000
    assert s["charged_tiyin"] == 12_000_000
    # FIFO: faqat Bekning bugungi kuni yopilgan (Ali/Hasan to'lovlari eski kunlarga ketgan).
    assert s["collected_tiyin"] == 4_000_000
    assert s["remaining_tiyin"] == 8_000_000
    assert s["collection_rate"] == 33.3

    scope = build_admin_scope(build_access_context(owner))
    assert s["charged_tiyin"] == metrics.charged_total(scope, TODAY, TODAY)
    assert s["collected_tiyin"] == metrics.collected_total(scope, TODAY, TODAY)

    # Bugun tushgan 410 000: bugungi ijaraga 40 000, eski qarzga 320 000, avans 50 000.
    r = s["received"]
    assert r["total_tiyin"] == 41_000_000
    assert r["cash_tiyin"] == 30_000_000
    assert r["channels"]["CLICK"]["amount_tiyin"] == 2_000_000
    assert r["for_day_tiyin"] == 4_000_000
    assert r["old_debt_tiyin"] == 32_000_000
    assert r["advance_tiyin"] == 5_000_000

    assert s["places"]["ALL"] == 3
    assert s["places"]["PAID"] == 1
    assert s["places"]["UNPAID"] == 2
    assert s["places"]["OPEN"] == 2
    assert s["missing_charge_count"] == 0


def test_rows_show_payment_channel_and_collectors(authed_client, owner, world, collector, collector_b):  # noqa: F811
    rows = _by_code(_get(authed_client(owner)))
    assert set(rows) == {"A-024", "A-025", "B-001"}

    bek = rows["B-001"]
    assert bek["status"] == "PAID"
    assert bek["paid_tiyin"] == 4_000_000
    assert bek["remaining_tiyin"] == 0
    assert bek["channels"] == ["CASH"]
    assert [p["full_name"] for p in bek["cash_collectors"]] == [collector_b.full_name]
    assert bek["last_paid_at"]

    ali = rows["A-024"]
    assert ali["status"] == "UNPAID"
    assert ali["paid_tiyin"] == 0
    assert ali["remaining_tiyin"] == 5_000_000
    assert ali["channels"] == []
    assert [p["full_name"] for p in ali["assigned_collectors"]] == [collector.full_name]

    billable = [r for r in rows.values() if r["status"] != "EXEMPT"]
    assert sum(r["paid_tiyin"] for r in billable) == 4_000_000


def test_past_day_partial_and_online(authed_client, owner, world):  # noqa: F811
    day = TODAY - timedelta(days=3)
    data = _get(authed_client(owner), date=day.isoformat())
    assert data["is_today"] is False
    rows = _by_code(data)

    # Ali: naqd 50 000 eng eski kunni yopgan, CLICK 20 000 shu kunga qisman.
    assert rows["A-024"]["status"] == "PARTIAL"
    assert rows["A-024"]["paid_tiyin"] == 2_000_000
    assert rows["A-024"]["remaining_tiyin"] == 3_000_000
    assert rows["A-024"]["channels"] == ["CLICK"]
    assert rows["A-024"]["cash_collectors"] == []
    assert rows["A-025"]["status"] == "PAID"
    assert rows["A-025"]["channels"] == ["PAYME"]

    s = data["summary"]
    assert s["collected_tiyin"] == sum(r["paid_tiyin"] for r in rows.values()) == 9_000_000
    # O'sha kuni pul tushmagan — barcha to'lovlar bugun.
    assert s["received"]["total_tiyin"] == 0
    assert s["received"]["advance_tiyin"] == 0


def test_filters_counts_and_sort(authed_client, owner, world, collector):  # noqa: F811
    client = authed_client(owner)

    open_rows = _get(client, status="OPEN")
    assert {r["market_place_code"] for r in open_rows["results"]} == {"A-024", "A-025"}
    # Tablar soni status filtridan OLDIN hisoblanadi.
    assert open_rows["counts"]["ALL"] == 3

    found = _get(client, q="b-001")
    assert [r["market_place_code"] for r in found["results"]] == ["B-001"]
    assert found["counts"]["ALL"] == 1
    # Jami (summary) qidiruvga bog'liq emas.
    assert found["summary"]["charged_tiyin"] == 12_000_000

    mine = _get(client, collector=collector.id)
    assert {r["market_place_code"] for r in mine["results"]} == {"A-024", "A-025"}

    by_debt = _get(client, sort="remaining")
    assert [r["market_place_code"] for r in by_debt["results"]] == ["A-024", "A-025", "B-001"]


def test_sector_scope(authed_client, sector_manager, world):  # noqa: F811
    data = _get(authed_client(sector_manager))
    assert {r["market_place_code"] for r in data["results"]} == {"A-024", "A-025"}
    assert data["summary"]["charged_tiyin"] == 8_000_000
    assert data["summary"]["places"]["ALL"] == 2


def test_market_filter_cannot_widen_scope(authed_client, sector_manager, world, sector_b):  # noqa: F811
    data = _get(authed_client(sector_manager), sector=sector_b.id)
    assert data["results"] == []
    assert data["summary"]["charged_tiyin"] == 0


def test_requires_billing_view(authed_client, cashier, world):  # noqa: F811
    assert authed_client(cashier).get(URL).status_code == 403


@pytest.mark.parametrize("params", [{"status": "CANCELLED"}, {"sort": "nonsense"}, {"date": "05.10.2026"}])
def test_invalid_params_are_rejected(authed_client, owner, params):  # noqa: F811
    assert authed_client(owner).get(URL, params).status_code == 400


def test_csv_export(authed_client, owner, world, collector_b):  # noqa: F811
    response = authed_client(owner).get(URL, {"export": "csv", "status": "PAID"})
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert [r["market_place_code"] for r in rows] == ["B-001"]
    assert rows[0]["cash_collectors"] == collector_b.full_name
    assert rows[0]["channels"] == "CASH"


# ---------------------------------------------------------------- kunlik hisobot
REPORT_URL = f"{URL}report/"


def _report(client, **params):
    response = client.get(REPORT_URL, params)
    assert response.status_code == 200, response.content
    return response.json()


def test_report_rows_by_trader_and_totals_match_receipts(authed_client, owner, world, collector, collector_b):  # noqa: F811
    data = _report(authed_client(owner))
    assert data["date"] == TODAY.isoformat()
    assert data["markets"] == ["Boyterak bozori"]
    # Joy tartibi: A-024, A-025, B-001; raqamlash 1 dan.
    assert [(r["n"], r["places"]) for r in data["results"]] == [(1, ["A-024"]), (2, ["A-025"]), (3, ["B-001"])]
    ali, hasan, bek = data["results"]

    # Ali: naqd 50 000 + CLICK 20 000 bitta qatorda; hammasi eski kunlarga ketgan.
    assert (ali["cash_tiyin"], ali["online_tiyin"], ali["total_tiyin"]) == (5_000_000, 2_000_000, 7_000_000)
    assert ali["payment_count"] == 2
    assert ali["channels"] == ["CLICK", "CASH"]
    assert ali["collectors"] == [collector.full_name]
    assert (ali["for_day_tiyin"], ali["old_debt_tiyin"], ali["advance_tiyin"]) == (0, 7_000_000, 0)
    # Hasan: bekor qilingan naqd 30 000 kirmaydi.
    assert (hasan["cash_tiyin"], hasan["online_tiyin"]) == (0, 9_000_000)
    # Bek: 250 000 = bugungi 40 000 + eski 160 000 + avans 50 000.
    assert (bek["for_day_tiyin"], bek["old_debt_tiyin"], bek["advance_tiyin"]) == (4_000_000, 16_000_000, 5_000_000)

    totals = data["totals"]
    scope = build_admin_scope(build_access_context(owner))
    mix = metrics.received_mix(scope, TODAY, TODAY)
    assert totals["total_tiyin"] == mix["total_tiyin"] == 41_000_000
    assert totals["cash_tiyin"] == mix["cash_tiyin"] == 30_000_000
    assert totals["online_tiyin"] == 11_000_000
    assert (totals["payer_count"], totals["payment_count"]) == (3, 4)
    assert {c["full_name"]: c["cash_tiyin"] for c in data["collectors"]} == {
        collector_b.full_name: 25_000_000, collector.full_name: 5_000_000,
    }


def test_report_filters_recompute_totals(authed_client, owner, world, collector):  # noqa: F811
    client = authed_client(owner)
    cash = _report(client, channel="CASH")
    assert [r["places"] for r in cash["results"]] == [["A-024"], ["B-001"]]
    assert cash["totals"]["total_tiyin"] == cash["totals"]["cash_tiyin"] == 30_000_000

    online = _report(client, channel="online")
    assert online["totals"] == {
        "cash_tiyin": 0, "online_tiyin": 11_000_000, "total_tiyin": 11_000_000, "payment_count": 2, "payer_count": 2,
    }
    assert online["collectors"] == []

    found = _report(client, q="a-025")
    assert [r["n"] for r in found["results"]] == [1]
    assert found["totals"]["total_tiyin"] == 9_000_000

    by_total = _report(client, sort="total")
    assert [r["places"][0] for r in by_total["results"]] == ["B-001", "A-025", "A-024"]


def test_report_hides_import_notes_but_shows_operator_notes(authed_client, owner, world):  # noqa: F811
    from apps.payments.models import Payment

    bek, hasan = world["bek"], world["hasan"]
    Payment.objects.filter(tenant=bek, status="CONFIRMED").update(note="Kechki smenada berdi")
    Payment.objects.filter(tenant=hasan, status="CONFIRMED").update(
        note="2026-10-03 kunlik hisobot, 5-qator", idempotency_key="report-2026-10-03-row-5"
    )
    rows = {r["places"][0]: r for r in _report(authed_client(owner))["results"]}
    assert rows["B-001"]["notes"] == ["Kechki smenada berdi"]
    assert rows["A-025"]["notes"] == []


def test_report_sector_scope_and_permissions(authed_client, sector_manager, world):  # noqa: F811
    data = _report(authed_client(sector_manager))
    assert [r["places"] for r in data["results"]] == [["A-024"], ["A-025"]]
    assert data["totals"]["total_tiyin"] == 16_000_000
    assert authed_client(sector_manager).get(REPORT_URL, {"channel": "CARD"}).status_code == 400
    assert authed_client(sector_manager).get(REPORT_URL, {"sort": "x"}).status_code == 400


def test_report_csv_in_som_with_total_row(authed_client, owner, world):  # noqa: F811
    response = authed_client(owner).get(REPORT_URL, {"export": "csv"})
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0][:3] == ["№", "Savdogar (F.I.Sh)", "Joy raqami"]
    assert rows[3][2] == "B-001"
    assert rows[3][4:7] == ["250000", "0", "250000"]
    assert "avans 50 000" in rows[3][7]
    assert rows[-1][1] == "Jami"
    assert rows[-1][4:7] == ["300000", "110000", "410000"]

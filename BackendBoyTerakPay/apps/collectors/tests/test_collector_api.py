"""
Pattachi paneli API.

Asosiy savol (83-bo'lim): pattachi panelni ochganda 3 soniyada
«qancha yig'ilishi kerak / qancha yig'ildi / qancha qoldi / kim qarzdor /
qo'limda qancha naqd» savollariga javob topadimi?
"""

from datetime import timedelta

import pytest

from apps.billing.services import generate_charges_for_date
from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource
from apps.cashbox import services as cashbox_services
from apps.collectors.models import CollectionVisit, CollectorIssue
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from core.dates import business_today

pytestmark = pytest.mark.django_db

TODAY = business_today()
BASE = "/api/v1/collector"


@pytest.fixture
def charged(contract, second_seller):
    """
    A-024 (50 000/kun) va A-025 (30 000/kun) uchun 3 kunlik hisoblanma.

    Jami kutilayotgan (bugun): 80 000. Uch kunlik qarz: 240 000.
    """
    for offset in range(2, -1, -1):
        generate_charges_for_date(TODAY - timedelta(days=offset))
    return contract


def collect(seller, collector, amount, place=None):
    return cash_services.collect_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=amount,
        market_place=place,
    )


# ---------------------------------------------------------------- bosh sahifa
def test_dashboard_answers_the_six_questions(
    miniapp_client, collector, seller, charged, place_a024
):
    # A-024 ning uch kunlik qarzi to'liq yopiladi (FIFO: eng eski kundan
    # boshlab, oxirida bugungi kun ham).
    collect(seller, collector, 15_000_000, place_a024)

    body = miniapp_client(collector).get(f"{BASE}/dashboard/").json()

    # 1) qancha yig'ilishi kerak  2) qancha yig'ildi  3) qancha qoldi
    assert body["collection"]["expected_tiyin"] == 8_000_000
    assert body["collection"]["collected_tiyin"] == 5_000_000
    assert body["collection"]["remaining_tiyin"] == 3_000_000
    assert body["collection"]["collection_rate"] == 62.5
    # 4) nechta savdo joyi to'lamadi
    assert body["collection"]["unpaid_count"] == 1
    # 5) qo'limda qancha naqd
    assert body["cash"]["in_hand_tiyin"] == 15_000_000
    # 6) kassaga qancha topshirishim kerak
    assert body["cash"]["available_to_hand_over_tiyin"] == 15_000_000


def test_dashboard_splits_cash_and_online(
    miniapp_client, collector, seller, charged, place_a024
):
    collect(seller, collector, 15_000_000, place_a024)

    collection = miniapp_client(collector).get(f"{BASE}/dashboard/").json()["collection"]

    assert collection["cash_tiyin"] == 5_000_000
    assert collection["online_tiyin"] == 0
    assert collection["cash_tiyin"] + collection["online_tiyin"] == collection["collected_tiyin"]


def test_dashboard_separates_debt_recovery_from_today(
    miniapp_client, collector, seller, charged, place_a024
):
    """
    Eski kunni yopgan pul «bugungi yig'im» ga qo'shilmaydi.

    Aks holda «qoldi» raqami yolg'on bo'lardi: bugungi hisoblanma hali
    to'lanmagan bo'lsa ham nol ko'rinardi.
    """
    collect(seller, collector, 10_000_000, place_a024)  # eng eski 2 kun

    body = miniapp_client(collector).get(f"{BASE}/dashboard/").json()

    assert body["collection"]["collected_tiyin"] == 0
    assert body["collection"]["remaining_tiyin"] == 8_000_000
    assert body["debt_recovered_today_tiyin"] == 10_000_000


def test_dashboard_counts_pending_confirmations(
    miniapp_client, collector, seller, charged, place_a024
):
    cash_services.declare_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=5_000_000,
        declared_by=seller,
        source=CashDeclarationSource.SELLER,
        market_place=place_a024,
    )

    body = miniapp_client(collector).get(f"{BASE}/dashboard/").json()
    assert body["pending"]["cash_confirmations"] == 1


def test_dashboard_without_charges_is_not_an_error(miniapp_client, collector):
    body = miniapp_client(collector).get(f"{BASE}/dashboard/").json()

    assert body["collection"]["expected_tiyin"] == 0
    assert body["collection"]["collection_rate"] is None
    assert body["cash"]["in_hand_tiyin"] == 0


# ---------------------------------------------------------------- savdo joylari
def test_shop_list_shows_today_and_previous_debt(
    miniapp_client, collector, seller, charged
):
    rows = miniapp_client(collector).get(f"{BASE}/shops/").json()["results"]
    a024 = next(r for r in rows if r["market_place_code"] == "A-024")

    assert a024["today_due_tiyin"] == 5_000_000
    assert a024["previous_debt_tiyin"] == 10_000_000
    assert a024["total_due_tiyin"] == 15_000_000
    assert a024["tenant_name"] == "Ali Valiyev"


def test_shop_search_tolerates_code_variants(miniapp_client, collector, seller, charged):
    """«A024», «A-024», «024» — uchalasi ham topilishi kerak (45-bo'lim)."""
    client = miniapp_client(collector)
    for query in ("A-024", "A024", "024", "a024"):
        rows = client.get(f"{BASE}/shops/?search={query}").json()["results"]
        assert [r["market_place_code"] for r in rows] == ["A-024"], query


def test_shop_search_by_seller_name(miniapp_client, collector, seller, charged):
    rows = miniapp_client(collector).get(f"{BASE}/shops/?search=Valiyev").json()["results"]
    assert [r["market_place_code"] for r in rows] == ["A-024"]


def test_shop_filter_paid_and_unpaid(
    miniapp_client, collector, seller, charged, place_a024
):
    collect(seller, collector, 15_000_000, place_a024)  # A-024 to'liq yopildi
    client = miniapp_client(collector)

    paid = client.get(f"{BASE}/shops/?status=paid").json()["results"]
    unpaid = client.get(f"{BASE}/shops/?status=unpaid").json()["results"]

    assert [r["market_place_code"] for r in paid] == ["A-024"]
    assert [r["market_place_code"] for r in unpaid] == ["A-025"]


def test_vacant_place_is_not_a_debtor(miniapp_client, collector, sector_a, charged):
    """
    Bo'sh savdo joyi «to'lamagan» emas — u VACANT.

    Bu ajratish qarzdorlar ro'yxatini toza saqlaydi: shartnomasiz joyda
    yopiladigan qarz yo'q.
    """
    MarketPlace.objects.create(sector=sector_a, code="A-099")
    client = miniapp_client(collector)

    rows = client.get(f"{BASE}/shops/?status=vacant").json()["results"]
    vacant = next(r for r in rows if r["market_place_code"] == "A-099")

    assert vacant["today_status"] == "VACANT"
    assert vacant["total_due_tiyin"] == 0

    debtors = client.get(f"{BASE}/debtors/").json()
    assert "A-099" not in [r["market_place_code"] for r in debtors["results"]]


def test_shop_detail_shows_unpaid_days_and_history(
    miniapp_client, collector, seller, charged, place_a024
):
    collect(seller, collector, 5_000_000, place_a024)

    body = miniapp_client(collector).get(
        f"{BASE}/shops/{place_a024.public_id}/"
    ).json()

    assert body["has_contract"] is True
    assert body["tenant"]["name"] == "Ali Valiyev"
    assert body["money"]["total_due_tiyin"] == 10_000_000
    assert len(body["charges"]) == 2           # qolgan ikki kun
    assert len(body["payments"]) == 1          # qabul qilingan naqd


# ---------------------------------------------------------------- qarzdorlar
def test_debtors_are_sorted_and_aged(miniapp_client, collector, seller, charged):
    body = miniapp_client(collector).get(f"{BASE}/debtors/").json()

    assert body["count"] == 2
    assert body["total_tiyin"] == 24_000_000
    assert body["results"][0]["market_place_code"] == "A-024"  # eng katta qarz
    assert body["results"][0]["overdue_days"] == 2
    assert body["buckets"]["2-3"] == 2


def test_debtors_age_filter(miniapp_client, collector, seller, charged):
    body = miniapp_client(collector).get(f"{BASE}/debtors/?age=7%2B").json()
    assert body["count"] == 0


# ---------------------------------------------------------------- marshrut
def test_route_follows_collection_order(miniapp_client, collector, charged, sector_a):
    MarketPlace.objects.filter(code="A-025").update(collection_order=1)
    MarketPlace.objects.filter(code="A-024").update(collection_order=2)

    body = miniapp_client(collector).get(f"{BASE}/route/").json()

    assert [r["market_place_code"] for r in body["results"]] == ["A-025", "A-024"]
    assert body["results"][0]["is_current"] is True


def test_visit_is_operational_only(miniapp_client, collector, charged, place_a024, seller):
    """
    25-bo'lim: tashrif natijasi MOLIYAVIY holatni o'zgartirmaydi.

    Pattachi «to'ladi» deb belgilasa ham qarz kamaymaydi — pul faqat
    to'lov orqali harakatlanadi.
    """
    client = miniapp_client(collector)
    response = client.post(
        f"{BASE}/shops/{place_a024.public_id}/visit/", {"result": "PAID"}
    )

    assert response.status_code == 201
    assert CollectionVisit.objects.count() == 1
    body = client.get(f"{BASE}/shops/{place_a024.public_id}/").json()
    assert body["money"]["total_due_tiyin"] == 15_000_000


def test_repeat_visit_updates_instead_of_duplicating(
    miniapp_client, collector, charged, place_a024
):
    client = miniapp_client(collector)
    client.post(f"{BASE}/shops/{place_a024.public_id}/visit/", {"result": "SHOP_CLOSED"})
    client.post(f"{BASE}/shops/{place_a024.public_id}/visit/", {"result": "PAID"})

    assert CollectionVisit.objects.count() == 1
    assert CollectionVisit.objects.get().result == "PAID"


# ---------------------------------------------------------------- naqd
def test_collector_accepts_cash_and_balance_grows(
    miniapp_client, collector, seller, charged, place_a024
):
    client = miniapp_client(collector)

    response = client.post(
        f"{BASE}/cash-payments/",
        {"market_place": str(place_a024.public_id), "preset": "today",
         "amount_tiyin": 1},
    )

    assert response.status_code == 201
    # `preset=today` — summa SERVERDA hisoblanadi, mijoznikiga ishonilmaydi.
    assert response.json()["amount_tiyin"] == 5_000_000
    balance = client.get(f"{BASE}/cash-balance/").json()
    assert balance["in_hand_tiyin"] == 5_000_000


def test_cash_amount_cannot_exceed_debt(
    miniapp_client, collector, seller, charged, place_a024
):
    response = miniapp_client(collector).post(
        f"{BASE}/cash-payments/",
        {"market_place": str(place_a024.public_id), "preset": "custom",
         "amount_tiyin": 99_000_000},
    )
    assert response.status_code == 400


def test_double_tap_creates_one_payment(
    miniapp_client, collector, seller, charged, place_a024
):
    """48-bo'lim: ikki marta bosilgan tugma bitta to'lov yaratadi."""
    client = miniapp_client(collector)
    payload = {
        "market_place": str(place_a024.public_id),
        "preset": "today",
        "amount_tiyin": 5_000_000,
        "idempotency_key": "tap-1",
    }

    first = client.post(f"{BASE}/cash-payments/", payload)
    second = client.post(f"{BASE}/cash-payments/", payload)

    assert first.json()["public_id"] == second.json()["public_id"]
    assert client.get(f"{BASE}/cash-balance/").json()["in_hand_tiyin"] == 5_000_000


def test_cash_confirmation_queue_and_confirm(
    miniapp_client, collector, seller, charged, place_a024
):
    declaration = cash_services.declare_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=5_000_000,
        declared_by=seller,
        source=CashDeclarationSource.SELLER,
        market_place=place_a024,
    )
    client = miniapp_client(collector)

    queue = client.get(f"{BASE}/cash-confirmations/").json()
    assert queue["waiting_count"] == 1

    response = client.post(
        f"{BASE}/cash-confirmations/{declaration.public_id}/confirm/"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "COLLECTOR_CONFIRMED"
    assert client.get(f"{BASE}/cash-balance/").json()["in_hand_tiyin"] == 5_000_000


def test_cash_rejection_requires_reason(
    miniapp_client, collector, seller, charged, place_a024
):
    declaration = cash_services.declare_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=5_000_000,
        declared_by=seller,
        source=CashDeclarationSource.SELLER,
        market_place=place_a024,
    )
    client = miniapp_client(collector)

    assert client.post(
        f"{BASE}/cash-confirmations/{declaration.public_id}/reject/", {}
    ).status_code == 400

    response = client.post(
        f"{BASE}/cash-confirmations/{declaration.public_id}/reject/",
        {"reason": "NOT_RECEIVED"},
    )
    assert response.json()["status"] == "DISPUTED"


# ---------------------------------------------------------------- QR
def test_qr_session_returns_token_once(
    miniapp_client, collector, seller, charged, place_a024
):
    response = miniapp_client(collector).post(
        f"{BASE}/payment-sessions/",
        {"market_place": str(place_a024.public_id), "preset": "total",
         "amount_tiyin": 1},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["amount_tiyin"] == 15_000_000   # jami qarz — serverdan
    assert body["token"]
    assert body["status"] == "PENDING"
    assert body["seconds_left"] > 0


def test_qr_status_is_polled_not_assumed(
    miniapp_client, collector, seller, charged, place_a024
):
    """F-9: pattachining ekrani to'lovni O'ZI tasdiqlangan deb hisoblamaydi."""
    client = miniapp_client(collector)
    created = client.post(
        f"{BASE}/payment-sessions/",
        {"market_place": str(place_a024.public_id), "preset": "today",
         "amount_tiyin": 5_000_000},
    ).json()

    polled = client.get(f"{BASE}/payment-sessions/{created['public_id']}/").json()

    assert polled["status"] == "PENDING"
    assert polled["payment"] is None


def test_qr_cannot_be_created_without_debt(
    miniapp_client, collector, contract, place_a024
):
    """Shartnoma bor, lekin hisoblanma yo'q — yopiladigan qarz ham yo'q."""
    response = miniapp_client(collector).post(
        f"{BASE}/payment-sessions/",
        {"market_place": str(place_a024.public_id), "preset": "today",
         "amount_tiyin": 5_000_000},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "nothing_to_pay"


# ---------------------------------------------------------------- kassa
def test_handover_flow_end_to_end(
    miniapp_client, collector, seller, charged, place_a024, cashier, market
):
    client = miniapp_client(collector)
    collect(seller, collector, 15_000_000, place_a024)

    created = client.post(
        f"{BASE}/handovers/", {"amount_tiyin": 15_000_000}
    ).json()
    assert created["status"] == "PENDING"
    assert created["reference"].startswith("HO-")
    assert client.get(f"{BASE}/cash-balance/").json()["in_hand_tiyin"] == 15_000_000

    from apps.cashbox.models import CashHandover

    cashbox_services.confirm_handover(
        CashHandover.objects.get(public_id=created["public_id"]), cashier=cashier
    )

    assert client.get(f"{BASE}/cash-balance/").json()["in_hand_tiyin"] == 0
    history = client.get(f"{BASE}/handovers/").json()["results"]
    assert history[0]["status"] == "CONFIRMED"


def test_handover_more_than_in_hand_is_rejected(miniapp_client, collector, market):
    response = miniapp_client(collector).post(
        f"{BASE}/handovers/", {"amount_tiyin": 1_000_000}
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "insufficient_cash"


# ---------------------------------------------------------------- muammolar
def test_issue_creation_and_listing(miniapp_client, collector, charged, place_a024):
    client = miniapp_client(collector)

    response = client.post(
        f"{BASE}/issues/",
        {
            "category": "SHOP_CLOSED",
            "description": "Savdo joyi ikki kundan beri yopiq",
            "market_place": str(place_a024.public_id),
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "OPEN"
    assert CollectorIssue.objects.get().market_place_id == place_a024.id
    assert client.get(f"{BASE}/issues/?status=open").json()["count"] == 1


# ---------------------------------------------------------------- kun yakuni
def test_day_close_warns_about_cash_in_hand(
    miniapp_client, collector, seller, charged, place_a024
):
    client = miniapp_client(collector)
    collect(seller, collector, 5_000_000, place_a024)

    body = client.get(f"{BASE}/day-close/").json()
    codes = {w["code"] for w in body["warnings"]}

    assert "cash_in_hand" in codes
    assert "remaining_collection" in codes
    assert body["closed"] is False


def test_day_close_does_not_change_money(
    miniapp_client, collector, seller, charged, place_a024
):
    """67-bo'lim: kunni yakunlash OPERATSION tasdiq, moliyaviy amal emas."""
    client = miniapp_client(collector)
    collect(seller, collector, 5_000_000, place_a024)
    before = client.get(f"{BASE}/cash-balance/").json()

    assert client.post(f"{BASE}/day-close/", {}).status_code == 201

    after = client.get(f"{BASE}/cash-balance/").json()
    assert before["in_hand_tiyin"] == after["in_hand_tiyin"]
    assert client.get(f"{BASE}/day-close/").json()["closed"] is True


def test_day_close_is_idempotent(miniapp_client, collector, charged):
    client = miniapp_client(collector)
    client.post(f"{BASE}/day-close/", {})
    client.post(f"{BASE}/day-close/", {})

    from apps.collectors.models import CollectorDayClose

    assert CollectorDayClose.objects.count() == 1


# ---------------------------------------------------------------- KPI
def test_performance_reports_three_periods(miniapp_client, collector, charged):
    body = miniapp_client(collector).get(f"{BASE}/performance/").json()

    assert set(body) >= {"today", "week", "month"}
    assert body["today"]["expected_tiyin"] == 8_000_000


def test_double_tap_after_debt_cleared_returns_receipt(
    miniapp_client, collector, seller, charged, place_a024
):
    """
    48-bo'lim: tarmoq uzilib so'rov qayta yuborilsa, MAVJUD kvitansiya
    qaytadi.

    Bu holat oson e'tibordan chetda qoladi: birinchi so'rov qarzni to'liq
    yopgani uchun ikkinchisi «qarz yo'q» degan xato berardi va pattachi
    pul o'tdimi-yo'qmi bilmay qolardi.
    """
    client = miniapp_client(collector)
    payload = {
        "market_place": str(place_a024.public_id),
        "preset": "total",
        "amount_tiyin": 1,
        "idempotency_key": "tap-retry",
    }

    first = client.post(f"{BASE}/cash-payments/", payload)
    second = client.post(f"{BASE}/cash-payments/", payload)

    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["public_id"] == second.json()["public_id"]
    assert client.get(f"{BASE}/cash-balance/").json()["in_hand_tiyin"] == 15_000_000


def test_qr_double_tap_returns_existing_session(
    miniapp_client, collector, seller, charged, place_a024
):
    client = miniapp_client(collector)
    payload = {
        "market_place": str(place_a024.public_id),
        "preset": "today",
        "amount_tiyin": 5_000_000,
        "idempotency_key": "qr-retry",
    }

    first = client.post(f"{BASE}/payment-sessions/", payload)
    second = client.post(f"{BASE}/payment-sessions/", payload)

    assert first.json()["public_id"] == second.json()["public_id"]
    # Xom token faqat BIRINCHI javobda beriladi — u bazada saqlanmaydi.
    assert first.json()["token"]
    assert "token" not in second.json()


def test_shop_list_hides_vacant_places_by_default(
    miniapp_client, collector, sector_a, charged
):
    """
    Bo'sh savdo joylari ish ro'yxatini ko'mib yubormasligi kerak.

    Sektorda o'nlab bo'sh joy bo'lishi mumkin; pattachiga ular kerak
    bo'lganda «Bo'sh» filtri orqali ochiladi.
    """
    MarketPlace.objects.create(sector=sector_a, code="A-098")
    client = miniapp_client(collector)

    default_rows = client.get(f"{BASE}/shops/").json()["results"]
    vacant_rows = client.get(f"{BASE}/shops/?status=vacant").json()["results"]

    assert "A-098" not in [r["market_place_code"] for r in default_rows]
    assert "A-098" in [r["market_place_code"] for r in vacant_rows]


def test_route_counts_only_occupied_places(
    miniapp_client, collector, sector_a, charged
):
    """
    Marshrutdagi «bajarildi / jami» nisbati faqat ISHLAYDIGAN joylarni
    sanaydi — aks holda 30 ta bo'sh do'kon nisbatni yolg'on qilardi.
    """
    for index in range(5):
        MarketPlace.objects.create(sector=sector_a, code=f"A-1{index:02d}")

    body = miniapp_client(collector).get(f"{BASE}/route/").json()

    assert body["total"] == 2  # A-024 va A-025
    assert all(r["today_status"] != "VACANT" for r in body["results"])


def test_dashboard_reports_route_progress(
    miniapp_client, collector, seller, charged, place_a024
):
    """
    Marshrut kartasi bosh sahifada ko'rinishi uchun uning holati ham
    dashboard javobida keladi — alohida so'rov kerak emas.
    """
    client = miniapp_client(collector)
    before = client.get(f"{BASE}/dashboard/").json()["route"]
    assert before == {"total": 2, "done": 0, "percent": 0.0}

    # To'langan joy ham, tashrif belgilangan joy ham «bajarildi» hisoblanadi.
    collect(seller, collector, 15_000_000, place_a024)
    after = client.get(f"{BASE}/dashboard/").json()["route"]

    assert after["done"] == 1
    assert after["percent"] == 50.0

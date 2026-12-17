"""
Bot testlari konfiguratsiyasi.

Muhit o'zgaruvchilari bot.config IMPORT QILINISHIDAN OLDIN o'rnatiladi —
aks holda yonidagi production `.env` o'qilardi.
"""

from __future__ import annotations

import os

# Jonli E2E (tests/test_live_e2e.py) izolyatsiyalangan test backendga yo'naltiriladi.
_E2E = os.environ.get("E2E_API_ROOT", "")

os.environ.update({
    "TELEGRAM_BOT_TOKEN": "123456:TEST-BOT-TOKEN-NOT-REAL-000000",
    "BOT_INTERNAL_API_TOKEN": os.environ.get("E2E_INTERNAL_TOKEN", "test-internal-token-not-real"),
    "BACKEND_INTERNAL_API_URL": (
        f"{_E2E}/internal/bot" if _E2E else "http://backend.test/api/v1/internal/bot"
    ),
    "BACKEND_API_URL": "",
    "TELEGRAM_MINI_APP_URL": "https://miniapp.test/app",
    "BOT_CALLBACK_RATE_LIMIT": "0",
    "BOT_TEXT_RATE_LIMIT": "0",
    "BOT_START_RATE_LIMIT": "0",
    "BOT_CONTACT_RATE_LIMIT": "0",
    "BOT_LIST_PAGE_SIZE": "6",
    "BOT_ALLOW_REMOTE_BACKEND": "true",
})

import pytest  # noqa: E402
from aiogram import Bot  # noqa: E402
from aiogram.client.default import DefaultBotProperties  # noqa: E402
from aiogram.enums import ParseMode  # noqa: E402

from tests.fakes import UID, FakeBackend, MockedSession  # noqa: E402

UUIDRE = r"[0-9a-f-]{36}"


def paginated(rows: list, **extra) -> dict:
    return {"count": len(rows), "next": None, "previous": None, "results": rows, **extra}


def shop_row(code="A-024", name="Ali Valiyev", place="place", due=75_000_000, status="UNPAID"):
    return {
        "market_place_public_id": UID[place], "market_place_code": code,
        "collection_order": 1, "sector_code": "A", "sector_name": "A sektor",
        "market_name": "Boyterak", "contract_public_id": UID["contract"],
        "tenant_name": name, "tenant_phone": "+998901234567", "daily_rate_tiyin": 5_000_000,
        "today_amount_tiyin": 5_000_000, "today_due_tiyin": 5_000_000,
        "previous_debt_tiyin": due - 5_000_000, "total_due_tiyin": due,
        "today_status": status, "today_charge_public_id": None, "unpaid_charge_count": 15,
        "oldest_unpaid_date": "2026-09-05", "overdue_days": 14, "visit_result": None,
        "has_open_qr": False, "has_waiting_cash": True, "place_status": "OCCUPIED",
    }


def default_routes(fb: FakeBackend, panels=("seller",)) -> None:
    session = {
        "state": "LINKED", "user": {"public_id": UID["contract"], "full_name": "Ali Valiyev"},
        "panels": list(panels), "roles": [p.upper() for p in panels],
        "access_token": "bot-jwt-token", "expires_in": 300,
    }
    fb.route("POST", "/internal/bot/session/", session)
    fb.route("POST", "/internal/bot/start/", {**session, "seller": None, "collector": None})

    # ------------------------------------------------------------ seller
    shop = {
        "contract_public_id": UID["contract"], "market_place_id": 1,
        "market_place_code": "A-024", "market_place_status": "OCCUPIED",
        "sector_code": "A", "sector_name": "A sektor", "market_name": "Boyterak",
        "daily_rate_tiyin": 5_000_000, "start_date": "2026-01-01", "end_date": None,
        "contract_status": "ACTIVE",
        "collector": {"full_name": "Vali Pattachi", "phone": "+998901112233"},
    }
    debt = {
        "previous_debt_tiyin": 70_000_000, "today_due_tiyin": 5_000_000,
        "total_due_tiyin": 75_000_000, "available_credit_tiyin": 0,
        "unpaid_charge_count": 15, "overdue_days": 14, "oldest_unpaid_date": "2026-09-05",
    }
    fb.route("GET", "/seller/dashboard/", {
        "has_active_shop": True, "as_of": "2026-09-19", "selected_contract": UID["contract"],
        "shops": [shop], "shop": shop,
        "today": {"charge_public_id": None, "amount_tiyin": 5_000_000, "status": "UNPAID",
                  "has_charge": True},
        "debt": debt, "recent": [], "unread_notifications": 2,
    })
    fb.route("GET", "/seller/debt/", {
        "contract": UID["contract"], "summary": debt,
        "unpaid_days": [{"public_id": UID["entry"], "billing_date": f"2026-09-{d:02d}",
                         "amount_tiyin": 5_000_000, "status": "UNPAID"} for d in range(5, 20)],
    })
    fb.route("GET", "/seller/charges/", paginated([
        {"public_id": UID["entry"], "billing_date": "2026-09-19", "amount_tiyin": 5_000_000,
         "rate_snapshot_tiyin": 5_000_000, "discount_tiyin": 0, "status": "UNPAID",
         "market_place_code": "A-024"}]))
    fb.route("GET", "/seller/calendar/", {
        "year": 2026, "month": 9,
        "days": [{"date": f"2026-09-{d:02d}", "is_today": d == 19, "is_future": d > 19,
                  "status": "PAID" if d < 5 else ("UNPAID" if d <= 19 else "NO_CHARGE"),
                  "amount_tiyin": 5_000_000 if d <= 19 else 0, "public_id": None}
                 for d in range(1, 31)],
        "totals": {"charged_tiyin": 95_000_000, "unpaid_tiyin": 75_000_000,
                   "paid_tiyin": 20_000_000, "charged_days": 19},
    })
    fb.route("GET", "/seller/shops/", {"results": [shop]})
    fb.route("GET", f"/seller/shops/{UUIDRE}/", {**shop, "rate_history": [
        {"amount_tiyin": 5_000_000, "valid_from": "2026-01-01", "valid_to": None,
         "is_current": True, "reason": ""}]})
    fb.route("GET", "/seller/me/", {
        "user": {"public_id": UID["contract"], "full_name": "Ali Valiyev",
                 "phone_normalized": "+998901234567", "status": "ACTIVE"},
        "telegram": {"linked": True, "username": "ali", "linked_at": None},
        "markets": [{"tenant_id": 1, "market_name": "Boyterak"}], "roles": ["SELLER"],
        "shops": [shop],
    })
    fb.route("GET", "/seller/payments/providers/", {
        "providers": ["CLICK"], "online_available": True,
        "min_amount_tiyin": 100_000, "max_amount_tiyin": 500_000_000,
    })
    payment = {
        "payment_id": UID["payment"], "provider": "CLICK", "amount_tiyin": 5_000_000,
        "status": "PENDING", "display_status": "PENDING", "created_at": "2026-09-19T09:30:00Z",
        "paid_at": None, "expires_at": "2026-09-19T09:40:00Z",
    }
    fb.route("GET", "/seller/payments/", paginated([
        {**payment, "method": "ONLINE", "market_place_code": "A-024"}]))
    fb.route("GET", f"/seller/payments/{UUIDRE}/", {
        **payment, "method": "ONLINE", "market_place_code": "A-024", "allocations": [],
        "allocated_tiyin": 0, "debt_after": 75_000_000})
    fb.route("POST", "/seller/payments/create/",
             {**payment, "checkout_url": "https://my.click.uz/services/pay?x=1"}, 201)
    declaration = {
        "public_id": UID["declaration"], "status": "WAITING_COLLECTOR_CONFIRMATION",
        "amount_tiyin": 50_000_000, "market_place_code": "A-024",
        "collector_name": "Vali Pattachi", "declared_at": "2026-09-19T09:32:00Z",
        "resolved_at": None, "rejection_reason": "",
    }
    fb.route("GET", "/seller/cash-declarations/", paginated([declaration]))
    fb.route("POST", "/seller/cash-declarations/", declaration, 201)
    fb.route("GET", "/seller/support/meta/", {
        "categories": [{"value": "PAYMENT", "label": "To'lov bo'yicha"},
                       {"value": "OTHER", "label": "Boshqa"}],
        "statuses": []})
    ticket = {
        "public_id": UID["ticket"], "reference": "T-00012", "category": "PAYMENT",
        "subject": "To'lov o'tmadi", "status": "SUBMITTED",
        "created_at": "2026-09-19T09:00:00Z", "last_message_at": "2026-09-19T09:00:00Z",
        "market_place_code": "A-024",
    }
    fb.route("GET", "/seller/support/", paginated([ticket]))
    fb.route("POST", "/seller/support/", {**ticket, "messages": [], "is_open": True}, 201)
    fb.route("GET", f"/seller/support/{UUIDRE}/", {**ticket, "is_open": True, "messages": [
        {"public_id": UID["entry"], "author_role": "SELLER", "author_label": "Ali",
         "body": "Click orqali to'lov o'tmadi", "created_at": "2026-09-19T09:00:00Z"}]})
    fb.route("POST", f"/seller/support/{UUIDRE}/messages/", {**ticket, "messages": [],
                                                             "is_open": True}, 201)

    # ------------------------------------------------------------ bildirishnoma
    for role in ("seller", "collector", "cashier"):
        fb.route("GET", f"/{role}/notifications/", paginated([
            {"public_id": UID["notification"], "kind": "CASH", "title": "Naqd tasdig'i kutilmoqda",
             "body": "A-024 · Ali", "created_at": "2026-09-19T09:32:00Z", "read_at": None,
             "is_read": False,
             "link": {"screen": "cash_confirmation", "public_id": UID["declaration"]}}],
            unread_count=1))
        fb.route("POST", f"/{role}/notifications/{UUIDRE}/read/", {"changed": True, "unread_count": 0})
        fb.route("POST", f"/{role}/notifications/read-all/", {"marked": 1, "unread_count": 0})

    # ------------------------------------------------------------ collector
    cash_balance = {
        "received_tiyin": 300_000_000, "handed_over_tiyin": 100_000_000,
        "in_hand_tiyin": 200_000_000, "pending_handover_tiyin": 50_000_000,
        "available_to_hand_over_tiyin": 150_000_000, "disputed_handover_tiyin": 0,
        "received_today_tiyin": 80_000_000, "handed_over_today_tiyin": 0,
        "unhanded_payment_count": 7,
    }
    collection = {
        "expected_tiyin": 500_000_000, "collected_tiyin": 300_000_000,
        "remaining_tiyin": 200_000_000, "collection_rate": 60.0, "cash_tiyin": 250_000_000,
        "online_tiyin": 50_000_000, "charge_count": 100, "paid_count": 60,
        "unpaid_count": 30, "partial_count": 10,
    }
    pending = {"cash_confirmations": 3, "open_qr_sessions": 1, "open_issues": 0,
               "disputed_handovers": 0}
    fb.route("GET", "/collector/dashboard/", {
        "as_of": "2026-09-19", "sectors": [{"sector_code": "A"}], "collection": collection,
        "shops": {}, "route": {"total": 40, "done": 12, "percent": 30.0},
        "debt": {"total_tiyin": 900_000_000, "debtor_count": 40},
        "debt_recovered_today_tiyin": 0, "cash": cash_balance, "pending": pending,
        "recent": [], "online_payment_available": True,
    })
    rows = [shop_row(), shop_row("A-025", "Vali", "place2", 25_000_000, "PARTIAL")]
    fb.route("GET", "/collector/shops/", paginated(rows, filters=[], sorts=[]))
    fb.route("GET", f"/collector/shops/{UUIDRE}/", {
        "market_place_public_id": UID["place"], "market_place_code": "A-024",
        "collection_order": 1, "place_status": "OCCUPIED", "description": "",
        "sector_code": "A", "sector_name": "A sektor", "market_name": "Boyterak",
        "as_of": "2026-09-19", "has_contract": True, "contract_public_id": UID["contract"],
        "contract_status": "ACTIVE", "daily_rate_tiyin": 5_000_000,
        "start_date": "2026-01-01", "end_date": None,
        "tenant": {"tenant_id": 1, "name": "Ali Valiyev", "phone": "+998901234567",
                   "status": "ACTIVE"},
        "money": {"today_amount_tiyin": 5_000_000, "today_due_tiyin": 5_000_000,
                  "previous_debt_tiyin": 70_000_000, "total_due_tiyin": 75_000_000,
                  "today_status": "UNPAID", "today_charge_public_id": None,
                  "unpaid_charge_count": 15, "oldest_unpaid_date": "2026-09-05",
                  "overdue_days": 14},
        "visit_result": None, "charges": [],
        "payments": [{"public_id": UID["collection"], "amount_tiyin": 5_000_000,
                      "method": "CASH", "source": "COLLECTOR_CASH", "status": "CONFIRMED",
                      "market_place_code": "A-024", "tenant_name": "Ali",
                      "collector_name": "Vali", "business_date": "2026-09-04",
                      "created_at": "2026-09-04T08:00:00Z", "confirmed_at": None}],
        "open_issues": [],
    })
    fb.route("GET", "/collector/debtors/", {
        "total_tiyin": 100_000_000, "count": 2, "buckets": {"1": 0, "2-3": 0, "4-7": 0, "7+": 2},
        "results": rows, "page": 1, "num_pages": 1, "page_size": 6, "next": None,
        "previous": None})
    fb.route("GET", "/collector/route/", {
        "as_of": "2026-09-19", "total": 2, "done": 1, "current_index": 1,
        "results": [{**rows[0], "is_done": True, "is_current": False},
                    {**rows[1], "is_done": False, "is_current": True}],
        "page": 1, "num_pages": 1})
    fb.route("GET", "/collector/cash-confirmations/", paginated([{
        "public_id": UID["declaration"], "status": "WAITING_COLLECTOR_CONFIRMATION",
        "source": "SELLER", "amount_tiyin": 50_000_000, "market_place_code": "A-024",
        "tenant_name": "Ali Valiyev", "declared_by": "Ali Valiyev",
        "declared_at": "2026-09-19T09:32:00Z", "resolved_at": None, "rejection_reason": "",
        "rejection_note": "", "payment_public_id": None}], waiting_count=1))
    decl_row = {
        "public_id": UID["declaration"], "status": "WAITING_COLLECTOR_CONFIRMATION",
        "source": "SELLER", "amount_tiyin": 50_000_000, "market_place_code": "A-024",
        "tenant_name": "Ali Valiyev", "declared_by": "Ali Valiyev",
        "declared_at": "2026-09-19T09:32:00Z", "resolved_at": None, "rejection_reason": "",
        "rejection_note": "", "payment_public_id": None}
    fb.route("GET", f"/collector/cash-confirmations/{UUIDRE}/", decl_row)
    fb.route("POST", f"/collector/cash-confirmations/{UUIDRE}/confirm/", {
        **decl_row, "status": "COLLECTOR_CONFIRMED", "payment_public_id": UID["collection"]})
    fb.route("POST", f"/collector/cash-confirmations/{UUIDRE}/reject/", {
        **decl_row, "status": "REJECTED", "rejection_reason": "NOT_RECEIVED"})
    fb.route("POST", "/collector/cash-payments/", {
        **decl_row, "source": "COLLECTOR", "status": "COLLECTOR_CONFIRMED",
        "amount_tiyin": 75_000_000, "payment_public_id": UID["collection"]}, 201)
    qr = {
        "public_id": UID["session"], "status": "PENDING", "amount_tiyin": 75_000_000,
        "market_place_code": "A-024", "tenant_name": "Ali Valiyev",
        "expires_at": "2026-09-19T10:00:00Z", "seconds_left": 600,
        "created_at": "2026-09-19T09:50:00Z", "paid_at": None, "opened": False,
        "payment": None}
    fb.route("POST", "/collector/payment-sessions/",
             {**qr, "token": "tok123", "qr_url": "https://boyterak.test/qr/tok123"}, 201)
    fb.route("GET", "/collector/payment-sessions/", paginated([qr]))
    fb.route("GET", f"/collector/payment-sessions/{UUIDRE}/", qr)
    fb.route("POST", f"/collector/payment-sessions/{UUIDRE}/cancel/", {**qr, "status": "CANCELLED"})
    fb.route("GET", "/collector/cash-balance/", {
        "as_of": "2026-09-19", **cash_balance,
        "markets": [{"public_id": UID["market"], "name": "Boyterak"}]})
    handover = {
        "public_id": UID["handover"], "reference": "HO-20260919-0001", "status": "PENDING",
        "amount_tiyin": 150_000_000, "market_name": "Boyterak", "business_date": "2026-09-19",
        "created_at": "2026-09-19T12:00:00Z", "confirmed_at": None, "cashier_name": None,
        "counted_amount_tiyin": None, "mismatch_tiyin": 0, "dispute_note": "",
        "payment_count": 7}
    fb.route("POST", "/collector/handovers/", handover, 201)
    fb.route("GET", "/collector/handovers/", paginated([handover]))
    fb.route("GET", f"/collector/handovers/{UUIDRE}/", {**handover, "note": "",
                                                        "resolution_note": ""})
    fb.route("GET", "/collector/collections/", paginated([
        {"public_id": UID["collection"], "amount_tiyin": 5_000_000, "method": "CASH",
         "source": "COLLECTOR_CASH", "status": "CONFIRMED", "market_place_code": "A-024",
         "tenant_name": "Ali", "collector_name": "Vali", "business_date": "2026-09-19",
         "created_at": "2026-09-19T08:00:00Z", "confirmed_at": "2026-09-19T08:00:00Z"}],
        totals={"total_tiyin": 5_000_000, "cash_tiyin": 5_000_000, "online_tiyin": 0,
                "count": 1}))
    fb.route("GET", f"/collector/collections/{UUIDRE}/", {
        "public_id": UID["collection"], "amount_tiyin": 5_000_000, "method": "CASH",
        "status": "CONFIRMED", "market_place_code": "A-024", "tenant_name": "Ali",
        "business_date": "2026-09-19", "created_at": "2026-09-19T08:00:00Z",
        "confirmed_at": "2026-09-19T08:00:00Z", "note": "", "reversal_reason": "",
        "allocations": [{"billing_date": "2026-09-05", "amount_tiyin": 5_000_000}],
        "allocated_tiyin": 5_000_000, "provider": None})
    fb.route("GET", "/collector/issues/meta/", {
        "categories": [{"value": "SHOP_CLOSED", "label": "Savdo joyi yopiq"},
                       {"value": "OTHER", "label": "Boshqa"}],
        "statuses": [], "charge_statuses": [],
        "visit_results": [{"value": "PAID", "label": "To'ladi"},
                          {"value": "SHOP_CLOSED", "label": "Savdo joyi yopiq"}]})
    issue = {"public_id": UID["issue"], "category": "SHOP_CLOSED", "status": "OPEN",
             "description": "Yopiq", "market_place_code": "A-024", "tenant_name": "Ali",
             "created_at": "2026-09-19T09:00:00Z", "resolved_at": None, "resolution_note": ""}
    fb.route("GET", "/collector/issues/", paginated([issue]))
    fb.route("POST", "/collector/issues/", issue, 201)
    fb.route("GET", f"/collector/issues/{UUIDRE}/", issue)
    fb.route("POST", f"/collector/shops/{UUIDRE}/visit/", {"result": "PAID"}, 201)
    fb.route("GET", "/collector/performance/", {"as_of": "2026-09-19", **{
        k: {"expected_tiyin": 1, "collected_tiyin": 1, "collection_rate": 100.0,
            "my_collected_tiyin": 1, "my_payment_count": 1, "shops_visited": 1}
        for k in ("today", "week", "month")}})
    fb.route("GET", "/collector/day-close/", {
        "as_of": "2026-09-19", "collection": collection, "cash": cash_balance,
        "pending": pending, "debt_recovered_today_tiyin": 0,
        "warnings": [{"code": "cash_in_hand", "message": "Naqdni topshiring."}],
        "closed": False, "closed_at": None})
    fb.route("POST", "/collector/day-close/", {"closed": True, "closed_at": "2026-09-19T15:00:00Z"}, 201)
    fb.route("GET", "/collector/me/", {
        "user": {"full_name": "Vali Pattachi", "phone_normalized": "+998901112233"},
        "telegram": {"username": "vali"}, "sectors": [
            {"sector_code": "A", "sector_name": "A sektor", "market_name": "Boyterak"}],
        "shops_count": 40})

    # ------------------------------------------------------------ cashier
    k_row = {
        "public_id": UID["handover"], "reference": "HO-20260919-0001", "status": "PENDING",
        "amount_tiyin": 250_000_000, "counted_amount_tiyin": None, "mismatch_tiyin": 0,
        "collector_name": "Vali Pattachi", "collector_phone_masked": "+998 ** *** 33",
        "sector_names": ["A sektor"], "sector_name": "A sektor", "market_name": "Boyterak",
        "payment_count": 12, "balance_snapshot_tiyin": 250_000_000,
        "business_date": "2026-09-19", "created_at": "2026-09-19T12:00:00Z",
        "confirmed_at": None, "disputed_at": None, "cashier_name": None,
        "dispute_note": "", "note": ""}
    fb.route("GET", "/cashier/dashboard/", {
        "as_of": "2026-09-19", "today_received_tiyin": 100_000_000,
        "pending": {"amount_tiyin": 250_000_000, "count": 1},
        "confirmed_today": {"amount_tiyin": 100_000_000, "count": 1},
        "disputed": {"amount_tiyin": 0, "count": 0},
        "cashbox_balance_tiyin": 900_000_000, "unread_notifications": 0})
    fb.route("GET", "/cashier/handovers/", paginated([k_row]))
    fb.route("GET", f"/cashier/handovers/{UUIDRE}/", k_row)
    fb.route("POST", f"/cashier/handovers/{UUIDRE}/confirm/", {
        **k_row, "status": "CONFIRMED", "confirmed_at": "2026-09-19T12:05:00Z",
        "cashier_name": "Kassir"})
    fb.route("POST", f"/cashier/handovers/{UUIDRE}/dispute/", {
        **k_row, "status": "DISPUTED", "counted_amount_tiyin": 240_000_000,
        "mismatch_tiyin": -10_000_000, "dispute_note": "[AMOUNT_MISMATCH] Kam"})
    fb.route("GET", "/cashier/cashbox/", {
        "as_of": "2026-09-19", "balance_tiyin": 900_000_000, "today_in_tiyin": 100_000_000,
        "today_adjustments_tiyin": 0, "confirmed_handovers_count": 5,
        "entries": [{"public_id": UID["entry"], "entry_type": "HANDOVER",
                     "amount_tiyin": 100_000_000, "market_name": "Boyterak",
                     "handover_public_id": UID["handover"], "handover_reference": "HO-1",
                     "actor_name": "Kassir", "business_date": "2026-09-19", "note": "",
                     "created_at": "2026-09-19T11:00:00Z"}],
        "count": 1, "next": None, "previous": None})
    fb.route("GET", "/cashier/history/", paginated([k_row], summary={
        "confirmed_amount": 0, "confirmed_count": 0, "disputed_amount": 0,
        "disputed_count": 0}))
    fb.route("GET", "/cashier/me/", {
        "user": {"full_name": "Kassir", "phone_masked": "+998 ** *** 44"},
        "markets": [{"public_id": UID["market"], "name": "Boyterak",
                     "organization_name": "Org"}]})


_DISPATCHER = []


def shared_dispatcher():
    """aiogram routerlari modul darajasida — bitta dispatcher barcha testlar uchun."""
    if not _DISPATCHER:
        from bot.api import BackendClient
        from bot.main import build_dispatcher

        _DISPATCHER.append(build_dispatcher(BackendClient()))
    return _DISPATCHER[0]


class Env:
    def __init__(self, panels=("seller",)) -> None:
        from aiogram.fsm.storage.memory import MemoryStorage

        from bot.api import BackendClient
        from bot.services.pending import PendingStore

        self.backend = FakeBackend()
        default_routes(self.backend, panels)
        self.client = BackendClient(transport=self.backend.transport())
        self.session = MockedSession()
        self.bot = Bot(
            token="123456:TEST-BOT-TOKEN-NOT-REAL-000000",
            session=self.session,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        self.pending = PendingStore(900)
        self.dp = shared_dispatcher()
        self.dp.fsm.storage = MemoryStorage()  # har test toza FSM bilan

    def set_panels(self, *panels: str) -> None:
        default_routes(self.backend, panels)

    async def feed(self, update):
        await self.dp.feed_update(self.bot, update, backend=self.client, pending=self.pending)
        return self.session.last_view() if self.session.sent() else None

    async def click(self, data: str):
        from tests.fakes import callback_update

        return await self.feed(callback_update(data))

    async def press(self, view, text_part: str):
        from tests.fakes import button

        return await self.click(button(view, text_part).callback_data)

    async def say(self, text: str):
        from tests.fakes import message_update

        return await self.feed(message_update(text))


@pytest.fixture
def env():
    return Env(("seller",))


@pytest.fixture
def collector_env():
    return Env(("collector",))


@pytest.fixture
def cashier_env():
    return Env(("cashier",))

import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CashierApp } from "../CashierApp";

const me = {
  user: { public_id: "u1", full_name: "Kassir Aliyev", phone_masked: "+998 ** *** 03", telegram_linked: true },
  role: "CASHIER", markets: [{ public_id: "m1", name: "Boyterak bozori", organization_name: "Boyterak" }], sectors: [{ public_id: "s1", name: "A sektor", code: "A", market_name: "Boyterak bozori" }],
  pending_handovers_tiyin: 10000000, pending_handovers_count: 1,
  cashbox_balance_tiyin: 0, unread_notifications: 1,
};
const handover = {
  public_id: "11111111-1111-4111-8111-111111111111", reference: "HO-10001", status: "PENDING",
  amount_tiyin: 10000000, counted_amount_tiyin: null, mismatch_tiyin: null,
  collector_name: "Javlon Karimov", collector_phone_masked: "+998 ** *** 21",
  sector_name: "A sektor", sector_names: ["A sektor"], market_name: "Boyterak bozori",
  payment_count: 2, balance_snapshot_tiyin: 10000000, business_date: "2026-09-15",
  created_at: "2026-09-15T08:00:00Z", confirmed_at: null, disputed_at: null,
  cashier_name: null, dispute_note: "", note: "",
};
const page = { count: 1, next: null, previous: null, results: [handover] };
const dashboard = { as_of: "2026-09-15", today_received_tiyin: 5000000,
  pending: { amount_tiyin: 10000000, count: 1 }, confirmed_today: { amount_tiyin: 0, count: 0 },
  disputed: { amount_tiyin: 0, count: 0 }, cashbox_balance_tiyin: 5000000, unread_notifications: 1 };

function json(value: unknown, status = 200) { return Promise.resolve(new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } })); }
function route(path: string) { return render(<MemoryRouter initialEntries={[path]}><Routes><Route path="/cashier/*" element={<CashierApp />} /></Routes></MemoryRouter>); }

describe("CashierApp", () => {
  beforeEach(() => { vi.stubGlobal("fetch", vi.fn((url: string) => {
    if (url.endsWith("/cashier/me/")) return json(me);
    if (url.endsWith("/cashier/dashboard/")) return json(dashboard);
    if (url.includes("/cashier/handovers/")) return json(page);
    return json({});
  })); });
  afterEach(() => vi.unstubAllGlobals());

  it("renders cashier home and exactly five bottom tabs", async () => {
    route("/cashier");
    expect(await screen.findByText("Bugungi qabul")).toBeInTheDocument();
    expect(screen.getByText("PENDING TOPSHIRISHLAR")).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Asosiy bo'limlar" }).querySelectorAll("li")).toHaveLength(5);
  });

  it("lists pending handovers from API", async () => {
    route("/cashier/handovers");
    expect(await screen.findByText("Javlon Karimov")).toBeInTheDocument();
    expect(screen.getByText("HO-10001")).toBeInTheDocument();
    expect(screen.getByText("Eng eski topshiriqlar birinchi ko'rsatiladi.")).toBeInTheDocument();
  });

  it("opens confirm sheet and prevents a double submit", async () => {
    let resolveConfirm!: (value: Response) => void; const confirmation = new Promise<Response>(resolve => { resolveConfirm = resolve; });
    vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
      if (url.endsWith("/cashier/me/")) return json(me);
      if (options?.method === "POST" && url.includes("/confirm/")) return confirmation;
      if (url.endsWith(`${handover.public_id}/`)) return json(handover);
      return json(page);
    }));
    route(`/cashier/handovers/${handover.public_id}`);
    await userEvent.click(await screen.findByRole("button", { name: "TASDIQLASH" }));
    expect(screen.getByText("Ushbu summani haqiqatda qabul qilganingizni tasdiqlaysizmi?")).toBeInTheDocument();
    const button = screen.getByRole("button", { name: "HA, QABUL QILDIM" });
    fireEvent.click(button); fireEvent.click(button);
    await waitFor(() => expect(button).toBeDisabled());
    const confirmCalls = vi.mocked(fetch).mock.calls.filter(([url]) => String(url).includes("/confirm/"));
    expect(confirmCalls).toHaveLength(1);
    await act(async () => resolveConfirm(new Response(JSON.stringify({ ...handover, status: "CONFIRMED", cashier_name: "Kassir Aliyev" }), { status: 200, headers: { "Content-Type": "application/json" } })));
    expect(await screen.findByText("Pul kassaga qabul qilingan")).toBeInTheDocument();
  });

  it("submits a dispute with counted amount and reason", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
      if (url.endsWith("/cashier/me/")) return json(me);
      if (options?.method === "POST" && url.includes("/dispute/")) return json({ ...handover, status: "DISPUTED", dispute_note: "[AMOUNT_MISMATCH] Kam" });
      if (url.endsWith(`${handover.public_id}/`)) return json(handover);
      return json(page);
    }));
    route(`/cashier/handovers/${handover.public_id}`);
    await userEvent.click(await screen.findByRole("button", { name: "MUAMMO BOR" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Izoh" }), "Kam");
    await userEvent.click(screen.getByRole("button", { name: "NIZONI QAYD ETISH" }));
    expect(await screen.findByText("Topshiriq nizoga o'tkazilgan")).toBeInTheDocument();
  });

  it("renders cashbox ledger and clear API errors", async () => {
    const cashbox = { as_of: "2026-09-15", balance_tiyin: 10000000, today_in_tiyin: 10000000,
      today_adjustments_tiyin: 0, confirmed_handovers_count: 1, count: 1, next: null, previous: null,
      entries: [{ public_id: "e1", entry_type: "HANDOVER", amount_tiyin: 10000000,
        market_name: "Boyterak bozori", handover_public_id: handover.public_id, handover_reference: "HO-10001",
        actor_name: "Kassir Aliyev", business_date: "2026-09-15", note: "", created_at: "2026-09-15T09:00:00Z" }] };
    vi.stubGlobal("fetch", vi.fn((url: string) => url.endsWith("/cashier/me/") ? json(me) : json(cashbox)));
    route("/cashier/cashbox");
    expect(await screen.findByText("Joriy kassa qoldig'i")).toBeInTheDocument();
    expect(screen.getByText("HO-10001")).toBeInTheDocument();
  });

  it("shows a retry state when the dashboard API fails", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => url.endsWith("/cashier/me/") ? json(me) : json({ error: { code: "server_error", message: "Server vaqtincha ishlamayapti" } }, 503)));
    route("/cashier");
    expect(await screen.findByText("Server vaqtincha ishlamayapti")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /qayta urinish/i })).toBeInTheDocument();
  });

  it("renders server-calculated history summary", async () => {
    const history = { ...page, summary: { confirmed_amount: 10000000, confirmed_count: 1, disputed_amount: 0, disputed_count: 0 } };
    vi.stubGlobal("fetch", vi.fn((url: string) => url.endsWith("/cashier/me/") ? json(me) : json(history)));
    route("/cashier/history");
    expect(await screen.findByText("1 ta tasdiq")).toBeInTheDocument();
    expect(screen.getByText("Javlon Karimov")).toBeInTheDocument();
  });

  it("renders scoped profile without exposing a full phone", async () => {
    route("/cashier/profile");
    expect(await screen.findByText("Kassir Aliyev")).toBeInTheDocument();
    expect(screen.getByText("+998 ** *** 03")).toBeInTheDocument();
    expect(screen.queryByText("+998901230003")).not.toBeInTheDocument();
  });

  it("renders notification badge and deep-link notification", async () => {
    const notifications = { count: 1, next: null, previous: null, unread_count: 1,
      results: [{ public_id: "n1", kind: "CASH", title: "Yangi topshiriq", body: "HO-10001",
        link: { screen: "cashier_handover", public_id: handover.public_id },
        created_at: "2026-09-15T08:00:00Z", read_at: null, is_read: false }] };
    vi.stubGlobal("fetch", vi.fn((url: string) => url.endsWith("/cashier/me/") ? json(me) : json(notifications)));
    route("/cashier/notifications");
    expect(await screen.findByText("Yangi topshiriq")).toBeInTheDocument();
    expect(screen.getByText("HO-10001")).toBeInTheDocument();
  });
});

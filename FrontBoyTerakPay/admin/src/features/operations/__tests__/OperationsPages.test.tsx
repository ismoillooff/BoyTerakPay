import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";

import { DisputesPage, OperationDetailPage, OperationsListPage, ReportsPage } from "../OperationsPages";

const auth = vi.hoisted(() => ({
  can: vi.fn<(permission: string) => boolean>(() => false),
  hasRole: vi.fn(() => false),
  session: null,
}));
vi.mock("@/features/auth/AuthProvider", () => ({ useAuth: () => auth }));

/** Sahifalar toast ishlatadi — provider bilan o'raymiz. */
function renderPage(ui: ReactElement, initialEntries?: string[]) {
  return render(<ToastProvider><MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter></ToastProvider>);
}

function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}

const PAYMENT_ID = "11111111-1111-1111-1111-111111111111";

const payment = {
  public_id: PAYMENT_ID,
  created_at: "2026-09-15T10:00:00Z",
  paid_at: "2026-09-15T10:00:00Z",
  business_date: "2026-09-15",
  amount_tiyin: 100000,
  method: "ONLINE",
  provider: "CLICK",
  source: "SELLER_ONLINE",
  status: "CONFIRMED",
  seller_name: "Ali",
  market_place_code: "A-024",
  provider_transaction_id: "tx-1",
  note: "",
  failure_reason: null,
  reversal_reason: null,
  reversed_at: null,
  collected_by: null,
  allocations: [],
  allocated_tiyin: 100000,
  credit_entries: [],
  credited_tiyin: 0,
  provider_transactions: [],
  webhook_events: [],
  notifications: [],
  audit_timeline: [],
  financial_timeline: [{ at: "2026-09-15T10:00:00Z", event: "CLICK_COMPLETED", source: "CLICK", detail: "SUCCEEDED" }],
  qr_session: null,
  cash_declaration: null,
  conservation: { amount_tiyin: 100000, allocated_tiyin: 100000, credited_tiyin: 0, balanced: true },
};

function renderDetail(kind: "payments" | "cash", path: string) {
  return renderPage(
    <Routes>
      <Route path={`/${kind}/:id`} element={<OperationDetailPage kind={kind} />} />
    </Routes>,
    [path],
  );
}

describe("Operatsion ro'yxatlar", () => {
  beforeEach(() => {
    auth.can.mockReturnValue(false);
    vi.restoreAllMocks();
  });

  it.each([
    ["payments", "To'lovlar"],
    ["qr", "QR to'lovlar"],
    ["cash", "Naqd e'lonlari"],
    ["handovers", "Kassaga topshirish"],
    ["cashbox", "Kassa jurnali"],
    ["support", "Murojaatlar"],
    ["issues", "Pattachi muammolari"],
  ] as const)("%s ro'yxati server natijasini jadvalda ko'rsatadi", async (kind, heading) => {
    vi.stubGlobal("fetch", vi.fn(() => json({
      count: 1, next: null, previous: null,
      results: [{
        public_id: "abc", reference: "HO-1", created_at: "2026-09-15T10:00:00Z", declared_at: "2026-09-15T10:00:00Z",
        last_message_at: "2026-09-15T10:00:00Z", expires_at: "2026-09-15T11:00:00Z", business_date: "2026-09-15",
        seller_name: "Ali", seller: "Ali", collector: "Javlon", market: "Boyterak", shop: "A-024", sector: "A",
        amount_tiyin: 100000, status: "CONFIRMED", entry_type: "HANDOVER", method: "CASH", source: "COLLECTOR_CASH",
        category: "OTHER", subject: "Savol", description: "", counted_amount_tiyin: null, open_count: 0,
      }],
    })));
    renderPage(<OperationsListPage kind={kind} />);
    expect(screen.getByRole("heading", { name: heading })).toBeInTheDocument();
    expect(await screen.findByRole("table")).toBeInTheDocument();
  });

  it("qidiruvni debounce qilib server so'roviga uzatadi", async () => {
    const fetchMock = vi.fn((_input: RequestInfo | URL) => json({ count: 0, next: null, previous: null, results: [] }));
    vi.stubGlobal("fetch", fetchMock);
    renderPage(<OperationsListPage kind="payments" />);
    await userEvent.type(screen.getByLabelText("Qidirish"), "PAY-10");
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => String(url).includes("q=PAY-10"))).toBe(true), { timeout: 1500 });
  });

  it("holat filtrida xom kod emas, o'qiladigan nom ko'rinadi", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json({ count: 0, next: null, previous: null, results: [] })));
    renderPage(<OperationsListPage kind="payments" />);
    expect(screen.getByRole("option", { name: "Tasdiqlangan" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "CONFIRMED" })).not.toBeInTheDocument();
  });

  it("server xatosini operatorga ko'rsatadi", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json({ error: { message: "Server tekshiruvi muvaffaqiyatsiz" } }, 500)));
    renderPage(<OperationsListPage kind="cash" />);
    expect(await screen.findByText("Ma'lumot yuklanmadi")).toBeInTheDocument();
  });

  it("403 da «ruxsat yo'q» holatini ko'rsatadi", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json({ error: { code: "permission_denied", message: "x" } }, 403)));
    renderPage(<OperationsListPage kind="cash" />);
    expect(await screen.findByText(/ruxsatingiz yo'q/i)).toBeInTheDocument();
  });

  it("kassa tuzatish tugmasi faqat cashbox.adjust ruxsati bilan ko'rinadi", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json({ count: 0, next: null, previous: null, results: [], summary: { balance_tiyin: 0, entry_count: 0 } })));
    const { unmount } = renderPage(<OperationsListPage kind="cashbox" />);
    expect(screen.queryByRole("button", { name: "Tuzatish" })).not.toBeInTheDocument();
    unmount();
    auth.can.mockImplementation((p) => p === "cashbox.adjust");
    renderPage(<OperationsListPage kind="cashbox" />);
    expect(screen.getByRole("button", { name: "Tuzatish" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bankka topshirish" })).toBeInTheDocument();
  });
});

describe("To'lov tafsiloti", () => {
  beforeEach(() => {
    auth.can.mockReturnValue(false);
    vi.restoreAllMocks();
  });

  it("Auditor uchun reversal formasini yashiradi", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json(payment)));
    renderDetail("payments", `/payments/${PAYMENT_ID}`);
    expect(await screen.findByText("Kunlarga taqsimlangan")).toBeInTheDocument();
    expect(screen.queryByText(/reversal\)/i)).not.toBeInTheDocument();
  });

  it("reversal sabab va to'lov ID tasdig'ini talab qiladi", async () => {
    auth.can.mockImplementation((p) => p === "payment.reverse");
    vi.stubGlobal("fetch", vi.fn(() => json(payment)));
    renderDetail("payments", `/payments/${PAYMENT_ID}`);
    expect(await screen.findByText("To'lovni bekor qilish (reversal)")).toBeInTheDocument();
    const submit = screen.getByRole("button", { name: "Reversal qilish" });
    expect(submit).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Sabab/), "Xato to'lov");
    expect(submit).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/to'lov ID/), PAYMENT_ID);
    expect(submit).toBeEnabled();
  });

  it("moliyaviy timeline'ni ko'rsatadi", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json(payment)));
    renderDetail("payments", `/payments/${PAYMENT_ID}`);
    await userEvent.click(await screen.findByRole("tab", { name: /Moliyaviy timeline/ }));
    expect(screen.getByText("CLICK_COMPLETED")).toBeInTheDocument();
  });

  it("naqd nizosi yechimi faqat ruxsat bilan va DISPUTED holatda", async () => {
    auth.can.mockImplementation((p) => p === "cash.dispute_resolve");
    vi.stubGlobal("fetch", vi.fn(() => json({
      public_id: "c1", declared_at: "2026-09-15T10:00:00Z", business_date: "2026-09-15", seller: "Ali", shop: "A-024", sector: "A",
      collector: "Javlon", amount_tiyin: 500000, status: "DISPUTED", source: "SELLER", resolved_at: null,
      rejection_reason: "NOT_RECEIVED", rejection_note: "", payment_public_id: null, audit_timeline: [],
    })));
    renderDetail("cash", "/cash/c1");
    expect(await screen.findByText("Nizoni hal qilish")).toBeInTheDocument();
    expect(screen.getByText("Pulni olmadim")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Amalni tasdiqlash" })).toBeDisabled();
  });
});

describe("Nizolar va hisobotlar", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("nizolar navbati ikkala turni ko'rsatadi", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json({
      count: 2,
      results: [
        { kind: "CASH", public_id: "c1", declared_at: "2026-09-15T10:00:00Z", seller: "Ali", collector: "Javlon", amount_tiyin: 100000, rejection_reason: "WRONG_AMOUNT" },
        { kind: "HANDOVER", public_id: "h1", created_at: "2026-09-15T10:00:00Z", collector: "Javlon", cashier: "Kassir", reference: "HO-5", amount_tiyin: 200000, mismatch_tiyin: 5000, dispute_note: "kam" },
      ],
    })));
    renderPage(<DisputesPage />);
    expect(await screen.findByText("Noto'g'ri summa")).toBeInTheDocument();
    expect(screen.getByText(/Topshiriq HO-5/)).toBeInTheDocument();
  });

  it("hisobot server metrikasi, grafik va eksportni ko'rsatadi", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json({
      payments: { count: 1, amount_tiyin: 100000 }, confirmed: { count: 1, amount_tiyin: 100000 }, reversed: { count: 0, amount_tiyin: 0 },
      cashbox: { balance_tiyin: 0, entries: 0 },
      core: { billed_tiyin: 200000, collected_tiyin: 100000, outstanding_tiyin: 100000, collection_rate: 50, advance_tiyin: 0, pending_tiyin: 0 },
      by_method: [{ method: "ONLINE", amount_tiyin: 100000, count: 1 }], by_provider: [], by_collector: [], by_market_sector: [],
      by_day: [{ business_date: "2026-09-15", amount_tiyin: 100000, count: 1 }],
    })));
    renderPage(<ReportsPage />);
    expect(await screen.findByText("Kunlik yig'im")).toBeInTheDocument();
    expect(screen.getByText("Naqd va online taqsimoti")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "CSV eksport" })).toBeInTheDocument();
  });
});

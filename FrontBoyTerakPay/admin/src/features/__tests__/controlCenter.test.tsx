/**
 * Operatsion markaz: pattachi 360° (ledger), topshiriq amallari, naqd zanjiri,
 * ish navbati, risk, faollik, texnik xizmat, kalendar, ommaviy tarif, qarz izi.
 *
 * Fetch URL bo'yicha mock qilinadi; yozuv amallarida so'rov tanasi (tiyin
 * butun son, tasdiqlash qiymati) ham tekshiriladi.
 */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { exportPath } from "@/components/ExportButton";
import { ToastProvider } from "@/components/Toast";
import { HandoverActions } from "@/features/cashchain/HandoverActions";
import { CashChainPage } from "@/features/center/CashChainPage";
import { ActivityPage, RiskPage, WorkQueuePage } from "@/features/center/CenterPages";
import { Collector360Page } from "@/features/collectors/Collector360";
import { CollectorsPage } from "@/features/collectors/CollectorPages";
import { DebtTracePanel } from "@/features/finance/DebtTrace";
import { BulkRateModal } from "@/features/structure/BulkRateModal";
import { CalendarExceptionsPage, MaintenancePage } from "@/features/system/SystemPages";

const auth = vi.hoisted(() => ({
  can: vi.fn<(permission: string) => boolean>(() => true),
  hasRole: vi.fn(() => false),
  session: { user: { public_id: "self-id", full_name: "Kassir Men" }, permissions: [], roles: [], scope: { market_ids: [], sector_ids: [] } },
}));
vi.mock("@/features/auth/AuthProvider", () => ({ useAuth: () => auth }));
const LOOKUPS = vi.hoisted(() => ({
  markets: [{ id: 1, code: "BT", name: "Boyterak" }],
  sectors: [{ id: 3, code: "A", name: "A sektor", market_id: 1, is_active: true }],
  collectors: [{ id: 12, full_name: "Pattachi Bir" }],
  cashiers: [{ id: 20, full_name: "Kassir Bir" }],
  providers: [],
}));
vi.mock("@/lib/lookups", () => ({
  useLookups: () => ({
    lookups: LOOKUPS,
    loading: false,
    reload: () => undefined,
    marketName: (id: unknown) => LOOKUPS.markets.find((m) => String(m.id) === String(id))?.name ?? null,
    sectorsOf: (marketId: unknown) => LOOKUPS.sectors.filter((s) => !marketId || String(s.market_id) === String(marketId)),
  }),
  LookupsProvider: ({ children }: { children: ReactElement }) => children,
}));

type Routes = Record<string, unknown>;

function mockApi(routes: Routes) {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://x");
    const method = (init?.method ?? "GET").toUpperCase();
    const key = Object.keys(routes).find((path) => {
      const [m, p] = path.includes(" ") ? path.split(" ") : ["GET", path];
      return m === method && url.pathname.endsWith(p);
    });
    const body = key ? routes[key] : { error: { message: "topilmadi" } };
    return Promise.resolve(new Response(JSON.stringify(body), { status: key ? 200 : 404, headers: { "Content-Type": "application/json" } }));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function postBody(fetchMock: ReturnType<typeof mockApi>, path: string): Record<string, unknown> | null {
  const call = fetchMock.mock.calls.find(([input, init]) => String(input).includes(path) && (init?.method ?? "GET").toUpperCase() === "POST");
  return call ? JSON.parse(String(call[1]?.body)) : null;
}

function renderAt(path: string, pattern: string, element: ReactElement) {
  return render(
    <ToastProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path={pattern} element={element} />
        </Routes>
      </MemoryRouter>
    </ToastProvider>,
  );
}

beforeEach(() => {
  vi.restoreAllMocks();
  auth.can.mockImplementation(() => true);
});

// ================================================================ pattachi 360°
const overview = {
  collector: { id: 12, public_id: "col-1", full_name: "Pattachi Bir", phone: "+998901112233", status: "ACTIVE", telegram_linked: true, markets: ["Boyterak"], sectors: [{ id: 3, code: "A", name: "A sektor" }], last_activity_at: null },
  kpis: {
    collected_today_tiyin: 30_000_000, collected_week_tiyin: 30_000_000, collected_month_tiyin: 30_000_000,
    in_hand_tiyin: 20_000_000, handed_over_today_tiyin: 10_000_000, handed_over_total_tiyin: 10_000_000,
    pending_handover_tiyin: 0, pending_handover_count: 0, disputed_handover_count: 0,
    waiting_declaration_count: 1, waiting_declaration_tiyin: 5_000_000, rejected_declaration_count: 0, declaration_count: 1,
    disputed_declaration_count: 0, debtor_shop_count: 2, assigned_shop_count: 10, visited_today: 4, unvisited_today: 6,
    efficiency_pct: 40, rank: 1, rank_of: 3,
  },
  alerts: [{ severity: "high", title: "Qo'lidagi naqd chegaradan oshgan", detail: "Chegara 100000 so'm" }],
};

describe("Pattachi 360°", () => {
  it("umumiy: qo'ldagi naqd va ogohlantirish", async () => {
    mockApi({ "/admin/collectors/col-1/overview/": overview });
    renderAt("/collectors/col-1", "/collectors/:id", <Collector360Page />);
    expect(await screen.findByRole("heading", { name: "Pattachi Bir" })).toBeInTheDocument();
    expect(screen.getByText("Qo'lidagi naqd chegaradan oshgan")).toBeInTheDocument();
    expect(screen.getByText("200 ming")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Qoldiq jurnali/ })).toBeInTheDocument();
  });

  it("qoldiq jurnali har qatordan keyingi qoldiqni va formula mosligini ko'rsatadi", async () => {
    mockApi({
      "/admin/collectors/col-1/overview/": overview,
      "/admin/collectors/col-1/cash-ledger/": {
        opening_balance_tiyin: 0, closing_balance_tiyin: 20_000_000, totals: { in_tiyin: 30_000_000, out_tiyin: 10_000_000 },
        current_balance_tiyin: 20_000_000, consistent: true, pending_handover_tiyin: 0, disputed_handover_tiyin: 0,
        count: 2, page: 1, page_size: 50,
        results: [
          { at: "2026-09-21T10:00:00Z", type: "HANDOVER_CONFIRMED", direction: "OUT", amount_tiyin: 10_000_000, effect_tiyin: -10_000_000, balance_after_tiyin: 20_000_000, source_type: "HANDOVER", source_public_id: "h1", link: "/handovers/h1", seller: null, shop: null, reference: "HO-1", note: "HO-1 qabul qilindi" },
          { at: "2026-09-21T08:00:00Z", type: "CASH_COLLECTED", direction: "IN", amount_tiyin: 30_000_000, effect_tiyin: 30_000_000, balance_after_tiyin: 30_000_000, source_type: "PAYMENT", source_public_id: "p1", link: "/payments/p1", seller: "Ali", shop: "A-1", note: "Naqd qabul qilindi" },
        ],
      },
    });
    renderAt("/collectors/col-1?tab=ledger", "/collectors/:id", <Collector360Page />);
    expect(await screen.findByText("formula bilan mos")).toBeInTheDocument();
    expect(screen.getByText("Kassir qabul qildi")).toBeInTheDocument();
    expect(screen.getByText("Naqd qabul qilindi", { selector: "a" })).toBeInTheDocument();
    expect(screen.getAllByText("300 000").length).toBeGreaterThan(0);
  });

  it("cashbox.view bo'lmasa naqd tablari yashirin", async () => {
    auth.can.mockImplementation((p) => p !== "cashbox.view");
    mockApi({ "/admin/collectors/col-1/overview/": { ...overview, kpis: { ...overview.kpis, in_hand_tiyin: null } } });
    renderAt("/collectors/col-1", "/collectors/:id", <Collector360Page />);
    expect(await screen.findByRole("heading", { name: "Pattachi Bir" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /Qoldiq jurnali/ })).not.toBeInTheDocument();
    expect(screen.getByText(/cashbox.view ruxsatini talab qiladi/)).toBeInTheDocument();
  });

  it("qamrovdan tashqari pattachi — topilmadi", async () => {
    mockApi({});
    renderAt("/collectors/x", "/collectors/:id", <Collector360Page />);
    expect(await screen.findByText("Pattachi topilmadi")).toBeInTheDocument();
  });
});

// ================================================================ topshiriq amallari
describe("Topshiriq amallari", () => {
  const row = { public_id: "h1", reference: "HO-77", collector: "Pattachi Bir", amount_tiyin: 10_000_000, status: "PENDING" };

  it("qabul qilish raqamni qo'lda kiritmaguncha bloklangan", async () => {
    const fetchMock = mockApi({ "POST /admin/handovers/h1/accept/": { ...row, status: "CONFIRMED" } });
    const done = vi.fn();
    render(<ToastProvider><MemoryRouter><HandoverActions row={row} onDone={done} /></MemoryRouter></ToastProvider>);
    await userEvent.click(screen.getByRole("button", { name: "Qabul qilish" }));
    const dialog = screen.getByRole("dialog");
    const submit = within(dialog).getByRole("button", { name: "Tasdiqlash" });
    expect(submit).toBeDisabled();
    await userEvent.type(within(dialog).getByRole("textbox"), "HO-77");
    expect(submit).toBeEnabled();
    await userEvent.click(submit);
    await waitFor(() => expect(done).toHaveBeenCalled());
    expect(postBody(fetchMock, "/accept/")).toEqual({ confirmation: "HO-77" });
  });

  it("nizo: sanalgan summa butun tiyinda yuboriladi", async () => {
    const fetchMock = mockApi({ "POST /admin/handovers/h1/dispute/": { ...row, status: "DISPUTED" } });
    const done = vi.fn();
    render(<ToastProvider><MemoryRouter><HandoverActions row={row} onDone={done} /></MemoryRouter></ToastProvider>);
    await userEvent.click(screen.getByRole("button", { name: "Summa mos emas" }));
    const dialog = screen.getByRole("dialog");
    const [amount, note] = within(dialog).getAllByRole("textbox");
    await userEvent.type(amount, "95000");
    await userEvent.type(note, "5 ming kam");
    await userEvent.click(within(dialog).getByRole("button", { name: "Tasdiqlash" }));
    await waitFor(() => expect(done).toHaveBeenCalled());
    expect(postBody(fetchMock, "/dispute/")).toEqual({ counted_amount_tiyin: 9_500_000, note: "5 ming kam" });
  });

  it("ruxsat bo'lmasa amallar ko'rinmaydi; PENDING emas — ham", () => {
    auth.can.mockReturnValue(false);
    const { container, rerender } = render(<ToastProvider><MemoryRouter><HandoverActions row={row} onDone={vi.fn()} /></MemoryRouter></ToastProvider>);
    expect(container.querySelector("button")).toBeNull();
    auth.can.mockReturnValue(true);
    rerender(<ToastProvider><MemoryRouter><HandoverActions row={{ ...row, status: "CONFIRMED" }} onDone={vi.fn()} /></MemoryRouter></ToastProvider>);
    expect(container.querySelector("button")).toBeNull();
  });
});

// ================================================================ naqd zanjiri
describe("Naqd zanjiri", () => {
  it("bosqichlarni ko'rsatadi va nizo ogohlantiradi", async () => {
    mockApi({
      "/admin/cash-chain/board/": {
        date_from: "2026-09-21", date_to: "2026-09-21", cash_chain_available: true,
        stages: [
          { key: "declared", label: "Sotuvchi e'lon qildi", count: 2, amount_tiyin: 10_000_000, kind: "now", link: "/cash", hint: "kutmoqda" },
          { key: "holding", label: "Pattachilar qo'lida", count: 0, amount_tiyin: 20_000_000, kind: "now", link: "/collectors", hint: "" },
        ],
        disputed_handovers: { count: 1, amount_tiyin: 5_000_000 },
      },
    });
    renderAt("/cash-chain", "/cash-chain", <CashChainPage />);
    expect(await screen.findByText("Sotuvchi e'lon qildi")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Pattachilar qo'lida/ })).toHaveAttribute("href", "/collectors");
    expect(screen.getByText(/1 ta nizoli topshiriq/)).toBeInTheDocument();
  });

  it("cashbox.view bo'lmasa — ruxsat yo'q holati", () => {
    auth.can.mockReturnValue(false);
    mockApi({});
    renderAt("/cash-chain", "/cash-chain", <CashChainPage />);
    expect(screen.getByText("Bu bo'limga ruxsatingiz yo'q")).toBeInTheDocument();
  });
});

// ================================================================ markaz
describe("Ish navbati, risk, faollik", () => {
  it("ish navbati elementlari va turlar", async () => {
    mockApi({
      "/admin/work-queue/": {
        count: 1, page: 1, page_size: 50,
        results: [{ category: "pending_handover", priority: "high", title: "HO-5 kassir tasdig'ini kutmoqda", object: "Pattachi Bir", detail: "2 soat", amount_tiyin: 10_000_000, created_at: "2026-09-21T05:00:00Z", age_seconds: 7200, responsible_role: "CASHIER", action: "Qabul qilish", link: "/handovers/h5" }],
        summary: { pending_handover: { count: 1, high: 1, amount_tiyin: 10_000_000 } },
        categories: { pending_handover: "Topshiriq" },
      },
    });
    renderAt("/work-queue", "/work-queue", <WorkQueuePage />);
    expect(await screen.findByText("HO-5 kassir tasdig'ini kutmoqda")).toBeInTheDocument();
    expect(screen.getByText("Kassir")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Qabul qilish →" })).toHaveAttribute("href", "/handovers/h5");
  });

  it("risk qarori izoh bilan yuboriladi", async () => {
    const event = { key: "COLLECTOR_BALANCE_HIGH:12", type: "COLLECTOR_BALANCE_HIGH", severity: "high", title: "Pattachi qoldig'i yuqori", reason: "300 000 so'm", entity: "Pattachi Bir", link: "/collectors/col-1", amount_tiyin: 30_000_000, first_seen: null, last_seen: null, fingerprint: "f", score: 90, status: "OPEN", review: null };
    const fetchMock = mockApi({
      "/admin/risk/overview/": { count: 1, page: 1, page_size: 25, results: [event], summary: { open: 1, high_open: 1, acknowledged: 0, resolved: 0, by_type: { COLLECTOR_BALANCE_HIGH: 1 } }, types: { COLLECTOR_BALANCE_HIGH: "Pattachi qoldig'i chegaradan yuqori" } },
      "POST /review/": { key: event.key, status: "ACKNOWLEDGED" },
    });
    renderAt("/risk", "/risk", <RiskPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Qaror" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByRole("textbox"), "Pattachi bilan gaplashildi");
    await userEvent.click(within(dialog).getByRole("button", { name: "Saqlash" }));
    await waitFor(() => expect(postBody(fetchMock, "/review/")).toEqual({ status: "ACKNOWLEDGED", note: "Pattachi bilan gaplashildi" }));
  });

  it("faollik lentasi kim nima qilganini ko'rsatadi", async () => {
    mockApi({
      "/admin/activity/": {
        count: 1, next: null, previous: null, types: ["payments", "cash"],
        results: [{ id: 1, created_at: "2026-09-21T06:00:00Z", action: "HANDOVER_CONFIRMED", outcome: "SUCCESS", actor_label: "Kassir Bir", actor_role: "CASHIER", telegram_user_id: null, entity_type: "CashHandover", entity_id: "5", metadata: {}, request_id: "", before: null, after: null, ip_address: null, category: "handovers", label: "Topshiriq tasdiqlandi" }],
      },
    });
    renderAt("/activity", "/activity", <ActivityPage />);
    expect(await screen.findByText("Kassir Bir")).toBeInTheDocument();
    expect(screen.getByText(/Topshiriq tasdiqlandi/)).toBeInTheDocument();
  });
});

// ================================================================ tizim
const maintenance = {
  database: { size_bytes: 5_242_880, wal_bytes: 0, shm_bytes: 0 },
  cache: { backend: "DatabaseCache", entries: 12, max_entries: 5000 },
  backups: [{ name: "boyterak-20260921.sqlite3", size_bytes: 4_000_000, checksum_file: true }],
  latest_backup_at: new Date().toISOString(),
  offsite_enabled: false,
  retention_days: 14,
  services: [{ unit: "boyterakpay-api", active: "active", sub: "running", since: "Mon" }],
  notes: [],
  can_trigger_backup: false,
};

describe("Texnik xizmat va kalendar", () => {
  it("zaxira tugmasi faqat tizim roliga", async () => {
    mockApi({ "/admin/maintenance/": maintenance });
    const { unmount } = renderAt("/maintenance", "/maintenance", <MaintenancePage />);
    expect(await screen.findByText("boyterakpay-api")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Hozir zaxira olish" })).not.toBeInTheDocument();
    unmount();
    mockApi({ "/admin/maintenance/": { ...maintenance, can_trigger_backup: true } });
    renderAt("/maintenance", "/maintenance", <MaintenancePage />);
    expect(await screen.findByRole("button", { name: "Hozir zaxira olish" })).toBeInTheDocument();
  });

  it("kalendar istisnosi: boshqa stavka tiyinda yuboriladi", async () => {
    const fetchMock = mockApi({
      "/admin/billing/calendar-exceptions/": { count: 0, page: 1, page_size: 25, results: [] },
      "POST /admin/billing/calendar-exceptions/": { id: 1 },
    });
    renderAt("/calendar", "/calendar", <CalendarExceptionsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Istisno qo'shish" }));
    const dialog = screen.getByRole("dialog");
    const selects = within(dialog).getAllByRole("combobox");
    await userEvent.selectOptions(selects[0], "1");
    await userEvent.selectOptions(selects[1], "ALTERNATE_RATE");
    const inputs = within(dialog).getAllByRole("textbox");
    await userEvent.type(inputs[0], "25000");
    await userEvent.type(inputs[1], "Bayram");
    await userEvent.click(within(dialog).getByRole("button", { name: "Saqlash" }));
    await waitFor(() => expect(postBody(fetchMock, "/calendar-exceptions/")).toMatchObject({ market_id: 1, kind: "ALTERNATE_RATE", alternate_rate_tiyin: 2_500_000, reason: "Bayram" }));
  });
});

// ================================================================ ommaviy tarif
describe("Ommaviy tarif", () => {
  it("avval preview, keyin sabab bilan qo'llash", async () => {
    const preview = {
      preview: true,
      summary: { contracts: 2, eligible: 1, daily_delta_tiyin: 500_000, monthly_delta_tiyin: 15_000_000 },
      results: [
        { contract_public_id: "c1", place: "A-1", seller: "Ali", current_tiyin: 5_000_000, new_tiyin: 5_500_000, delta_tiyin: 500_000, eligible: true, skip_reason: null },
        { contract_public_id: "c2", place: "A-2", seller: "Vali", current_tiyin: null, new_tiyin: null, delta_tiyin: null, eligible: false, skip_reason: "Stavka jadvalida xato" },
      ],
    };
    const fetchMock = mockApi({ "POST /admin/rates/bulk-change/": preview });
    const done = vi.fn();
    render(<ToastProvider><MemoryRouter><BulkRateModal onClose={vi.fn()} onDone={done} /></MemoryRouter></ToastProvider>);
    const dialog = screen.getByRole("dialog");
    await userEvent.selectOptions(within(dialog).getAllByRole("combobox")[0], "1");
    await userEvent.type(within(dialog).getAllByRole("textbox")[0], "10");
    await userEvent.click(within(dialog).getByRole("button", { name: "Natijani ko'rish" }));
    expect(await within(dialog).findByText("Stavka jadvalida xato")).toBeInTheDocument();
    expect(postBody(fetchMock, "/bulk-change/")).toMatchObject({ market_id: 1, mode: "percent", percent: 10, preview: true });
    const apply = within(dialog).getByRole("button", { name: "1 ta shartnomaga qo'llash" });
    expect(apply).toBeDisabled();
    const inputs = within(dialog).getAllByRole("textbox");
    await userEvent.type(inputs[inputs.length - 1], "Yillik indeksatsiya");
    await userEvent.click(apply);
    await waitFor(() => expect(done).toHaveBeenCalled());
    const last = fetchMock.mock.calls.filter(([, init]) => init?.method === "POST").pop();
    expect(JSON.parse(String(last?.[1]?.body))).toMatchObject({ preview: false, reason: "Yillik indeksatsiya" });
  });
});

// ================================================================ qarz izi
describe("Qarz izi", () => {
  it("kun → to'lov → pattachi izini ochadi", async () => {
    mockApi({
      "/admin/sellers/u1/debt-trace/": {
        count: 1, next: null, previous: null, as_of: "2026-09-21",
        summary: { outstanding_tiyin: 2_000_000, open_charges: 1 },
        aging: [{ key: "d1_3", amount_tiyin: 2_000_000, charge_count: 1, debtor_count: 1, share_pct: 100 }],
        results: [{
          public_id: "ch1", billing_date: "2026-09-20", contract_public_id: "c1", place: "A-1", rate_tiyin: 5_000_000, discount_tiyin: 0,
          payable_tiyin: 5_000_000, paid_tiyin: 3_000_000, remaining_tiyin: 2_000_000, status: "PARTIAL", source: "BILLING", age_days: 1, note: "",
          allocations: [{ payment_public_id: "pay-12345678", amount_tiyin: 3_000_000, counted: true, payment_status: "CONFIRMED", method: "CASH", provider: null, source: "COLLECTOR_CASH", collector: "Pattachi Bir", paid_at: "2026-09-20T09:00:00Z" }],
        }],
      },
    });
    render(<ToastProvider><MemoryRouter><DebtTracePanel endpoint="/admin/sellers/u1/debt-trace/" /></MemoryRouter></ToastProvider>);
    await userEvent.click(await screen.findByText("A-1"));
    expect(screen.getByText("Pattachi Bir")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "pay-1234 →" })).toHaveAttribute("href", "/payments/pay-12345678");
  });
});

describe("Eksport yo'li", () => {
  it("sahifalashni olib tashlab export=csv qo'shadi", () => {
    expect(exportPath("/admin/payments/?status=CONFIRMED&page=3&page_size=25")).toBe("/admin/payments/?status=CONFIRMED&export=csv");
    expect(exportPath("/admin/cash-chain/ledger/")).toBe("/admin/cash-chain/ledger/?export=csv");
  });
});

describe("Pattachilar ro'yxati", () => {
  it("jami ko'rsatkichlar va qo'ldagi naqd kassirdagi topshiriq bilan", async () => {
    const base = { status: "ACTIVE", telegram_linked: true, markets: ["Boyterak"], sectors: [{ id: 3, code: "A", name: "A" }], assigned_shops: 3, remaining_tiyin: 0, cash_collected_tiyin: 0, cash_payment_count: 0, online_portfolio_tiyin: 0, available_to_hand_over_tiyin: 0, dispute_count: 0, open_issue_count: 0, last_activity_at: null };
    mockApi({
      "/admin/analytics/collectors/": {
        count: 2, page: 1, page_size: 200, period: {},
        results: [
          { ...base, id: 1, public_id: "c1", full_name: "Hayotbek Patta", phone: "+998901234567", expected_tiyin: 10_000_000, collected_tiyin: 5_000_000, collection_rate: 50, cash_in_hand_tiyin: 80_000_000, pending_handover_tiyin: 80_000_000, pending_handover_count: 1, portfolio_debt_tiyin: 100_000_000 },
          { ...base, id: 2, public_id: "c2", full_name: "Javlon Karimov", phone: "+998907654321", telegram_linked: false, expected_tiyin: 10_000_000, collected_tiyin: 10_000_000, collection_rate: 100, cash_in_hand_tiyin: 0, pending_handover_tiyin: 0, pending_handover_count: 0, portfolio_debt_tiyin: 0 },
        ],
      },
    });
    renderAt("/collectors", "/collectors", <CollectorsPage />);
    expect(await screen.findByText("Hayotbek Patta")).toBeInTheDocument();
    expect(screen.getByText("75,0%")).toBeInTheDocument();
    expect(screen.getByText(/kassirda 800 ming ×1/)).toBeInTheDocument();
    expect(screen.getByText("Telegram yo'q")).toBeInTheDocument();
  });
});

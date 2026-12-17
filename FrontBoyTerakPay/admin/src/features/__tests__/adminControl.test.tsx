/**
 * Admin nazorat (2026-09-23 audit): Sotuvchi 360 nazorat bloki, sotuvchi
 * filtrlari va eksporti, Pattachi 360 bugungi reja, audit kanali va
 * topshirilgan naqd reversal'ida ongli tasdiq.
 */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { AuditTable } from "@/features/audit/AuditPage";
import { Collector360Page } from "@/features/collectors/Collector360";
import { ReverseForm } from "@/features/payments/PaymentPages";
import { UserDetailPage } from "@/features/people/UserDetailPage";
import { UsersTable } from "@/features/people/UsersTable";
import type { AuditRow } from "@/lib/types";

const auth = vi.hoisted(() => ({
  can: vi.fn<(permission: string) => boolean>(() => true),
  hasRole: vi.fn(() => false),
  session: { user: { public_id: "self-id", full_name: "Admin" }, permissions: [], roles: [], scope: { market_ids: [], sector_ids: [] } },
}));
vi.mock("@/features/auth/AuthProvider", () => ({ useAuth: () => auth }));

type RouteMap = Record<string, unknown | ((url: URL, init?: RequestInit) => Response)>;

function mockApi(routes: RouteMap) {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://x");
    const method = (init?.method ?? "GET").toUpperCase();
    const key = Object.keys(routes).find((path) => {
      const [m, p] = path.includes(" ") ? path.split(" ") : ["GET", path];
      return m === method && url.pathname.endsWith(p);
    });
    const value = key ? routes[key] : undefined;
    if (typeof value === "function") return Promise.resolve(value(url, init));
    const body = key ? value : { error: { message: "topilmadi" } };
    return Promise.resolve(new Response(JSON.stringify(body), { status: key ? 200 : 404, headers: { "Content-Type": "application/json" } }));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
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

// ================================================================ Sotuvchi 360
const sellerDetail = {
  public_id: "seller-1",
  full_name: "Ali Valiyev",
  phone_normalized: "+998901234567",
  status: "ACTIVE",
  telegram_link_status: "LINKED",
  telegram_user_id: 1,
  telegram_linked_at: null,
  roles: ["SELLER"],
  places: ["A-024"],
  created_at: "2026-01-01T00:00:00Z",
  last_login: null,
  notes: "",
  telegram_events: [],
  role_assignments: [],
  tenants: [{ id: 5, public_id: "t-5", display_name: "Ali", market: "Boyterak", market_id: 1, status: "ACTIVE" }],
  contracts: [],
  collector: null,
  cashier: null,
  finance: { outstanding_tiyin: 10_000_000, available_credit_tiyin: 0, unpaid_charge_count: 2, overdue_days: 1, confirmed_payment_count: 3, last_payment_at: null },
  seller_control: {
    as_of: "2026-09-23",
    today_charge_tiyin: 5_000_000,
    today_charge_count: 1,
    places: [
      { contract_public_id: "c-1", market_place: "A-024", sector: "A", market: "Boyterak", trade_type: "Kiyim", daily_rate_tiyin: 5_000_000, collector: { public_id: "col-1", full_name: "Javlon Karimov" } },
      { contract_public_id: "c-2", market_place: "A-025", sector: "A", market: "Boyterak", trade_type: null, daily_rate_tiyin: 3_000_000, collector: null },
    ],
    payments: {
      by_channel: { cash: { confirmed_count: 2, confirmed_tiyin: 30_000_000 }, qr: { confirmed_count: 0, confirmed_tiyin: 0 }, online: { confirmed_count: 1, confirmed_tiyin: 7_000_000 } },
      reversed: { count: 1, tiyin: 2_000_000 },
      pending: { count: 0, tiyin: 0 },
    },
    cash_declarations: {
      WAITING_COLLECTOR_CONFIRMATION: { count: 1, tiyin: 2_000_000 },
      COLLECTOR_CONFIRMED: { count: 4, tiyin: 0 },
      DISPUTED: { count: 1, tiyin: 0 },
      REJECTED: { count: 0, tiyin: 0 },
      CANCELLED: { count: 2, tiyin: 0 },
    },
  },
  active_sessions: 0,
  audit_timeline: [],
};

describe("Sotuvchi 360 — nazorat bloki", () => {
  it("mas'ul pattachi, bugungi hisoblanma va so'rovlar holatini ko'rsatadi", async () => {
    mockApi({ "/admin/users/seller-1/": sellerDetail });
    renderAt("/sellers/seller-1", "/sellers/:id", <UserDetailPage backTo="/sellers" backLabel="Sotuvchilar" />);

    expect(await screen.findByText("Savdo joylari va mas'ul pattachi")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Javlon Karimov" })).toHaveAttribute("href", "/collectors/col-1");
    // Pattachisiz joy ochiq ko'rinadi.
    expect(screen.getByText("Biriktirilmagan")).toBeInTheDocument();
    expect(screen.getByText("Bugungi hisoblanma")).toBeInTheDocument();
    expect(screen.getByText("Bekor qilingan (reversal)")).toBeInTheDocument();

    const requests = screen.getByText("«Naqd berdim» so'rovlari").closest("section") ?? document.body;
    const waiting = within(requests as HTMLElement).getByRole("link", { name: "Kutilmoqda" });
    expect(waiting).toHaveAttribute("href", "/sellers/seller-1?tab=cash&status=WAITING_COLLECTOR_CONFIRMATION");
  });

  it("nazorat bloki bo'lmasa (qamrovdan tashqari) sahifa buzilmaydi", async () => {
    mockApi({ "/admin/users/seller-1/": { ...sellerDetail, seller_control: null } });
    renderAt("/sellers/seller-1", "/sellers/:id", <UserDetailPage />);
    expect(await screen.findByText("Joriy qarz")).toBeInTheDocument();
    expect(screen.queryByText("Savdo joylari va mas'ul pattachi")).not.toBeInTheDocument();
  });

  it("naqd so'rovlari tabi URL'dagi holat filtrini backendga uzatadi", async () => {
    const fetchMock = mockApi({
      "/admin/users/seller-1/": sellerDetail,
      "/admin/cash/": { count: 0, results: [] },
    });
    renderAt("/sellers/seller-1?tab=cash&status=DISPUTED", "/sellers/:id", <UserDetailPage />);
    await screen.findByText("Naqd e'loni yo'q");
    const call = fetchMock.mock.calls.map(([u]) => String(u)).find((u) => u.includes("/admin/cash/"));
    expect(call).toContain("status=DISPUTED");
    expect(call).toContain("seller=5");
  });
});

// ================================================================ Sotuvchilar ro'yxati
describe("Sotuvchilar ro'yxati — filtrlar", () => {
  it("savdo turi, pattachi va qarz filtrlarini so'rovga qo'shadi, CSV tugmasi bor", async () => {
    const fetchMock = mockApi({
      "/admin/users/": { count: 0, results: [] },
      "/admin/analytics/collectors/": { count: 1, results: [{ public_id: "col-1", full_name: "Javlon Karimov" }] },
    });
    renderAt("/sellers?market=1", "/sellers", <UsersTable role="SELLER" emptyTitle="Sotuvchi topilmadi" detailBase="/sellers" />);
    await screen.findByText("Sotuvchi topilmadi");

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Qarz"), "has");
    await screen.findByRole("option", { name: "Javlon Karimov" });
    await user.selectOptions(screen.getByLabelText("Pattachi"), "col-1");
    await user.type(screen.getByLabelText("Savdo turi"), "kiyim");

    await waitFor(() => {
      const last = fetchMock.mock.calls.map(([u]) => String(u)).filter((u) => u.includes("/admin/users/")).at(-1) ?? "";
      expect(last).toContain("debt=has");
      expect(last).toContain("collector=col-1");
      expect(last).toContain("trade_type=kiyim");
      expect(last).toContain("market=1");
      expect(last).toContain("role=SELLER");
    });
    expect(screen.getByRole("button", { name: /CSV/ })).toBeInTheDocument();
  });

  it("umumiy foydalanuvchilar ro'yxatida sotuvchi filtrlari ko'rinmaydi", async () => {
    mockApi({ "/admin/users/": { count: 0, results: [] } });
    renderAt("/users", "/users", <UsersTable emptyTitle="Foydalanuvchi topilmadi" />);
    await screen.findByText("Foydalanuvchi topilmadi");
    expect(screen.queryByLabelText("Qarz")).not.toBeInTheDocument();
  });
});

// ================================================================ Pattachi 360
describe("Pattachi 360 — bugungi reja", () => {
  it("reja, yig'ilgan naqd, qoldiq va e'lon holatlarini ko'rsatadi", async () => {
    mockApi({
      "/admin/collectors/col-1/overview/": {
        collector: { id: 12, public_id: "col-1", full_name: "Javlon Karimov", phone: "+998907654321", status: "ACTIVE", telegram_linked: true, markets: [], sectors: [], last_activity_at: null },
        kpis: {
          collected_today_tiyin: 2_000_000, collected_week_tiyin: 2_000_000, collected_month_tiyin: 2_000_000,
          in_hand_tiyin: 2_000_000, handed_over_today_tiyin: 0, handed_over_total_tiyin: 0,
          pending_handover_tiyin: 0, pending_handover_count: 0, disputed_handover_count: 0,
          waiting_declaration_count: 0, waiting_declaration_tiyin: 0, rejected_declaration_count: 0,
          confirmed_declaration_count: 7, cancelled_declaration_count: 3, declaration_count: 10,
          disputed_declaration_count: 0, debtor_shop_count: 1, assigned_shop_count: 4, visited_today: 1,
          unvisited_today: 3, efficiency_pct: 25, rank: 2, rank_of: 5,
          today_plan_tiyin: 5_000_000, today_remaining_tiyin: 3_000_000, portfolio_outstanding_tiyin: 9_000_000,
        },
        alerts: [],
      },
    });
    renderAt("/collectors/col-1", "/collectors/:id", <Collector360Page />);
    expect(await screen.findByText("Bugungi yig'im rejasi")).toBeInTheDocument();
    expect(screen.getByText("Rejadan qoldiq")).toBeInTheDocument();
    expect(screen.getByText("30 ming")).toBeInTheDocument();
    expect(screen.getByText("Sotuvchi bekor qilgan")).toBeInTheDocument();
  });
});

// ================================================================ audit kanali
describe("Audit — kanal", () => {
  it("har yozuvda kanal nishoni ko'rinadi", () => {
    const rows: AuditRow[] = [
      { id: 1, created_at: "2026-09-23T10:00:00Z", action: "CASH_DECLARED", outcome: "SUCCESS", actor_label: "Ali", actor_role: "", telegram_user_id: null, entity_type: "CashDeclaration", entity_id: "1", metadata: { channel: "telegram_bot" }, request_id: "r", before: null, after: null, ip_address: null, channel: "telegram_bot" },
      { id: 2, created_at: "2026-09-23T10:01:00Z", action: "USER_SUSPENDED", outcome: "SUCCESS", actor_label: "Admin", actor_role: "", telegram_user_id: null, entity_type: "User", entity_id: "2", metadata: {}, request_id: "r", before: null, after: null, ip_address: null, channel: "admin" },
    ];
    render(<MemoryRouter><AuditTable rows={rows} labels={new Map()} /></MemoryRouter>);
    expect(screen.getByText("Telegram bot")).toBeInTheDocument();
    expect(screen.getByText("Admin panel")).toBeInTheDocument();
  });
});

// ================================================================ reversal
describe("Reversal — topshirilgan naqd", () => {
  it("409 dan keyin ongli tasdiqsiz yubormaydi, tasdiq bilan flag yuboradi", async () => {
    let attempts = 0;
    const fetchMock = mockApi({
      "POST /admin/payments/pay-1/reverse/": () => {
        attempts += 1;
        if (attempts === 1) {
          return new Response(JSON.stringify({ error: { code: "cash_already_handed_over", message: "Bu naqd pattachi qo'lida emas", details: { shortfall_tiyin: 10_000_000 } } }), { status: 409, headers: { "Content-Type": "application/json" } });
        }
        return new Response(JSON.stringify({ public_id: "pay-1", status: "REVERSED" }), { status: 200, headers: { "Content-Type": "application/json" } });
      },
    });
    const onDone = vi.fn();
    render(<ToastProvider><ReverseForm paymentId="pay-1" onDone={onDone} /></ToastProvider>);

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Sabab/), "xato kiritilgan");
    await user.type(screen.getByLabelText(/to'lov ID/), "pay-1");
    await user.click(screen.getByRole("button", { name: "Reversal qilish" }));

    expect(await screen.findByText("Bu naqd allaqachon kassaga topshirilgan")).toBeInTheDocument();
    const submit = screen.getByRole("button", { name: "Reversal qilish" });
    expect(submit).toBeDisabled();

    await user.click(screen.getByRole("checkbox"));
    await user.click(submit);
    await waitFor(() => expect(onDone).toHaveBeenCalled());

    const posts = fetchMock.mock.calls.filter(([, init]) => (init?.method ?? "GET") === "POST");
    expect(JSON.parse(String(posts[0][1]?.body))).not.toHaveProperty("acknowledge_handed_over_cash");
    expect(JSON.parse(String(posts[1][1]?.body)).acknowledge_handed_over_cash).toBe(true);
  });
});

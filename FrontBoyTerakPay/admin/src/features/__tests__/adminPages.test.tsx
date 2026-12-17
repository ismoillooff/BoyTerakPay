/**
 * Yangi admin sahifalari: 360°, xavfsizlik, moliya, tuzilma.
 *
 * Fetch URL bo'yicha mock qilinadi — har sahifa aynan qaysi endpointni
 * chaqirishi ham shu bilan tekshiriladi (noma'lum URL → 404).
 */

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { Cashier360Page, CreateCashierPage } from "@/features/cashiers/CashierPages";
import { DebtorsPage, ReconciliationPage } from "@/features/finance/FinancePages";
import { UserDetailPage } from "@/features/people/UserDetailPage";
import { RoleAssignmentsPanel } from "@/features/security/RoleAssignments";
import { SecurityPage, SessionsPage } from "@/features/security/SecurityPages";
import { ContractDetailPage } from "@/features/structure/StructurePages";

const auth = vi.hoisted(() => ({
  can: vi.fn<(permission: string) => boolean>(() => true),
  hasRole: vi.fn(() => false),
  session: { user: { public_id: "self-id", full_name: "Men" }, permissions: [], roles: [], scope: { market_ids: [], sector_ids: [] } },
}));
vi.mock("@/features/auth/AuthProvider", () => ({ useAuth: () => auth }));

type Routes = Record<string, unknown>;

function mockApi(routes: Routes) {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const url = new URL(String(input), "http://x");
    const key = Object.keys(routes).find((path) => url.pathname.endsWith(path));
    const body = key ? routes[key] : { error: { message: "topilmadi" } };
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

describe("Foydalanuvchi 360°", () => {
  beforeEach(() => { vi.restoreAllMocks(); auth.can.mockReturnValue(true); });

  const user = {
    public_id: "u1", full_name: "Ali Valiyev", phone_normalized: "+998901234567", status: "ACTIVE",
    telegram_link_status: "LINKED", telegram_user_id: 5, telegram_linked_at: "2026-09-01T10:00:00Z",
    roles: ["SELLER"], places: ["A-024"], created_at: "2026-01-01T00:00:00Z", last_login: null, notes: "",
    telegram_events: [], role_assignments: [], tenants: [{ id: 7, public_id: "t1", display_name: "Ali", market: "Boyterak", market_id: 1, status: "ACTIVE" }],
    contracts: [{ public_id: "c1", market_place: "A-024", sector: "A", market: "Boyterak", daily_rate_tiyin: 5_000_000, start_date: "2026-01-01", end_date: null, status: "ACTIVE" }],
    collector: null, cashier: null,
    finance: { outstanding_tiyin: 15_000_000, available_credit_tiyin: 0, unpaid_charge_count: 3, overdue_days: 12, confirmed_payment_count: 4, last_payment_at: null },
    active_sessions: 0, audit_timeline: [],
  };

  it("qarzni backend qiymatidan ko'rsatadi va sotuvchi tablarini ochadi", async () => {
    mockApi({ "/admin/users/u1/": user });
    renderAt("/users/u1", "/users/:id", <UserDetailPage />);
    expect(await screen.findByRole("heading", { name: "Ali Valiyev" })).toBeInTheDocument();
    expect(screen.getByText("150 ming")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /To'lovlar/ })).toBeInTheDocument();
    expect(screen.getByText("A-024")).toBeInTheDocument();
  });

  it("o'z hisobida bloklash tugmasi yo'q", async () => {
    mockApi({ "/admin/users/self-id/": { ...user, public_id: "self-id" } });
    renderAt("/users/self-id", "/users/:id", <UserDetailPage />);
    expect(await screen.findByText("Bu sizning hisobingiz")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Bloklash" })).not.toBeInTheDocument();
  });

  it("qamrovdan tashqari (404) — topilmadi holati", async () => {
    mockApi({});
    renderAt("/users/x", "/users/:id", <UserDetailPage />);
    expect(await screen.findByText("Foydalanuvchi topilmadi")).toBeInTheDocument();
  });
});

describe("Rol berish", () => {
  beforeEach(() => { vi.restoreAllMocks(); auth.can.mockReturnValue(true); });

  it("faqat backend ruxsat bergan rollarni taklif qiladi", async () => {
    mockApi({
      "/admin/users/u1/roles/": { results: [], assignable: ["MARKET_ADMIN", "AUDITOR"] },
      "/admin/roles/": { roles: [{ role: "MARKET_ADMIN", label: "Bozor administratori", scope_level: "MARKET", permissions: [], permission_count: 0 }], permissions: [], assignable: ["MARKET_ADMIN", "AUDITOR"], self_service_roles: ["SELLER"] },
    });
    render(<ToastProvider><MemoryRouter><RoleAssignmentsPanel userPublicId="u1" isSelf={false} /></MemoryRouter></ToastProvider>);
    const select = await screen.findByLabelText("Rol");
    const options = Array.from((select as HTMLSelectElement).options).map((o) => o.textContent);
    expect(options).toContain("Bozor administratori");
    expect(options).not.toContain("Egasi");
  });
});

describe("Xavfsizlik", () => {
  beforeEach(() => { vi.restoreAllMocks(); auth.can.mockReturnValue(true); });

  it("monitoring xulosa va muvaffaqiyatsiz kirishlarni ko'rsatadi", async () => {
    mockApi({
      "/admin/security/overview/": {
        window_hours: 24, checked_at: "2026-09-21T06:00:00Z",
        summary: { failed_logins: 6, lockouts: 1, active_sessions: 2, blocked_access_attempts: 0, rebind_attempts: 0, rejected_webhooks: 0, sensitive_actions: 0 },
        failed_logins: [{ id: 1, created_at: "2026-09-21T05:00:00Z", action: "ADMIN_LOGIN_LOCKED", outcome: "FAILURE", actor_label: null, actor_role: null, entity_type: "AdminLogin", entity_id: null, ip_address: "10.0.0.9", user_agent: null, request_id: null, metadata: { login_masked: "+99890*****01" } }],
        failed_login_by_ip: [{ ip_address: "10.0.0.9", count: 6 }],
        identity_events: [], sensitive_actions: [], rejected_webhooks: [],
      },
    });
    renderAt("/security", "/security", <SecurityPage />);
    expect(await screen.findByText("Hisob qulflandi")).toBeInTheDocument();
    expect(screen.getAllByText("10.0.0.9").length).toBeGreaterThan(0);
  });

  it("o'z sessiyasini yopish tugmasi ko'rinmaydi", async () => {
    mockApi({
      "/admin/sessions/": { count: 1, results: [{ jti: "j1", user_public_id: "self-id", user_name: "Men", user_status: "ACTIVE", is_self: true, created_at: "2026-09-21T05:00:00Z", expires_at: "2026-09-22T05:00:00Z", last_used_at: null, revoked_at: null, ip_address: "1.1.1.1", user_agent: "Mozilla/5.0 (Windows) Chrome/120" }] },
    });
    renderAt("/sessions", "/sessions", <SessionsPage />);
    expect(await screen.findByText("Chrome · Windows")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Yopish" })).not.toBeInTheDocument();
  });
});

describe("Moliya", () => {
  beforeEach(() => { vi.restoreAllMocks(); auth.can.mockReturnValue(true); });

  it("solishtirish anomaliyalarni jiddiylik bilan ko'rsatadi, avtomatik tuzatish yo'q", async () => {
    mockApi({
      "/admin/analytics/reconciliation/": {
        count: 1, page: 1, page_size: 25,
        results: [{ type: "STALE_PENDING", label: "Osilib qolgan to'lov", section: "provider", severity: "high", entity_type: "Payment", entity_public_id: "p1", link: "/payments/p1", amount_tiyin: 100000, occurred_at: null, age_seconds: 7200, provider: "CLICK", reference: null, details: {} }],
        summary: { types: [{ type: "STALE_PENDING", label: "Osilib qolgan to'lov", section: "provider", count: 1, amount_tiyin: 100000 }], total: 1, checked_at: "2026-09-21T06:00:00Z" },
      },
    });
    renderAt("/reconciliation", "/reconciliation", <ReconciliationPage />);
    expect((await screen.findAllByText("Osilib qolgan to'lov")).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Force/i)).not.toBeInTheDocument();
  });

  it("qarzdorlar ro'yxati server sahifalashi bilan", async () => {
    mockApi({
      "/admin/debtors/": { count: 1, page: 1, page_size: 25, results: [{ tenant_id: 7, tenant_public_id: "t1", user_public_id: "u1", name: "Ali", phone: null, market_name: "Boyterak", places: ["A-024"], outstanding_tiyin: 15_000_000, unpaid_charge_count: 3, oldest_unpaid_date: "2026-09-10", overdue_days: 11 }], summary: { debtor_count: 1, outstanding_tiyin: 15_000_000, as_of: "2026-09-21" } },
      "/admin/analytics/debt/": { period: { granularity: "day", date_to: "2026-09-21" }, kpis: { total_debt: { value: 0 }, new_debt: { value: 0 }, recovered_debt: { value: 0 }, debtor_count: { value: 1 }, average_debt: { value: null }, oldest_debt_days: { value: 11, date: "2026-09-10" }, collection_rate: { value: null } }, trend: [], aging: [], by_market: [], by_sector: [], top_debtors: [] },
    });
    renderAt("/debtors", "/debtors", <DebtorsPage />);
    expect(await screen.findByText("Ali")).toBeInTheDocument();
    expect(screen.getAllByText("11 kun").length).toBeGreaterThan(0);
  });
});

describe("Kassir", () => {
  beforeEach(() => { vi.restoreAllMocks(); auth.can.mockReturnValue(true); });

  it("yaratish formasi telefon formatini tekshiradi", async () => {
    const fetchMock = mockApi({ "/admin/lookups/": { markets: [], sectors: [], collectors: [], cashiers: [], providers: [] } });
    renderAt("/cashiers/new", "/cashiers/new", <CreateCashierPage />);
    await userEvent.type(screen.getByLabelText(/F\.I\.SH/), "Kassir Aliyev");
    await userEvent.type(screen.getByLabelText(/Telefon/), "12345");
    await userEvent.click(screen.getByRole("button", { name: "Yaratish" }));
    expect(await screen.findByText(/\+998XXXXXXXXX/)).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("/admin/cashiers/"))).toBe(false);
  });

  it("360° kassir KPI'larini ko'rsatadi", async () => {
    mockApi({
      "/admin/analytics/cashiers/k1/": {
        period: { granularity: "day" }, cashier: { id: 1, public_id: "k1", full_name: "Kassir Aliyev", phone: "+998901230003", status: "ACTIVE", markets: [{ id: 1, name: "Boyterak" }], last_activity_at: null, roles: ["CASHIER"] },
        kpis: { received: { value: 20_000_000 }, confirmed_count: { value: 4 }, disputed: { value: 0, count: 0 }, market_pending: { value: 0, count: 0 }, average_handover_tiyin: { value: 5_000_000 }, cashbox_balance: { value: 20_000_000 } },
        cashbox_movement: {}, series: [], timeline: [],
      },
    });
    renderAt("/cashiers/k1", "/cashiers/:id", <Cashier360Page />);
    expect(await screen.findByRole("heading", { name: "Kassir Aliyev" })).toBeInTheDocument();
    expect(screen.getByText("Tasdiqlangan topshiriq")).toBeInTheDocument();
  });
});

describe("Shartnoma 360°", () => {
  beforeEach(() => { vi.restoreAllMocks(); auth.can.mockReturnValue(true); });

  const contract = {
    public_id: "c1", status: "ACTIVE", start_date: "2026-01-01", end_date: null, note: "", daily_rate_tiyin: 5_000_000,
    effective_rate_today: { amount_tiyin: 5_000_000, source: "CONTRACT_BASE", error: null }, rate_periods: [],
    seller: { name: "Ali", phone: "+99890*****67", tenant_id: 7, user_public_id: "u1" },
    place: { code: "A-024", sector_code: "A", market_name: "Boyterak" },
    current_debt_tiyin: 0, available_credit_tiyin: 0, last_billed_date: "2026-09-20", recent_charges: [],
    can_manage: true, can_manage_rates: true, first_changeable_date: "2026-09-21", billing_pauses: [], audit_timeline: [],
  };

  it("yakunlash joy kodini qo'lda kiritmaguncha ishlamaydi", async () => {
    mockApi({ "/admin/contracts/c1/": contract });
    renderAt("/contracts/c1", "/contracts/:id", <ContractDetailPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Yakunlash" }));
    const confirm = screen.getAllByRole("button", { name: "Yakunlash" }).at(-1)!;
    expect(confirm).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/^Sabab/), "Ijarachi ketdi");
    await userEvent.type(screen.getByLabelText(/joy kodini kiriting/), "A-024");
    expect(confirm).toBeEnabled();
  });

  it("stavka jadvalidagi xatoni yashirmaydi", async () => {
    mockApi({ "/admin/contracts/c1/": { ...contract, effective_rate_today: { amount_tiyin: null, source: null, error: "Teshik: 2026-09-21" } } });
    renderAt("/contracts/c1", "/contracts/:id", <ContractDetailPage />);
    expect(await screen.findByText("Teshik: 2026-09-21")).toBeInTheDocument();
  });
});

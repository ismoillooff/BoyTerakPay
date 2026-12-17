import { expect, test, type Page, type Route } from "@playwright/test";

const paymentId = "11111111-1111-4111-8111-111111111111";
const contractId = "22222222-2222-4222-8222-222222222222";
const sector = { sector_public_id: "44444444-4444-4444-8444-444444444444", sector_id: 1, sector_code: "A", sector_name: "A sektor", market_id: 1, market_name: "Boyterak bozori" };
const shop = { contract_public_id: contractId, market_place_id: 1, market_place_code: "A-024", market_place_status: "OCCUPIED", sector_code: "A", sector_name: "A sektor", market_name: "Boyterak bozori", daily_rate_tiyin: 5_000_000, start_date: "2026-01-01", end_date: null, contract_status: "ACTIVE", collector: { full_name: "Javlon Karimov", phone: "+998907654321" } };
const debt = { today_due_tiyin: 5_000_000, previous_debt_tiyin: 10_000_000, total_due_tiyin: 15_000_000, available_credit_tiyin: 0, unpaid_charge_count: 3, oldest_unpaid_date: "2026-09-13", overdue_days: 2 };
const sellerMe = { user: { public_id: "seller", full_name: "Ali Valiyev", phone_normalized: "+998901234567", status: "ACTIVE" }, telegram: { linked: true, username: "ali", linked_at: "2026-09-15T07:00:00Z" }, markets: [{ tenant_id: 1, market_name: "Boyterak bozori" }], roles: ["SELLER"], shops: [shop] };
const sellerDashboard = { has_active_shop: true, as_of: "2026-09-15", selected_contract: contractId, shops: [shop], shop, today: { charge_public_id: "charge", amount_tiyin: 5_000_000, status: "UNPAID", has_charge: true }, debt, recent: [{ public_id: "charge", billing_date: "2026-09-15", amount_tiyin: 5_000_000, status: "UNPAID" }], unread_notifications: 1 };
const payment = { payment_id: paymentId, provider: "CLICK", method: "ONLINE", amount_tiyin: 5_000_000, status: "CONFIRMED", display_status: "PAID", created_at: "2026-09-15T08:00:00Z", paid_at: "2026-09-15T08:01:00Z", expires_at: null, market_place_code: "A-024", allocations: [{ billing_date: "2026-09-13", amount_tiyin: 5_000_000 }], allocated_tiyin: 5_000_000, debt_after: 10_000_000 };

async function sellerHarness(page: Page, { pendingCash = false } = {}) {
  const pendingRow = {
    public_id: "cash", status: "WAITING_COLLECTOR_CONFIRMATION", amount_tiyin: 5_000_000,
    market_place_code: "A-024", collector_name: "Javlon Karimov",
    declared_at: "2026-09-15T09:00:00Z", resolved_at: null, rejection_reason: "",
  };
  await page.addInitScript(() => {
    (window as any).Telegram = { WebApp: { initData: "qa", ready() {}, expand() {}, openLink() {}, BackButton: { show() {}, hide() {}, onClick() {}, offClick() {} } } };
  });
  await page.route("**/api/v1/**", async (route: Route) => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    let body: any = {};
    if (path.endsWith("/auth/telegram/miniapp/")) body = { access_token: "safe-e2e", token_type: "Bearer", expires_in: 300, user: sellerMe.user, panels: ["seller"], roles: ["SELLER"], seller: {}, collector: null };
    else if (path.endsWith("/seller/me/")) body = sellerMe;
    else if (path.endsWith("/seller/dashboard/")) body = sellerDashboard;
    else if (path.endsWith("/seller/payments/providers/")) body = { providers: ["CLICK"], online_available: true, min_amount_tiyin: 100_000, max_amount_tiyin: 500_000_000 };
    else if (path.endsWith("/seller/payments/create/") && method === "POST") body = { ...payment, status: "PENDING", display_status: "PENDING", checkout_url: "https://checkout.test/pay" };
    else if (path.endsWith(`/seller/payments/${paymentId}/`)) body = payment;
    else if (path.endsWith("/seller/payments/")) body = { count: 1, next: null, previous: null, results: [payment] };
    else if (path.includes(`/seller/shops/${contractId}/`)) body = { ...shop, rate_history: [{ amount_tiyin: 5_000_000, valid_from: "2026-01-01", valid_to: null, is_current: true, reason: "" }] };
    else if (path.endsWith("/seller/cash-declarations/") && method === "POST") body = pendingRow;
    // Tugma holati («Naqd berdim» / «So'rov yuborildi») SHU javobdan olinadi —
    // lokal holatdan emas (useCashRequests).
    else if (path.endsWith("/seller/cash-declarations/")) body = pendingCash
      ? { count: 1, next: null, previous: null, results: [pendingRow],
          summary: { pending_count: 1, pending_amount_tiyin: 5_000_000, pending: [pendingRow], recent_resolved: [] } }
      : { count: 0, next: null, previous: null, results: [],
          summary: { pending_count: 0, pending_amount_tiyin: 0, pending: [], recent_resolved: [] } };
    else if (path.endsWith("/seller/support/meta/")) body = { categories: [{ value: "PAYMENT", label: "To'lov" }], statuses: [] };
    else if (path.endsWith("/seller/support/")) body = { count: 0, next: null, previous: null, results: [] };
    else if (path.endsWith("/seller/notifications/")) body = { count: 0, next: null, previous: null, results: [], unread_count: 0 };
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
}

async function open(page: Page, path: string) {
  await page.goto(`/app${path}?qa_init_data=eA%3D%3D`);
}

test("seller critical navigation, cash intent and online intent", async ({ page }) => {
  await sellerHarness(page);
  await open(page, "/seller");
  await expect(page.getByText("Bugungi to'lov", { exact: true }).first()).toBeVisible();
  // Tezkor amal tugmasi — ko'rinadigan matn «Naqd berdim», aria-label esa uni
  // o'z ichiga oladi; varaqning yuborish tugmasi ham xuddi shu matnda, shuning
  // uchun `exact` bilan ajratamiz.
  await page.getByRole("button", { name: "Naqd berdim" }).first().click();
  await Promise.all([
    page.waitForResponse((response) =>
      response.request().method() === "POST"
      && new URL(response.url()).pathname.endsWith("/seller/cash-declarations/")),
    page.getByRole("button", { name: "Naqd berdim", exact: true }).last().click(),
  ]);
  await expect(page.getByText("Pattachi tasdig'i kutilmoqda")).toBeVisible();

  await open(page, "/seller/payments");
  await page.getByRole("button", { name: "Click" }).click();
  await expect.poll(() => page.url()).toContain("/app/seller/payments");
  await open(page, "/seller/payments/history");
  await page.getByText("Click · A-024").click();
  await expect(page.getByText("Qaysi kunlar yopildi")).toBeVisible();
  // Profil ekranida h1 — foydalanuvchining ismi (sahifa nomi Telegram
  // sarlavhasida turadi), shuning uchun shu yerda ism tekshiriladi.
  for (const [path, heading] of [["/seller/shop", "Savdo joyim"], ["/seller/support", "Murojaatlar"], ["/seller/profile", "Ali Valiyev"]] as const) {
    await open(page, path);
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
  }
});

test("seller mobile widths have no horizontal overflow", async ({ page }) => {
  await sellerHarness(page);
  for (const width of [320, 360, 375, 390, 414, 430]) {
    await page.setViewportSize({ width, height: 844 });
    await open(page, "/seller");
    await expect(page.getByText("Bugungi to'lov", { exact: true }).first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  }
});

const collectorMe = { user: { public_id: "collector", full_name: "Javlon Karimov", phone_normalized: "+998907654321", status: "ACTIVE" }, telegram: { linked: true, username: "javlon" }, roles: ["COLLECTOR"], sectors: [sector], shops_count: 1, today: { expected_tiyin: 5_000_000, collected_tiyin: 0, remaining_tiyin: 5_000_000, collection_rate: 0, cash_tiyin: 0, online_tiyin: 0, charge_count: 1, paid_count: 0, unpaid_count: 1, partial_count: 0 }, unread_notifications: 1, online_payment_available: true };
const collectorDashboard = { as_of: "2026-09-15", sectors: [sector], collection: collectorMe.today, shops: { total_places: 1, active_contracts: 1, vacant_places: 0, paid_today: 0, partial_today: 0, unpaid_today: 1, visited_today: 0 }, route: { total: 1, done: 0, percent: 0 }, debt: { total_tiyin: 5_000_000, debtor_count: 1 }, debt_recovered_today_tiyin: 0, cash: { received_tiyin: 0, handed_over_tiyin: 0, in_hand_tiyin: 0, pending_handover_tiyin: 0, available_to_hand_over_tiyin: 0, disputed_handover_tiyin: 0, received_today_tiyin: 0, handed_over_today_tiyin: 0, unhanded_payment_count: 0 }, pending: { cash_confirmations: 0, open_qr_sessions: 0, open_issues: 0, disputed_handovers: 0 }, recent: [], online_payment_available: true };

async function collectorHarness(page: Page) {
  await page.route("**/api/v1/**", async (route: Route) => {
    const path = new URL(route.request().url()).pathname;
    let body: any = {};
    if (path.endsWith("/auth/telegram/miniapp/")) body = { access_token: "safe-e2e", token_type: "Bearer", expires_in: 300, user: collectorMe.user, panels: ["collector"], roles: ["COLLECTOR"], collector: {}, seller: null };
    else if (path.endsWith("/collector/me/")) body = collectorMe;
    else if (path.endsWith("/collector/dashboard/")) body = collectorDashboard;
    else if (path.endsWith("/collector/shops/")) body = { count: 0, next: null, previous: null, results: [], filters: [], sorts: [] };
    else if (path.endsWith("/collector/debtors/")) body = { total_tiyin: 0, count: 0, buckets: {}, results: [] };
    else if (path.endsWith("/collector/route/")) body = { as_of: "2026-09-15", total: 0, done: 0, current_index: null, results: [] };
    else if (path.endsWith("/collector/collections/")) body = { count: 0, next: null, previous: null, results: [], totals: { total_tiyin: 0, cash_tiyin: 0, online_tiyin: 0, count: 0 } };
    else if (path.endsWith("/collector/cash-confirmations/")) body = { count: 0, next: null, previous: null, results: [], waiting_count: 0 };
    else if (path.endsWith("/collector/cash-balance/")) body = collectorDashboard.cash;
    else if (path.endsWith("/collector/handovers/")) body = { count: 0, next: null, previous: null, results: [] };
    else if (path.endsWith("/collector/issues/meta/")) body = { categories: [], statuses: [], visit_results: [], charge_statuses: [] };
    else if (path.endsWith("/collector/issues/")) body = { count: 0, next: null, previous: null, results: [] };
    else if (path.endsWith("/collector/notifications/")) body = { count: 0, next: null, previous: null, results: [], unread_count: 0 };
    else if (path.endsWith("/collector/performance/")) body = { as_of: "2026-09-15", today: {}, week: {}, month: {} };
    else if (path.endsWith("/collector/day-close/")) body = { as_of: "2026-09-15", collection: collectorMe.today, cash: collectorDashboard.cash, pending: collectorDashboard.pending, debt_recovered_today_tiyin: 0, warnings: [], closed: false, closed_at: null };
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
}

test("collector operational routes and mobile widths", async ({ page }) => {
  await collectorHarness(page);
  for (const width of [320, 360, 375, 390, 414, 430]) {
    await page.setViewportSize({ width, height: 844 });
    await open(page, "/collector");
    await expect(page.getByText("QR yaratish")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

    // «QR yaratish» HAQIQATAN bosiladigan bo'lsin: pastki menyu uni yopib
    // turmasin. Ko'rinish (`toBeVisible`) yetarli emas — element ko'rinib
    // turib, ustida boshqa qatlam bo'lishi mumkin. Shuning uchun tugma
    // markazidagi nuqtada AYNAN o'sha tugma turganini tekshiramiz.
    const covering = await page.evaluate(() => {
      const el = [...document.querySelectorAll("a, button")]
        .find((n) => (n.textContent ?? "").includes("QR yaratish"));
      if (!el) return "tugma topilmadi";
      const r = el.getBoundingClientRect();
      if (r.bottom > window.innerHeight) return "tugma ko'rinish maydonidan pastda";
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return hit && el.contains(hit) ? null : `ustini yopgan: ${hit?.className || hit?.tagName}`;
    });
    expect(covering, `width=${width}`).toBeNull();
  }
  await page.setViewportSize({ width: 360, height: 844 });
  for (const path of ["/collector/shops", "/collector/debtors", "/collector/route", "/collector/collection", "/collector/cash-confirmations", "/collector/cashbox", "/collector/issues", "/collector/notifications", "/collector/day-close", "/collector/profile"]) {
    await open(page, path);
    await expect(page.locator("main")).toBeVisible();
    await expect(page.getByText("Kutilmagan xatolik.")).toHaveCount(0);
    // Sarlavha (bildirishnoma badge'i bilan) ham kontent bilan bir gutterda
    // turishi kerak — aks holda ekran gorizontal siljiydi.
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  }
});


test("seller: kutilayotgan so'rov bo'lsa tugma «So'rov yuborildi» ko'rsatadi", async ({ page }) => {
  await sellerHarness(page, { pendingCash: true });
  await open(page, "/seller");
  // Tezkor amal tugmasi holati serverdagi `summary.pending_count` ga bog'liq.
  await expect(page.getByRole("button", { name: /so'rov yuborildi/i })).toBeVisible();
  await expect(page.getByRole("button", { name: "Naqd berdim", exact: true })).toHaveCount(0);

  // Bosilganda yuborilgan so'rovlar ro'yxati ochiladi (yangi so'rov formasi EMAS).
  await page.getByRole("button", { name: /so'rov yuborildi/i }).click();
  await expect(page.getByText("Javlon Karimov").first()).toBeVisible();
  await expect(page.getByText("Kutilmoqda").first()).toBeVisible();
});

import { expect, test, type Page, type Route } from "@playwright/test";

const me = { user: { public_id: "u1", full_name: "Kassir Aliyev", phone_masked: "+998 ** *** 03", telegram_linked: true }, role: "CASHIER", markets: [{ public_id: "m1", name: "Boyterak bozori", organization_name: "Boyterak" }], sectors: [{ public_id: "s1", name: "A sektor", code: "A", market_name: "Boyterak bozori" }], pending_handovers_tiyin: 10000000, pending_handovers_count: 1, cashbox_balance_tiyin: 0, unread_notifications: 1 };
const handover = { public_id: "11111111-1111-4111-8111-111111111111", reference: "HO-10001", status: "PENDING", amount_tiyin: 10000000, counted_amount_tiyin: null, mismatch_tiyin: null, collector_name: "Javlon Karimov", collector_phone_masked: "+998 ** *** 21", sector_name: "A sektor", sector_names: ["A sektor"], market_name: "Boyterak bozori", payment_count: 2, balance_snapshot_tiyin: 10000000, business_date: "2026-09-15", created_at: "2026-09-15T08:00:00Z", confirmed_at: null, disputed_at: null, cashier_name: null, dispute_note: "", note: "" };
const dashboard = { as_of: "2026-09-15", today_received_tiyin: 0, pending: { amount_tiyin: 10000000, count: 1 }, confirmed_today: { amount_tiyin: 0, count: 0 }, disputed: { amount_tiyin: 0, count: 0 }, cashbox_balance_tiyin: 0, unread_notifications: 1 };
const entry = { public_id: "22222222-2222-4222-8222-222222222222", entry_type: "HANDOVER", amount_tiyin: 10000000, market_name: "Boyterak bozori", handover_public_id: handover.public_id, handover_reference: handover.reference, actor_name: "Kassir Aliyev", business_date: "2026-09-15", note: "", created_at: "2026-09-15T09:00:00Z" };

async function apiHarness(page: Page) {
  let current = { ...handover };
  await page.route("**/api/v1/**", async (route: Route) => {
    const url = new URL(route.request().url()); const path = url.pathname; const method = route.request().method();
    let body: unknown;
    if (path.endsWith("/auth/telegram/miniapp/")) body = { access_token: "safe-browser-test-token", token_type: "Bearer", expires_in: 300, user: me.user, panels: ["cashier"], roles: ["CASHIER"], seller: null, collector: null };
    else if (path.endsWith("/cashier/me/")) body = me;
    else if (path.endsWith("/cashier/dashboard/")) body = dashboard;
    else if (path.includes(`/handovers/${handover.public_id}/confirm/`) && method === "POST") current = { ...current, status: "CONFIRMED", cashier_name: "Kassir Aliyev", confirmed_at: new Date().toISOString() };
    else if (path.includes(`/handovers/${handover.public_id}/dispute/`) && method === "POST") current = { ...current, status: "DISPUTED", dispute_note: "[AMOUNT_MISMATCH] Kam" };
    else if (path.endsWith(`/handovers/${handover.public_id}/`)) body = current;
    else if (path.endsWith("/cashier/handovers/")) body = { count: current.status === "PENDING" ? 1 : 0, next: null, previous: null, results: current.status === "PENDING" ? [current] : [] };
    else if (path.endsWith("/cashier/history/")) body = { count: 1, next: null, previous: null, results: [current], summary: { confirmed_amount: current.status === "CONFIRMED" ? current.amount_tiyin : 0, confirmed_count: current.status === "CONFIRMED" ? 1 : 0, disputed_amount: current.status === "DISPUTED" ? current.amount_tiyin : 0, disputed_count: current.status === "DISPUTED" ? 1 : 0 } };
    else if (path.endsWith("/cashier/cashbox/")) body = { as_of: "2026-09-15", balance_tiyin: current.status === "CONFIRMED" ? 10000000 : 0, today_in_tiyin: current.status === "CONFIRMED" ? 10000000 : 0, today_adjustments_tiyin: 0, confirmed_handovers_count: current.status === "CONFIRMED" ? 1 : 0, entries: current.status === "CONFIRMED" ? [entry] : [], count: current.status === "CONFIRMED" ? 1 : 0, next: null, previous: null };
    else if (path.endsWith(`/cashier/cashbox/${entry.public_id}/`)) body = entry;
    else if (path.endsWith("/cashier/notifications/")) body = { count: 1, next: null, previous: null, unread_count: 1, results: [{ public_id: "n1", kind: "CASH", title: "Yangi topshiriq", body: "HO-10001", link: { screen: "cashier_handover", public_id: handover.public_id }, created_at: handover.created_at, read_at: null, is_read: false }] };
    else if (method === "POST") body = { changed: true, unread_count: 0 };
    else body = {};
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body ?? current) });
  });
}

async function openCashier(page: Page, path = "") { await page.goto(`/app/cashier${path}?qa_init_data=eA%3D%3D`); }
async function settle(page: Page) { await page.waitForTimeout(450); }

test("authenticated cashier confirm flow reaches cashbox and history", async ({ page }) => {
  await apiHarness(page); await openCashier(page);
  await expect(page.getByText("PENDING TOPSHIRISHLAR")).toBeVisible();
  await page.getByText("PENDING TOPSHIRISHLAR").click();
  await page.getByText("Javlon Karimov").click();
  await page.getByRole("button", { name: "TASDIQLASH" }).click();
  await expect(page.getByText("Ushbu summani haqiqatda qabul qilganingizni tasdiqlaysizmi?")).toBeVisible();
  await page.getByRole("button", { name: "HA, QABUL QILDIM" }).click();
  await expect(page.getByText("Pul kassaga qabul qilingan")).toBeVisible();
  await page.getByText("Kassa", { exact: true }).last().click();
  await expect(page.getByText("HO-10001")).toBeVisible();
  await page.getByText("Tarix", { exact: true }).last().click();
  await expect(page.getByText("1 ta tasdiq")).toBeVisible();
});

test("cashier can record a dispute without fake financial success", async ({ page }) => {
  await apiHarness(page); await openCashier(page, `/handovers/${handover.public_id}`);
  await page.getByRole("button", { name: "MUAMMO BOR" }).click();
  await page.getByRole("textbox", { name: "Izoh" }).fill("Kam");
  await page.getByRole("button", { name: "NIZONI QAYD ETISH" }).click();
  await expect(page.getByText("Topshiriq nizoga o'tkazilgan")).toBeVisible();
});

test("visual QA at required mobile widths", async ({ page }) => {
  await apiHarness(page);
  for (const width of [320, 360, 375, 390, 414, 430]) {
    await page.setViewportSize({ width, height: 844 }); await openCashier(page); await settle(page);
    await expect(page.locator("body")).toHaveJSProperty("scrollWidth", width);
    await page.screenshot({ path: `artifacts/cashier-visual/home-${width}.png`, fullPage: true });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  for (const [name, path] of [["pending", "/handovers"], ["detail", `/handovers/${handover.public_id}`], ["cashbox", "/cashbox"], ["history", "/history"]]) {
    await openCashier(page, path); await settle(page); await page.screenshot({ path: `artifacts/cashier-visual/${name}-390.png`, fullPage: true });
  }
  await openCashier(page, `/handovers/${handover.public_id}`); await page.getByRole("button", { name: "TASDIQLASH" }).click(); await settle(page);
  await page.screenshot({ path: "artifacts/cashier-visual/confirm-sheet-390.png" });
});

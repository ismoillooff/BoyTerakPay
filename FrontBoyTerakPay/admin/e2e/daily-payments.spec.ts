/**
 * Kunlik to'lov sahifasi — menyu, kunlik hisobot (qog'oz shakli), jami,
 * joylar nazorati tablari, kun almashtirish va pattachi kesimi. API mock (e2e/support/admin-mocks.ts) backend kontrakti
 * bo'yicha; hech qanday so'rov haqiqiy serverga ketmaydi.
 *
 * `DAILY_SHOTS_DIR` berilsa, desktop va mobil skrinshotlar o'sha papkaga
 * yoziladi (vizual QA uchun; oddiy yugurishda yozilmaydi).
 */

import { expect, test, type Page } from "@playwright/test";

import { adminHarness } from "./support/admin-mocks";

// e2e tsconfig'ga kirmaydi — Node tiplarisiz `process` e'loni.
declare const process: { env: Record<string, string | undefined> };

const period = { preset: "custom", days: 1, compare: "none", compare_from: null, compare_to: null, granularity: "day", timezone: "Asia/Tashkent" };

async function harness(page: Page) {
  await adminHarness(page);
  // Keyin ro'yxatdan o'tgan route ustun turadi — faqat shu sahifa kesimlari.
  await page.route("**/api/v1/admin/analytics/collectors/**", (route) =>
    route.fulfill({ json: { count: 3, page: 1, page_size: 200, period, results: [
      { id: 11, public_id: "c11", full_name: "Javlon Karimov", sectors: [{ id: 65, code: "A", name: "A sektor" }], expected_tiyin: 18_000_000, collected_tiyin: 11_000_000, collection_rate: 61.1 },
      { id: 12, public_id: "c12", full_name: "Abdurahmonov Muhammadali Shavkatovich", sectors: [{ id: 66, code: "B", name: "B sektor" }], expected_tiyin: 12_000_000, collected_tiyin: 6_000_000, collection_rate: 50 },
      { id: 13, public_id: "c13", full_name: "Akmal Yusupov", sectors: [{ id: 67, code: "C", name: "C sektor" }], expected_tiyin: 7_000_000, collected_tiyin: 3_500_000, collection_rate: 50 },
    ] } }),
  );
  await page.route("**/api/v1/admin/analytics/sectors/**", (route) =>
    route.fulfill({ json: { period, results: [
      { id: 65, public_id: "s65", code: "A", name: "A sektor", is_active: true, market_name: "Boyterak bozori", charged_tiyin: 18_000_000, collected_tiyin: 11_000_000, remaining_tiyin: 7_000_000, collection_rate: 61.1, debt_tiyin: 0, debtor_count: 0, active_shops: 4, cash_tiyin: 0, online_tiyin: 0 },
      { id: 66, public_id: "s66", code: "B", name: "B sektor", is_active: true, market_name: "Boyterak bozori", charged_tiyin: 12_000_000, collected_tiyin: 6_000_000, remaining_tiyin: 6_000_000, collection_rate: 50, debt_tiyin: 0, debtor_count: 0, active_shops: 3, cash_tiyin: 0, online_tiyin: 0 },
    ] } }),
  );
}

/** `admin/daily-payments/` ga berilgan parametr bilan so'rov ketishini kutadi. */
function dailyRequest(page: Page, key: string, value: string, endpoint = "/admin/daily-payments/") {
  return page.waitForRequest((request) => {
    const url = new URL(request.url());
    return url.pathname.endsWith(endpoint) && url.searchParams.get(key) === value;
  });
}

test("menyudan ochiladi: standart ko'rinish — kunlik hisobot", async ({ page }) => {
  await harness(page);
  await page.goto("/");
  await page.getByRole("complementary", { name: "Yon menyu" }).getByRole("link", { name: "Kunlik to'lov" }).click();
  await expect(page).toHaveURL(/\/daily-payments$/);
  await expect(page.getByRole("heading", { name: "Kunlik to'lov" })).toBeVisible();
  await expect(page.getByText("Bugun · jonli")).toBeVisible();
  await expect(page.getByText("370 ming")).toBeVisible();

  // Qog'oz shakli: sarlavha, guruhlangan «To'lov turi», savdogar qatori, «Jami».
  await expect(page.getByRole("heading", { name: /BOYTERAK EKO BOZORI.*Kunlik hisobot/ })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "To'lov turi" })).toBeVisible();
  const pavlova = page.getByRole("row").filter({ hasText: "Павлова" });
  await expect(pavlova).toContainText("8, 9, 10, 11, 44, 45, 46, 47");
  await expect(pavlova).toContainText("1 000 000");
  await expect(pavlova).toContainText("eski qarzga 200 000");
  await expect(page.getByRole("row").filter({ hasText: "Jami:" })).toContainText("3 355 000");
  await expect(page.getByText("Primov Laziz Toshmurodovich")).toBeVisible();
  await expect(page.getByRole("button", { name: "Chop etish" })).toBeEnabled();
});

test("hisobot: to'lov turi va qidiruv jamini qayta hisoblaydi", async ({ page }) => {
  await harness(page);
  await page.goto("/daily-payments");
  await expect(page.getByRole("row").filter({ hasText: "Jami:" })).toBeVisible();

  const online = dailyRequest(page, "channel", "ONLINE", "/admin/daily-payments/report/");
  await page.getByRole("radio", { name: "Plastik / online" }).click();
  await online;
  await expect(page.getByRole("row").filter({ hasText: "Jami:" })).toContainText("200 000");
  await expect(page.getByRole("row").filter({ hasText: "Абдувалиев" })).toContainText("Click");

  await page.getByRole("radio", { name: "Hammasi" }).click();
  await page.getByLabel("Hisobotdan qidirish").fill("раста");
  await expect(page.getByRole("row").filter({ hasText: "Бекпўлатова" })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "Павлова" })).toHaveCount(0);
});

test("joylar nazorati: holat tabi va joylar kartasi", async ({ page }) => {
  await harness(page);
  await page.goto("/daily-payments?view=places");
  await expect(page.getByRole("row").filter({ hasText: "A-001" })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "B-011" })).toContainText("Naqd");

  const openRequest = dailyRequest(page, "status", "OPEN");
  await page.getByRole("tab", { name: /Yopilmagan/ }).click();
  await openRequest;
  await expect(page).toHaveURL(/status=OPEN/);
  await expect(page.getByRole("row").filter({ hasText: "A-001" })).toHaveCount(0);
  await expect(page.getByRole("row").filter({ hasText: "C-102" })).toBeVisible();

  // Hisobot ko'rinishidan joylar kartasi bosilsa — nazoratga o'tadi.
  await page.getByRole("tab", { name: "Kunlik hisobot" }).click();
  await expect(page).not.toHaveURL(/view=places/);
  await page.getByRole("button", { name: /Ozod qilingan/ }).click();
  await expect(page).toHaveURL(/view=places/);
  await expect(page).toHaveURL(/status=EXEMPT/);
  await expect(page.getByRole("row").filter({ hasText: "B-013" })).toBeVisible();
});

test("kun almashtirish va pattachi kesimi", async ({ page }) => {
  await harness(page);
  await page.goto("/daily-payments");
  await expect(page.getByRole("heading", { name: "Kunlik to'lov" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Keyingi kun" })).toBeDisabled();

  await page.getByRole("button", { name: "Oldingi kun" }).click();
  await expect(page).toHaveURL(/date=\d{4}-\d{2}-\d{2}/);
  await expect(page.getByText("Bugun · jonli")).toHaveCount(0);
  await page.getByRole("button", { name: "Bugun", exact: true }).click();
  await expect(page).not.toHaveURL(/date=/);

  const collectorRequest = dailyRequest(page, "collector", "11");
  await page.getByRole("button", { name: /Javlon Karimov/ }).click();
  await collectorRequest;
  await expect(page).toHaveURL(/collector=11/);
  await expect(page).toHaveURL(/view=places/);

  await page.getByRole("radio", { name: "Sektorlar" }).click();
  await page.getByRole("button", { name: /^B Boyterak bozori/ }).click();
  await expect(page).toHaveURL(/sector=66/);
});

test("skrinshotlar (faqat DAILY_SHOTS_DIR bilan)", async ({ page }) => {
  const dir = process.env.DAILY_SHOTS_DIR;
  test.skip(!dir, "vizual QA yugurishi emas");
  await harness(page);
  for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await page.goto("/daily-payments");
    await expect(page.getByRole("row").filter({ hasText: "Jami:" })).toBeVisible();
    await page.waitForLoadState("networkidle");
    await page.screenshot({ path: `${dir}/report-${viewport.width}.png`, fullPage: true });
  }
  // Chop etish ko'rinishi: faqat hisobot qoladi.
  await page.setViewportSize({ width: 1123, height: 794 });
  await page.emulateMedia({ media: "print" });
  await page.screenshot({ path: `${dir}/report-print.png`, fullPage: true });
  await page.emulateMedia({ media: "screen" });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/daily-payments?view=places");
  await expect(page.getByRole("row").filter({ hasText: "A-001" })).toBeVisible();
  await page.screenshot({ path: `${dir}/places-1440.png`, fullPage: true });
});

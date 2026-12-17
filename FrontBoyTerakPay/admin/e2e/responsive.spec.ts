/**
 * Admin va kassir panellari — responsive regressiya testlari.
 *
 * Har bir breakpoint'da asosiy sahifalar ochiladi va umumiy layout auditi
 * (e2e/support/layout-audit.ts) o'tkaziladi: gorizontal scroll yo'q,
 * element ekran chetidan chiqmaydi (yashirin qirqilish ham), dialog ekranga
 * sig'adi, touch target ≥24px, sahifa yiqilmaydi.
 */

import { expect, test, type Page } from "@playwright/test";

import { adminHarness } from "./support/admin-mocks";
import { auditLayout, RESPONSIVE_VIEWPORTS } from "./support/layout-audit";

const ADMIN_ROUTES = [
  "/", "/sellers", "/collectors", "/cashiers", "/cash-chain", "/cash", "/handovers", "/cashbox",
  "/reconciliation", "/disputes", "/debtors", "/audit", "/security", "/sessions", "/work-queue", "/payments",
  "/daily-payments",
];
const KASSIR_ROUTES = [
  "/kassir", "/kassir/handovers", "/kassir/handovers/11111111-1111-4111-8111-111111111111", "/kassir/cashbox",
  "/kassir/bank-deposits", "/kassir/collectors", "/kassir/disputes", "/kassir/day-close", "/kassir/notifications", "/kassir/profile",
];

async function open(page: Page, path: string) {
  await page.goto(path);
  await page.waitForLoadState("networkidle");
  await expect(page.locator("#main, main").first()).toBeVisible();
}

async function expectCleanLayout(page: Page, label: string) {
  await expect(page.getByText("Bo'limni ko'rsatib bo'lmadi"), `${label}: sahifa yiqildi`).toHaveCount(0);
  const audit = await auditLayout(page);
  expect.soft(audit.docOverflowPx, `${label}: gorizontal scroll`).toBe(0);
  expect.soft(audit.offscreen, `${label}: ekrandan chiqqan elementlar`).toEqual([]);
  expect.soft(audit.covered, `${label}: pastki qatlam ostida qolgan tugmalar`).toEqual([]);
  expect.soft(audit.dialogs, `${label}: dialog muammolari`).toEqual([]);
  expect.soft(audit.tinyTargets, `${label}: 24px dan kichik touch target`).toEqual([]);
}

for (const vp of RESPONSIVE_VIEWPORTS) {
  test.describe(`${vp.width}x${vp.height}`, () => {
    test.use({ viewport: vp });

    test("admin: asosiy sahifalar", async ({ page }, info) => {
      test.setTimeout(180_000);
      await adminHarness(page);
      for (const path of ADMIN_ROUTES) {
        await open(page, path);
        await expectCleanLayout(page, `${path} @${vp.width}`);
      }
      await open(page, "/");
      await page.screenshot({ path: info.outputPath(`dashboard-${vp.width}.png`) });
    });

    test("admin: sidebar / mobil menyu", async ({ page }) => {
      await adminHarness(page);
      await open(page, "/");
      const aside = page.getByRole("complementary", { name: "Yon menyu" });
      if (vp.width >= 1024) {
        // Desktop: doimiy sidebar, guruh ochiladi-yopiladi.
        await expect(aside).toBeVisible();
        const group = aside.getByRole("button", { name: /Naqd nazorati/ });
        await group.click();
        await expect(group).toHaveAttribute("aria-expanded", "true");
        await expect(aside.locator('a[href="/disputes"]')).toBeVisible();
        return;
      }
      // Mobil/planshet: sidebar yashirin, drawer orqali.
      await expect(aside).toBeHidden();
      await page.getByRole("button", { name: "Menyuni ochish" }).click();
      const drawer = page.getByRole("dialog", { name: "Asosiy menyu" });
      await expect(drawer).toBeVisible();
      await drawer.getByRole("button", { name: /Naqd nazorati/ }).click();
      await drawer.getByRole("button", { name: /Xavfsizlik/ }).click();
      const audit = await auditLayout(page, { scrollToEnd: false });
      expect(audit.dialogs).toEqual([]);
      expect(audit.docOverflowPx).toBe(0);
      // Guruh ichidagi eng pastki havolaga aylantirib yetib bo'ladi va u bosiladi.
      const last = drawer.locator('a[href="/sessions"]');
      await last.scrollIntoViewIfNeeded();
      await expect(last).toBeInViewport();
      await last.click();
      await expect(page).toHaveURL(/\/sessions$/);
      await expect(drawer).toBeHidden();
    });

    test("kassir paneli: role guard va sahifalar", async ({ page }) => {
      test.setTimeout(150_000);
      await adminHarness(page, { role: "CASHIER" });
      // Faqat CASHIER roli admin paneliga kira olmaydi — /kassir ga qaytariladi.
      await page.goto("/");
      await expect(page).toHaveURL(/\/kassir$/);
      for (const path of KASSIR_ROUTES) {
        await open(page, path);
        await expectCleanLayout(page, `${path} @${vp.width}`);
      }
    });
  });
}

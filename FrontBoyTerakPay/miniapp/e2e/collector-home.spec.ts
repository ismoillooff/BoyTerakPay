/**
 * Pattachi bosh sahifasi — dizayn regressiyasi (320 / 360 / 390 / 430px).
 *
 *   * gorizontal scroll yo'q (scrollWidth === clientWidth) va hech bir
 *     element ekrandan chiqmaydi;
 *   * «QR yaratish», «Naqd olish», «Tasdiqlar» va naqd kartasi pastki dock
 *     ostida qolmaydi — elementFromPoint bilan tekshiriladi;
 *   * 999 999 999 so'm kabi summalar va 3 xonali badge'lar sig'adi;
 *   * xato holati ham toza chiqadi.
 *
 * Skrinshotlar: PW_SHOTS_DIR berilsa o'sha papkaga (repo'ga emas).
 */

import { expect, test, type Page } from "@playwright/test";

import { auditLayout, hitTestProblem } from "./support/layout-audit";
import { collector, collectorHarness } from "./support/mocks";

const WIDTHS = [320, 360, 390, 430] as const;
const SHOTS = process.env.PW_SHOTS_DIR;

async function open(page: Page, path: string) {
  await page.goto(`/app${path}?qa_init_data=eA%3D%3D`);
  await expect(page.locator("main").first()).toBeVisible();
  await page.waitForLoadState("networkidle", { timeout: 3_000 }).catch(() => undefined);
  await page.waitForTimeout(150);
}

async function expectNoOverflow(page: Page, label: string) {
  const audit = await auditLayout(page);
  expect(audit.docOverflowPx, `${label}: gorizontal scroll`).toBe(0);
  expect(audit.offscreen, `${label}: ekrandan chiqqan elementlar`).toEqual([]);
  expect(audit.covered, `${label}: dock ostida qolgan tugmalar`).toEqual([]);
  expect(audit.tinyTargets, `${label}: 24px dan kichik touch target`).toEqual([]);
}

/** Juda katta summalar va 3 xonali hisoblagichlar — eng og'ir holat. */
function huge(body: Record<string, any>) {
  body.collection = { ...body.collection, expected_tiyin: 99_999_999_900, collected_tiyin: 99_999_999_900, remaining_tiyin: 0, collection_rate: 100 };
  body.cash = { ...body.cash, in_hand_tiyin: 99_999_999_900, available_to_hand_over_tiyin: 99_999_999_900, pending_handover_tiyin: 0 };
  body.shops = { ...body.shops, paid_today: 1234, unpaid_today: 999, partial_today: 0 };
  body.debt = { ...body.debt, debtor_count: 999 };
  body.pending = { ...body.pending, cash_confirmations: 150 };
  body.debt_recovered_today_tiyin = 99_999_999_900;
}

for (const width of WIDTHS) {
  test.describe(`${width}px`, () => {
    test.use({ viewport: { width, height: width === 320 ? 568 : 844 } });

    test("bosh sahifa: layout toza, asosiy amallar bosiladi", async ({ page }) => {
      await collectorHarness(page);
      await open(page, "/collector");

      await expect(page.getByRole("region", { name: /Bugungi yig'im/ })).toBeVisible();
      await expect(page.getByRole("link", { name: /^Bildirishnomalar, 23 ta/ })).toBeVisible();
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/collector-home-${width}.png`, fullPage: true });

      for (const name of [/^QR yaratish/, /^Naqd olish/, /^Qarzdorlar/, /^Tasdiqlar/, /^Qo'limdagi naqd/]) {
        const target = page.getByRole("link", { name }).first();
        expect(await hitTestProblem(page, target), `${name} @${width}`).toBeNull();
      }
      await expectNoOverflow(page, `/collector @${width}`);

      // Faol tab mint fon bilan belgilangan va aria-current bor.
      await expect(page.locator(".col-bottom-nav a[aria-current='page']")).toHaveText("Bosh");
    });

    test("bosh sahifa: 999 999 999 so'm va 3 xonali badge'lar sig'adi", async ({ page }) => {
      await collectorHarness(page, { dashboardPatch: huge });
      await open(page, "/collector");

      await expect(page.getByTestId("collector-collected")).toContainText("999 999 999");
      await expect(page.getByRole("link", { name: /^Qarzdorlar.*999 ta/ })).toBeVisible();
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/collector-home-huge-${width}.png`, fullPage: true });
      await expectNoOverflow(page, `/collector (huge) @${width}`);
    });

    test("bosh sahifa: xato holati", async ({ page }) => {
      await collectorHarness(page);
      await page.route("**/api/v1/collector/dashboard/**", (route) =>
        route.fulfill({ status: 500, json: { error: { code: "SERVER_ERROR", message: "Server vaqtincha ishlamayapti" } } }),
      );
      await open(page, "/collector");
      await expect(page.getByRole("button", { name: /Qayta/ })).toBeVisible();
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/collector-home-error-${width}.png`, fullPage: true });
      await expectNoOverflow(page, `/collector (error) @${width}`);
    });

    test("ichki sahifalar: layout toza, asosiy CTA'lar bosiladi", async ({ page }) => {
      test.setTimeout(180_000);
      await collectorHarness(page);

      // [yo'l, bosilishi shart bo'lgan CTA'lar]
      const screens: [string, { role: "button" | "link"; name: RegExp }[]][] = [
        ["/collector/shops", [{ role: "button", name: /^To'lov olish/ }, { role: "button", name: /^Saralash/ }]],
        [`/collector/shops/${collector.shopId}`, [{ role: "button", name: /^QR$/ }, { role: "button", name: /^Naqd$/ }, { role: "button", name: /Muammo/ }]],
        ["/collector/collection", [{ role: "link", name: /QR orqali/ }, { role: "link", name: /Naqd orqali/ }, { role: "link", name: /^Kassaga topshirish/ }]],
        ["/collector/collection/history", [{ role: "link", name: /A-024-KIYIM/ }]],
        ["/collector/collection/pay-1", []],
        ["/collector/cashbox", [{ role: "button", name: /^Kassaga topshirish/ }, { role: "link", name: /HO-10000/ }]],
        ["/collector/cashbox/ho-1", []],
        ["/collector/debtors", [{ role: "button", name: /^To'lov olish/ }]],
        ["/collector/cash-confirmations", [{ role: "button", name: /^Qabul qildim/ }, { role: "button", name: /^Olmadim/ }]],
        ["/collector/cash-confirmations/decl-0", [{ role: "button", name: /^Qabul qildim/ }, { role: "link", name: /Barcha naqd tasdiqlar/ }]],
        ["/collector/profile", [{ role: "button", name: /Ilovani yopish/ }, { role: "button", name: /^Til/ }]],
        ["/collector/route", [{ role: "button", name: /^To'lov olish/ }, { role: "link", name: /^Batafsil/ }, { role: "link", name: /A-029-KIYIM/ }]],
        ["/collector/issues", [{ role: "button", name: /^Muammo bildirish/ }, { role: "button", name: /^Hal qilingan/ }]],
        ["/collector/notifications", [{ role: "button", name: /^Hammasini o'qilgan deb belgilash/ }, { role: "button", name: /^O'qilmagan: / }]],
        ["/collector/day-close", [{ role: "button", name: /^Kunni yakunlash/ }, { role: "link", name: /^Kassaga/ }, { role: "link", name: /^Tasdiqlar/ }]],
        ["/collector/profile/performance", [{ role: "tab", name: "Hafta" }, { role: "tab", name: "Oy" }]],
      ];

      for (const [path, ctas] of screens) {
        await open(page, path);
        await expect(page.getByText("Kutilmagan xatolik.")).toHaveCount(0);
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/collector${path.replace("/collector", "").replace(/\//g, "-")}-${width}.png`, fullPage: true });
        for (const cta of ctas) {
          const target = page.getByRole(cta.role, { name: cta.name }).first();
          expect(await hitTestProblem(page, target), `${path} ${cta.name} @${width}`).toBeNull();
        }
        await expectNoOverflow(page, `${path} @${width}`);
      }
    });

    test("kassa varag'i va sotuvchilar filtri sarlavha bilan to'qnashmaydi", async ({ page }) => {
      await collectorHarness(page);
      await open(page, "/collector/cashbox");
      await page.getByRole("button", { name: /^Kassaga topshirish/ }).click();
      const dialog = page.getByRole("dialog", { name: "Kassaga topshirish" });
      await expect(dialog).toBeVisible();
      expect(await hitTestProblem(page, dialog.getByRole("button", { name: "Topshirishni yaratish" })), "varaq CTA").toBeNull();
      const audit = await auditLayout(page, { scrollToEnd: false });
      expect(audit.docOverflowPx).toBe(0);
      expect(audit.dialogs).toEqual([]);

      // Yopishqoq qidiruv paneli sarlavha OSTIDA to'xtaydi (ustiga chiqmaydi).
      await open(page, "/collector/shops");
      await page.evaluate(() => window.scrollTo(0, 600));
      await page.waitForTimeout(120);
      const gap = await page.evaluate(() => {
        const header = document.querySelector(".col-header--inner")!.getBoundingClientRect();
        const tools = document.querySelector(".col-tools-sticky")!.getBoundingClientRect();
        return { headerTop: header.top, gap: Math.round(tools.top - header.bottom) };
      });
      expect(gap.headerTop).toBe(0);
      expect(Math.abs(gap.gap), "sarlavha va filtr orasidagi farq").toBeLessThanOrEqual(1);
    });

    test("ikkinchi darajali sahifalar: varaq va segment oqimlari", async ({ page }) => {
      await collectorHarness(page);

      // Murojaat: varaq ochiladi, kategoriya tanlanadi, «Yuborish» bosiladi.
      await open(page, "/collector/issues");
      await page.getByRole("button", { name: /^Muammo bildirish/ }).click();
      const issue = page.getByRole("dialog", { name: "Muammo bildirish" });
      await expect(issue).toBeVisible();
      await issue.getByText("Boshqa").click();
      expect(await hitTestProblem(page, issue.getByRole("button", { name: "Yuborish" })), "«Yuborish»").toBeNull();
      const audit = await auditLayout(page, { scrollToEnd: false });
      expect(audit.docOverflowPx).toBe(0);
      expect(audit.dialogs).toEqual([]);
      await page.keyboard.press("Escape");

      // Marshrut: joriy joydan to'lov varag'i ochiladi.
      await open(page, "/collector/route");
      await page.getByRole("button", { name: /^To'lov olish/ }).first().click();
      await expect(page.getByRole("dialog", { name: "To'lov olish" })).toBeVisible();
      await page.keyboard.press("Escape");

      // Natija: segment almashganda batafsil karta sarlavhasi o'zgaradi.
      await open(page, "/collector/profile/performance");
      await page.getByRole("tab", { name: "Oy" }).click();
      await expect(page.getByRole("heading", { name: "Shu oy" })).toBeVisible();
      await expectNoOverflow(page, `/collector/profile/performance (oy) @${width}`);
    });

    test("toast dock ustida turadi", async ({ page }) => {
      await collectorHarness(page);
      await open(page, "/collector/cashbox");
      const geometry = await page.evaluate(() => {
        const toaster = document.querySelector<HTMLElement>("[role=status][aria-live=polite].fixed")!;
        const dock = document.querySelector(".col-nav-dock")!.getBoundingClientRect();
        return {
          hasClass: document.documentElement.classList.contains("has-dock-nav"),
          toastBottom: parseFloat(getComputedStyle(toaster).bottom),
          dockTopFromBottom: window.innerHeight - dock.top,
        };
      });
      expect(geometry.hasClass).toBe(true);
      expect(geometry.toastBottom - geometry.dockTopFromBottom, "toast va dock orasi").toBeGreaterThanOrEqual(8);
    });

    test("profil: bir nechta sektor — sarlavha va almashtirgich tartibli", async ({ page }) => {
      await collectorHarness(page, {
        mePatch: (me) => {
          const base = me.sectors[0];
          me.sectors = [base, { ...base, sector_public_id: "55555555-5555-4555-8555-555555555555", sector_id: 2, sector_code: "B", sector_name: "B sektor — oziq-ovqat, meva-sabzavot va quruq mevalar" }];
        },
      });
      await open(page, "/collector/profile");
      const heading = page.getByRole("heading", { name: "Mening sektorlarim" });
      await expect(heading).toBeVisible();
      await expect(page.getByText("2 ta sektor biriktirilgan")).toBeVisible();
      const switcher = page.getByRole("button", { name: /^Sektorni almashtirish/ });
      expect(await hitTestProblem(page, switcher)).toBeNull();
      // Sarlavha bir qatorda (o'ralmaydi) va almashtirgich uning ustiga chiqmaydi.
      const [h, b] = await Promise.all([heading.boundingBox(), switcher.boundingBox()]);
      expect(h!.height).toBeLessThanOrEqual(26);
      const overlap = !(b!.x >= h!.x + h!.width || b!.y >= h!.y + h!.height || b!.y + b!.height <= h!.y);
      expect(overlap, "almashtirgich sarlavha ustida").toBe(false);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/collector-profile-multi-${width}.png`, fullPage: true });
      await expectNoOverflow(page, `/collector/profile (2 sektor) @${width}`);

      await switcher.click();
      const dialog = page.getByRole("dialog", { name: "Sektor tanlash" });
      await expect(dialog).toBeVisible();
      await expect(dialog.getByRole("button", { pressed: true })).toHaveCount(1);
    });
  });
}

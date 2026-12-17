/**
 * Mini App (sotuvchi / pattachi / kassir / ochiq QR) — responsive regressiya.
 *
 * Har bir breakpoint'da:
 *   * asosiy ekranlar va bottom sheet'lar umumiy layout auditidan o'tadi
 *     (gorizontal scroll, yashirin qirqilish, pastki menyu ostida qolgan
 *     tugma, dialog chegarasi, touch target ≥24px);
 *   * asosiy CTA'lar HAQIQATAN bosiladi (elementFromPoint).
 *
 * Alohida oqim testlari: «Naqd berdim» dublikat yubormaydi va pending
 * holatni ko'rsatadi; pattachi tasdig'i ikki marta ketmaydi; «QR yaratish»
 * tezkor amali to'g'ridan-to'g'ri QR varag'ini ochadi.
 *
 * Ma'lumot ataylab «og'ir» (uzun F.I.Sh., katta summalar) — e2e/support/mocks.ts.
 */

import { expect, test, type Locator, type Page } from "@playwright/test";

import { auditLayout, hitTestProblem, RESPONSIVE_VIEWPORTS } from "./support/layout-audit";
import { cashier, cashierHarness, collector, collectorHarness, publicQrHarness, sellerHarness } from "./support/mocks";

async function open(page: Page, path: string) {
  await page.goto(`/app${path}${path.includes("?") ? "&" : "?"}qa_init_data=eA%3D%3D`);
  await expect(page.locator("main").first()).toBeVisible();
  // Pattachi paneli fon so'rovlari (polling) tufayli networkidle kelmasligi mumkin.
  await page.waitForLoadState("networkidle", { timeout: 3_000 }).catch(() => undefined);
  await page.waitForTimeout(150);
}

async function expectClean(page: Page, label: string, { scrollToEnd = true } = {}) {
  await expect(page.getByText("Kutilmagan xatolik."), `${label}: xato holati`).toHaveCount(0);
  const audit = await auditLayout(page, { scrollToEnd });
  expect.soft(audit.docOverflowPx, `${label}: gorizontal scroll`).toBe(0);
  expect.soft(audit.offscreen, `${label}: ekrandan chiqqan / qirqilgan elementlar`).toEqual([]);
  expect.soft(audit.covered, `${label}: pastki menyu ostida qolgan tugmalar`).toEqual([]);
  expect.soft(audit.dialogs, `${label}: varaq/dialog muammolari`).toEqual([]);
  // Varaq ochiq bo'lsa, orqa fon elementlari baribir bosilmaydi — faqat
  // sahifa holatida tekshiramiz.
  if (scrollToEnd) expect.soft(audit.tinyTargets, `${label}: 24px dan kichik touch target`).toEqual([]);
}

async function expectTappable(page: Page, locator: Locator, label: string) {
  await expect(locator, label).toBeVisible();
  expect(await hitTestProblem(page, locator), `${label}: bosib bo'lmaydi`).toBeNull();
}

const sheet = (page: Page) => page.getByRole("dialog");

for (const vp of RESPONSIVE_VIEWPORTS) {
  test.describe(`${vp.width}x${vp.height}`, () => {
    test.use({ viewport: vp });

    test("sotuvchi: ekranlar va «Naqd berdim» varag'i", async ({ page }) => {
      test.setTimeout(120_000);
      await sellerHarness(page);
      for (const path of [
        "/seller", "/seller/payments", "/seller/payments/debt", "/seller/payments/calendar", "/seller/payments/history",
        `/seller/payments/history/11111111-1111-4111-8111-111111111111`, "/seller/payments/cash-declarations",
        "/seller/shop", "/seller/support", "/seller/notifications", "/seller/profile",
      ]) {
        await open(page, path);
        await expectClean(page, `${path} @${vp.width}`);
      }

      await open(page, "/seller");
      const cta = page.getByRole("button", { name: /^Naqd berdim/ }).first();
      await expectTappable(page, cta, "«Naqd berdim» tezkor amali");
      await cta.click();
      await expect(sheet(page)).toBeVisible();
      await expectClean(page, `naqd varag'i @${vp.width}`, { scrollToEnd: false });
      await expectTappable(page, sheet(page).getByRole("button", { name: "Naqd berdim", exact: true }), "varaqdagi «Naqd berdim»");
    });

    test("sotuvchi: kutilayotgan so'rovlar varag'i", async ({ page }) => {
      await sellerHarness(page, { pendingCash: 3 });
      await open(page, "/seller");
      await expectClean(page, `/seller (pending) @${vp.width}`);
      await page.getByRole("button", { name: /so'rov yuborildi/i }).first().click();
      const dialog = page.getByRole("dialog", { name: "So'rov yuborildi" });
      await expect(dialog).toBeVisible();
      await expect(dialog.getByTestId("cash-request-row")).toHaveCount(6);
      await expectClean(page, `pending varag'i @${vp.width}`, { scrollToEnd: false });
      await expectTappable(page, dialog.getByRole("button", { name: "Naqd to'ladim" }), "«Naqd to'ladim»");
      await expectTappable(page, dialog.getByRole("link", { name: "So'rovlarim" }), "«So'rovlarim»");
      // Ro'yxat ichidagi «qaytarib olish» ga aylantirib yetib bo'ladi.
      await expectTappable(page, dialog.getByRole("button", { name: /Barcha 3 ta so'rovni qaytarib olish/ }), "«Barchasini qaytarib olish»");
    });

    test("pattachi: ekranlar, to'lov varag'i, QR va naqd tasdiqlari", async ({ page }) => {
      test.setTimeout(150_000);
      await collectorHarness(page);
      for (const path of [
        "/collector", "/collector/shops", `/collector/shops/${collector.shopId}`, "/collector/debtors", "/collector/route",
        "/collector/collection", "/collector/collection/history", "/collector/cash-confirmations", "/collector/cashbox",
        "/collector/issues", "/collector/notifications", "/collector/day-close", "/collector/profile", "/collector/profile/performance",
      ]) {
        await open(page, path);
        await expectClean(page, `${path} @${vp.width}`);
      }

      await open(page, "/collector");
      await expectTappable(page, page.getByRole("link", { name: /QR yaratish/ }).first(), "«QR yaratish»");

      // To'lov olish varag'i: ikkala amal tugmasi ko'rinadi va bosiladi.
      await open(page, "/collector/shops");
      await page.getByRole("button", { name: "To'lov olish" }).first().click();
      await expect(sheet(page)).toBeVisible();
      await expectClean(page, `to'lov varag'i @${vp.width}`, { scrollToEnd: false });
      await expectTappable(page, sheet(page).getByRole("button", { name: "QR", exact: true }), "varaqdagi «QR»");
      await expectTappable(page, sheet(page).getByRole("button", { name: "Naqd", exact: true }), "varaqdagi «Naqd»");

      // QR yaratildi: QR va «bekor qilish» varaqqa sig'adi.
      await sheet(page).getByRole("button", { name: "QR", exact: true }).click();
      await expect(sheet(page).getByRole("img", { name: "To'lov QR kodi" })).toBeVisible();
      await expectClean(page, `QR varag'i @${vp.width}`, { scrollToEnd: false });
      await expectTappable(page, sheet(page).getByRole("button", { name: "QR ni bekor qilish" }), "«QR ni bekor qilish»");

      // Naqd tasdiqlari: «Olmadim» / «Qabul qildim» har kartada bosiladi.
      await open(page, "/collector/cash-confirmations");
      const cards = page.locator("main article");
      await expect(cards).toHaveCount(3);
      for (const index of [0, 2]) {
        await expectTappable(page, cards.nth(index).getByRole("button", { name: "Olmadim" }), `karta ${index}: «Olmadim»`);
        await expectTappable(page, cards.nth(index).getByRole("button", { name: "Qabul qildim" }), `karta ${index}: «Qabul qildim»`);
      }
      await cards.first().getByRole("button", { name: "Olmadim" }).click();
      await expect(sheet(page)).toBeVisible();
      await expectClean(page, `rad etish varag'i @${vp.width}`, { scrollToEnd: false });
      await expectTappable(page, sheet(page).getByRole("button", { name: "Olmadim" }), "rad etish «Olmadim»");
      await expectTappable(page, sheet(page).getByRole("button", { name: "Bekor" }), "rad etish «Bekor»");
    });

    test("kassir: ekranlar va tasdiqlash varag'i", async ({ page }) => {
      await cashierHarness(page);
      for (const path of ["", "/handovers", `/handovers/${cashier.handoverId}`, "/cashbox", `/cashbox/${cashier.entryId}`, "/history", "/notifications", "/profile"]) {
        await open(page, `/cashier${path}`);
        await expectClean(page, `/cashier${path} @${vp.width}`);
      }
      await open(page, `/cashier/handovers/${cashier.handoverId}`);
      await page.getByRole("button", { name: "TASDIQLASH" }).click();
      await expectClean(page, `kassir tasdiq varag'i @${vp.width}`, { scrollToEnd: false });
      await expectTappable(page, page.getByRole("button", { name: "HA, QABUL QILDIM" }), "«HA, QABUL QILDIM»");
    });

    test("ochiq QR to'lov sahifasi", async ({ page }) => {
      await publicQrHarness(page);
      await page.goto("/pay/tok");
      await expect(page.getByText("A-024-KIYIM").first()).toBeVisible();
      await expectClean(page, `/pay @${vp.width}`);
    });
  });
}

/* ================================================================ oqimlar */

test.describe("oqimlar (360x640)", () => {
  test.use({ viewport: { width: 360, height: 640 } });

  test("«Naqd berdim»: ikki marta bosish — bitta so'rov, pending holat, tugma qayta faollashmaydi", async ({ page }) => {
    await sellerHarness(page, { declareDelayMs: 800 });
    const posts: string[] = [];
    page.on("request", (r) => {
      if (r.method() === "POST" && r.url().includes("/seller/cash-declarations/")) posts.push(r.url());
    });
    await open(page, "/seller");
    await page.getByRole("button", { name: /^Naqd berdim/ }).first().click();
    const submit = sheet(page).getByRole("button", { name: "Naqd berdim", exact: true });
    await submit.click();
    const pending = sheet(page).getByRole("button", { name: /Yuborilmoqda/ });
    await expect(pending).toBeDisabled();
    await pending.click({ force: true }); // ikkinchi bosish — e'tiborsiz
    await expect(page.getByRole("dialog", { name: "Pattachi tasdig'i kutilmoqda" })).toBeVisible();
    expect(posts).toHaveLength(1);

    await sheet(page).getByRole("button", { name: "Yopish" }).click();
    // Bosh sahifa endi «So'rov yuborildi» ni ko'rsatadi (server holatidan).
    await expect(page.getByRole("button", { name: /so'rov yuborildi/i })).toBeVisible();
    // Qayta ochilganda — forma emas, kutilayotgan so'rovlar ro'yxati.
    await page.getByRole("button", { name: /so'rov yuborildi/i }).click();
    await expect(page.getByRole("dialog", { name: "So'rov yuborildi" })).toBeVisible();
    await expect(sheet(page).getByRole("button", { name: "Naqd berdim", exact: true })).toHaveCount(0);
    expect(posts).toHaveLength(1);
  });

  test("pattachi tasdig'i: ikki marta bosish — bitta POST, karta ro'yxatdan ketadi", async ({ page }) => {
    await collectorHarness(page, { confirmDelayMs: 800 });
    const posts: string[] = [];
    page.on("request", (r) => {
      if (r.method() === "POST" && /cash-confirmations\/[^/]+\/confirm\/$/.test(new URL(r.url()).pathname)) posts.push(r.url());
    });
    await open(page, "/collector/cash-confirmations");
    await expect(page.locator("main article")).toHaveCount(3);
    await page.locator("main article").first().getByRole("button", { name: "Qabul qildim" }).click();
    const confirm = sheet(page).getByRole("button", { name: "Qabul qildim" });
    await confirm.click();
    await expect(confirm).toBeDisabled();
    await confirm.click({ force: true });
    await expect(sheet(page)).toHaveCount(0);
    await expect(page.locator("main article")).toHaveCount(2);
    expect(posts).toHaveLength(1);
  });

  test("«QR yaratish» tezkor amali QR varag'ini to'g'ridan-to'g'ri ochadi", async ({ page }) => {
    await collectorHarness(page);
    await open(page, "/collector");
    await page.getByRole("link", { name: /QR yaratish/ }).first().click();
    await expect(page).toHaveURL(/intent=qr/);
    await page.getByRole("button", { name: "To'lov olish" }).first().click();
    // Usul allaqachon tanlangan: bitta «QR yaratish» tugmasi, «Naqd» yo'q.
    await expect(sheet(page).getByRole("button", { name: "Naqd", exact: true })).toHaveCount(0);
    await sheet(page).getByRole("button", { name: "QR yaratish" }).click();
    await expect(sheet(page).getByRole("img", { name: "To'lov QR kodi" })).toBeVisible();
  });

  test("online ulanmagan bo'lsa «QR yaratish» intent'i naqdni yopib qo'ymaydi", async ({ page }) => {
    await collectorHarness(page, { online: false });
    await open(page, "/collector/shops?intent=qr");
    await page.getByRole("button", { name: "To'lov olish" }).first().click();
    await expect(sheet(page).getByRole("button", { name: "Naqd", exact: true })).toBeEnabled();
  });
});

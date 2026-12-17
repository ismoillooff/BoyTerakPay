import { expect, test, type Page } from "@playwright/test";

const session = {
  access_token: "test-access", expires_in: 900,
  user: { public_id: "admin", full_name: "Finance Admin", phone_normalized: "+998900000000" },
  roles: ["FINANCE_ADMIN"],
  permissions: ["report.view", "payment.view", "payment.reverse", "cash.dispute_resolve", "cashbox.view", "cashbox.adjust", "billing.view", "billing.health_view", "audit.view", "structure.view", "user.view", "user.update"],
  scope: { market_ids: [1], sector_ids: [1] },
};

test.beforeEach(async ({ page }) => {
  let reversed = false;
  let cashResolved = false;
  await page.addInitScript(() => localStorage.setItem("boyterakpay.admin.refresh", "test-refresh"));
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/auth/admin/refresh/")) return route.fulfill({ json: session });
    // Lug'atlar: bozor tanlagichi va «bozor kodi bilan tasdiqlash» shu yerdan.
    if (url.pathname.includes("/admin/work-queue/")) return route.fulfill({ json: { count: 0, next: null, previous: null, results: [], summary: {} } });
    if (url.pathname.endsWith("/admin/lookups/")) return route.fulfill({ json: { markets: [{ id: 1, public_id: "m1", code: "BT", name: "Boyterak bozori", is_active: true, full_access: true }], sectors: [{ id: 1, public_id: "s1", code: "A", name: "A sektor", market_id: 1, is_active: true }], collectors: [], cashiers: [], providers: ["CLICK", "PAYME"] } });
    if (url.pathname.endsWith("/admin/operations/summary/")) return route.fulfill({ json: { stale_payments: 4, pending_handovers: 2, open_disputes: 1, open_support: 3, open_issues: 2 } });
    // Dashboard `analytics/overview/` + `analytics/timeseries/` +
    // `operations/system-health/` dan oziqlanadi. Shakl BACKEND kontrakti
    // bo'yicha to'liq beriladi: yetishmagan maydon vidjetni yiqitadi.
    if (url.pathname.endsWith("/admin/analytics/overview/")) return route.fulfill({ json: {
      period: { preset: "today", date_from: "2026-09-15", date_to: "2026-09-15", days: 1, compare: "previous", compare_from: "2026-09-14", compare_to: "2026-09-14", granularity: "day", timezone: "Asia/Tashkent" },
      spark_window: { date_from: "2026-09-01", date_to: "2026-09-15", granularity: "day" },
      cash_chain_available: true,
      kpis: {
        charged: { value: 1000000, previous: 900000, change_pct: 11.1, trend: [1, 2, 3] }, received: { value: 1000000, previous: 900000, change_pct: 11.1, trend: [1, 2, 3] }, collected: { value: 1000000, previous: 900000, change_pct: 11.1, trend: [1, 2, 3] }, remaining: { value: 1000000, previous: 900000, change_pct: 11.1, trend: [1, 2, 3] },
        collection_rate: { value: 50, previous: 45, change_pp: 5 },
        online: { value: 1000000, previous: 900000, change_pct: 11.1, trend: [1, 2, 3] }, cash: { value: 1000000, previous: 900000, change_pct: 11.1, trend: [1, 2, 3] }, debt: { value: 1000000, previous: 900000, change_pct: 11.1, trend: [1, 2, 3] },
        debtor_count: { value: 1, count: 1 },
        handed_over: { value: 1000000, previous: 900000, change_pct: 11.1, trend: [1, 2, 3] },
        collector_cash_in_hand: { value: 200000 },
        pending_handovers: { value: 200000, count: 2 },
        cashbox_balance: { value: 0 },
      },
      payment_mix: { total_tiyin: 500000, count: 2, channels: [
        { key: "CLICK", amount_tiyin: 300000, count: 1, share_pct: 60 },
        { key: "CASH", amount_tiyin: 200000, count: 1, share_pct: 40 },
      ] },
      debt_aging: [],
      money_flow: {
        flow: { click_tiyin: 300000, payme_tiyin: 0, other_online_tiyin: 0, online_tiyin: 300000, cash_tiyin: 200000, total_tiyin: 500000, handed_over_confirmed_tiyin: 0, cashbox_inflow_tiyin: 0 },
        cash_chain: { collector_cash_in_hand_tiyin: 200000, pending_handovers_tiyin: 200000, disputed_handovers_tiyin: 0, cashbox_balance_tiyin: 0 },
      },
    } });
    if (url.pathname.endsWith("/admin/analytics/timeseries/")) return route.fulfill({ json: {
      period: { preset: "today", date_from: "2026-09-15", date_to: "2026-09-15", days: 1, compare: "previous", compare_from: "2026-09-14", compare_to: "2026-09-14", granularity: "day", timezone: "Asia/Tashkent" },
      buckets: [{ date_from: "2026-09-15", date_to: "2026-09-15", charged_tiyin: 1000000, collected_tiyin: 500000, received: { total: 500000, CLICK: 300000, PAYME: 0, CASH: 200000, OTHER: 0 } }],
      summary: { received_tiyin: 500000, charged_tiyin: 1000000, collected_tiyin: 500000, remaining_tiyin: 500000, collection_rate: 50, average_daily_received_tiyin: 500000 },
    } });
    // Qarzdorlar sahifasi: `period`/`kpis`/`by_market` — kontraktda doim bor.
    if (url.pathname.endsWith("/admin/analytics/debt/")) return route.fulfill({ json: {
      period: { preset: "today", date_from: "2026-09-15", date_to: "2026-09-15", days: 1, compare: "previous", compare_from: "2026-09-14", compare_to: "2026-09-14", granularity: "day", timezone: "Asia/Tashkent" },
      kpis: { total_debt: { value: 0, previous: 0, change_pct: null, trend: null }, new_debt: { value: 0, previous: 0, change_pct: null, trend: null }, recovered_debt: { value: 0, previous: 0, change_pct: null, trend: null }, debtor_count: { value: 0 }, average_debt: { value: null }, oldest_debt_days: { value: null, date: null }, collection_rate: { value: null, previous: null, change_pp: null } },
      trend: [], aging: [], by_market: [], by_sector: [], top_debtors: [],
    } });
    if (url.pathname.endsWith("/admin/operations/system-health/")) return route.fulfill({ json: {
      healthy: true,
      database: { healthy: true },
      disk: { healthy: true, warning: false, used_percent: 41 },
      backup: { healthy: true, configured: true, fresh: true, age_seconds: 3600 },
      billing: { healthy: true, missing_charges_count: 0, generation_errors: 0 },
      payments: { stale_pending: 4 },
      notifications: { healthy: true },
      checked_at: "2026-09-15T10:00:00Z",
    } });
    if (/\/admin\/payments\/[0-9a-f-]+\/reverse\/$/.test(url.pathname)) { reversed = true; return route.fulfill({ json: { public_id: "11111111-1111-1111-1111-111111111111", status: "REVERSED" } }); }
    // Mock backend KONTRAKTINI to'liq takrorlaydi (`conservation`,
    // `financial_timeline`, `method`/`source`): yetishmagan maydon sahifani
    // yiqitadi va bu real xatoni yashiradi.
    if (/\/admin\/payments\/[0-9a-f-]+\/$/.test(url.pathname)) return route.fulfill({ json: { public_id: "11111111-1111-1111-1111-111111111111", created_at: "2026-09-15T10:00:00Z", business_date: "2026-09-15", paid_at: "2026-09-15T10:00:00Z", seller_name: "Ali", market_place_code: "A-024", method: "ONLINE", provider: "CLICK", provider_transaction_id: "clk-1", source: "SELLER_ONLINE", amount_tiyin: 100000, allocated_tiyin: 100000, credited_tiyin: 0, status: reversed ? "REVERSED" : "CONFIRMED", reversed_at: reversed ? "2026-09-15T11:00:00Z" : null, reversal_reason: reversed ? "Provayder qaytardi" : "", conservation: { amount_tiyin: 100000, allocated_tiyin: 100000, credited_tiyin: 0, balanced: true }, allocations: [{ billing_date: "2026-09-15", amount_tiyin: 100000, charge_status: reversed ? "UNPAID" : "PAID" }], provider_transactions: [], webhook_events: [], credit_entries: [], financial_timeline: [], audit_timeline: [] } });
    if (/\/admin\/cash\/[0-9a-f-]+\/resolve\/$/.test(url.pathname)) { cashResolved = true; return route.fulfill({ json: { public_id: "22222222-2222-2222-2222-222222222222", status: "REJECTED", amount_tiyin: 100000 } }); }
    if (/\/admin\/cash\/[0-9a-f-]+\/$/.test(url.pathname)) return route.fulfill({ json: { public_id: "22222222-2222-2222-2222-222222222222", declared_at: "2026-09-15T10:00:00Z", seller: "Ali", collector: "Javlon", amount_tiyin: 100000, status: cashResolved ? "REJECTED" : "DISPUTED", audit_timeline: [] } });
    if (url.pathname.endsWith("/admin/cashbox/adjustments/")) return route.fulfill({ status: 201, json: { public_id: "33333333-3333-3333-3333-333333333333", entry_type: "ADJUSTMENT", amount_tiyin: -100000 } });
    if (url.pathname.endsWith("/admin/payments/")) return route.fulfill({ json: { count: 1, next: null, previous: null, results: [{ public_id: "11111111-1111-1111-1111-111111111111", created_at: "2026-09-15T10:00:00Z", seller_name: "Ali", market_place_code: "A-024", method: "ONLINE", provider: "CLICK", amount_tiyin: 100000, status: "CONFIRMED" }] } });
    if (url.pathname.endsWith("/admin/payments/health/")) return route.fulfill({ json: { pending_over_threshold: 4, provider_mismatch_count: 0, allocation_mismatch_count: 0, failed_callbacks_24h: 0, provider_mismatches: {} } });
    if (url.pathname.endsWith("/admin/disputes/")) return route.fulfill({ json: { count: 0, results: [] } });
    if (url.pathname.endsWith("/admin/reports/")) return route.fulfill({ json: { payments: { count: 1, amount_tiyin: 100000 }, confirmed: { count: 1, amount_tiyin: 100000 }, reversed: { count: 0, amount_tiyin: 0 }, cashbox: { balance_tiyin: 0, entries: 0 }, core: { billed_tiyin: 100000, collected_tiyin: 100000, outstanding_tiyin: 0, collection_rate: 100, advance_tiyin: 0, pending_tiyin: 0 }, by_method: [], by_provider: [], by_collector: [], by_market_sector: [], by_day: [] } });
    return route.fulfill({ json: { count: 0, next: null, previous: null, results: [] } });
  });
});

test("finance operator payment trace and explicit reversal", async ({ page }) => {
  await page.goto("/payments");
  await expect(page.getByRole("heading", { name: "To'lovlar" })).toBeVisible();
  // «Ali» matni jadvalda ham, yon kartalarda ham uchraydi — qat'iy rejimda
  // aniq qatorni tanlaymiz.
  await page.getByRole("row").filter({ hasText: "Ali" }).first().click();
  await expect(page.getByText("FIFO taqsimot")).toBeVisible();
  await page.getByLabel("Sabab").fill("Provayder qaytardi");
  await page.getByLabel(/Tasdiqlash uchun/).fill("11111111-1111-1111-1111-111111111111");
  await page.getByRole("button", { name: "Reversal qilish" }).click();
  // Holatlar UI'da o'zbekcha ko'rsatiladi (`statusLabel`), xom enum emas.
  await expect(page.getByText("Bekor qilingan").first()).toBeVisible();
});

test("all finance and operations routes render real pages", async ({ page }) => {
  const pages: Array<[string, string]> = [
    ["/", "Dashboard"], ["/payments", "To'lovlar"], ["/qr", "QR to'lovlar"],
    ["/cash", "Naqd e'lonlari"], ["/handovers", "Kassaga topshirish"],
    ["/cashbox", "Kassa jurnali"], ["/disputes", "Nizolar markazi"],
    ["/reconciliation", "Solishtirish"], ["/support", "Murojaatlar"],
    ["/issues", "Pattachi muammolari"], ["/reports", "Moliyaviy hisobotlar"],
    ["/audit", "Audit"],
  ];
  for (const [path, heading] of pages) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: heading })).toBeVisible();
  }
});

test("cash dispute and cashbox adjustment require operator inputs", async ({ page }) => {
  await page.goto("/cash/22222222-2222-2222-2222-222222222222");
  await expect(page.getByText("Nizoni hal qilish")).toBeVisible();
  await page.getByLabel("Sabab").fill("Dalil tasdiqlanmadi");
  await page.getByLabel(/Tasdiqlash uchun/).fill("22222222-2222-2222-2222-222222222222");
  await page.getByRole("button", { name: "Amalni tasdiqlash" }).click();
  await expect(page.getByText("Rad etilgan").first()).toBeVisible();

  await page.goto("/cashbox");
  await page.getByRole("button", { name: "Tuzatish" }).click();
  const adjustment = page.locator("#cashbox-form");
  // Tanlagichning ochiq nomi `aria-label="Bozor"` — `exact` bo'lmasa
  // «...bozor kodini...» maydoni ham mos keladi.
  await adjustment.getByRole("combobox", { name: "Bozor", exact: true }).selectOption("1");
  await adjustment.getByLabel("Summa (so'm)").fill("1000");
  await adjustment.getByLabel("Yo'nalish").selectOption("OUT");
  await adjustment.getByLabel("Sabab").fill("Sanash farqi");
  // Tasdiqlash maydoni bozor kodini TALAB qiladi — yorliqda kod ham ko'rinadi.
  await adjustment.getByLabel(/Tasdiqlash uchun bozor kodini/).fill("BT");
  await page.getByRole("button", { name: "Tasdiqlash" }).click();
  await expect(page.getByRole("heading", { name: "Kassa jurnali" })).toBeVisible();
});

test("admin responsive visual smoke", async ({ page }, testInfo) => {
  for (const width of [1024, 1280, 1366, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`dashboard-${width}.png`), fullPage: true });
    await page.goto("/payments");
    await expect(page.getByRole("heading", { name: "To'lovlar" })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`payments-${width}.png`), fullPage: true });
    await page.goto("/reports");
    await expect(page.getByRole("heading", { name: "Moliyaviy hisobotlar" })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`reports-${width}.png`), fullPage: true });
  }
});

/** Yon menyudagi havola: `href` ANIQ mos kelsin (`/cash` ≠ `/cash-chain`). */
function navLink(nav: ReturnType<Page["getByRole"]>, href: string) {
  return nav.locator(`a[href="${href}"], a[href^="${href}?"]`).first();
}

/**
 * Yon menyu — qayta tartiblangandan keyingi xatti-harakat.
 *
 * Bu test smoke checklistdagi qo'lda bosib tekshiriladigan bandlarni
 * avtomatlashtiradi: kundalik bo'limlar doim ko'rinadi, qolganlari
 * yig'iladigan guruhlarda, badge parentda jamlanadi va joriy sahifa
 * guruh ichida bo'lsa guruh o'zi ochiladi.
 */
test("sidebar: doimiy bo'limlar, dropdownlar, badge jamlanishi", async ({ page }) => {
  await page.goto("/");
  const nav = page.getByRole("complementary", { name: "Yon menyu" });
  await expect(nav).toBeVisible();

  // --- Sarlavhalar: ASOSIY / ODAMLAR / QO'SHIMCHA (CSS uppercase)
  for (const label of [/asosiy/i, /odamlar/i, /qo'shimcha/i]) {
    await expect(nav.getByText(label).first()).toBeVisible();
  }

  // --- Kundalik bo'limlar HECH NARSA bosmasdan ko'rinadi.
  //     `href` bo'yicha izlaymiz: badge bor elementda ochiq nom «Solishtirish 4»
  //     bo'ladi, ya'ni matn bo'yicha aniq moslik ishonchsiz.
  const pinned: Array<[string, string]> = [
    ["/", "Dashboard"], ["/work-queue", "Ish navbati"], ["/cash-chain", "Naqd zanjiri"],
    ["/reconciliation", "Solishtirish"], ["/debtors", "Qarzdorlar"], ["/payments", "To'lovlar"],
    ["/sellers", "Sotuvchilar"], ["/collectors", "Pattachilar"], ["/cashiers", "Kassirlar"],
  ];
  for (const [href, label] of pinned) {
    const link = navLink(nav, href);
    await expect(link).toBeVisible();
    await expect(link).toContainText(label);
  }

  // --- Yig'iladigan guruhlar: boshida YOPIQ
  const groups = ["Naqd nazorati", "Hisob va billing", "Bozor tuzilmasi",
                  "Moliya va hisobotlar", "Xizmat", "Xavfsizlik", "Tizim"];
  for (const label of groups) {
    await expect(nav.getByRole("button", { name: new RegExp(label) }))
      .toHaveAttribute("aria-expanded", "false");
  }

  // --- Badge jamlanishi: «Naqd nazorati» = Topshirishlar 2 + Nizolar 1 = 3;
  //     «Xizmat» = Murojaatlar 3 + Muammolar 2 = 5.
  await expect(nav.getByRole("button", { name: /Naqd nazorati/ })).toContainText("3");
  await expect(nav.getByRole("button", { name: /Xizmat/ })).toContainText("5");
  // Doimiy bo'limdagi badge ham joyida: Solishtirish = 4.
  await expect(navLink(nav, "/reconciliation")).toContainText("4");

  // --- Ochiladi va yopiladi
  const cash = nav.getByRole("button", { name: /Naqd nazorati/ });
  await cash.click();
  await expect(cash).toHaveAttribute("aria-expanded", "true");
  for (const [href, label] of [["/cash", "Naqd e'lonlari"], ["/handovers", "Topshirishlar"],
                               ["/cashbox", "Kassa jurnali"], ["/disputes", "Nizolar"]] as const) {
    const link = navLink(nav, href);
    await expect(link).toBeVisible();
    await expect(link).toContainText(label);
  }
  await cash.click();
  await expect(cash).toHaveAttribute("aria-expanded", "false");
  await expect(navLink(nav, "/disputes")).toBeHidden();

  // --- Joriy sahifa guruh ichida bo'lsa, guruh O'ZI ochiladi
  await page.goto("/disputes");
  await expect(nav.getByRole("button", { name: /Naqd nazorati/ }))
    .toHaveAttribute("aria-expanded", "true");
  await expect(navLink(nav, "/disputes")).toBeVisible();
});

test("smoke: checklistdagi kundalik bo'limlar ochiladi", async ({ page }) => {
  const sections: Array<[string, string | RegExp]> = [
    ["/", "Dashboard"],
    ["/work-queue", /Ish navbati/],
    ["/cash-chain", /Naqd zanjiri/],
    ["/reconciliation", "Solishtirish"],
    ["/debtors", /Qarzdor/],
    ["/payments", "To'lovlar"],
    ["/sellers", "Sotuvchilar"],
    ["/collectors", "Pattachilar"],
    ["/cashiers", "Kassirlar"],
  ];
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  for (const [path, heading] of sections) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: heading }).first()).toBeVisible();
  }
  expect(errors).toEqual([]);
});

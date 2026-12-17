/**
 * Admin / kassir panellari uchun responsive QA mock'lari.
 *
 * Shakllar backend kontraktiga mos (src/lib/types.ts, src/lib/analytics.ts,
 * src/features/kassir/types.ts). Noma'lum endpoint — bo'sh sahifalangan
 * ro'yxat: sahifa «bo'sh holat» ni ko'rsatishi kerak, yiqilmasligi kerak.
 * Hech qanday so'rov haqiqiy serverga ketmaydi.
 */

import type { Page, Route } from "@playwright/test";

const MARKET = "Boyterak dehqon va oziq-ovqat bozori";
const LONG = "Abdurahmonov Muhammadali Shavkatovich";

const period = { preset: "today", date_from: "2026-09-15", date_to: "2026-09-15", days: 1, compare: "previous", compare_from: "2026-09-14", compare_to: "2026-09-14", granularity: "day", timezone: "Asia/Tashkent" };
const kpi = (value: number) => ({ value, previous: Math.round(value * 0.9), change_pct: 11.1, trend: [1, 3, 2, 5, 4] });
const list = <T>(results: T[], extra: Record<string, unknown> = {}) => ({ count: results.length, next: null, previous: null, results, ...extra });

const ADMIN_PERMISSIONS = [
  "report.view", "payment.view", "payment.reverse", "cash.dispute_resolve", "cashbox.view", "cashbox.adjust",
  "billing.view", "billing.health_view", "audit.view", "structure.view", "user.view", "user.update", "user.create",
];

export async function adminHarness(page: Page, { role = "FINANCE_ADMIN" as "FINANCE_ADMIN" | "CASHIER" } = {}) {
  const session = {
    access_token: "test-access", expires_in: 900,
    user: { public_id: "admin", full_name: role === "CASHIER" ? "Kassir Aliyev Baxtiyor O'ktamovich" : "Finance Admin", phone_normalized: "+998900000000" },
    roles: [role],
    permissions: role === "CASHIER" ? ["cashbox.view"] : ADMIN_PERMISSIONS,
    scope: { market_ids: [1], sector_ids: [1] },
  };
  const handover = { public_id: "11111111-1111-4111-8111-111111111111", reference: "HO-10001", status: "PENDING", amount_tiyin: 12_345_600_000, counted_amount_tiyin: null, mismatch_tiyin: null, collector_name: LONG, collector_phone_masked: "+998 ** *** 21", sector_name: "A sektor — kiyim-kechak", market_name: MARKET, payment_count: 42, business_date: "2026-09-15", created_at: "2026-09-15T08:00:00Z", confirmed_at: null, disputed_at: null, cashier_name: null, dispute_note: "", note: "Kechki smena, ikki sektor jamlanmasi" };
  const userRow = { public_id: "u1", id: 1, full_name: LONG, phone_normalized: "+998901234567", phone_masked: "+998 ** *** 67", status: "ACTIVE", telegram_link_status: "LINKED", telegram_user_id: 1, telegram_linked_at: "2026-01-02T00:00:00Z", places: ["A-024-KIYIM", "A-025-KIYIM", "B-101-OZIQ"], roles: ["SELLER"], markets: [MARKET], market_names: [MARKET], telegram_linked: true, created_at: "2026-01-01T00:00:00Z", last_login_at: "2026-09-15T08:00:00Z", outstanding_tiyin: 4_875_000_000, shops_count: 3, sectors: ["A"], cash_in_hand_tiyin: 4_000_000_000 };

  await page.addInitScript(() => localStorage.setItem("boyterakpay.admin.refresh", "test-refresh"));
  await page.route("**/api/v1/**", async (route: Route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, json: body });

    if (p.endsWith("/auth/admin/refresh/")) return json(session);
    if (p.endsWith("/admin/lookups/")) return json({ markets: [{ id: 1, public_id: "m1", code: "BT", name: MARKET, is_active: true, full_access: true }], sectors: [{ id: 1, public_id: "s1", code: "A", name: "A sektor", market_id: 1, is_active: true }], collectors: [], cashiers: [], providers: ["CLICK", "PAYME"] });
    if (p.endsWith("/admin/operations/summary/")) return json({ stale_payments: 4, pending_handovers: 12, open_disputes: 3, open_support: 27, open_issues: 2 });
    if (p.includes("/admin/work-queue/")) return json({ ...list([]), summary: {} });
    if (p.endsWith("/admin/analytics/overview/")) return json({
      period, spark_window: { date_from: "2026-09-01", date_to: "2026-09-15", granularity: "day" }, cash_chain_available: true,
      kpis: { charged: kpi(123_456_780_000), received: kpi(98_765_430_000), collected: kpi(98_765_430_000), remaining: kpi(24_691_350_000), collection_rate: { value: 80, previous: 75, change_pp: 5 }, online: kpi(45_000_000_000), cash: kpi(53_765_430_000), debt: kpi(987_654_320_000), debtor_count: { value: 1234, count: 1234 }, handed_over: kpi(50_000_000_000), collector_cash_in_hand: { value: 3_765_430_000 }, pending_handovers: { value: 12_345_600_000, count: 12 }, cashbox_balance: { value: 98_765_400_000 } },
      payment_mix: { total_tiyin: 98_765_430_000, count: 2400, channels: [{ key: "CLICK", amount_tiyin: 30_000_000_000, count: 800, share_pct: 30 }, { key: "PAYME", amount_tiyin: 15_000_000_000, count: 400, share_pct: 15 }, { key: "CASH", amount_tiyin: 53_765_430_000, count: 1200, share_pct: 55 }] },
      debt_aging: [],
      money_flow: { flow: { click_tiyin: 30_000_000_000, payme_tiyin: 15_000_000_000, other_online_tiyin: 0, online_tiyin: 45_000_000_000, cash_tiyin: 53_765_430_000, total_tiyin: 98_765_430_000, handed_over_confirmed_tiyin: 50_000_000_000, cashbox_inflow_tiyin: 50_000_000_000 }, cash_chain: { collector_cash_in_hand_tiyin: 3_765_430_000, pending_handovers_tiyin: 12_345_600_000, disputed_handovers_tiyin: 500_000_000, cashbox_balance_tiyin: 98_765_400_000 } },
    });
    if (p.endsWith("/admin/analytics/timeseries/")) return json({ period, buckets: [{ date_from: "2026-09-15", date_to: "2026-09-15", charged_tiyin: 123_456_780_000, collected_tiyin: 98_765_430_000, received: { total: 98_765_430_000, CLICK: 30_000_000_000, PAYME: 15_000_000_000, CASH: 53_765_430_000, OTHER: 0 } }], summary: { received_tiyin: 98_765_430_000, charged_tiyin: 123_456_780_000, collected_tiyin: 98_765_430_000, remaining_tiyin: 24_691_350_000, collection_rate: 80, average_daily_received_tiyin: 98_765_430_000 } });
    if (p.endsWith("/admin/operations/system-health/")) return json({ healthy: true, database: { healthy: true }, disk: { healthy: true, warning: false, used_percent: 41 }, backup: { healthy: true, configured: true, fresh: true, age_seconds: 3600 }, billing: { healthy: true, missing_charges_count: 0, generation_errors: 0 }, payments: { stale_pending: 4 }, notifications: { healthy: true }, checked_at: "2026-09-15T10:00:00Z" });
    if (p.endsWith("/admin/analytics/debt/")) return json({
      period,
      kpis: { total_debt: kpi(987_654_320_000), new_debt: kpi(12_345_600_000), recovered_debt: kpi(5_000_000_000), debtor_count: { value: 1234, count: 1234 }, average_debt: { value: 800_000_000 }, oldest_debt_days: { value: 97, date: "2026-06-10" }, collection_rate: { value: 80, previous: 75, change_pp: 5 } },
      trend: [{ date_from: "2026-09-15", date_to: "2026-09-15", debt_tiyin: 987_654_320_000 }],
      aging: [], by_market: [{ id: 1, name: MARKET, outstanding_tiyin: 987_654_320_000, open_charges: 9876 }], by_sector: [{ id: 1, code: "A", market_name: MARKET, outstanding_tiyin: 987_654_320_000, open_charges: 9876 }], top_debtors: [],
    });
    if (p.endsWith("/admin/cash-chain/board/")) return json({ date_from: "2026-09-15", date_to: "2026-09-15", cash_chain_available: true, disputed_handovers: { count: 3, amount_tiyin: 500_000_000 }, stages: [
      { key: "declared", label: "Sotuvchi «naqd berdim»", count: 42, amount_tiyin: 5_250_000_000, kind: "now", link: "/cash", hint: "Pattachi tasdig'ini kutmoqda" },
      { key: "in_hand", label: "Pattachilar qo'lida", count: 18, amount_tiyin: 3_765_430_000, kind: "now", link: "/cash-chain?tab=balances", hint: "Hali kassaga topshirilmagan" },
      { key: "pending", label: "Topshirish kutilmoqda", count: 12, amount_tiyin: 12_345_600_000, kind: "now", link: "/handovers", hint: "Kassir qabul qilishi kerak" },
      { key: "cashbox", label: "Kassaga tushdi", count: 120, amount_tiyin: 98_765_400_000, kind: "period", link: "/cashbox", hint: "Davr ichida" },
    ] });
    if (p.endsWith("/admin/disputes/")) return json(list([]));
    if (p.endsWith("/admin/security/overview/")) {
      const event = { at: "2026-09-15T08:00:00Z", created_at: "2026-09-15T08:00:00Z", action: "ADMIN_LOGIN_FAILED", outcome: "FAILURE", actor_label: LONG, actor_role: "MARKET_ADMIN", ip_address: "185.213.229.114", entity_type: "user", entity_id: "u1", metadata: {}, request_id: "req-1" };
      return json({ window_hours: 24, checked_at: "2026-09-15T10:00:00Z", summary: { failed_logins: 3, lockouts: 1, active_sessions: 12, blocked_access_attempts: 0, rebind_attempts: 0, rejected_webhooks: 1, sensitive_actions: 2 }, failed_logins: [event], failed_login_by_ip: [{ ip_address: "185.213.229.114", count: 3 }], identity_events: [], sensitive_actions: [{ ...event, action: "PAYMENT_REVERSED", outcome: "SUCCESS" }], rejected_webhooks: [{ received_at: "2026-09-15T08:00:00Z", provider: "CLICK", operation: "complete", processing_status: "REJECTED", response_code: 400, remote_ip: "185.213.229.114", note: "Imzo mos kelmadi" }] });
    }
    if (p.endsWith("/admin/payments/health/")) return json({ pending_over_threshold: 4, provider_mismatch_count: 0, allocation_mismatch_count: 0, failed_callbacks_24h: 0, provider_mismatches: {} });
    if (/\/admin\/(sellers|collectors|cashiers|users)\/$/.test(p)) return json(list([userRow, { ...userRow, public_id: "u2", id: 2, full_name: "Ali Valiyev", status: "BLOCKED" }]));
    if (p.endsWith("/admin/handovers/")) return json(list([handover, { ...handover, public_id: "h2", reference: "HO-10002", status: "DISPUTED" }]));
    if (p.endsWith("/admin/daily-payments/")) return json(dailyPaymentsMock(url.searchParams));
    if (p.endsWith("/admin/daily-payments/report/")) return json(dailyReportMock(url.searchParams));

    // --- kassir paneli (/kassir)
    if (p.endsWith("/cashier/dashboard/")) return json({ as_of: "2026-09-15", today_received_tiyin: 98_765_400_000, pending: { amount_tiyin: 12_345_600_000, count: 3 }, confirmed_today: { amount_tiyin: 98_765_400_000, count: 17 }, disputed: { amount_tiyin: 500_000_000, count: 1 }, cashbox_balance_tiyin: 98_765_400_000, unread_notifications: 14, deposited_today_tiyin: 50_000_000_000, recent_confirmed: [{ ...handover, status: "CONFIRMED" }], recent_disputes: [], oldest_pending_at: "2026-09-15T08:00:00Z", stale_pending_count: 1 });
    if (/\/cashier\/handovers\/[^/]+\/$/.test(p)) return json({ ...handover, collector_note: "Ikki sektor", cashier_note: null, resolution_note: null, resolved_by_name: null, cancel_reason: null, cashbox_entry: null, audit_timeline: [] });
    if (p.endsWith("/cashier/handovers/")) return json(list([handover, { ...handover, public_id: "h2", reference: "HO-10002" }]));
    if (p.endsWith("/cashier/day-close/")) return json({ summary: { business_date: "2026-09-15", market: { public_id: "m1", name: MARKET, code: "BT" }, received_tiyin: 98_765_400_000, received_count: 17, received_by_me_tiyin: 98_765_400_000, received_by_me_count: 17, deposited_tiyin: 50_000_000_000, ending_balance_tiyin: 48_765_400_000, pending_count: 3, pending_tiyin: 12_345_600_000, disputed_count: 1, disputed_tiyin: 500_000_000 }, closed: null, history: [] });
    if (p.endsWith("/cashier/profile/")) return json({ public_id: "k1", full_name: session.user.full_name, phone: "+998900000003", status: "ACTIVE", telegram_linked: true, roles: ["CASHIER"], markets: [{ public_id: "m1", name: MARKET, code: "BT", organization_name: "Boyterak" }], sessions: [], last_activity_at: null });

    if (route.request().method() !== "GET") return json({});
    return json(list([]));
  });
}

// ---------------------------------------------------------------- kunlik to'lov
/**
 * `admin/daily-payments/` kontrakti (apps/reports/daily_payments_views.py).
 * Jami raqamlar qatorlarga mos: hisoblandi 370 000, undirildi 205 000.
 */
export function dailyPaymentsMock(params: URLSearchParams) {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tashkent", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  const date = params.get("date") || today;
  const at = (hm: string) => `${date}T${hm}:00+05:00`;
  const person = (id: number, full_name: string) => ({ id, public_id: `c${id}`, full_name });
  const javlon = person(11, "Javlon Karimov");
  const begona = person(12, LONG);
  const akmal = person(13, "Akmal Yusupov");
  type Status = "UNPAID" | "PARTIAL" | "PAID" | "EXEMPT";
  const row = (
    code: string, sector: string, tenant: string, status: Status, payable: number, paid: number,
    channels: string[], cash: Array<ReturnType<typeof person>>, assigned: Array<ReturnType<typeof person>>, last: string | null, payments = channels.length,
  ) => ({
    charge_public_id: `ch-${code}`, market_place_id: code.length, market_place_code: code, sector_id: sector.charCodeAt(0), sector_code: sector,
    market_name: MARKET, tenant_name: tenant, user_public_id: `u-${code}`, phone: "+998901234567", status,
    payable_tiyin: payable, paid_tiyin: paid, remaining_tiyin: status === "UNPAID" || status === "PARTIAL" ? payable - paid : 0,
    channels, payment_count: payments, last_paid_at: last ? at(last) : null, cash_collectors: cash, assigned_collectors: assigned,
  });
  const rows = [
    row("A-001", "A", "Dilshod Rahimov", "PAID", 5_000_000, 5_000_000, ["CASH"], [javlon], [javlon], "09:12"),
    row("A-002", "A", "Gulnora Saidova", "PARTIAL", 5_000_000, 2_000_000, ["CLICK"], [], [javlon], "10:40"),
    row("A-003-KIYIM", "A", LONG, "UNPAID", 4_000_000, 0, [], [], [javlon], null),
    row("A-004", "A", "Malika Tursunova", "PAID", 4_000_000, 4_000_000, ["PAYME"], [], [javlon], "08:05"),
    row("B-011", "B", "Bek Nurov", "PAID", 6_000_000, 6_000_000, ["CASH", "CLICK"], [begona], [begona], "11:30", 2),
    row("B-012", "B", "Ozoda Karimova", "UNPAID", 6_000_000, 0, [], [], [begona], null),
    row("B-013", "B", "Rustam Qodirov", "EXEMPT", 6_000_000, 0, [], [], [begona], null),
    row("C-101", "C", "Shahlo Ergasheva", "PAID", 3_500_000, 3_500_000, ["CASH"], [akmal], [akmal], "12:02"),
    row("C-102", "C", "Jasur Mamatov", "UNPAID", 3_500_000, 0, [], [], [akmal], null),
  ];
  const count = (items: typeof rows) => {
    const by = (s: Status) => items.filter((r) => r.status === s).length;
    return { ALL: items.length, OPEN: by("UNPAID") + by("PARTIAL"), UNPAID: by("UNPAID"), PARTIAL: by("PARTIAL"), PAID: by("PAID"), EXEMPT: by("EXEMPT") };
  };
  const q = (params.get("q") ?? "").toLowerCase();
  const searched = q ? rows.filter((r) => r.market_place_code.toLowerCase().includes(q) || r.tenant_name.toLowerCase().includes(q)) : rows;
  const status = params.get("status");
  const listed = !status ? searched : status === "OPEN" ? searched.filter((r) => r.status === "UNPAID" || r.status === "PARTIAL") : searched.filter((r) => r.status === status);
  return {
    count: listed.length, page: 1, page_size: 25, results: listed,
    date, is_today: date === today,
    summary: {
      charged_tiyin: 37_000_000, collected_tiyin: 20_500_000, remaining_tiyin: 16_500_000, collection_rate: 55.4,
      received: {
        total_tiyin: 31_200_000, count: 9, cash_tiyin: 14_500_000, online_tiyin: 16_700_000,
        channels: { CASH: { amount_tiyin: 14_500_000, count: 4 }, CLICK: { amount_tiyin: 9_700_000, count: 3 }, PAYME: { amount_tiyin: 7_000_000, count: 2 }, OTHER: { amount_tiyin: 0, count: 0 } },
        for_day_tiyin: 20_500_000, old_debt_tiyin: 8_700_000, advance_tiyin: 2_000_000,
      },
      places: count(rows),
      missing_charge_count: 0,
    },
    counts: count(searched),
  };
}

/**
 * `admin/daily-payments/report/` kontrakti — savdogar kesimidagi kunlik hisobot
 * (haqiqiy 2026-10-03 qog'oz hisobotiga o'xshash qatorlar).
 */
export function dailyReportMock(params: URLSearchParams) {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tashkent", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  const date = params.get("date") || today;
  const som = (value: number) => value * 100;
  const row = (
    name: string, places: string[], trade: string, cash: number, online = 0,
    extra: { count?: number; old?: number; advance?: number; channels?: string[] } = {},
  ) => ({
    tenant_id: places.length * 1000 + name.length, user_public_id: `u-${name.length}`, name, places, trade_types: trade.split(" | "),
    cash_tiyin: som(cash), online_tiyin: som(online), total_tiyin: som(cash + online),
    for_day_tiyin: som(cash + online - (extra.old ?? 0) - (extra.advance ?? 0)), old_debt_tiyin: som(extra.old ?? 0), advance_tiyin: som(extra.advance ?? 0),
    channels: extra.channels ?? [...(online ? ["CLICK"] : []), ...(cash ? ["CASH"] : [])], payment_count: extra.count ?? 1, notes: [] as string[],
    collectors: cash ? ["Primov Laziz Toshmurodovich"] : [], first_paid_at: `${date}T09:00:00+05:00`, last_paid_at: `${date}T12:00:00+05:00`,
  });
  const all = [
    row("Отабоев Хожиакбар Худойбердиевич", ["00-00"], "Хот-дог, Салатлар", 100_000),
    row("Бобомуродов Музаффар Умурқулович", ["1", "54"], "Шашлик", 200_000),
    row("Маликов Артур Арсенович", ["2", "4", "51", "53"], "Сабзавот | Сабзавотлар", 400_000, 0, { count: 2 }),
    row("Муродов Шухрат Ўткирович", ["3", "52"], "Тарвуз қовун", 200_000),
    row("Павлова Алия Адилжановна", ["8", "9", "10", "11", "44", "45", "46", "47"], "Мева | Полиз экинлари", 1_000_000, 0, { count: 3, old: 200_000 }),
    row("Абдувалиев Олим Абдуфаттохович", ["13"], "Помидор бодиринг", 0, 200_000),
    row("Султонов Дониёр Юлдошевич", ["24", "25", "30", "31", "32", "33"], "Сабзавотлар", 700_000, 0, { count: 2, advance: 50_000 }),
    row("Бекпўлатова Ойдин Очилдиновна", ["Раста-1"], "Озиқ-овқат қатори", 355_000),
    row("Деҳқон савдогарлар (Анор шарбати / Лағмон / Узум)", ["Ҳар-хил"], "Ҳар-хил турдаги", 200_000),
  ];
  const q = (params.get("q") ?? "").toLowerCase();
  const channel = params.get("channel");
  const rows = all
    .map((r) => (channel === "CASH" ? { ...r, online_tiyin: 0, total_tiyin: r.cash_tiyin } : channel === "ONLINE" ? { ...r, cash_tiyin: 0, total_tiyin: r.online_tiyin } : r))
    .filter((r) => r.total_tiyin > 0)
    .filter((r) => !q || r.name.toLowerCase().includes(q) || r.places.some((p) => p.toLowerCase().includes(q)))
    .map((r, index) => ({ ...r, n: index + 1 }));
  const sum = (key: "cash_tiyin" | "online_tiyin" | "total_tiyin") => rows.reduce((acc, r) => acc + r[key], 0);
  const cash = sum("cash_tiyin");
  return {
    date, is_today: date === today, markets: ["BOYTERAK EKO BOZORI"], count: rows.length, results: rows,
    totals: { cash_tiyin: cash, online_tiyin: sum("online_tiyin"), total_tiyin: sum("total_tiyin"), payment_count: rows.reduce((acc, r) => acc + r.payment_count, 0), payer_count: rows.length },
    collectors: cash ? [{ id: 21, public_id: "c21", full_name: "Primov Laziz Toshmurodovich", cash_tiyin: cash, payment_count: rows.filter((r) => r.cash_tiyin).length }] : [],
  };
}

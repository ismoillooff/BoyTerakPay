/**
 * Responsive QA uchun API mock'lari — ATAYLAB «og'ir» ma'lumot:
 * uzun F.I.Sh., katta summalar, bir nechta kutilayotgan so'rov. Qisqa
 * test ma'lumotida ko'rinmaydigan overflow/qirqilish shu yerda chiqadi.
 *
 * Shakllar backend kontraktiga mos (features/<rol>/types.ts).
 * Hech qanday so'rov haqiqiy serverga ketmaydi.
 */

import type { Page, Route } from "@playwright/test";

const LONG_SELLER = "Abdurahmonov Muhammadali Shavkatovich";
const LONG_COLLECTOR = "Xo'jamberdiyev Javlonbek Baxtiyorovich";
const MARKET = "Boyterak dehqon va oziq-ovqat bozori";

const iso = (h: number, m = 0) => `2026-09-15T${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:00Z`;
const page = <T>(results: T[], extra: Record<string, unknown> = {}) => ({ count: results.length, next: null, previous: null, results, ...extra });

async function fulfill(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body ?? {}) });
}

function telegramStub(page: Page) {
  return page.addInitScript(() => {
    (window as unknown as { Telegram: unknown }).Telegram = {
      WebApp: {
        initData: "qa", ready() {}, expand() {}, openLink() {}, HapticFeedback: { impactOccurred() {}, notificationOccurred() {} },
        BackButton: { show() {}, hide() {}, onClick() {}, offClick() {} },
      },
    };
  });
}

/* ================================================================ sotuvchi */

export const seller = {
  contractId: "22222222-2222-4222-8222-222222222222",
  paymentId: "11111111-1111-4111-8111-111111111111",
};

export interface SellerOptions {
  /** Server «kutilayotgan so'rov bor» deydi. */
  pendingCash?: number;
  /** POST javobini sekinlashtirish (ms) — pending holatni ko'rish uchun. */
  declareDelayMs?: number;
}

export async function sellerHarness(pw: Page, opts: SellerOptions = {}) {
  const shop = {
    contract_public_id: seller.contractId, market_place_id: 1, market_place_code: "A-024-KIYIM", market_place_status: "OCCUPIED",
    sector_code: "A", sector_name: "A sektor — kiyim-kechak", market_name: MARKET, daily_rate_tiyin: 5_000_000,
    start_date: "2026-01-01", end_date: null, contract_status: "ACTIVE", collector: { full_name: LONG_COLLECTOR, phone: "+998907654321" },
  };
  const debt = { today_due_tiyin: 5_000_000, previous_debt_tiyin: 4_870_000_000, total_due_tiyin: 4_875_000_000, available_credit_tiyin: 0, unpaid_charge_count: 97, oldest_unpaid_date: "2026-06-10", overdue_days: 97 };
  const me = { user: { public_id: "seller", full_name: LONG_SELLER, phone_normalized: "+998901234567", status: "ACTIVE" }, telegram: { linked: true, username: "ali_valiyev_long_username", linked_at: "2026-09-15T07:00:00Z" }, markets: [{ tenant_id: 1, market_name: MARKET }], roles: ["SELLER"], shops: [shop] };
  const dashboard = { has_active_shop: true, as_of: "2026-09-15", selected_contract: seller.contractId, shops: [shop], shop, today: { charge_public_id: "charge", amount_tiyin: 5_000_000, status: "UNPAID", has_charge: true }, debt, recent: Array.from({ length: 5 }, (_, i) => ({ public_id: `c${i}`, billing_date: `2026-09-${String(15 - i).padStart(2, "0")}`, amount_tiyin: 5_000_000, status: i ? "UNPAID" : "PARTIAL" })), unread_notifications: 12 };
  const payment = { payment_id: seller.paymentId, provider: "CLICK", method: "ONLINE", amount_tiyin: 4_875_000_000, status: "CONFIRMED", display_status: "PAID", created_at: iso(8), paid_at: iso(8, 1), expires_at: null, market_place_code: "A-024-KIYIM", allocations: Array.from({ length: 6 }, (_, i) => ({ billing_date: `2026-09-${String(10 + i).padStart(2, "0")}`, amount_tiyin: 5_000_000 })), allocated_tiyin: 30_000_000, debt_after: 4_845_000_000 };
  const cashRow = (i: number, status = "WAITING_COLLECTOR_CONFIRMATION") => ({
    public_id: `cash-${status}-${i}`, status, amount_tiyin: 1_250_000_000 + i * 100_000, market_place_code: "A-024-KIYIM",
    collector_name: LONG_COLLECTOR, declared_at: iso(9, i), resolved_at: status === "WAITING_COLLECTOR_CONFIRMATION" ? null : iso(10, i),
    rejection_reason: status === "DISPUTED" ? "NOT_RECEIVED" : "", rejection_reason_label: status === "DISPUTED" ? "Pulni olmadim" : null,
    rejection_note: status === "DISPUTED" ? "Sotuvchi bilan gaplashib, pulni ertaga olishga kelishdik — bugun hech narsa olinmadi." : null,
  });
  let pending = Array.from({ length: opts.pendingCash ?? 0 }, (_, i) => cashRow(i));
  const resolved = [cashRow(7, "COLLECTOR_CONFIRMED"), cashRow(8, "DISPUTED"), cashRow(9, "CANCELLED")];

  await telegramStub(pw);
  await pw.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    if (path.endsWith("/auth/telegram/miniapp/")) return fulfill(route, { access_token: "safe-e2e", token_type: "Bearer", expires_in: 300, user: me.user, panels: ["seller"], roles: ["SELLER"], seller: {}, collector: null });
    if (path.endsWith("/seller/me/")) return fulfill(route, me);
    if (path.endsWith("/seller/dashboard/")) return fulfill(route, dashboard);
    if (path.endsWith("/seller/debt/")) return fulfill(route, { contract: seller.contractId, summary: debt, unpaid_days: dashboard.recent });
    if (path.endsWith("/seller/calendar/")) return fulfill(route, { year: 2026, month: 9, days: Array.from({ length: 30 }, (_, i) => ({ date: `2026-09-${String(i + 1).padStart(2, "0")}`, is_today: i === 14, is_future: i > 14, status: i > 14 ? "FUTURE" : i % 3 ? "UNPAID" : "PAID", amount_tiyin: 5_000_000, public_id: `c${i}` })), totals: { charged_tiyin: 75_000_000, unpaid_tiyin: 50_000_000, paid_tiyin: 25_000_000, charged_days: 15 } });
    if (path.endsWith("/seller/charges/")) return fulfill(route, page(dashboard.recent));
    if (path.endsWith("/seller/payments/providers/")) return fulfill(route, { providers: ["CLICK", "PAYME"], online_available: true, min_amount_tiyin: 100_000, max_amount_tiyin: 500_000_000_000 });
    if (path.endsWith("/seller/payments/create/") && method === "POST") return fulfill(route, { ...payment, status: "PENDING", display_status: "PENDING", checkout_url: "https://checkout.test/pay" });
    if (path.endsWith(`/seller/payments/${seller.paymentId}/`)) return fulfill(route, payment);
    if (path.endsWith("/seller/payments/")) return fulfill(route, page([payment, { ...payment, payment_id: "p2", provider: null, method: "CASH", display_status: "PENDING", status: "PENDING" }]));
    if (path.includes(`/seller/shops/${seller.contractId}/`)) return fulfill(route, { ...shop, rate_history: [{ amount_tiyin: 5_000_000, valid_from: "2026-01-01", valid_to: null, is_current: true, reason: "Yillik tarif qayta ko'rib chiqildi" }] });
    if (path.endsWith("/seller/shops/")) return fulfill(route, [shop]);
    if (path.endsWith("/seller/cash-declarations/") && method === "POST") {
      if (opts.declareDelayMs) await new Promise((r) => setTimeout(r, opts.declareDelayMs));
      const row = cashRow(pending.length);
      pending = [...pending, row];
      return fulfill(route, row, 201);
    }
    if (path.endsWith("/cancel/") && method === "POST") return fulfill(route, { cancelled: 1 });
    if (path.endsWith("/seller/cash-declarations/")) return fulfill(route, {
      ...page([...pending, ...resolved]),
      summary: { pending_count: pending.length, pending_amount_tiyin: pending.reduce((s, r) => s + r.amount_tiyin, 0), pending, recent_resolved: resolved },
    });
    if (path.endsWith("/seller/support/meta/")) return fulfill(route, { categories: [{ value: "PAYMENT", label: "To'lov" }, { value: "OTHER", label: "Boshqa" }], statuses: [] });
    if (path.endsWith("/seller/support/")) return fulfill(route, page([{ public_id: "t1", reference: "SUP-000123", category: "PAYMENT", subject: "Click orqali to'lagan pulim qarzimdan ayirilmadi, iltimos tekshirib bering", status: "OPEN", created_at: iso(7), last_message_at: iso(9), market_place_code: "A-024-KIYIM" }]));
    if (path.endsWith("/seller/notifications/")) return fulfill(route, { ...page([{ public_id: "n1", kind: "PAYMENT", title: "To'lov qabul qilindi — 48 750 000 so'm", body: "A-024-KIYIM savdo joyi uchun to'lov tasdiqlandi va 97 kunlik qarz yopildi.", link: {}, created_at: iso(8), read_at: null, is_read: false }]), unread_count: 12 });
    return fulfill(route, {});
  });
}

/* ================================================================ pattachi */

export const collector = {
  shopId: "55555555-5555-4555-8555-555555555555",
  qrId: "66666666-6666-4666-8666-666666666666",
};

export interface CollectorOptions {
  online?: boolean;
  /** Tasdiq POST javobini sekinlashtirish (ms). */
  confirmDelayMs?: number;
  /** Dashboard javobini testga moslash (masalan, juda katta summalar). */
  dashboardPatch?: (dashboard: Record<string, any>) => void;
  /** `/collector/me/` javobini moslash (masalan, bir nechta sektor). */
  mePatch?: (me: Record<string, any>) => void;
}

export async function collectorHarness(pw: Page, opts: CollectorOptions = {}) {
  const online = opts.online ?? true;
  const sector = { sector_public_id: "44444444-4444-4444-8444-444444444444", sector_id: 1, sector_code: "A", sector_name: "A sektor — kiyim-kechak va poyabzal", market_id: 1, market_name: MARKET };
  const today = { expected_tiyin: 12_345_600_000, collected_tiyin: 8_765_400_000, remaining_tiyin: 3_580_200_000, collection_rate: 71, cash_tiyin: 5_000_000_000, online_tiyin: 3_765_400_000, charge_count: 240, paid_count: 170, unpaid_count: 60, partial_count: 10 };
  const cash = { received_tiyin: 5_000_000_000, handed_over_tiyin: 1_000_000_000, in_hand_tiyin: 4_000_000_000, pending_handover_tiyin: 500_000_000, available_to_hand_over_tiyin: 3_500_000_000, disputed_handover_tiyin: 0, received_today_tiyin: 5_000_000_000, handed_over_today_tiyin: 1_000_000_000, unhanded_payment_count: 42 };
  const pendingCounts = { cash_confirmations: 3, open_qr_sessions: 1, open_issues: 2, disputed_handovers: 0 };
  const me = { user: { public_id: "collector", full_name: LONG_COLLECTOR, phone_normalized: "+998907654321", status: "ACTIVE" }, telegram: { linked: true, username: "javlon" }, roles: ["COLLECTOR"], sectors: [sector], shops_count: 240, today, unread_notifications: 23, online_payment_available: online };
  const shop = (i: number, extra: Record<string, unknown> = {}) => ({
    market_place_public_id: i === 0 ? collector.shopId : `shop-${i}`, market_place_code: `A-${String(24 + i).padStart(3, "0")}-KIYIM`, collection_order: i + 1,
    sector_code: "A", sector_name: sector.sector_name, market_name: MARKET, contract_public_id: `contract-${i}`, tenant_name: LONG_SELLER, tenant_phone: "+998901234567",
    daily_rate_tiyin: 5_000_000, today_amount_tiyin: 5_000_000, today_due_tiyin: 5_000_000, previous_debt_tiyin: 4_870_000_000, total_due_tiyin: 4_875_000_000,
    today_status: ["UNPAID", "PARTIAL", "PAID", "UNPAID"][i % 4], today_charge_public_id: `charge-${i}`, unpaid_charge_count: 97, oldest_unpaid_date: "2026-06-10", overdue_days: 97,
    visit_result: null, has_open_qr: i === 1, has_waiting_cash: i === 0, place_status: "OCCUPIED", ...extra,
  });
  const shops = Array.from({ length: 6 }, (_, i) => shop(i));
  const declaration = (i: number, status = "WAITING_COLLECTOR_CONFIRMATION") => ({
    public_id: `decl-${i}`, status, source: "SELLER", amount_tiyin: 1_250_000_000 + i * 100_000, market_place_code: `A-${String(24 + i).padStart(3, "0")}-KIYIM`,
    tenant_name: LONG_SELLER, declared_by: LONG_SELLER, declared_at: iso(9, i), resolved_at: null, rejection_reason: "", rejection_note: "", payment_public_id: null,
  });
  let declarations = [declaration(0), declaration(1), declaration(2)];
  const qr = { public_id: collector.qrId, status: "PENDING", amount_tiyin: 4_875_000_000, market_place_code: "A-024-KIYIM", tenant_name: LONG_SELLER, expires_at: new Date(Date.now() + 600_000).toISOString(), seconds_left: 600, created_at: iso(9), paid_at: null, opened: false, payment: null, token: "tok", qr_url: "https://boyterak.nyrosoft.uz/pay/tok" };
  const handover = { public_id: "ho-1", reference: "HO-10001", status: "PENDING", amount_tiyin: 500_000_000, market_name: MARKET, business_date: "2026-09-15", created_at: iso(12), confirmed_at: null, cashier_name: null, counted_amount_tiyin: null, mismatch_tiyin: null, dispute_note: "", payment_count: 42 };
  const paymentRow = { public_id: "pay-1", amount_tiyin: 4_875_000_000, method: "CASH", source: "COLLECTOR", status: "CONFIRMED", market_place_code: "A-024-KIYIM", tenant_name: LONG_SELLER, collector_name: LONG_COLLECTOR, business_date: "2026-09-15", created_at: iso(9), confirmed_at: iso(9) };
  const dashboard = { as_of: "2026-09-15", online_payment_available: online, sectors: [sector], collection: today, shops: { total_places: 250, active_contracts: 240, vacant_places: 10, paid_today: 170, partial_today: 10, unpaid_today: 60, visited_today: 120 }, route: { total: 240, done: 120, percent: 50 }, debt: { total_tiyin: 98_765_400_000, debtor_count: 60 }, debt_recovered_today_tiyin: 1_234_500_000, cash, pending: pendingCounts, recent: [{ kind: "PAYMENT", public_id: "pay-1", at: iso(9), market_place_code: "A-024-KIYIM", tenant_name: LONG_SELLER, amount_tiyin: 4_875_000_000, method: "CASH", status: "CONFIRMED" }, { kind: "CASH_DECLARATION", public_id: "decl-0", at: iso(9), market_place_code: "A-024-KIYIM", tenant_name: LONG_SELLER, amount_tiyin: 1_250_000_000, method: "CASH", status: "WAITING_COLLECTOR_CONFIRMATION" }] };

  await telegramStub(pw);
  await pw.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    if (path.endsWith("/auth/telegram/miniapp/")) return fulfill(route, { access_token: "safe-e2e", token_type: "Bearer", expires_in: 300, user: me.user, panels: ["collector"], roles: ["COLLECTOR"], collector: {}, seller: null });
    if (path.endsWith("/collector/me/")) {
      const body = structuredClone(me) as Record<string, any>;
      opts.mePatch?.(body);
      return fulfill(route, body);
    }
    if (path.endsWith("/collector/dashboard/")) {
      const body = structuredClone(dashboard) as Record<string, any>;
      opts.dashboardPatch?.(body);
      return fulfill(route, body);
    }
    if (path.endsWith(`/collector/shops/${collector.shopId}/`)) return fulfill(route, {
      market_place_public_id: collector.shopId, market_place_code: "A-024-KIYIM", collection_order: 1, place_status: "OCCUPIED", description: "Burchakdagi ikki qavatli do'kon, kiraverishda chap tomonda", sector_code: "A", sector_name: sector.sector_name, market_name: MARKET, as_of: "2026-09-15",
      has_contract: true, contract_public_id: "contract-0", contract_status: "ACTIVE", daily_rate_tiyin: 5_000_000, start_date: "2026-01-01", end_date: null,
      tenant: { tenant_id: 1, name: LONG_SELLER, phone: "+998901234567", status: "ACTIVE" },
      money: { today_amount_tiyin: 5_000_000, today_due_tiyin: 5_000_000, previous_debt_tiyin: 4_870_000_000, total_due_tiyin: 4_875_000_000, today_status: "UNPAID", today_charge_public_id: "charge-0", unpaid_charge_count: 97, oldest_unpaid_date: "2026-06-10", overdue_days: 97 },
      visit_result: null, charges: Array.from({ length: 4 }, (_, i) => ({ public_id: `ch-${i}`, billing_date: `2026-09-${15 - i}`, amount_tiyin: 5_000_000, paid_tiyin: 0, due_tiyin: 5_000_000, status: "UNPAID" })), payments: [paymentRow], open_issues: [],
    });
    if (path.endsWith("/collector/shops/")) return fulfill(route, { ...page(shops), filters: [], sorts: [] });
    if (path.endsWith("/collector/debtors/")) return fulfill(route, { total_tiyin: 98_765_400_000, count: 3, buckets: { "1-7": 1, "8-30": 1, "30+": 1 }, results: shops.slice(0, 3) });
    if (path.endsWith("/collector/route/")) return fulfill(route, { as_of: "2026-09-15", total: 6, done: 2, current_index: 2, results: shops.map((s, i) => ({ ...s, is_done: i < 2, is_current: i === 2 })) });
    if (path.endsWith("/collector/payment-sessions/") && method === "POST") return fulfill(route, qr, 201);
    if (path.includes("/collector/payment-sessions/")) return fulfill(route, qr);
    if (path.endsWith("/collector/cash-payments/") && method === "POST") return fulfill(route, declaration(9, "COLLECTOR_CONFIRMED"), 201);
    if (/\/cash-confirmations\/[^/]+\/(confirm|reject)\/$/.test(path) && method === "POST") {
      if (opts.confirmDelayMs) await new Promise((r) => setTimeout(r, opts.confirmDelayMs));
      const id = path.split("/").at(-3)!;
      const status = path.includes("/confirm/") ? "COLLECTOR_CONFIRMED" : "DISPUTED";
      declarations = declarations.filter((d) => d.public_id !== id);
      return fulfill(route, { ...declaration(0), public_id: id, status });
    }
    if (/\/cash-confirmations\/[^/]+\/$/.test(path)) return fulfill(route, declarations[0] ?? declaration(0));
    if (path.endsWith("/collector/cash-confirmations/")) return fulfill(route, { ...page(declarations), waiting_count: declarations.length });
    if (path.endsWith("/collector/collections/")) return fulfill(route, { ...page([paymentRow, { ...paymentRow, public_id: "pay-2", method: "ONLINE" }]), totals: { total_tiyin: 8_765_400_000, cash_tiyin: 5_000_000_000, online_tiyin: 3_765_400_000, count: 2 } });
    if (/\/collector\/collections\/[^/]+\/$/.test(path)) return fulfill(route, { ...paymentRow, note: "", reversal_reason: "", allocated_tiyin: 4_875_000_000, allocations: [{ billing_date: "2026-09-15", amount_tiyin: 5_000_000, charge_public_id: "c", charge_status: "PAID" }], provider: null });
    if (path.endsWith("/collector/cash-balance/")) return fulfill(route, cash);
    if (path.endsWith("/collector/handovers/") && method === "POST") return fulfill(route, handover, 201);
    if (path.endsWith("/collector/handovers/")) return fulfill(route, page([handover, { ...handover, public_id: "ho-2", reference: "HO-10000", status: "CONFIRMED", cashier_name: "Kassir Aliyev", confirmed_at: iso(13) }]));
    if (/\/collector\/handovers\/[^/]+\/$/.test(path)) return fulfill(route, handover);
    if (path.endsWith("/collector/issues/meta/")) return fulfill(route, { categories: [{ value: "OTHER", label: "Boshqa" }], statuses: [{ value: "OPEN", label: "Ochiq" }], visit_results: [{ value: "CLOSED", label: "Do'kon yopiq" }], charge_statuses: [] });
    if (path.endsWith("/collector/issues/")) return fulfill(route, page([{ public_id: "i1", category: "OTHER", status: "OPEN", description: "Sotuvchi to'lovdan bosh tortdi, tarif noto'g'ri deb hisoblaydi va ma'muriyat bilan gaplashmoqchi", market_place_code: "A-024-KIYIM", tenant_name: LONG_SELLER, created_at: iso(8), resolved_at: null, resolution_note: "" }]));
    if (path.endsWith("/collector/notifications/")) return fulfill(route, { ...page([{ public_id: "n1", kind: "CASH", title: "Yangi «naqd berdim» so'rovi — 12 500 000 so'm", body: `${LONG_SELLER} A-024-KIYIM`, link: { screen: "cash_confirmation", public_id: "decl-0" }, created_at: iso(9), read_at: null, is_read: false }]), unread_count: 23 });
    if (path.endsWith("/collector/performance/")) { const s = { date_from: "2026-09-01", date_to: "2026-09-15", ...today, my_collected_tiyin: 8_765_400_000, my_payment_count: 170, my_cash_tiyin: 5_000_000_000, shops_visited: 120, shops_unpaid: 60 }; return fulfill(route, { as_of: "2026-09-15", today: s, week: s, month: s }); }
    if (path.endsWith("/collector/day-close/")) return fulfill(route, { as_of: "2026-09-15", collection: today, cash, pending: pendingCounts, debt_recovered_today_tiyin: 1_234_500_000, warnings: [{ code: "CASH_IN_HAND", message: "Qo'lingizda 40 000 000 so'm topshirilmagan naqd pul bor — kassaga topshiring.", amount_tiyin: 4_000_000_000 }, { code: "PENDING_CASH", message: "3 ta «naqd berdim» so'rovi hali tasdiqlanmagan.", count: 3 }], closed: false, closed_at: null });
    if (path.endsWith("/collector/assignments/")) return fulfill(route, [sector]);
    if (method === "POST") return fulfill(route, { changed: true, unread_count: 0 });
    return fulfill(route, {});
  });
}

/* =================================================================== kassir */

export const cashier = { handoverId: "11111111-1111-4111-8111-111111111111", entryId: "22222222-2222-4222-8222-222222222222" };

export async function cashierHarness(pw: Page) {
  const me = { user: { public_id: "u1", full_name: "Kassir Aliyev Baxtiyor O'ktamovich", phone_masked: "+998 ** *** 03", telegram_linked: true }, role: "CASHIER", markets: [{ public_id: "m1", name: MARKET, organization_name: "Boyterak" }], sectors: [{ public_id: "s1", name: "A sektor", code: "A", market_name: MARKET }], pending_handovers_tiyin: 12_345_600_000, pending_handovers_count: 3, cashbox_balance_tiyin: 98_765_400_000, unread_notifications: 14 };
  const handover = { public_id: cashier.handoverId, reference: "HO-10001", status: "PENDING", amount_tiyin: 12_345_600_000, counted_amount_tiyin: null, mismatch_tiyin: null, collector_name: LONG_COLLECTOR, collector_phone_masked: "+998 ** *** 21", sector_name: "A sektor", sector_names: ["A sektor", "B sektor", "Oziq-ovqat qatori"], market_name: MARKET, payment_count: 42, balance_snapshot_tiyin: 12_345_600_000, business_date: "2026-09-15", created_at: iso(8), confirmed_at: null, disputed_at: null, cashier_name: null, dispute_note: "", note: "Kechki smena, ikki sektor jamlanmasi" };
  const entry = { public_id: cashier.entryId, entry_type: "HANDOVER", amount_tiyin: 12_345_600_000, market_name: MARKET, handover_public_id: handover.public_id, handover_reference: handover.reference, actor_name: me.user.full_name, business_date: "2026-09-15", note: "", created_at: iso(9) };

  await telegramStub(pw);
  await pw.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    if (path.endsWith("/auth/telegram/miniapp/")) return fulfill(route, { access_token: "safe-e2e", token_type: "Bearer", expires_in: 300, user: me.user, panels: ["cashier"], roles: ["CASHIER"], seller: null, collector: null });
    if (path.endsWith("/cashier/me/")) return fulfill(route, me);
    if (path.endsWith("/cashier/dashboard/")) return fulfill(route, { as_of: "2026-09-15", today_received_tiyin: 98_765_400_000, pending: { amount_tiyin: 12_345_600_000, count: 3 }, confirmed_today: { amount_tiyin: 98_765_400_000, count: 17 }, disputed: { amount_tiyin: 500_000_000, count: 1 }, cashbox_balance_tiyin: 98_765_400_000, unread_notifications: 14 });
    if (path.endsWith(`/handovers/${handover.public_id}/`)) return fulfill(route, handover);
    if (path.endsWith("/cashier/handovers/")) return fulfill(route, page([handover, { ...handover, public_id: "h2", reference: "HO-10002" }]));
    if (path.endsWith("/cashier/history/")) return fulfill(route, { ...page([{ ...handover, status: "CONFIRMED", cashier_name: me.user.full_name, confirmed_at: iso(9) }, { ...handover, public_id: "h3", status: "DISPUTED", dispute_note: "[AMOUNT_MISMATCH] Sanaganda 50 000 so'm kam chiqdi, pattachi bilan qayta sanaladi" }]), summary: { confirmed_amount: 98_765_400_000, confirmed_count: 17, disputed_amount: 500_000_000, disputed_count: 1 } });
    if (path.endsWith(`/cashier/cashbox/${entry.public_id}/`)) return fulfill(route, entry);
    if (path.endsWith("/cashier/cashbox/")) return fulfill(route, { as_of: "2026-09-15", balance_tiyin: 98_765_400_000, today_in_tiyin: 98_765_400_000, today_adjustments_tiyin: -500_000_000, confirmed_handovers_count: 17, entries: [entry, { ...entry, public_id: "e2", entry_type: "ADJUSTMENT", amount_tiyin: -500_000_000, note: "Tuzatish: sanashdagi farq" }], count: 2, next: null, previous: null });
    if (path.endsWith("/cashier/notifications/")) return fulfill(route, { ...page([{ public_id: "n1", kind: "CASH", title: "Yangi topshiriq", body: "HO-10001", link: { screen: "cashier_handover", public_id: handover.public_id }, created_at: handover.created_at, read_at: null, is_read: false }]), unread_count: 14 });
    if (method === "POST") return fulfill(route, { ...handover, status: "CONFIRMED" });
    return fulfill(route, {});
  });
}

/* ============================================================== ochiq QR */

export async function publicQrHarness(pw: Page) {
  // Dev serverda Mini App `/app/` ostida; ochiq `/pay/<token>` sahifasini
  // nginx beradi. Testda shu index.html'ni `/pay/…` ga qaytaramiz.
  await pw.route(/\/pay\/[^/]+\/?$/, async (route) => {
    const res = await pw.request.get("/app/");
    await route.fulfill({ status: 200, contentType: "text/html", body: await res.text() });
  });
  await pw.route("**/api/v1/qr/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/intent/")) return fulfill(route, { provider: "CLICK", checkout_url: "https://checkout.test/pay", amount_tiyin: 4_875_000_000, session: "s" });
    return fulfill(route, { status: "PENDING", amount_tiyin: 4_875_000_000, market_place_code: "A-024-KIYIM", tenant_name: LONG_SELLER, market_name: MARKET, expires_at: new Date(Date.now() + 600_000).toISOString(), seconds_left: 600, is_open: true, providers: ["CLICK", "PAYME"], online_available: true });
  });
}

/**
 * Global filtrlar (davr, taqqoslash, bozor, sektor) — URL query parametrlarida.
 *
 * Nega URL: admin ko'rinishni ulashishi va xatcho'pga qo'yishi mumkin; sahifa
 * yangilanganda filtr yo'qolmaydi. Sana SEMANTIKASI backendda (`range=7d` →
 * backend sanalarni o'zi hisoblaydi), shuning uchun barcha vidjetlarda «7 kun»
 * bir xil ma'noni anglatadi.
 */

import { useCallback, useMemo } from "react";
import { useSearchParams, type SetURLSearchParams } from "react-router-dom";

/**
 * Bir hodisada (bitta tick) qilingan barcha URL yozuvlari BITTA navigatsiyaga
 * yig'iladi.
 *
 * Sabab: react-router `setSearchParams(fn)` ni render paytidagi parametrlar
 * bilan chaqiradi va darhol navigatsiya qiladi. Ketma-ket ikki chaqiruvda
 * ikkinchisi birinchisini bekor qilardi: sana oralig'ida `date_from` yo'qolardi,
 * «filtr + sahifa=1» da filtrning o'zi, «bozor → sektorni tozalash» da bozor.
 * Endi har bir yozuv o'zgartirish sifatida navbatga qo'yiladi va mikrotaskda
 * hammasi birga qo'llanadi. `replace` — faqat barcha yozuvlar replace bo'lsa.
 */
let pendingWrite: {
  setParams: SetURLSearchParams;
  mutations: Array<(params: URLSearchParams) => void>;
  replace: boolean;
} | null = null;

function queueUrlWrite(setParams: SetURLSearchParams, mutate: (params: URLSearchParams) => void, replace = false) {
  if (pendingWrite) {
    pendingWrite.mutations.push(mutate);
    pendingWrite.replace = pendingWrite.replace && replace;
    return;
  }
  pendingWrite = { setParams, mutations: [mutate], replace };
  queueMicrotask(() => {
    const batch = pendingWrite;
    pendingWrite = null;
    if (!batch) return;
    batch.setParams(
      (current) => {
        const next = new URLSearchParams(current);
        for (const apply of batch.mutations) apply(next);
        return next;
      },
      { replace: batch.replace },
    );
  });
}

export type RangePreset =
  | "today" | "yesterday" | "7d" | "30d" | "this_month" | "last_month"
  | "3m" | "6m" | "1y" | "custom";

export type CompareMode = "previous_period" | "previous_week" | "previous_month" | "previous_year" | "none";

export const RANGE_OPTIONS: Array<{ value: RangePreset; label: string; short: string }> = [
  { value: "today", label: "Bugun", short: "Bugun" },
  { value: "yesterday", label: "Kecha", short: "Kecha" },
  { value: "7d", label: "Oxirgi 7 kun", short: "7 kun" },
  { value: "30d", label: "Oxirgi 30 kun", short: "30 kun" },
  { value: "this_month", label: "Shu oy", short: "Shu oy" },
  { value: "last_month", label: "O'tgan oy", short: "O'tgan oy" },
  { value: "3m", label: "Oxirgi 3 oy", short: "3 oy" },
  { value: "6m", label: "Oxirgi 6 oy", short: "6 oy" },
  { value: "1y", label: "Oxirgi 1 yil", short: "1 yil" },
  { value: "custom", label: "Boshqa oraliq", short: "Oraliq" },
];

export const COMPARE_OPTIONS: Array<{ value: CompareMode; label: string }> = [
  { value: "previous_period", label: "Oldingi davr" },
  { value: "previous_week", label: "O'tgan hafta" },
  { value: "previous_month", label: "O'tgan oy" },
  { value: "previous_year", label: "O'tgan yil" },
  { value: "none", label: "Taqqoslamaslik" },
];

export const GLOBAL_KEYS = ["range", "date_from", "date_to", "compare", "market", "sector"] as const;

export interface GlobalFilters {
  range: RangePreset;
  date_from: string;
  date_to: string;
  compare: CompareMode;
  market: string;
  sector: string;
}

const RANGE_VALUES = new Set(RANGE_OPTIONS.map((o) => o.value));
const COMPARE_VALUES = new Set(COMPARE_OPTIONS.map((o) => o.value));

export function readGlobalFilters(params: URLSearchParams, defaultRange: RangePreset = "today"): GlobalFilters {
  const range = params.get("range") as RangePreset | null;
  const compare = params.get("compare") as CompareMode | null;
  return {
    range: range && RANGE_VALUES.has(range) ? range : defaultRange,
    date_from: params.get("date_from") ?? "",
    date_to: params.get("date_to") ?? "",
    compare: compare && COMPARE_VALUES.has(compare) ? compare : "previous_period",
    market: params.get("market") ?? "",
    sector: params.get("sector") ?? "",
  };
}

/** Filtrlarni API query string'iga aylantiradi (bo'sh qiymatlar tashlanadi). */
export function filtersToQuery(filters: GlobalFilters, extra: Record<string, string | number | undefined | null> = {}): string {
  const search = new URLSearchParams();
  search.set("range", filters.range);
  if (filters.range === "custom") {
    if (filters.date_from) search.set("date_from", filters.date_from);
    if (filters.date_to) search.set("date_to", filters.date_to);
  }
  search.set("compare", filters.compare);
  if (filters.market) search.set("market", filters.market);
  if (filters.sector) search.set("sector", filters.sector);
  for (const [key, value] of Object.entries(extra)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  return search.toString();
}

/** Custom oraliq to'liq kiritilmaguncha so'rov yuborilmaydi (400 oldini olish). */
export function filtersReady(filters: GlobalFilters): boolean {
  return filters.range !== "custom" || Boolean(filters.date_from && filters.date_to && filters.date_from <= filters.date_to);
}

export function useGlobalFilters(defaultRange: RangePreset = "today") {
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => readGlobalFilters(params, defaultRange), [params, defaultRange]);

  const update = useCallback(
    (patch: Partial<GlobalFilters>) => {
      queueUrlWrite(setParams, (next) => {
        for (const [key, value] of Object.entries(patch)) {
          if (value === undefined || value === "") next.delete(key);
          else next.set(key, String(value));
        }
        if (patch.market !== undefined && patch.sector === undefined) next.delete("sector");
        if (patch.range && patch.range !== "custom") {
          next.delete("date_from");
          next.delete("date_to");
        }
        next.delete("page");
      });
    },
    [setParams],
  );

  const ready = filtersReady(filters);
  const query = useCallback(
    (extra: Record<string, string | number | undefined | null> = {}) => filtersToQuery(filters, extra),
    [filters],
  );
  return { filters, update, query, ready };
}

/**
 * Sahifadan sahifaga o'tganda global filtrlarni saqlab qolish uchun: joriy
 * URL'dan faqat global kalitlarni oladi.
 */
export function carryGlobalParams(search: string): string {
  const current = new URLSearchParams(search);
  const next = new URLSearchParams();
  for (const key of GLOBAL_KEYS) {
    const value = current.get(key);
    if (value) next.set(key, value);
  }
  const text = next.toString();
  return text ? `?${text}` : "";
}

/** Sahifa ichidagi oddiy URL parametri (qidiruv, holat, sahifa). */
export function useUrlParam(key: string, fallback = "") {
  const [params, setParams] = useSearchParams();
  const value = params.get(key) ?? fallback;
  const set = useCallback(
    (next: string) => {
      queueUrlWrite(
        setParams,
        (copy) => {
          if (next) copy.set(key, next);
          else copy.delete(key);
          if (key !== "page") copy.delete("page");
        },
        key === "q",
      );
    },
    [key, setParams],
  );
  return [value, set] as const;
}

/** Bir nechta URL parametrini bir chaqiruvda o'zgartiradi. Bo'sh qiymat — o'chirish. */
export function useUrlPatch() {
  const [, setParams] = useSearchParams();
  return useCallback(
    (changes: Record<string, string>) => {
      queueUrlWrite(setParams, (copy) => {
        for (const [key, value] of Object.entries(changes)) {
          if (value) copy.set(key, value);
          else copy.delete(key);
        }
        if (!("page" in changes)) copy.delete("page");
      });
    },
    [setParams],
  );
}

export function rangeLabel(filters: GlobalFilters): string {
  if (filters.range === "custom" && filters.date_from && filters.date_to) {
    return `${filters.date_from.split("-").reverse().join(".")} – ${filters.date_to.split("-").reverse().join(".")}`;
  }
  return RANGE_OPTIONS.find((o) => o.value === filters.range)?.label ?? "";
}

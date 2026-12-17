/**
 * Filtr lug'atlari (bozor, sektor, pattachi, kassir) — bir marta yuklanadi va
 * barcha sahifalardagi tanlagichlar shu kontekstdan oladi. Ro'yxat BACKEND
 * qamroviga ko'ra cheklangan: foydalanuvchi ko'ra olmaydigan bozor bu yerda yo'q.
 */

import { createContext, useContext, useMemo } from "react";
import type { ReactNode } from "react";

import { useAuth } from "@/features/auth/AuthProvider";
import type { Lookups } from "@/lib/analytics";
import { useApi } from "@/lib/useApi";

interface LookupsValue {
  lookups: Lookups | null;
  loading: boolean;
  reload: () => void;
  marketName: (id: string | number | null | undefined) => string | null;
  sectorsOf: (marketId: string | number | null | undefined) => Lookups["sectors"];
}

const EMPTY: Lookups = { markets: [], sectors: [], collectors: [], cashiers: [], providers: [] };

const LookupsContext = createContext<LookupsValue>({
  lookups: null,
  loading: false,
  reload: () => undefined,
  marketName: () => null,
  sectorsOf: () => [],
});

export function LookupsProvider({ children }: { children: ReactNode }) {
  const { status, can } = useAuth();
  const enabled = status === "authenticated" && can("report.view");
  const { data, loading, reload } = useApi<Lookups>(enabled ? "/admin/lookups/" : null);

  const value = useMemo<LookupsValue>(() => {
    const lookups = data ?? (enabled ? null : EMPTY);
    return {
      lookups,
      loading,
      reload,
      marketName: (id) => lookups?.markets.find((m) => String(m.id) === String(id))?.name ?? null,
      sectorsOf: (marketId) =>
        (lookups?.sectors ?? []).filter((s) => !marketId || String(s.market_id) === String(marketId)),
    };
  }, [data, enabled, loading, reload]);

  return <LookupsContext.Provider value={value}>{children}</LookupsContext.Provider>;
}

export function useLookups() {
  return useContext(LookupsContext);
}

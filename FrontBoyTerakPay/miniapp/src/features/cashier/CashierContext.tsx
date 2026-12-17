import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { cashierApi } from "./api";
import type { CashierMe } from "./types";
import { ApiError } from "@/shared/api/client";

interface Value { me: CashierMe | null; loading: boolean; error: ApiError | null; reload: () => void; unread: number; setUnread: (n: number) => void; pending: number; setPending: (n: number) => void }
const Context = createContext<Value | null>(null);
export function useCashier() { const value = useContext(Context); if (!value) throw new Error("useCashier CashierProvider ichida ishlaydi"); return value; }
export function CashierProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<CashierMe | null>(null); const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiError | null>(null); const [tick, setTick] = useState(0);
  const [unread, setUnread] = useState(0); const [pending, setPending] = useState(0);
  const reload = useCallback(() => setTick(v => v + 1), []);
  useEffect(() => { let active = true; setLoading(true); cashierApi.me().then(v => { if (!active) return; setMe(v); setUnread(v.unread_notifications); setPending(v.pending_handovers_count); setError(null); }).catch(e => { if (active) setError(e instanceof ApiError ? e : new ApiError("unknown", "Kutilmagan xatolik.", 0)); }).finally(() => { if (active) setLoading(false); }); return () => { active = false; }; }, [tick]);
  const value = useMemo(() => ({ me, loading, error, reload, unread, setUnread, pending, setPending }), [me, loading, error, reload, unread, pending]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

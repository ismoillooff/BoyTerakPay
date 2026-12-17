/**
 * Ma'lumot yuklash hooki.
 *
 * Tashqi kutubxona qo'shilmadi — kerak bo'lgani: yuklanish, xato, qayta
 * yuklash, filtr o'zgarganda ESKI ma'lumotni ushlab turish (ekran bo'sh
 * qolmasin) va ixtiyoriy, sahifa ko'rinmayotganda TO'XTAYDIGAN davriy yangilash.
 */

import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "@/lib/api";

interface State<T> {
  data: T | null;
  loading: boolean;
  error: ApiError | null;
}

interface Options {
  /** Davriy yangilash (ms). Sahifa yashirin bo'lsa so'rov yuborilmaydi. */
  refreshMs?: number;
}

export function useApi<T>(path: string | null, options: Options = {}) {
  const [state, setState] = useState<State<T>>({
    data: null,
    loading: path !== null,
    error: null,
  });
  const [nonce, setNonce] = useState(0);
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);

  const reload = useCallback(() => setNonce((value) => value + 1), []);

  useEffect(() => {
    if (path === null) {
      setState({ data: null, loading: false, error: null });
      return;
    }
    const controller = new AbortController();
    // Eski ma'lumot saqlanadi — filtr o'zgarganda jadval/grafik bo'sh qolmaydi.
    setState((prev) => ({ ...prev, loading: true, error: null }));

    api
      .get<T>(path, controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        setState({ data, loading: false, error: null });
        setUpdatedAt(Date.now());
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          data: null,
          loading: false,
          error:
            error instanceof ApiError
              ? error
              : new ApiError("unknown", "Kutilmagan xatolik.", 0),
        });
      });

    return () => controller.abort();
  }, [path, nonce]);

  const { refreshMs } = options;
  useEffect(() => {
    if (!refreshMs || path === null) return undefined;
    const timer = window.setInterval(() => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
      setNonce((value) => value + 1);
    }, refreshMs);
    const onVisible = () => {
      if (document.visibilityState === "visible" && updatedAt && Date.now() - updatedAt > refreshMs) {
        setNonce((value) => value + 1);
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [refreshMs, path, updatedAt]);

  return {
    ...state,
    /** Birinchi yuklanish (ma'lumot hali yo'q). */
    initialLoading: state.loading && state.data === null,
    /** Mavjud ma'lumot ustidan yangilanmoqda. */
    refreshing: state.loading && state.data !== null,
    updatedAt,
    reload,
  };
}

/** Yozish amallari uchun — yuklanish holati va xato bilan. */
export function useMutation() {
  const [busy, setBusy] = useState(false);

  const run = useCallback(
    async <T>(action: () => Promise<T>): Promise<T | null> => {
      setBusy(true);
      try {
        return await action();
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  return { busy, run };
}

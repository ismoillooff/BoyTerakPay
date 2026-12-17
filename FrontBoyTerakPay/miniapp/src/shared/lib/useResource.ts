/**
 * Ma'lumot yuklash uchun yagona hook.
 *
 * Nima uchun kutubxona emas: pattachi paneli bozorda, sust internetda
 * ochiladi — har bir kilobayt sanaladi. Bu yerda kerak bo'lgan narsa
 * (yuklanmoqda / xato / qayta urinish / qayta yuklash) ellik qatorga
 * sig'adi, react-query esa bundle'ga o'nlab kilobayt qo'shadi.
 *
 * Har bir so'rov bekor qilinadigan (AbortController) — foydalanuvchi
 * sahifani tez almashtirsa, eski javob yangisini bosib ketmaydi.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, api } from "@/shared/api/client";

export interface Resource<T> {
  data: T | null;
  error: ApiError | null;
  /** Birinchi yuklash — skeleton ko'rsatiladi. */
  loading: boolean;
  /** Fon yangilanishi — mavjud ma'lumot ekranda qoladi. */
  refreshing: boolean;
  reload: () => void;
  /** Serverga bormasdan mahalliy nusxani yangilash (optimistik EMAS). */
  patch: (updater: (current: T) => T) => void;
}

export function useResource<T>(
  path: string | null,
  options: { pollMs?: number; enabled?: boolean } = {},
): Resource<T> {
  const { pollMs, enabled = true } = options;
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(Boolean(path) && enabled);
  const [refreshing, setRefreshing] = useState(false);
  const [tick, setTick] = useState(0);

  // Ma'lumot bor-yo'qligini effekt ichida bilish uchun — `data` ni
  // bog'liqlikka qo'shsak, har yangilanishda qayta so'rov ketardi.
  const hasData = useRef(false);

  const reload = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    if (!path || !enabled) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();

    if (hasData.current) setRefreshing(true);
    else setLoading(true);

    api
      .get<T>(path, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        hasData.current = true;
        setData(result);
        setError(null);
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setError(
          cause instanceof ApiError
            ? cause
            : new ApiError("unknown", "Kutilmagan xatolik.", 0),
        );
      })
      .finally(() => {
        if (controller.signal.aborted) return;
        setLoading(false);
        setRefreshing(false);
      });

    return () => controller.abort();
  }, [path, enabled, tick]);

  // So'rov davriy takrorlanishi (QR ekrani holatni kuzatadi).
  useEffect(() => {
    if (!pollMs || !path || !enabled) return;
    const timer = window.setInterval(reload, pollMs);
    return () => window.clearInterval(timer);
  }, [pollMs, path, enabled, reload]);

  const patch = useCallback((updater: (current: T) => T) => {
    setData((current) => (current === null ? current : updater(current)));
  }, []);

  return { data, error, loading, refreshing, reload, patch };
}

/**
 * Yozuv amallari uchun holat.
 *
 * MUHIM (47-bo'lim): moliyaviy amal serverdan javob kelmaguncha
 * «bajarildi» deb ko'rsatilmaydi. Shu sabab bu yerda optimistik
 * yangilash ataylab YO'Q.
 */
export function useAction<TArgs extends unknown[], TResult>(
  perform: (...args: TArgs) => Promise<TResult>,
) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const inFlight = useRef(false);

  const run = useCallback(
    async (...args: TArgs): Promise<TResult | null> => {
      // Ikki marta bosishdan birinchi to'siq. Ikkinchisi — serverdagi
      // idempotency_key (48-bo'lim).
      if (inFlight.current) return null;
      inFlight.current = true;
      setPending(true);
      setError(null);
      try {
        return await perform(...args);
      } catch (cause) {
        setError(
          cause instanceof ApiError
            ? cause
            : new ApiError("unknown", "Kutilmagan xatolik.", 0),
        );
        return null;
      } finally {
        inFlight.current = false;
        setPending(false);
      }
    },
    [perform],
  );

  return { run, pending, error, clearError: () => setError(null) };
}

/**
 * Sahifalanadigan ro'yxat.
 *
 * Sektorda 100–500 savdo joyi bo'lishi mumkin (62-bo'lim), shuning uchun
 * hammasi bir marta yuklanmaydi. «Yana yuklash» tugmasi cheksiz scroll'dan
 * afzal: pattachi ro'yxatning oxiriga yetganini bilishi va tasodifiy
 * yuklanishdan traffik sarflamasligi kerak.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, api } from "@/shared/api/client";

interface Page<T> {
  count: number;
  next: string | null;
  results: T[];
}

export function usePagedList<T, TPage extends Page<T> = Page<T>>(path: string) {
  const [items, setItems] = useState<T[]>([]);
  const [meta, setMeta] = useState<TPage | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [tick, setTick] = useState(0);
  const pageRef = useRef(1);

  const reload = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    pageRef.current = 1;
    setLoading(true);

    api
      .get<TPage>(path, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        setItems(result.results);
        setMeta(result);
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
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [path, tick]);

  const loadMore = useCallback(async () => {
    if (!meta?.next || loadingMore) return;
    setLoadingMore(true);
    const next = pageRef.current + 1;
    const separator = path.includes("?") ? "&" : "?";
    try {
      const result = await api.get<TPage>(`${path}${separator}page=${next}`);
      pageRef.current = next;
      setItems((current) => [...current, ...result.results]);
      setMeta(result);
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? cause
          : new ApiError("unknown", "Kutilmagan xatolik.", 0),
      );
    } finally {
      setLoadingMore(false);
    }
  }, [meta, loadingMore, path]);

  return {
    items,
    meta,
    error,
    loading,
    loadingMore,
    hasMore: Boolean(meta?.next),
    count: meta?.count ?? 0,
    loadMore,
    reload,
  };
}

/**
 * Qidiruv uchun kechiktirilgan qiymat.
 *
 * Pattachi «A-024» ni yozganda beshta so'rov ketmasligi kerak — sust
 * tarmoqda bu ro'yxatni sekinlashtiradi (62-bo'lim).
 */
export function useDebounced<T>(value: T, delayMs = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delayMs);
    return () => window.clearTimeout(timer);
  }, [value, delayMs]);
  return debounced;
}

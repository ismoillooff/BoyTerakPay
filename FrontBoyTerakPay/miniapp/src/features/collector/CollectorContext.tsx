/**
 * Pattachi paneli konteksti.
 *
 * Bitta joyda saqlanadigan narsalar:
 *   * tanlangan sektor (44-bo'lim) — barcha sahifalar bir xil doiraga qaraydi;
 *   * o'qilmagan bildirishnomalar soni — sarlavhadagi belgi uchun;
 *   * profil ma'lumoti.
 *
 * Tanlangan sektor XAVFSIZLIK vositasi EMAS. U faqat ko'rinishni
 * toraytiradi; haqiqiy chegara backendda, `CollectorAssignment` jadvalida.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { collectorApi } from "@/features/collector/api";
import type { CollectorMe, SectorRef } from "@/features/collector/types";
import { ApiError } from "@/shared/api/client";

const SECTOR_STORAGE_KEY = "boyterak:collector:sector";

interface CollectorContextValue {
  me: CollectorMe | null;
  loading: boolean;
  error: ApiError | null;
  reload: () => void;

  sectors: SectorRef[];
  /** `undefined` — barcha biriktirilgan sektorlar. */
  sector: string | undefined;
  setSector: (value: string | undefined) => void;
  activeSector: SectorRef | null;

  unread: number;
  setUnread: (value: number) => void;

  /**
   * Pattachidan HARAKAT kutayotgan ishlar soni — pastki navigatsiyadagi
   * belgi uchun. Bosh sahifa va tasdiqlar ro'yxati uni yangilab turadi,
   * shunda belgi ekran almashganda ham to'g'ri qoladi.
   */
  pendingCash: number;
  setPendingCash: (value: number) => void;

  /**
   * Online to'lov provayderi ulanganmi.
   *
   * Ulanmagan bo'lsa QR tugmasi o'chiriladi va sabab yoziladi — ishlamaydigan
   * tugma ko'rsatish pattachini bozor o'rtasida boshi berk ko'chaga
   * olib borardi (79-bo'lim).
   */
  onlineAvailable: boolean;
}

const CollectorContext = createContext<CollectorContextValue | null>(null);

export function useCollector(): CollectorContextValue {
  const value = useContext(CollectorContext);
  if (!value) {
    throw new Error("useCollector faqat CollectorProvider ichida ishlaydi.");
  }
  return value;
}

function readStoredSector(): string | undefined {
  try {
    return window.sessionStorage.getItem(SECTOR_STORAGE_KEY) ?? undefined;
  } catch {
    // Maxfiy rejim yoki cheklangan brauzer — sektor tanlovi shunchaki
    // saqlanmaydi, bu xato emas.
    return undefined;
  }
}

export function CollectorProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<CollectorMe | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const [sector, setSectorState] = useState<string | undefined>(readStoredSector);
  const [unread, setUnread] = useState(0);
  const [pendingCash, setPendingCash] = useState(0);

  const reload = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    collectorApi
      .me()
      .then((result) => {
        if (controller.signal.aborted) return;
        setMe(result);
        setUnread(result.unread_notifications);
        setError(null);
        // Biriktirma bekor qilingan bo'lsa, eski tanlov o'chiriladi.
        setSectorState((current) =>
          current && !result.sectors.some((s) => s.sector_public_id === current)
            ? undefined
            : current,
        );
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
  }, [tick]);

  const setSector = useCallback((value: string | undefined) => {
    setSectorState(value);
    try {
      if (value) window.sessionStorage.setItem(SECTOR_STORAGE_KEY, value);
      else window.sessionStorage.removeItem(SECTOR_STORAGE_KEY);
    } catch {
      // saqlanmadi — xatti-harakat o'zgarmaydi
    }
  }, []);

  const value = useMemo<CollectorContextValue>(() => {
    const sectors = me?.sectors ?? [];
    return {
      me,
      loading,
      error,
      reload,
      sectors,
      sector,
      setSector,
      activeSector:
        sectors.find((item) => item.sector_public_id === sector) ??
        (sectors.length === 1 ? sectors[0] : null),
      unread,
      setUnread,
      pendingCash,
      setPendingCash,
      onlineAvailable: me?.online_payment_available ?? false,
    };
  }, [me, loading, error, reload, sector, setSector, unread, pendingCash]);

  return (
    <CollectorContext.Provider value={value}>{children}</CollectorContext.Provider>
  );
}

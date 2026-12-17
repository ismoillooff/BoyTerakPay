/**
 * Sotuvchi kabineti konteksti.
 *
 * Bir joyda saqlanadigan narsalar:
 *   * tanlangan savdo joyi (shartnoma) — 36-bo'lim;
 *   * o'qilmagan bildirishnomalar soni;
 *   * profil va savdo joylari ro'yxati.
 *
 * MUHIM: savdo joyi almashganda BARCHA moliyaviy ekranlar yangi
 * shartnoma konteksti bilan qayta so'raladi. Bir savdo joyining qarzi
 * ikkinchisiga ko'rinib qolmasligi kerak.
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

import { sellerApi } from "@/features/seller/api";
import type { SellerMe, SellerShop } from "@/features/seller/types";
import { ApiError } from "@/shared/api/client";

const SHOP_STORAGE_KEY = "boyterak:seller:contract";

export interface SellerContextValue {
  me: SellerMe | null;
  loading: boolean;
  error: ApiError | null;
  reload: () => void;

  shops: SellerShop[];
  /** Tanlangan shartnomaning public_id si. */
  contract: string | undefined;
  setContract: (value: string) => void;
  shop: SellerShop | null;

  unread: number;
  setUnread: (value: number) => void;
}

export const SellerContext = createContext<SellerContextValue | null>(null);

export function useSeller(): SellerContextValue {
  const value = useContext(SellerContext);
  if (!value) throw new Error("useSeller faqat SellerProvider ichida ishlaydi.");
  return value;
}

function readStoredContract(): string | undefined {
  try {
    return window.sessionStorage.getItem(SHOP_STORAGE_KEY) ?? undefined;
  } catch {
    return undefined;
  }
}

export function SellerProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<SellerMe | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const [contract, setContractState] = useState<string | undefined>(readStoredContract);
  const [unread, setUnread] = useState(0);

  const reload = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    sellerApi
      .me()
      .then((result) => {
        if (controller.signal.aborted) return;
        setMe(result);
        setError(null);
        // Shartnoma tugagan bo'lsa eski tanlov o'chiriladi.
        setContractState((current) => {
          const valid = result.shops.some((s) => s.contract_public_id === current);
          return valid ? current : result.shops[0]?.contract_public_id;
        });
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

  const setContract = useCallback((value: string) => {
    setContractState(value);
    try {
      window.sessionStorage.setItem(SHOP_STORAGE_KEY, value);
    } catch {
      // saqlanmadi — xatti-harakat o'zgarmaydi
    }
  }, []);

  const value = useMemo<SellerContextValue>(() => {
    const shops = me?.shops ?? [];
    return {
      me,
      loading,
      error,
      reload,
      shops,
      contract,
      setContract,
      shop: shops.find((s) => s.contract_public_id === contract) ?? shops[0] ?? null,
      unread,
      setUnread,
    };
  }, [me, loading, error, reload, contract, setContract, unread]);

  return <SellerContext.Provider value={value}>{children}</SellerContext.Provider>;
}

/**
 * Savdo joylari ro'yxati (11-bo'lim).
 *
 * Pattachi ko'pincha SAVDO JOYI RAQAMI bo'yicha qidiradi, shuning uchun
 * qidiruv maydoni ekranning eng tepasida va u «A024», «A-024», «024»
 * variantlarini bir xil qabul qiladi (45-bo'lim).
 */

import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { Page, Stack } from "@/features/collector/components/Page";
import { Callout } from "@/features/collector/components/ui";
import { PaymentSheet } from "@/features/collector/components/PaymentSheet";
import { ShopCard } from "@/features/collector/components/ShopCard";
import type { ShopListResponse, ShopRow } from "@/features/collector/types";
import { useDebounced, usePagedList } from "@/features/collector/usePagedList";
import { Icon } from "@/shared/ui/icons";
import { Button, ChipRow } from "@/shared/ui/primitives";
import { Sheet } from "@/shared/ui/sheet";
import { NativeList, NativeListRow } from "@/shared/ui/shell";
import { EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";

const FILTERS = [
  { value: "all", label: "Barchasi" },
  { value: "unpaid", label: "Qarzdor" },
  { value: "paid", label: "To'lagan" },
  { value: "partial", label: "Qisman" },
  { value: "pending", label: "Kutilmoqda" },
  { value: "vacant", label: "Bo'sh" },
] as const;

const SORTS = [
  { value: "route", label: "Marshrut" },
  { value: "code", label: "Savdo joyi" },
  { value: "debt", label: "Eng katta qarz" },
  { value: "oldest", label: "Eng eski qarz" },
  { value: "name", label: "Ism" },
  { value: "status", label: "Holat" },
] as const;

type Filter = (typeof FILTERS)[number]["value"];
type Sort = (typeof SORTS)[number]["value"];

export function ShopsPage() {
  const { sector, onlineAvailable } = useCollector();
  const [params, setParams] = useSearchParams();

  const [search, setSearch] = useState("");
  const debouncedSearch = useDebounced(search);
  const [sort, setSort] = useState<Sort>("route");
  const [sortOpen, setSortOpen] = useState(false);
  const [selected, setSelected] = useState<ShopRow | null>(null);

  const status = (params.get("status") as Filter) ?? "all";
  const intent = params.get("intent");
  // Bosh sahifadagi «QR yaratish» / «Naqd qabul qilish» dan kelgan bo'lsa,
  // varaq shu usul bilan ochiladi — pattachi usulni ikkinchi marta tanlamaydi.
  // Online ulanmagan bo'lsa QR'ga majburlamaymiz: ikkala tugma ko'rinadi.
  const payMethod =
    intent === "cash" ? "cash" : intent === "qr" && onlineAvailable ? "qr" : null;

  const path = useMemo(
    () =>
      paths.shops({
        sector,
        search: debouncedSearch,
        status,
        sort,
        include_vacant: status === "vacant" ? 1 : 0,
      }),
    [sector, debouncedSearch, status, sort],
  );

  const list = usePagedList<ShopRow, ShopListResponse>(path);

  return (
    <Page title="Sotuvchilar" subtitle="Savdo joylari va bugungi to'lov holati">
      <Stack>
        {/*
          Qidiruv va filtr ekranning tepasida yopishib turadi: pattachi
          uzun ro'yxatni aylantirganda ham ular qo'l ostida qoladi.
        */}
        <div className="col-tools-sticky">
          <label className="col-search">
            <Icon name="search" size={18} />
            <input
              type="search"
              inputMode="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Savdo joyi yoki sotuvchi"
              aria-label="Qidirish"
            />
          </label>

          {/*
            Auditda IKKI qator chip bor edi (~90px). Saralash endi
            varaqda — u kamdan-kam o'zgaradi, filtr esa tez-tez.
          */}
          <div className="col-toolbar">
            <ChipRow
              bleed={false}
              options={FILTERS.map((item) => ({ ...item }))}
              value={status}
              onChange={(value) => {
                const next = new URLSearchParams(params);
                if (value === "all") next.delete("status");
                else next.set("status", value);
                setParams(next, { replace: true });
              }}
            />
            <button
              type="button"
              onClick={() => setSortOpen(true)}
              aria-label={`Saralash: ${SORTS.find((item) => item.value === sort)?.label}`}
              className="col-icon-btn"
            >
              <Icon name="sliders" size={18} />
            </button>
          </div>
        </div>

        {intent ? (
          <Callout tone="info" icon={intent === "qr" ? "qr" : "cash"}>
            {intent === "qr"
              ? "QR yaratish uchun savdo joyini tanlang."
              : "Naqd qabul qilish uchun savdo joyini tanlang."}
          </Callout>
        ) : null}

        {list.loading ? (
          <ListSkeleton />
        ) : list.error ? (
          <RetryState
            description={list.error.message}
            requestId={list.error.requestId}
            code={list.error.code}
            status={list.error.status}
            onRetry={list.reload}
          />
        ) : list.items.length === 0 ? (
          <div className="col-card col-state">
          <EmptyState
            title={debouncedSearch ? "Hech narsa topilmadi" : "Ro'yxat bo'sh"}
            description={
              debouncedSearch
                ? "Savdo joyi raqamini yoki sotuvchi ismini tekshiring."
                : "Bu filtr bo'yicha savdo joyi yo'q."
            }
            icon="search"
          />
          </div>
        ) : (
          <>
            <p className="col-count">{list.count} ta savdo joyi</p>
            <ul className="space-y-2.5">
              {list.items.map((shop) => (
                <li key={shop.market_place_public_id}>
                  <ShopCard shop={shop} onCollect={setSelected} />
                </li>
              ))}
            </ul>
            {list.hasMore ? (
              <Button
                variant="secondary"
                loading={list.loadingMore}
                onClick={() => void list.loadMore()}
              >
                Yana yuklash
              </Button>
            ) : null}
          </>
        )}
      </Stack>

      <Sheet
        open={sortOpen}
        onClose={() => setSortOpen(false)}
        title="Saralash"
      >
        <NativeList>
          {SORTS.map((option) => (
            <NativeListRow
              key={option.value}
              label={option.label}
              onClick={() => {
                setSort(option.value);
                setSortOpen(false);
              }}
              trailing={
                sort === option.value ? (
                  <Icon
                    name="check"
                    size={18}
                    className="text-[var(--color-accent)]"
                  />
                ) : (
                  <span className="w-[18px]" />
                )
              }
            />
          ))}
        </NativeList>
      </Sheet>

      <PaymentSheet
        shop={selected}
        open={selected !== null}
        onClose={() => setSelected(null)}
        onPaid={list.reload}
        method={payMethod}
      />
    </Page>
  );
}

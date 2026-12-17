/**
 * Qarzdorlar (21, 22-bo'limlar).
 *
 * Sarlavhada jami qarzdorlik va qarzdorlar soni.
 * Filtr qarzdorlik yoshi bo'yicha.
 * Yuqori darajadagi zamonaviy fintech dizayn.
 */

import { useMemo, useState } from "react";

import { paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { Page, Stack } from "@/features/collector/components/Page";
import { PaymentSheet } from "@/features/collector/components/PaymentSheet";
import { ShopCard } from "@/features/collector/components/ShopCard";
import type { DebtorsResponse, ShopRow } from "@/features/collector/types";
import { useResource } from "@/shared/lib/useResource";
import { formatUzs } from "@/shared/lib/money";
import { Icon } from "@/shared/ui/icons";
import { SegmentedControl } from "@/shared/ui/primitives";
import { Sheet } from "@/shared/ui/sheet";
import { NativeList, NativeListRow } from "@/shared/ui/shell";
import { BlockSkeleton, EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";

const AGES = [
  { value: "", label: "Barchasi" },
  { value: "1", label: "1 kun" },
  { value: "2-3", label: "2–3 kun" },
  { value: "4-7", label: "4–7 kun" },
  { value: "7+", label: "7+ kun" },
];

const SORTS = [
  { value: "debt", label: "Eng katta qarz" },
  { value: "oldest", label: "Eng eski qarz" },
  { value: "code", label: "Savdo joyi" },
];

export function DebtorsPage() {
  const { sector } = useCollector();
  const [age, setAge] = useState("");
  const [sort, setSort] = useState("debt");
  const [sortOpen, setSortOpen] = useState(false);
  const [selected, setSelected] = useState<ShopRow | null>(null);

  const path = useMemo(
    () => paths.debtors({ sector, age, sort }),
    [sector, age, sort],
  );
  const debtors = useResource<DebtorsResponse>(path);
  const data = debtors.data;

  return (
    <Page title="Qarzdorlar" subtitle="Muddat va summa bo'yicha" back>
      <Stack>
        {debtors.loading && !data ? (
          <BlockSkeleton height={150} />
        ) : data ? (
          <section className="col-hero-card is-danger" aria-labelledby="debtors-hero-title">
            <div className="col-hero-glow" aria-hidden="true" />
            <div className="col-hero-top">
              <span className="col-hero-chip" id="debtors-hero-title">
                <Icon name="alert-circle" size={13} />
                <span>Jami qarzdorlik</span>
              </span>
              <span className="col-hero-date">{data.count} ta savdo joyi</span>
            </div>
            <strong className="col-hero-amount">
              {formatUzs(data.total_tiyin, { withCurrency: false })}
              <small> so'm</small>
            </strong>
            <span className="col-hero-rate-sub">
              {age ? `${AGES.find((item) => item.value === age)?.label ?? ""} qarzdorlik bo'yicha` : "Barcha muddatlar bo'yicha"}
            </span>
          </section>
        ) : null}

        {/* Qarzdorlik yoshi bo'yicha segmented control + saralash */}
        <div className="col-toolbar">
          <SegmentedControl
            options={AGES.map((item) => ({
              value: item.value,
              label: item.label.replace(" kun", ""),
            }))}
            value={age}
            onChange={setAge}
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

        {debtors.loading && !data ? (
          <ListSkeleton />
        ) : debtors.error ? (
          <RetryState
            description={debtors.error.message}
            requestId={debtors.error.requestId}
            code={debtors.error.code}
            status={debtors.error.status}
            onRetry={debtors.reload}
          />
        ) : data && data.results.length === 0 ? (
          <div className="col-card col-state">
          <EmptyState
            title="Qarzdor yo'q"
            description={
              age
                ? "Bu muddat bo'yicha qarzdor topilmadi."
                : "Bugun barcha savdo joylari to'lagan."
            }
            icon="check-circle"
          />
          </div>
        ) : (
          <div className="space-y-2.5">
            {(data?.results ?? []).map((shop) => (
              <ShopCard
                key={shop.market_place_public_id}
                shop={shop}
                onCollect={setSelected}
              />
            ))}
          </div>
        )}
      </Stack>

      <Sheet open={sortOpen} onClose={() => setSortOpen(false)} title="Saralash">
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
        onPaid={debtors.reload}
      />
    </Page>
  );
}

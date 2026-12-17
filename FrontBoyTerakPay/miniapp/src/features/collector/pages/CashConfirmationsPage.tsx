/**
 * Naqd tasdiqlari (18-bo'lim).
 *
 * Sotuvchi «naqd berdim» degan e'lonlar shu yerda kutadi. Ro'yxat bo'sh
 * bo'lishi — YAXSHI holat, shuning uchun bo'sh ekran ham tinch ohangda.
 */

import { useEffect, useMemo, useState } from "react";

import { paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { CashConfirmationCard } from "@/features/collector/components/CashConfirmationCard";
import { Page, Stack } from "@/features/collector/components/Page";
import type {
  CashConfirmationsResponse,
  CashDeclarationRow,
} from "@/features/collector/types";
import { usePagedList } from "@/features/collector/usePagedList";
import { Button, ChipRow } from "@/shared/ui/primitives";
import { EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";

const FILTERS = [
  { value: "waiting", label: "Kutilmoqda" },
  { value: "COLLECTOR_CONFIRMED", label: "Tasdiqlangan" },
  { value: "DISPUTED", label: "Nizoli" },
  { value: "all", label: "Barchasi" },
];

export function CashConfirmationsPage() {
  const { setPendingCash } = useCollector();
  const [status, setStatus] = useState("waiting");

  const path = useMemo(() => paths.cashConfirmations({ status }), [status]);
  const list = usePagedList<CashDeclarationRow, CashConfirmationsResponse>(path);

  // Pastki navigatsiyadagi belgi shu ro'yxatdan yangilanadi — pattachi
  // tasdiqlagach raqam darhol kamayishi kerak.
  const waiting = (list.meta as CashConfirmationsResponse | null)?.waiting_count;
  useEffect(() => {
    if (waiting !== undefined) setPendingCash(waiting);
  }, [waiting, setPendingCash]);

  return (
    <Page title="Naqd tasdiqlar" subtitle="Sotuvchilarning «naqd berdim» e'lonlari" back>
      <Stack>
        <ChipRow options={FILTERS} value={status} onChange={setStatus} />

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
              title={status === "waiting" ? "Tasdiq kutilmayapti" : "Bu filtrda yozuv yo'q"}
              description={
                status === "waiting"
                  ? "Tasdiqlanishi kerak bo'lgan naqd to'lov yo'q."
                  : "Boshqa holatni tanlab ko'ring."
              }
              icon="check-circle"
            />
          </div>
        ) : (
          <>
            <ul className="space-y-2.5">
              {list.items.map((declaration) => (
                <li key={declaration.public_id}>
                  <CashConfirmationCard
                    declaration={declaration}
                    onResolved={list.reload}
                  />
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
    </Page>
  );
}

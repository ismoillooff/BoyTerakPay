/**
 * «Naqd so'rovlarim» — «Naqd berdim» so'rovlari tarixi.
 *
 * Sotuvchi «naqd berdim» deganidan keyin uning holatini kuzata olishi
 * kerak: tasdiqlandimi, rad etildimi yoki nizoda. Bu ro'yxatsiz e'lon
 * «yuborildi va yo'qoldi» bo'lib qolardi.
 */

import { useMemo, useState } from "react";

import { paths } from "@/features/seller/api";
import { CancelRequestButton } from "@/features/seller/components/CashDeclareSheet";
import { Page, Stack } from "@/features/seller/components/SellerShell";
import type { CashDeclarationRow } from "@/features/seller/types";
import { CASH_STATUS_LABEL, CASH_STATUS_TONE } from "@/features/seller/useCashRequests";
import { usePagedList } from "@/features/collector/usePagedList";
import { formatDateTime } from "@/shared/lib/format";
import { Money } from "@/shared/ui/money";
import { Button, ChipRow } from "@/shared/ui/primitives";
import { EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

const FILTERS = [
  { value: "", label: "Barchasi" },
  { value: "WAITING_COLLECTOR_CONFIRMATION", label: "Kutilmoqda" },
  { value: "COLLECTOR_CONFIRMED", label: "Tasdiqlangan" },
  { value: "DISPUTED", label: "Bekor qilingan" },
  { value: "CANCELLED", label: "Qaytarib olingan" },
];

export function SellerCashDeclarationsPage() {
  const [status, setStatus] = useState("");
  const path = useMemo(() => paths.cashDeclarations({ status }), [status]);
  const list = usePagedList<CashDeclarationRow>(path);

  return (
    <Page title="Naqd so'rovlarim" back>
      <Stack>
        <ChipRow options={FILTERS} value={status} onChange={setStatus} />

        {list.loading ? (
          <ListSkeleton rows={3} />
        ) : list.error ? (
          <RetryState
            description={list.error.message}
            requestId={list.error.requestId}
            code={list.error.code}
            status={list.error.status}
            onRetry={list.reload}
          />
        ) : list.items.length === 0 ? (
          <EmptyState
            title="Naqd e'loni yo'q"
            description="Pattachiga naqd berganingizda «Naqd berdim» tugmasi orqali xabar bering."
            icon="cash"
          />
        ) : (
          <>
            <ul className="space-y-2.5">
              {list.items.map((row) => (
                <li
                  key={row.public_id}
                  className="rounded-[var(--radius-card)] bg-[var(--color-card)] p-4 shadow-[var(--shadow-card)]"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-[15px] font-bold">
                        {row.market_place_code ?? "—"}
                      </p>
                      <p className="truncate text-[12px] text-[var(--color-muted)]">
                        Pattachi: {row.collector_name}
                      </p>
                    </div>
                    <StatusChip status={row.status} label={CASH_STATUS_LABEL[row.status]} tone={CASH_STATUS_TONE[row.status]} />
                  </div>
                  <div className="mt-2 flex items-end justify-between">
                    <Money tiyin={row.amount_tiyin} size="xl" currency />
                    <p className="text-[11px] text-[var(--color-muted)]">
                      {formatDateTime(row.declared_at)}
                    </p>
                  </div>
                  {row.status === "WAITING_COLLECTOR_CONFIRMATION" ? (
                    <>
                      <p className="mt-2 text-[12px] text-[var(--color-pending)]">
                        Pattachi tasdig'i kutilmoqda — qarzingiz hali kamaymadi.
                      </p>
                      <CancelRequestButton publicId={row.public_id} onCancelled={list.reload} />
                    </>
                  ) : null}
                  {row.status === "DISPUTED" || row.status === "REJECTED" ? (
                    <div className="mt-2 rounded-xl bg-[var(--color-unpaid-soft)] px-3 py-2 text-[12px] text-[var(--color-unpaid)]">
                      <p className="font-semibold">
                        Sabab: {row.rejection_reason_label ?? "Pattachi tomonidan bekor qilindi"}
                      </p>
                      {row.rejection_note ? <p className="mt-0.5">{row.rejection_note}</p> : null}
                      <p className="mt-0.5 text-[var(--color-muted)]">
                        Qarzingiz o'zgarmadi. Holatni ma'muriyat ko'rib chiqadi.
                      </p>
                    </div>
                  ) : null}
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

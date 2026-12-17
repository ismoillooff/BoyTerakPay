/**
 * To'lovlar tarixi va cheklar (31, 34-bo'limlar).
 *
 * Chek — alohida hujjat emas, TO'LOV yozuvining o'zi. PDF yuklab olish
 * tugmasi qo'yilmadi: backendda hujjat generatsiyasi yo'q va ishlamaydigan
 * tugma foydalanuvchini aldardi (55-bo'lim). Elektron chek sifatida
 * to'lov kartasi to'liq ma'lumot beradi.
 */

import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { paths } from "@/features/seller/api";
import { Page, Stack } from "@/features/seller/components/SellerShell";
import type { SellerPaymentRow } from "@/features/seller/types";
import { usePagedList } from "@/features/collector/usePagedList";
import { formatDateTime } from "@/shared/lib/format";
import { Money } from "@/shared/ui/money";
import { Button, ChipRow } from "@/shared/ui/primitives";
import { EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

const FILTERS = [
  { value: "", label: "Barchasi" },
  { value: "ONLINE", label: "Online" },
  { value: "CASH", label: "Naqd" },
];

export function SellerHistoryPage() {
  const [method, setMethod] = useState("");
  const path = useMemo(() => paths.payments({ method }), [method]);
  const list = usePagedList<SellerPaymentRow>(path);

  return (
    <Page title="Cheklar va to'lovlar" back>
      <Stack>
        <ChipRow options={FILTERS} value={method} onChange={setMethod} />

        {list.loading ? (
          <ListSkeleton rows={4} />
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
            title="To'lovlar yo'q"
            description="Hali to'lovlar mavjud emas. To'lov qilganingizdan keyin chek shu yerda saqlanadi."
            icon="receipt"
          />
        ) : (
          <>
            <p className="px-1 text-[12px] text-[var(--color-muted)]">
              {list.count} ta to'lov
            </p>
            <ul className="divide-y divide-[var(--color-border)] overflow-hidden rounded-[var(--radius-card)] bg-[var(--color-card)] shadow-[var(--shadow-card)]">
              {list.items.map((payment) => (
                <li key={payment.payment_id}>
                  <Link
                    to={`/seller/payments/history/${payment.payment_id}`}
                    className="flex items-center gap-3 px-4 py-3"
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block text-[14px] font-semibold">
                        {payment.method === "CASH" ? "Naqd" : payment.provider ?? "Online"}
                        {payment.market_place_code
                          ? ` · ${payment.market_place_code}`
                          : ""}
                      </span>
                      <span className="block text-[12px] text-[var(--color-muted)]">
                        {formatDateTime(payment.created_at)}
                      </span>
                    </span>
                    <span className="shrink-0 text-right">
                      <Money tiyin={payment.amount_tiyin} size="md" className="block" />
                      <StatusChip status={payment.display_status} className="mt-1" />
                    </span>
                  </Link>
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

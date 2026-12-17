/**
 * To'lov (elektron chek) kartasi.
 *
 * Holat SERVERDAN o'qiladi: provayder sahifasidan qaytish to'lov
 * tasdiqlangani degani EMAS (F-9).
 */

import { useParams } from "react-router-dom";

import { paths } from "@/features/seller/api";
import { Page, Stack } from "@/features/seller/components/SellerShell";
import type { SellerPaymentDetail } from "@/features/seller/types";
import { formatDate, formatDateTime } from "@/shared/lib/format";
import { useResource } from "@/shared/lib/useResource";
import { Money } from "@/shared/ui/money";
import { Card, SectionTitle } from "@/shared/ui/primitives";
import { BlockSkeleton, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

export function SellerPaymentDetailPage() {
  const { publicId = "" } = useParams();
  // Kutilayotgan to'lov holati o'zgarishi mumkin — sahifa uni so'rab turadi.
  const detail = useResource<SellerPaymentDetail>(paths.payment(publicId), {
    pollMs: 5000,
  });
  const data = detail.data;

  return (
    <Page title="Chek" back>
      {detail.loading && !data ? (
        <BlockSkeleton height={220} />
      ) : detail.error ? (
        <RetryState
          description={detail.error.message}
          requestId={detail.error.requestId}
          code={detail.error.code}
          status={detail.error.status}
          onRetry={detail.reload}
        />
      ) : data ? (
        <Stack gap="lg">
          <Card>
            {/* Katta summa + holat 320px'da bir qatorga sig'maydi — chip pastga o'tadi. */}
            <div className="flex flex-wrap items-start justify-between gap-2">
              <Money tiyin={data.amount_tiyin} size="hero" currency />
              <StatusChip status={data.display_status} />
            </div>

            <dl className="mt-3 space-y-1.5 border-t border-[var(--color-border)] pt-3 text-[13px]">
              <Row
                label="Usul"
                value={data.method === "CASH" ? "Naqd" : data.provider ?? "Online"}
              />
              {data.market_place_code ? (
                <Row label="Savdo joyi" value={data.market_place_code} />
              ) : null}
              <Row label="Yaratildi" value={formatDateTime(data.created_at)} />
              {data.paid_at ? (
                <Row label="To'landi" value={formatDateTime(data.paid_at)} />
              ) : null}
              <Row label="Chek raqami" value={data.payment_id} mono />
            </dl>
          </Card>

          {data.allocations.length ? (
            <section>
              <SectionTitle>Qaysi kunlar yopildi</SectionTitle>
              <ul className="divide-y divide-[var(--color-border)] overflow-hidden rounded-[var(--radius-card)] bg-[var(--color-card)] shadow-[var(--shadow-card)]">
                {data.allocations.map((allocation) => (
                  <li
                    key={allocation.billing_date}
                    className="flex items-center justify-between px-4 py-3"
                  >
                    <span className="text-[14px]">
                      {formatDate(allocation.billing_date)}
                    </span>
                    <Money tiyin={allocation.amount_tiyin} size="md" />
                  </li>
                ))}
              </ul>
              {data.allocated_tiyin < data.amount_tiyin ? (
                <p className="mt-2 px-1 text-[12px] text-[var(--color-muted)]">
                  Qolgan{" "}
                  <Money tiyin={data.amount_tiyin - data.allocated_tiyin} size="sm" />{" "}
                  avansga o'tdi va keyingi kunlarda ishlatiladi.
                </p>
              ) : null}
            </section>
          ) : data.display_status === "PENDING" ? (
            <Card tone="pending">
              <p className="text-[14px] font-semibold text-[var(--color-pending)]">
                To'lov tasdiqlanmoqda
              </p>
              <p className="mt-1 text-[13px] text-[var(--color-muted)]">
                To'lov tizimidan tasdiq kelganda holat o'zi yangilanadi.
                Sahifani yopsangiz ham to'lov bekor bo'lmaydi.
              </p>
            </Card>
          ) : null}

          <Card>
            <div className="flex items-baseline justify-between text-[13px]">
              <span className="text-[var(--color-muted)]">To'lovdan keyingi qarz</span>
              <Money tiyin={data.debt_after} size="lg" />
            </div>
          </Card>
        </Stack>
      ) : null}
    </Page>
  );
}

function Row({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="shrink-0 text-[var(--color-muted)]">{label}</dt>
      <dd className={`min-w-0 truncate text-right ${mono ? "font-mono text-[11px]" : ""}`}>
        {value}
      </dd>
    </div>
  );
}

/**
 * To'lov kartasi (30-bo'lim).
 *
 * Eng muhim qismi — TAQSIMOT: bu pul qaysi kunlarni yopgani. Nizo
 * chiqqanda aynan shu ro'yxat javob beradi.
 */

import { useParams } from "react-router-dom";

import { paths } from "@/features/collector/api";
import { Page, Stack } from "@/features/collector/components/Page";
import { Callout, DetailRow, SectionHeader } from "@/features/collector/components/ui";
import type { PaymentDetail } from "@/features/collector/types";
import { formatDate, formatDateTime } from "@/shared/lib/format";
import { useResource } from "@/shared/lib/useResource";
import { formatUzs } from "@/shared/lib/money";
import { Icon } from "@/shared/ui/icons";
import { BlockSkeleton, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

export function CollectionDetailPage() {
  const { publicId = "" } = useParams();
  const detail = useResource<PaymentDetail>(paths.collection(publicId));
  const data = detail.data;

  return (
    <Page title="To'lov" back>
      {detail.loading && !data ? (
        <BlockSkeleton height={200} />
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
          <section className="col-card" aria-label="To'lov">
            <div className="col-card-head">
              <div>
                <p className="col-card-title">{data.market_place_code ?? "—"}</p>
                <p className="col-card-sub">{data.tenant_name}</p>
              </div>
              <StatusChip status={data.status} />
            </div>
            <strong className="col-card-amount" style={{ fontSize: "clamp(26px, 8vw, 32px)" }}>
              {formatUzs(data.amount_tiyin, { withCurrency: false })}
              <small> so'm</small>
            </strong>
            <dl className="col-kv col-card-foot" style={{ display: "grid" }}>
              <DetailRow label="Usul" value={data.method === "CASH" ? "Naqd" : "Online"} />
              <DetailRow label="Yaratildi" value={formatDateTime(data.created_at)} />
              {data.confirmed_at ? (
                <DetailRow label="Tasdiqlandi" value={formatDateTime(data.confirmed_at)} />
              ) : null}
              {data.collector_name ? <DetailRow label="Pattachi" value={data.collector_name} /> : null}
              {data.provider ? <DetailRow label="Provayder" value={data.provider.name} /> : null}
              <DetailRow
                label="ID"
                value={<span className="font-mono text-[11px] font-medium">{data.public_id}</span>}
              />
            </dl>
          </section>

          {data.allocations.length ? (
            <section aria-labelledby="payment-allocations-title">
              <SectionHeader id="payment-allocations-title" title="Qaysi kunlar yopildi" />
              <ul className="col-list">
                {data.allocations.map((allocation) => (
                  <li key={allocation.charge_public_id} className="col-list-row">
                    <span className="col-list-icon mint" aria-hidden="true">
                      <Icon name="calendar" size={17} />
                    </span>
                    <span className="col-list-main">
                      <span className="col-list-title">{formatDate(allocation.billing_date)}</span>
                      <span className="col-list-chip"><StatusChip status={allocation.charge_status} /></span>
                    </span>
                    <span className="col-list-side">
                      <span className="col-list-amount">{formatUzs(allocation.amount_tiyin)}</span>
                    </span>
                  </li>
                ))}
              </ul>
              {data.allocated_tiyin < data.amount_tiyin ? (
                <div className="mt-2.5">
                  <Callout tone="info">
                    Qolgan <b>{formatUzs(data.amount_tiyin - data.allocated_tiyin)}</b> avansga
                    o'tdi va keyingi kunlarda ishlatiladi.
                  </Callout>
                </div>
              ) : null}
            </section>
          ) : null}

          {data.reversal_reason ? (
            <Callout tone="danger" title="To'lov bekor qilingan">
              {data.reversal_reason}
            </Callout>
          ) : null}
        </Stack>
      ) : null}
    </Page>
  );
}

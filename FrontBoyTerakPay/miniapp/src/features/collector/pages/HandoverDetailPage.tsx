/**
 * Topshiriq kartasi (34, 35, 37-bo'limlar).
 *
 * Nizo holatida ikkala summa ham ko'rsatiladi — pattachi e'lon qilgani
 * va kassir sanagani. Farqni yashirish nizoni hal qilishni qiyinlashtirardi.
 */

import { useParams } from "react-router-dom";

import { paths } from "@/features/collector/api";
import { Page, Stack } from "@/features/collector/components/Page";
import { Callout, DetailRow } from "@/features/collector/components/ui";
import type { HandoverRow } from "@/features/collector/types";
import { formatDate, formatDateTime } from "@/shared/lib/format";
import { useResource } from "@/shared/lib/useResource";
import { formatUzs } from "@/shared/lib/money";
import { BlockSkeleton, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

export function HandoverDetailPage() {
  const { publicId = "" } = useParams();
  const detail = useResource<HandoverRow>(paths.handover(publicId));
  const data = detail.data;

  return (
    <Page title="Topshiriq" back>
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
          <section className="col-card" aria-label="Topshiriq">
            <div className="col-card-head">
              <div>
                <p className="col-card-title" style={{ fontSize: 20, lineHeight: "25px" }}>{data.reference}</p>
                <p className="col-card-sub">
                  {data.payment_count} ta naqd tranzaksiya · {data.market_name}
                </p>
              </div>
              <StatusChip status={data.status} />
            </div>
            <strong className="col-card-amount" style={{ fontSize: "clamp(26px, 8vw, 32px)" }}>
              {formatUzs(data.amount_tiyin, { withCurrency: false })}
              <small> so'm</small>
            </strong>

            <dl className="col-kv col-card-foot" style={{ display: "grid" }}>
              <DetailRow label="Yaratildi" value={formatDateTime(data.created_at)} />
              <DetailRow label="Kun" value={formatDate(data.business_date)} />
              {data.confirmed_at ? (
                <DetailRow label="Tasdiqlandi" value={formatDateTime(data.confirmed_at)} />
              ) : null}
              {data.cashier_name ? <DetailRow label="Kassir" value={data.cashier_name} /> : null}
            </dl>
          </section>

          {data.status === "PENDING" ? (
            <Callout tone="pending" title="Kassir tasdig'i kutilmoqda">
              Kassir pulni sanab tasdiqlagandan keyin qo'lingizdagi naqd kamayadi.
            </Callout>
          ) : null}

          {data.status === "DISPUTED" ? (
            <section className="col-card tone-amber" aria-labelledby="handover-dispute-title">
              <p id="handover-dispute-title" className="col-card-title" style={{ color: "#b54708" }}>
                Kassa topshirishda muammo
              </p>
              <dl className="col-kv" style={{ marginTop: 12 }}>
                <DetailRow label="Siz e'lon qilgan" value={formatUzs(data.amount_tiyin)} />
                <DetailRow label="Kassir sanagan" value={formatUzs(data.counted_amount_tiyin ?? 0)} />
                {data.mismatch_tiyin !== null ? (
                  <div className="col-kv-row is-total">
                    <dt>Farq</dt>
                    <dd style={{ color: data.mismatch_tiyin < 0 ? "#be123c" : "var(--col-green)" }}>
                      {formatUzs(data.mismatch_tiyin)}
                    </dd>
                  </div>
                ) : null}
              </dl>
              {data.dispute_note ? (
                <p className="col-card-sub" style={{ marginTop: 12, color: "#344054" }}>{data.dispute_note}</p>
              ) : null}
              <p className="col-card-foot" style={{ display: "block", color: "var(--col-muted)", fontWeight: 550 }}>
                Bu holatni ma'muriyat hal qiladi. Summani o'zingiz tuzata olmaysiz.
              </p>
            </section>
          ) : null}

          {data.note ? (
            <section className="col-card">
              <p className="col-card-sub" style={{ marginTop: 0 }}>Izoh</p>
              <p className="mt-1 text-[14px]">{data.note}</p>
            </section>
          ) : null}
        </Stack>
      ) : null}
    </Page>
  );
}

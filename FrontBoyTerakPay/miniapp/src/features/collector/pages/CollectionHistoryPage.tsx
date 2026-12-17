/**
 * Yig'im tarixi (29-bo'lim).
 *
 * Davr va usul bo'yicha filtr. Yuqorida davr yakuni — pattachi
 * «bugun/haftada qancha yig'dim» degan savolga darhol javob oladi.
 */

import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { paths } from "@/features/collector/api";
import { Page, Stack } from "@/features/collector/components/Page";
import type { CollectionsResponse, PaymentRow } from "@/features/collector/types";
import { usePagedList } from "@/features/collector/usePagedList";
import { formatDateTime } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { Icon } from "@/shared/ui/icons";
import { Button, ChipRow } from "@/shared/ui/primitives";
import { EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

const PERIODS = [
  { value: "today", label: "Bugun" },
  { value: "yesterday", label: "Kecha" },
  { value: "week", label: "Hafta" },
  { value: "month", label: "Oy" },
];

const METHODS = [
  { value: "", label: "Barchasi" },
  { value: "CASH", label: "Naqd" },
  { value: "ONLINE", label: "Online" },
];

export function CollectionHistoryPage() {
  const [period, setPeriod] = useState("today");
  const [method, setMethod] = useState("");

  const path = useMemo(
    () => paths.collections({ period, method }),
    [period, method],
  );
  const list = usePagedList<PaymentRow, CollectionsResponse>(path);
  const totals = (list.meta as CollectionsResponse | null)?.totals;

  return (
    <Page title="Yig'im tarixi" back>
      <Stack>
        <ChipRow options={PERIODS} value={period} onChange={setPeriod} />
        <ChipRow options={METHODS} value={method} onChange={setMethod} />

        {totals ? (
          <section className="col-card" aria-label="Davr bo'yicha jami">
            <p className="col-card-sub" style={{ marginTop: 0 }}>Davr bo'yicha yig'ilgan</p>
            <strong className="col-card-amount" style={{ marginTop: 2 }}>
              {formatUzs(totals.total_tiyin, { withCurrency: false })}
              <small> so'm</small>
            </strong>
            <dl className="col-kv col-card-foot" style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 12 }}>
              <div className="min-w-0">
                <dt className="col-card-sub" style={{ marginTop: 0 }}>Naqd</dt>
                <dd className="m-0 font-bold tabular-nums" style={{ overflowWrap: "anywhere" }}>{formatUzs(totals.cash_tiyin)}</dd>
              </div>
              <div className="min-w-0">
                <dt className="col-card-sub" style={{ marginTop: 0 }}>Online</dt>
                <dd className="m-0 font-bold tabular-nums" style={{ overflowWrap: "anywhere" }}>{formatUzs(totals.online_tiyin)}</dd>
              </div>
            </dl>
          </section>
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
            title="Bu davrda yig'im yo'q"
            description="Boshqa davrni tanlab ko'ring."
            icon="inbox"
          />
          </div>
        ) : (
          <>
            <ul className="col-list">
              {list.items.map((payment) => (
                <li key={payment.public_id}>
                  <Link to={`/collector/collection/${payment.public_id}`} className="col-list-row">
                    <span
                      className={`col-list-icon ${payment.method === "CASH" ? "mint" : "blue"}`}
                      aria-hidden="true"
                    >
                      <Icon name={payment.method === "CASH" ? "cash" : "qr"} size={17} />
                    </span>
                    <span className="col-list-main">
                      <span className="col-list-title">{payment.market_place_code ?? "—"}</span>
                      <span className="col-list-sub">{payment.tenant_name}</span>
                      <span className="col-list-sub">
                        {formatDateTime(payment.created_at)} · {payment.method === "CASH" ? "Naqd" : "Online"}
                      </span>
                      <span className="col-list-chip"><StatusChip status={payment.status} /></span>
                    </span>
                    <span className="col-list-side">
                      <span className="col-list-amount">{formatUzs(payment.amount_tiyin)}</span>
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

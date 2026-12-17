/**
 * Yig'im marshruti (23-bo'lim).
 *
 * Pattachi sektorni tartib bilan aylanadi. Ekranda uchta narsa bo'lishi
 * kerak: qayerda turibman, qancha qoldi, keyingi qayerga boraman.
 *
 * «Bajarildi» belgisi TO'LOVdan yoki tashrif yozuvidan kelib chiqadi —
 * pattachi uni qo'lda «to'landi» qilib qo'ya olmaydi (25-bo'lim).
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import { paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { Page, Stack } from "@/features/collector/components/Page";
import { PaymentSheet } from "@/features/collector/components/PaymentSheet";
import { Callout, SectionHeader } from "@/features/collector/components/ui";
import type { RouteResponse, ShopRow } from "@/features/collector/types";
import { useResource } from "@/shared/lib/useResource";
import { formatDateFull } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { BlockSkeleton, EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";
import { Icon } from "@/shared/ui/icons";

export function RoutePage() {
  const { sector } = useCollector();
  const route = useResource<RouteResponse>(paths.route(sector));
  const [selected, setSelected] = useState<ShopRow | null>(null);

  const data = route.data;
  const percent = data && data.total ? (data.done / data.total) * 100 : 0;
  const current =
    data && data.current_index !== null ? data.results[data.current_index] : null;

  return (
    <Page title="Yig'im marshruti" subtitle="Sektorni tartib bilan aylanish" back>
      {route.loading && !data ? (
        <Stack gap="lg">
          <BlockSkeleton height={172} />
          <BlockSkeleton height={190} />
          <ListSkeleton rows={3} />
        </Stack>
      ) : route.error ? (
        <RetryState
          description={route.error.message}
          requestId={route.error.requestId}
          code={route.error.code}
          status={route.error.status}
          onRetry={route.reload}
        />
      ) : data ? (
        <Stack gap="lg">
          <section className="col-hero-card" aria-labelledby="route-hero-title">
            <div className="col-hero-glow" aria-hidden="true" />
            <div className="col-hero-top">
              <span className="col-hero-chip" id="route-hero-title">
                <Icon name="route" size={13} />
                <span>Bugungi marshrut</span>
              </span>
              <span className="col-hero-date">{formatDateFull(data.as_of)}</span>
            </div>
            <div className="col-hero-amount-wrap">
              <strong className="col-hero-amount">
                {data.done}
                <small> / {data.total} joy</small>
              </strong>
              <span className="col-hero-rate-sub">
                {data.total && data.done >= data.total ? "Marshrut yakunlandi" : "aylanib chiqildi"}
              </span>
            </div>
            <div className="col-hero-progress">
              <div
                className="col-hero-progress-track"
                role="progressbar"
                aria-label="Marshrut bajarilishi"
                aria-valuenow={Math.round(percent)}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div className="col-hero-progress-fill" style={{ width: `${percent}%` }} />
              </div>
              <span className="col-hero-progress-pct" aria-hidden="true">{Math.round(percent)}%</span>
            </div>
            <dl className="col-hero-split">
              <div className="col-hero-split-col">
                <dt className="col-hero-split-lbl">Qoldi</dt>
                <dd className="col-hero-split-val">
                  {Math.max(0, data.total - data.done)}
                  <small> joy</small>
                </dd>
              </div>
              <div className="col-hero-split-col">
                <dt className="col-hero-split-lbl">Joriy joy</dt>
                <dd className="col-hero-split-val">{current?.market_place_code ?? "—"}</dd>
              </div>
            </dl>
          </section>

          {current ? (
            <section className="col-card" aria-labelledby="route-current-title">
              <div className="col-card-head">
                <div>
                  <span className="col-pill" id="route-current-title">
                    <Icon name="map-pin" size={12} />
                    Hozir shu yerda
                  </span>
                  <p className="col-card-title" style={{ marginTop: 8, fontSize: 20, lineHeight: "25px" }}>
                    {current.market_place_code}
                  </p>
                  <p className="col-card-sub">{current.tenant_name ?? "Ijarachi biriktirilmagan"}</p>
                </div>
                <StatusChip status={current.today_status} />
              </div>

              {current.total_due_tiyin > 0 ? (
                <strong className="col-card-amount" style={{ color: "#be123c" }}>
                  {formatUzs(current.total_due_tiyin, { withCurrency: false })}
                  <small> so'm qarz</small>
                </strong>
              ) : (
                <p className="col-shop-settled" style={{ marginTop: 10 }}>Qarz yo'q</p>
              )}

              <div className="col-btn-pair col-card-foot" style={{ display: "grid" }}>
                {current.total_due_tiyin > 0 ? (
                  <button type="button" className="col-btn primary" onClick={() => setSelected(current)}>
                    <Icon name="card" size={16} />
                    To'lov olish
                  </button>
                ) : null}
                <Link
                  to={`/collector/shops/${current.market_place_public_id}`}
                  className="col-btn secondary"
                  style={current.total_due_tiyin > 0 ? undefined : { gridColumn: "1 / -1" }}
                >
                  Batafsil
                  <Icon name="chevron-right" size={16} />
                </Link>
              </div>
            </section>
          ) : (
            <Callout tone="success" icon="flag" title="Marshrut yakunlandi">
              Barcha savdo joylari aylanib chiqilgan. Kunni yakunlashni unutmang.
            </Callout>
          )}

          <section aria-labelledby="route-list-title">
            <SectionHeader
              id="route-list-title"
              title="Tartib bo'yicha"
              hint={`${data.results.length} ta savdo joyi`}
            />
            {data.results.length ? (
              <ol className="col-list">
                {data.results.map((shop, index) => {
                  const state = shop.is_done ? "done" : shop.is_current ? "current" : "";
                  return (
                    <li key={shop.market_place_public_id}>
                      <Link
                        to={`/collector/shops/${shop.market_place_public_id}`}
                        className={`col-list-row ${shop.is_current ? "is-current" : ""}`}
                        aria-current={shop.is_current ? "step" : undefined}
                      >
                        <span className={`col-step ${state}`} aria-hidden="true">
                          {shop.is_done ? <Icon name="check" size={15} /> : index + 1}
                        </span>
                        <span className="col-list-main">
                          <span className="col-list-title">{shop.market_place_code}</span>
                          <span className="col-list-sub">{shop.tenant_name ?? "Bo'sh"}</span>
                          <span className="col-route-meta">
                            <StatusChip status={shop.today_status} />
                            {shop.total_due_tiyin > 0 ? (
                              <span className="col-list-amount" style={{ color: "#be123c" }}>
                                {formatUzs(shop.total_due_tiyin)}
                              </span>
                            ) : null}
                          </span>
                        </span>
                        <Icon name="chevron-right" size={18} className="col-row-arrow" />
                      </Link>
                    </li>
                  );
                })}
              </ol>
            ) : (
              <div className="col-card col-state">
                <EmptyState
                  title="Marshrut bo'sh"
                  description="Sektoringizda aylanadigan savdo joyi yo'q."
                  icon="map-pin"
                />
              </div>
            )}
          </section>
        </Stack>
      ) : null}

      <PaymentSheet
        shop={selected}
        open={selected !== null}
        onClose={() => setSelected(null)}
        onPaid={route.reload}
      />
    </Page>
  );
}

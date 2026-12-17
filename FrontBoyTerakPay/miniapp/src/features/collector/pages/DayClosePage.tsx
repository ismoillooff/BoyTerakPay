/**
 * Kunni yakunlash (67, 68-bo'limlar).
 *
 * MUHIM: bu OPERATSION tasdiq. Hech qanday to'lov, qarz yoki kassa
 * yozuvi o'zgarmaydi. Maqsad — pattachi kun oxirida qo'lida pul
 * qolganini yoki tasdiqlanmagan e'lon borligini KO'RISHI.
 */

import { Link } from "react-router-dom";

import { paths } from "@/features/collector/api";
import { collectorApi } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { Page, Stack } from "@/features/collector/components/Page";
import { CollectionHero } from "@/features/collector/components/CollectionHero";
import { Callout, DetailRow, SectionHeader } from "@/features/collector/components/ui";
import type { DayCloseSummary } from "@/features/collector/types";
import { formatDateTime } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { useAction, useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { Icon } from "@/shared/ui/icons";
import { BlockSkeleton, InlineError, RetryState } from "@/shared/ui/states";

export function DayClosePage() {
  const { sector } = useCollector();
  const summary = useResource<DayCloseSummary>(paths.dayClose(sector));
  const data = summary.data;

  const close = useAction(async () => {
    const result = await collectorApi.closeDay({}, sector);
    haptic("success");
    summary.reload();
    return result;
  });

  return (
    <Page title="Kun yakuni" subtitle="Bugungi natija va ochiq ishlar" back>
      {summary.loading && !data ? (
        <Stack gap="lg">
          <BlockSkeleton height={214} />
          <BlockSkeleton height={120} />
          <BlockSkeleton height={190} />
        </Stack>
      ) : summary.error ? (
        <RetryState
          description={summary.error.message}
          requestId={summary.error.requestId}
          code={summary.error.code}
          status={summary.error.status}
          onRetry={summary.reload}
        />
      ) : data ? (
        <Stack gap="lg">
          <CollectionHero
            summary={data.collection}
            asOf={data.as_of}
            debtRecoveredTiyin={data.debt_recovered_today_tiyin}
          />

          <section aria-labelledby="dayclose-methods-title">
            <SectionHeader id="dayclose-methods-title" title="To'lov usullari" />
            <div className="col-cta-grid">
              <div className="col-card" style={{ padding: 12 }}>
                <span className="col-list-icon mint" aria-hidden="true">
                  <Icon name="cash" size={17} />
                </span>
                <p className="col-card-sub" style={{ marginTop: 8 }}>Naqd</p>
                <p className="col-list-amount" style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}>
                  {formatUzs(data.collection.cash_tiyin)}
                </p>
              </div>
              <div className="col-card" style={{ padding: 12 }}>
                <span className="col-list-icon blue" aria-hidden="true">
                  <Icon name="qr" size={17} />
                </span>
                <p className="col-card-sub" style={{ marginTop: 8 }}>Online</p>
                <p className="col-list-amount" style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}>
                  {formatUzs(data.collection.online_tiyin)}
                </p>
              </div>
            </div>
          </section>

          <section aria-labelledby="dayclose-cash-title">
            <SectionHeader id="dayclose-cash-title" title="Naqd holati" />
            <div className="col-card">
              <dl className="col-kv">
                <DetailRow label="Bugun qabul qilindi" value={formatUzs(data.cash.received_today_tiyin)} />
                <DetailRow label="Kassaga topshirildi" value={formatUzs(data.cash.handed_over_today_tiyin)} />
                <DetailRow label="Tasdiq kutmoqda" value={`${data.pending.cash_confirmations} ta e'lon`} />
                <div className="col-kv-row is-total">
                  <dt>Qo'lda qoldi</dt>
                  <dd style={{ color: data.cash.in_hand_tiyin > 0 ? "#be123c" : "var(--col-green)" }}>
                    {formatUzs(data.cash.in_hand_tiyin)}
                  </dd>
                </div>
              </dl>
              {data.cash.in_hand_tiyin > 0 || data.pending.cash_confirmations > 0 ? (
                <div className="col-btn-pair col-card-foot" style={{ display: "grid" }}>
                  {data.cash.in_hand_tiyin > 0 ? (
                    <Link to="/collector/cashbox" className="col-btn secondary">
                      <Icon name="bank" size={16} />
                      Kassaga
                    </Link>
                  ) : null}
                  {data.pending.cash_confirmations > 0 ? (
                    <Link to="/collector/cash-confirmations" className="col-btn secondary">
                      <Icon name="check-circle" size={16} />
                      Tasdiqlar
                    </Link>
                  ) : null}
                </div>
              ) : null}
            </div>
          </section>

          {data.warnings.length ? (
            <section aria-labelledby="dayclose-warnings-title">
              <SectionHeader
                id="dayclose-warnings-title"
                title="Diqqat"
                hint="Kunni yakunlashdan oldin tekshiring"
              />
              <div className="space-y-2">
                {data.warnings.map((warning) => (
                  <Callout key={warning.code} tone="danger" title={warning.message}>
                    {warning.amount_tiyin !== undefined ? (
                      <b className="text-[15px] tabular-nums text-[#101828]">{formatUzs(warning.amount_tiyin)}</b>
                    ) : warning.count !== undefined ? (
                      <b className="text-[15px] tabular-nums text-[#101828]">{warning.count} ta</b>
                    ) : null}
                  </Callout>
                ))}
              </div>
            </section>
          ) : null}

          {close.error ? (
            <InlineError message={close.error.message} requestId={close.error.requestId} />
          ) : null}

          {data.closed ? (
            <Callout tone="success" icon="check-circle" title="Kun yakunlandi">
              {data.closed_at ? `${formatDateTime(data.closed_at)} da belgilandi. ` : ""}
              Bu belgi moliyaviy yozuvlarni o'zgartirmaydi.
            </Callout>
          ) : (
            <div className="space-y-2">
              <button
                type="button"
                className="col-btn primary"
                disabled={close.pending}
                onClick={() => void close.run()}
              >
                {close.pending ? <span className="col-btn-spinner" aria-hidden="true" /> : <Icon name="flag" size={17} />}
                Kunni yakunlash
              </button>
              <p className="col-count text-center">
                Yakunlash — operatsion belgi. To'lovlar, qarz va kassa yozuvlari o'zgarmaydi.
              </p>
            </div>
          )}
        </Stack>
      ) : null}
    </Page>
  );
}

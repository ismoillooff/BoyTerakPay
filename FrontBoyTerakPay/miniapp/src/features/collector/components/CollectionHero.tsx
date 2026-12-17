/**
 * Bugungi yig'im — bosh sahifaning YAGONA asosiy sirti.
 *
 * Sotuvchi bosh sahifasidagi `home-hero` bilan bir xil zumrad palitra va
 * 20px radius. Asosiy raqam — yig'ilgan summa; ostida reja bo'yicha
 * progress, keyin «Reja / Qoldi» juftligi. Ustunlar `minmax(0, 1fr)` —
 * 999 999 999 so'm kabi summa 320px ekranda ham ustunni kengaytirmaydi.
 */

import type { CollectionSummary } from "@/features/collector/types";
import { formatDateFull } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { Icon } from "@/shared/ui/icons";

export function CollectionHero({
  summary,
  asOf,
  debtRecoveredTiyin = 0,
}: {
  summary: CollectionSummary;
  asOf: string;
  debtRecoveredTiyin?: number;
}) {
  const rate = summary.collection_rate;
  const percent = rate !== null && rate !== undefined ? Math.min(100, Math.max(0, rate)) : 0;
  const rateLabel = rate === null || rate === undefined ? "0%" : `${rate.toFixed(0)}%`;
  const done = summary.expected_tiyin > 0 && summary.remaining_tiyin <= 0;

  return (
    <section className="col-hero-card" aria-labelledby="col-hero-title">
      <div className="col-hero-glow" aria-hidden="true" />

      <div className="col-hero-top">
        <span className="col-hero-chip" id="col-hero-title">
          <Icon name="wallet" size={13} />
          <span>Bugungi yig'im</span>
        </span>
        <span className="col-hero-date">{formatDateFull(asOf)}</span>
      </div>

      <div className="col-hero-amount-wrap">
        <strong className="col-hero-amount" data-testid="collector-collected">
          {formatUzs(summary.collected_tiyin, { withCurrency: false })}
          <small> so'm</small>
        </strong>
        <span className="col-hero-rate-sub">
          {done ? "Kunlik reja bajarildi" : "yig'ildi"}
        </span>
      </div>

      <div className="col-hero-progress">
        <div
          className="col-hero-progress-track"
          role="progressbar"
          aria-label="Kunlik reja bajarilishi"
          aria-valuenow={Math.round(percent)}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuetext={`Rejadan ${rateLabel}`}
        >
          <div className="col-hero-progress-fill" style={{ width: `${percent}%` }} />
        </div>
        <span className="col-hero-progress-pct" aria-hidden="true">{rateLabel}</span>
      </div>

      <dl className="col-hero-split">
        <div className="col-hero-split-col">
          <dt className="col-hero-split-lbl">Kunlik reja</dt>
          <dd className="col-hero-split-val">
            {formatUzs(summary.expected_tiyin, { withCurrency: false })}
            <small> so'm</small>
          </dd>
        </div>

        <div className="col-hero-split-col">
          <dt className="col-hero-split-lbl">Qoldi</dt>
          <dd className="col-hero-split-val">
            {formatUzs(summary.remaining_tiyin, { withCurrency: false })}
            <small> so'm</small>
          </dd>
        </div>
      </dl>

      {debtRecoveredTiyin > 0 ? (
        <p className="col-hero-debt-note">
          <span className="col-hero-debt-mark" aria-hidden="true">
            <Icon name="check" size={12} />
          </span>
          <span>
            Shundan <b>{formatUzs(debtRecoveredTiyin)}</b> eski qarzni yopdi
          </span>
        </p>
      ) : null}
    </section>
  );
}

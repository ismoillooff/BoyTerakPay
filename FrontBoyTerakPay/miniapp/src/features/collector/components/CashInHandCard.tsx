/**
 * Qo'limdagi naqd — ixcham moliyaviy karta.
 *
 * Holat (topshirsa bo'ladi / kassir kutilmoqda / nizo / hisobda farq)
 * rang + matn bilan; topshirish mumkin bo'lsa pastda aniq CTA ko'rinadi.
 *
 * Pattachining JAVOBGARLIGIDAGI pul.
 * Kassa bo'limiga olib boradi va topshiriq holatini aniq aks ettiradi.
 */

import { Link } from "react-router-dom";

import type { CashBalance } from "@/features/collector/types";
import { formatUzs } from "@/shared/lib/money";
import { haptic } from "@/shared/telegram/webapp";
import { Icon } from "@/shared/ui/icons";

export function CashInHandCard({ cash }: { cash: CashBalance }) {
  const pending = cash.pending_handover_tiyin > 0;
  const disputed = cash.disputed_handover_tiyin > 0;
  const canHandOver = cash.available_to_hand_over_tiyin > 0;
  const negative = cash.in_hand_tiyin < 0;

  const note = negative
    ? "Hisobda farq bor — ma'muriyat tekshiruvi zarur"
    : disputed
      ? "Nizoli topshiriq mavjud"
      : pending
        ? "Kassir tasdig'i kutilmoqda"
        : canHandOver
          ? "Kassaga topshirish mumkin"
          : "Kassa bo'limi";

  const statusTone = negative || disputed ? "danger" : pending ? "pending" : "positive";

  return (
    <Link
      to="/collector/cashbox"
      data-testid="cash-card-action"
      className={`col-cash-card ${statusTone}`}
      onClick={() => haptic("light")}
      aria-label={`Qo'limdagi naqd: ${formatUzs(cash.in_hand_tiyin)}. ${note}`}
    >
      <div className="col-cash-main">
        <div className={`col-cash-icon ${statusTone}`} aria-hidden="true">
          <Icon name="cash" size={22} />
        </div>

        <div className="col-cash-body">
          <span className="col-cash-label">Qo'limdagi naqd</span>
          <strong className={`col-cash-val ${negative ? "negative" : ""}`}>
            {formatUzs(cash.in_hand_tiyin, { withCurrency: false })}
            <small> so'm</small>
          </strong>
        </div>
      </div>

      <div className="col-cash-foot">
        <span className={`col-cash-note ${statusTone}`}>
          <span className="col-cash-dot" aria-hidden="true" />
          <span>{note}</span>
        </span>
        <span className={`col-cash-cta ${canHandOver && !negative ? "is-primary" : ""}`} aria-hidden="true">
          {canHandOver && !negative ? <span>Topshirish</span> : null}
          <Icon name="arrow-right" size={16} />
        </span>
      </div>
    </Link>
  );
}

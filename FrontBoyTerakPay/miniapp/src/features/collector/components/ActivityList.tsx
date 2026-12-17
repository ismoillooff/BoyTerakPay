/**
 * So'nggi operatsiyalar (10-bo'lim).
 *
 * Tasdiqlangan to'lovlar va kutilayotgan naqd e'lonlari ro'yxati.
 */

import { Link } from "react-router-dom";

import type { ActivityRow } from "@/features/collector/types";
import { formatTime } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { haptic } from "@/shared/telegram/webapp";
import { Icon } from "@/shared/ui/icons";
import { StatusChip } from "@/shared/ui/status";

export function ActivityList({ rows }: { rows: ActivityRow[] }) {
  return (
    <ul className="col-activity-card" aria-label="So'nggi yig'imlar ro'yxati">
      {rows.map((row) => {
        const to =
          row.kind === "PAYMENT"
            ? `/collector/collection/${row.public_id}`
            : "/collector/cash-confirmations";
        const isCash = row.method === "CASH";

        // Qator 3 qavat: [kod ··· summa] / sotuvchi / [vaqt · usul ··· holat].
        // Summa hech qachon ism ustiga chiqmaydi — kod qisqaradi, summa emas.
        return (
          <li key={`${row.kind}-${row.public_id}`}>
            <Link to={to} className="col-activity-row" onClick={() => haptic("light")}>
              <span className={`col-activity-icon ${isCash ? "cash" : "qr"}`} aria-hidden="true">
                <Icon name={isCash ? "cash" : "qr"} size={16} />
              </span>

              <span className="col-activity-info">
                <span className="col-activity-top">
                  <strong className="col-activity-code">{row.market_place_code ?? "—"}</strong>
                  <strong className="col-activity-amount">{formatUzs(row.amount_tiyin)}</strong>
                </span>
                <span className="col-activity-tenant">{row.tenant_name}</span>
                <span className="col-activity-meta">
                  <span className="col-activity-time">
                    {formatTime(row.at)} · {isCash ? "Naqd" : "Online"}
                  </span>
                  <StatusChip status={row.status} />
                </span>
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Bugungi marshrut — ixcham progress qatori.
 *
 * Marshrut pattachi uchun kunning asosiy ish rejasi.
 */

import { Link } from "react-router-dom";

import type { RouteProgress } from "@/features/collector/types";
import { haptic } from "@/shared/telegram/webapp";
import { Icon } from "@/shared/ui/icons";

export function RouteProgressCard({ route }: { route: RouteProgress }) {
  if (!route.total) return null;
  const finished = route.done >= route.total;
  const percent = Math.min(100, Math.max(0, route.percent ?? 0));

  return (
    <Link
      to="/collector/route"
      className="col-route-card"
      onClick={() => haptic("light")}
      aria-label={`Bugungi marshrut: ${route.done} ta ${route.total} tadan o'tildi`}
    >
      <div className="col-route-icon">
        <Icon name="route" size={20} />
      </div>

      <div className="col-route-info">
        <div className="col-route-header">
          <strong className="col-route-title">Bugungi marshrut</strong>
          <span className="col-route-counts">
            {route.done} / {route.total} joy · {finished ? "Tugallandi" : `${percent}%`}
          </span>
        </div>

        <div className="col-route-track" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
          <div
            className="col-route-fill"
            style={{
              width: `${percent}%`,
              background: finished ? "#059669" : "#2563eb",
            }}
          />
        </div>
      </div>

      <Icon name="chevron-right" size={18} className="col-cash-arrow" />
    </Link>
  );
}

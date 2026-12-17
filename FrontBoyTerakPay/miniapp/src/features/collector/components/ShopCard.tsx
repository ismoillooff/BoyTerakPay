/**
 * Savdo joyi kartasi (Pattachi savdo joyi kartasi).
 *
 * Karta ikki qismdan: yuqorida savdo joyi havolasi (kod, sotuvchi, qarz,
 * ogohlantirishlar), pastda alohida «To'lov olish» tugmasi — tugma
 * havola ichida emas (ichma-ich interaktiv element bo'lmasin).
 */

import { Link } from "react-router-dom";

import type { ShopRow } from "@/features/collector/types";
import { formatDate, relativeDays } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { haptic } from "@/shared/telegram/webapp";
import { Icon } from "@/shared/ui/icons";
import { Money } from "@/shared/ui/money";
import { StatusChip } from "@/shared/ui/status";

export function ShopCard({
  shop,
  onCollect,
}: {
  shop: ShopRow;
  onCollect?: (shop: ShopRow) => void;
}) {
  const vacant = shop.today_status === "VACANT";
  const settled = !vacant && shop.total_due_tiyin === 0;
  const actionable = Boolean(onCollect) && !vacant && !settled;

  const statusClass =
    shop.today_status === "PAID"
      ? "status-paid"
      : shop.today_status === "UNPAID"
        ? "status-unpaid"
        : shop.today_status === "PARTIAL"
          ? "status-partial"
          : shop.today_status === "VACANT"
            ? "status-vacant"
            : "";

  const hasPills =
    (shop.overdue_days > 1 && shop.total_due_tiyin > 0) || shop.has_waiting_cash || shop.has_open_qr;

  return (
    <article className={`col-shop-card ${statusClass}`}>
      <Link
        to={`/collector/shops/${shop.market_place_public_id}`}
        className="col-shop-link"
        onClick={() => haptic("light")}
      >
        <div className="col-shop-header">
          <div className="col-shop-code-wrap">
            <span className="col-shop-code">{shop.market_place_code}</span>
            <span className="col-shop-tenant">
              {shop.tenant_name ?? "Ijarachi biriktirilmagan"}
            </span>
          </div>

          <StatusChip status={shop.today_status} />
        </div>

        {!vacant ? (
          <div className="col-shop-body">
            <div className="col-shop-due-info">
              {settled ? (
                <span className="col-shop-settled">
                  To'liq to'langan · {formatUzs(shop.today_due_tiyin)}
                </span>
              ) : (
                <>
                  <Money
                    tiyin={shop.total_due_tiyin}
                    size="card"
                    currency
                    tone="negative"
                    className="col-shop-due-amount negative"
                  />
                  <span className="col-shop-due-sub">
                    Bugun {formatUzs(shop.today_due_tiyin, { withCurrency: false })}
                    {shop.previous_debt_tiyin > 0
                      ? ` · Eski ${formatUzs(shop.previous_debt_tiyin, { withCurrency: false })}`
                      : ""}
                  </span>
                </>
              )}
            </div>
            <Icon name="chevron-right" size={18} className="col-row-arrow" />
          </div>
        ) : null}

        {hasPills ? (
          <div className="col-shop-pills">
            {shop.overdue_days > 1 && shop.total_due_tiyin > 0 ? (
              <span className="col-shop-alert-pill danger">
                <Icon name="alert-circle" size={12} />
                <span>
                  {relativeDays(shop.overdue_days)} qarzdor
                  {shop.oldest_unpaid_date
                    ? ` · ${formatDate(shop.oldest_unpaid_date)} dan`
                    : ""}
                </span>
              </span>
            ) : null}

            {shop.has_waiting_cash ? (
              <span className="col-shop-alert-pill pending">
                <Icon name="cash" size={12} />
                <span>Sotuvchi «naqd berdim» dedi — tasdiqlash kerak</span>
              </span>
            ) : null}

            {shop.has_open_qr ? (
              <span className="col-shop-alert-pill pending">
                <Icon name="qr" size={12} />
                <span>Ochiq QR to'lov kutilmoqda</span>
              </span>
            ) : null}
          </div>
        ) : null}
      </Link>

      {actionable ? (
        <div className="col-shop-foot">
          <button
            type="button"
            onClick={() => {
              haptic("medium");
              onCollect?.(shop);
            }}
            className="col-shop-collect-btn"
            aria-label={`To'lov olish — ${shop.market_place_code}`}
          >
            <Icon name="card" size={16} />
            <span>To'lov olish</span>
          </button>
        </div>
      ) : null}
    </article>
  );
}

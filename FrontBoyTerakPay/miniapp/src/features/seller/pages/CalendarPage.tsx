/**
 * To'lov kalendari (32-bo'lim).
 *
 * Kun holati FAQAT rang bilan ko'rsatilmaydi (47-bo'lim): har bir katakda
 * belgi ham bor. Rang ko'rish buzilishi keng tarqalgan va bozorda ekran
 * quyoshda so'nadi.
 *
 * «Hisoblanmagan» kun «to'lanmagan» dan BOSHQA narsa — dam olish kuni yoki
 * shartnoma oralig'idan tashqarida. Ularni aralashtirish sotuvchini
 * asossiz qarzdor qilib ko'rsatardi.
 *
 * Yuqori darajadagi zamonaviy fintech dizayn tizimi.
 */

import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { paths } from "@/features/seller/api";
import { Page } from "@/features/seller/components/SellerShell";
import { useSeller } from "@/features/seller/SellerContext";
import type { CalendarDay, CalendarResponse } from "@/features/seller/types";
import "@/features/seller/calendar/calendar.css";
import { formatDateFull } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { Icon } from "@/shared/ui/icons";
import { Sheet } from "@/shared/ui/sheet";
import { BlockSkeleton, RetryState } from "@/shared/ui/states";
import { statusMeta } from "@/shared/ui/status";

const MONTHS = [
  "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
  "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr",
];

const WEEKDAYS = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"];

const STATUS_ICONS: Record<string, string> = {
  PAID: "✓",
  UNPAID: "!",
  PARTIAL: "½",
  EXEMPT: "–",
  NO_CHARGE: "",
};

export function SellerCalendarPage() {
  const { contract } = useSeller();
  const now = new Date();
  const currentYear = now.getFullYear();
  const currentMonth = now.getMonth() + 1;

  const [year, setYear] = useState(currentYear);
  const [month, setMonth] = useState(currentMonth);
  const [selected, setSelected] = useState<CalendarDay | null>(null);

  const path = useMemo(
    () => paths.calendar({ contract, year, month }),
    [contract, year, month],
  );
  const calendar = useResource<CalendarResponse>(path);
  const data = calendar.data;

  const shift = (delta: number) => {
    haptic("light");
    const next = new Date(year, month - 1 + delta, 1);
    setYear(next.getFullYear());
    setMonth(next.getMonth() + 1);
  };

  const jumpToCurrentMonth = () => {
    haptic("light");
    setYear(currentYear);
    setMonth(currentMonth);
  };

  const isCurrentMonthView = year === currentYear && month === currentMonth;

  // Oyning birinchi kuni haftaning qaysi kuniga to'g'ri kelishi (Du = 0).
  const offset = data
    ? (new Date(data.year, data.month - 1, 1).getDay() + 6) % 7
    : 0;

  // Hisoblangan to'lov foizi
  const paidPercent = data?.totals?.charged_tiyin
    ? Math.min(
        100,
        Math.round((data.totals.paid_tiyin / data.totals.charged_tiyin) * 100),
      )
    : 0;

  return (
    <Page
      title="To'lov kalendari"
      subtitle="Kunlik hisob va to'lov holati"
      back
      backTo="/seller/payments"
      action={
        !isCurrentMonthView ? (
          <button
            type="button"
            onClick={jumpToCurrentMonth}
            className="cal-header-today-btn"
            aria-label="Joriy oyga qaytish"
          >
            <Icon name="calendar" size={13} />
            <span>Joriy oy</span>
          </button>
        ) : null
      }
    >
      <div className="seller-calendar-theme">
        {/* 1. Month Selector Hero Card */}
        <section className="cal-month-card" aria-label="Oy tanlash">
          <svg className="cal-month-leaf cal-month-leaf--1" viewBox="0 0 32 32" fill="none" aria-hidden="true">
            <ellipse cx="12" cy="16" rx="10" ry="14" fill="rgba(255,255,255,.08)" transform="rotate(-22 12 16)" />
          </svg>
          <svg className="cal-month-leaf cal-month-leaf--2" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <ellipse cx="12" cy="12" rx="8" ry="10" fill="rgba(255,255,255,.06)" transform="rotate(18 12 12)" />
          </svg>

          <button
            type="button"
            onClick={() => shift(-1)}
            aria-label="Oldingi oy"
            className="cal-month-btn"
          >
            <Icon name="chevron-left" size={20} />
          </button>

          <div className="cal-month-center">
            <span className="cal-month-pill">
              <Icon name="calendar" size={12} />
              <span>{year}-yil</span>
            </span>
            <h2 className="cal-month-title">{MONTHS[month - 1]}</h2>
          </div>

          <button
            type="button"
            onClick={() => shift(1)}
            aria-label="Keyingi oy"
            className="cal-month-btn"
          >
            <Icon name="chevron-right" size={20} />
          </button>
        </section>

        {/* 2. Loading / Error / Content */}
        {calendar.loading && !data ? (
          <BlockSkeleton height={340} />
        ) : calendar.error ? (
          <RetryState
            description={calendar.error.message}
            requestId={calendar.error.requestId}
            code={calendar.error.code}
            status={calendar.error.status}
            onRetry={calendar.reload}
          />
        ) : data ? (
          <>
            {/* 3. Totals Summary Strip */}
            <section className="cal-totals-card" aria-label="Oylik to'lovlar sarhisobi">
              <div className="cal-totals-grid">
                <div className="cal-total-item charged">
                  <div className="cal-total-header">
                    <span className="cal-total-label">Hisoblangan</span>
                    <Icon name="receipt" size={14} style={{ color: "#064e3b" }} />
                  </div>
                  <strong className="cal-total-val">
                    {formatUzs(data.totals.charged_tiyin)}
                  </strong>
                </div>

                <div className="cal-total-item paid">
                  <div className="cal-total-header">
                    <span className="cal-total-label">To'langan</span>
                    <Icon name="check" size={14} style={{ color: "#059669" }} />
                  </div>
                  <strong className="cal-total-val">
                    {formatUzs(data.totals.paid_tiyin)}
                  </strong>
                </div>

                <div className="cal-total-item unpaid">
                  <div className="cal-total-header">
                    <span className="cal-total-label">To'lanmagan</span>
                    <Icon name="alert-circle" size={14} style={{ color: "#e11d48" }} />
                  </div>
                  <strong className="cal-total-val">
                    {formatUzs(data.totals.unpaid_tiyin)}
                  </strong>
                </div>

                <div className="cal-total-item days">
                  <div className="cal-total-header">
                    <span className="cal-total-label">Hisob kunlar</span>
                    <Icon name="calendar" size={14} style={{ color: "#2563eb" }} />
                  </div>
                  <strong className="cal-total-val">
                    {data.totals.charged_days} kun
                  </strong>
                </div>
              </div>

              {/* Progress Bar */}
              {data.totals.charged_tiyin > 0 ? (
                <div className="cal-progress-wrap">
                  <div className="cal-progress-meta">
                    <span>Oylik to'lov bajarilishi</span>
                    <span className="cal-progress-rate">{paidPercent}%</span>
                  </div>
                  <div className="cal-progress-track" role="progressbar" aria-valuenow={paidPercent} aria-valuemin={0} aria-valuemax={100}>
                    <div
                      className="cal-progress-fill"
                      style={{ width: `${paidPercent}%` }}
                    />
                  </div>
                </div>
              ) : null}
            </section>

            {/* 4. Calendar Matrix Grid */}
            <section className="cal-matrix-card" aria-label="Oy kunlari jadvali">
              <div className="cal-weekdays-row" aria-hidden="true">
                {WEEKDAYS.map((day, idx) => (
                  <span
                    key={day}
                    className={`cal-weekday ${idx >= 5 ? "weekend" : ""}`}
                  >
                    {day}
                  </span>
                ))}
              </div>

              <div className="cal-days-grid" role="grid">
                {Array.from({ length: offset }, (_, index) => (
                  <span key={`pad-${index}`} className="cal-day-pad" aria-hidden="true" />
                ))}

                {data.days.map((day) => {
                  const meta = statusMeta(day.status);
                  const number = Number(day.date.slice(-2));
                  const statusClass = day.status.toLowerCase();
                  const iconText = STATUS_ICONS[day.status] ?? "";

                  return (
                    <button
                      key={day.date}
                      type="button"
                      role="gridcell"
                      onClick={() => {
                        haptic("light");
                        setSelected(day);
                      }}
                      aria-label={`${number}-kun, ${meta.label}, ${formatUzs(day.amount_tiyin)}`}
                      className={`cal-day-cell ${statusClass} ${
                        day.is_today ? "today" : ""
                      } ${day.is_future ? "future" : ""}`}
                    >
                      <span className="cal-day-num">{number}</span>
                      {iconText ? (
                        <span className="cal-day-icon" aria-hidden="true">
                          {iconText}
                        </span>
                      ) : null}
                    </button>
                  );
                })}
              </div>
            </section>

            {/* 5. Legend Section */}
            <section className="cal-legend-card" aria-label="Belgilar sharhi">
              <h2 className="cal-legend-title">Belgilar sharhi</h2>
              <div className="cal-legend-grid">
                <div className="cal-legend-item">
                  <span className="cal-legend-indicator paid">✓</span>
                  <span>To'liq to'langan</span>
                </div>

                <div className="cal-legend-item">
                  <span className="cal-legend-indicator unpaid">!</span>
                  <span>To'lanmagan</span>
                </div>

                <div className="cal-legend-item">
                  <span className="cal-legend-indicator partial">½</span>
                  <span>Qisman to'langan</span>
                </div>

                <div className="cal-legend-item">
                  <span className="cal-legend-indicator no_charge">–</span>
                  <span>Hisoblanmagan</span>
                </div>
              </div>
            </section>
          </>
        ) : null}
      </div>

      {/* 6. Day Detail Sheet */}
      <Sheet
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected ? formatDateFull(selected.date) : ""}
      >
        {selected ? (
          <div className="cal-sheet-wrap">
            <div className="cal-sheet-top-card">
              <div className="cal-sheet-amount">
                <span className="cal-sheet-amount-lbl">Kunlik hisob</span>
                <strong className="cal-sheet-amount-val">
                  {formatUzs(selected.amount_tiyin)}
                </strong>
              </div>

              <span
                className={`cal-sheet-status-badge ${selected.status.toLowerCase()}`}
              >
                {statusMeta(selected.status).label}
              </span>
            </div>

            <div className="cal-sheet-info-box">
              <Icon name="info" size={16} className="cal-sheet-info-icon" />
              <p className="cal-sheet-info-text">
                {selected.status === "NO_CHARGE"
                  ? "Bu kun uchun ijara to'lovi hisoblanmagan (dam olish kuni yoki shartnoma muddatidan tashqarida)."
                  : selected.status === "PAID"
                    ? "Bu kun uchun to'lov to'liq amalga oshirilgan. Qarz mavjud emas."
                    : selected.status === "PARTIAL"
                      ? "Bu kun uchun to'lov qisman qilingan. Qolgan summani to'lash tavsiya etiladi."
                      : "Bu kun uchun to'lov qilinmagan. Qarzni bartaraf qilish uchun to'lovni amalga oshiring."}
              </p>
            </div>

            {selected.status === "UNPAID" || selected.status === "PARTIAL" ? (
              <Link
                to="/seller/payments"
                className="cal-sheet-pay-btn"
                onClick={() => {
                  haptic("medium");
                  setSelected(null);
                }}
              >
                <Icon name="card" size={18} />
                <span>To'lov sahifasiga o'tish</span>
              </Link>
            ) : null}
          </div>
        ) : null}
      </Sheet>
    </Page>
  );
}

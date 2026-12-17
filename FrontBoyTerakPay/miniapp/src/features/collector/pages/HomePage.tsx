/**
 * Pattachi bosh ekrani (Collector Home Page).
 *
 * Sotuvchi paneli bilan bitta dizayn tili (zumrad hero, oq kartalar,
 * 16–20px radius, yengil soya). Barcha asosiy operatsiyalar (yig'im, naqd qoldiq, QR yaratish, naqd olish,
 * qarzdorlar va marshrut) birinchi ekranda qulay va tezkor taqdim etiladi.
 */

import { useEffect } from "react";
import { Link } from "react-router-dom";

import { paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { ActivityList } from "@/features/collector/components/ActivityList";
import { CashInHandCard } from "@/features/collector/components/CashInHandCard";
import { CollectionHero } from "@/features/collector/components/CollectionHero";
import { CollectorHomeHeader } from "@/features/collector/components/CollectorHeader";
import { Page } from "@/features/collector/components/Page";
import { RouteProgressCard } from "@/features/collector/components/RouteProgressCard";
import type { Dashboard } from "@/features/collector/types";
import { useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { Icon, type IconName } from "@/shared/ui/icons";
import { BlockSkeleton, EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";

type Tone = "accent" | "success" | "danger" | "pending";

interface Metric {
  label: string;
  value: number;
  tone: Exclude<Tone, "accent">;
  icon: IconName;
  to: string;
}

interface QuickAction {
  label: string;
  hint: string;
  tone: Tone;
  icon: IconName;
  to: string;
  badge?: number;
}

export function HomePage() {
  const { me, sector, setPendingCash, setUnread } = useCollector();
  const dashboard = useResource<Dashboard>(paths.dashboard(sector));

  const data = dashboard.data;

  useEffect(() => {
    if (data) setPendingCash(data.pending.cash_confirmations);
  }, [data, setPendingCash]);

  useEffect(() => {
    if (me) setUnread(me.unread_notifications);
  }, [me, setUnread]);

  const metrics: Metric[] = data
    ? [
        { label: "To'ladi", value: data.shops.paid_today, tone: "success", icon: "check-circle", to: "/collector/shops?status=paid" },
        { label: "Qarzdor", value: data.shops.unpaid_today, tone: "danger", icon: "alert-circle", to: "/collector/shops?status=debtor" },
        { label: "Kutilmoqda", value: data.pending.cash_confirmations, tone: "pending", icon: "clock", to: "/collector/cash-confirmations" },
      ]
    : [];

  const quickActions: QuickAction[] = data
    ? [
        { label: "QR yaratish", hint: "Onlayn to'lov", tone: "accent", icon: "qr", to: "/collector/shops?intent=qr" },
        { label: "Naqd olish", hint: "Qo'lda qabul", tone: "success", icon: "cash", to: "/collector/shops?intent=cash" },
        { label: "Qarzdorlar", hint: "Qarz ro'yxati", tone: "danger", icon: "alert-circle", to: "/collector/debtors", badge: data.debt.debtor_count },
        { label: "Tasdiqlar", hint: "Naqd e'lonlari", tone: "pending", icon: "check-circle", to: "/collector/cash-confirmations", badge: data.pending.cash_confirmations },
      ]
    : [];

  return (
    <Page title="Bosh sahifa" header={<CollectorHomeHeader />}>
      <div className="collector-theme">
        {dashboard.loading && !data ? (
          <div className="space-y-3">
            <BlockSkeleton height={214} />
            <div className="grid grid-cols-3 gap-2">
              <BlockSkeleton height={84} />
              <BlockSkeleton height={84} />
              <BlockSkeleton height={84} />
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <BlockSkeleton height={76} />
              <BlockSkeleton height={76} />
              <BlockSkeleton height={76} />
              <BlockSkeleton height={76} />
            </div>
            <BlockSkeleton height={84} />
            <ListSkeleton rows={2} />
          </div>
        ) : dashboard.error ? (
          <RetryState
            description={dashboard.error.message}
            requestId={dashboard.error.requestId}
            code={dashboard.error.code}
            status={dashboard.error.status}
            onRetry={dashboard.reload}
          />
        ) : data ? (
          <>
            {/* 1. Main Collection Hero Card */}
            <CollectionHero
              summary={data.collection}
              asOf={data.as_of}
              debtRecoveredTiyin={data.debt_recovered_today_tiyin}
            />

            {/* 2. Holat kartalari: To'ladi / Qarzdor / Kutilmoqda */}
            <div className="col-metrics-strip" role="group" aria-label="Do'konlar holati">
              {metrics.map((metric) => (
                <Link
                  key={metric.label}
                  to={metric.to}
                  className={`col-metric-btn ${metric.tone}`}
                  aria-label={`${metric.label}: ${metric.value}`}
                  onClick={() => haptic("light")}
                >
                  <span className="col-metric-icon" aria-hidden="true">
                    <Icon name={metric.icon} size={16} />
                  </span>
                  <strong className="col-metric-val">{metric.value}</strong>
                  <span className="col-metric-lbl">{metric.label}</span>
                </Link>
              ))}
            </div>

            {/* 3. Tezkor amallar 2x2 */}
            <section aria-labelledby="col-quick-heading">
              <h2 id="col-quick-heading" className="col-section-title col-section-title--solo">
                Tezkor amallar
              </h2>
              <div className="col-quick-grid">
                {quickActions.map((action) => (
                  <Link
                    key={action.label}
                    to={action.to}
                    className={`col-quick-btn ${action.tone}`}
                    aria-label={
                      action.badge
                        ? `${action.label} — ${action.hint}, ${action.badge} ta`
                        : `${action.label} — ${action.hint}`
                    }
                    onClick={() => haptic("light")}
                  >
                    <span className="col-quick-icon" aria-hidden="true">
                      <Icon name={action.icon} size={22} />
                    </span>
                    <span className="col-quick-info">
                      <strong className="col-quick-label">{action.label}</strong>
                      <span className="col-quick-hint">{action.hint}</span>
                    </span>
                    {action.badge ? (
                      <span className="col-quick-badge" aria-hidden="true">
                        {action.badge > 99 ? "99+" : action.badge}
                      </span>
                    ) : null}
                  </Link>
                ))}
              </div>
            </section>

            {/* 4. Cash in Hand & Route Progress */}
            <CashInHandCard cash={data.cash} />
            <RouteProgressCard route={data.route} />

            {/* 5. Recent Collections Section */}
            <section aria-labelledby="recent-activity-heading">
              <div className="col-section-header">
                <h2 id="recent-activity-heading" className="col-section-title">
                  So'nggi yig'imlar
                </h2>
                <Link
                  to="/collector/collection/history"
                  className="col-section-action"
                  onClick={() => haptic("light")}
                >
                  Barchasi
                </Link>
              </div>

              {data.recent.length ? (
                <ActivityList rows={data.recent} />
              ) : (
                <div className="col-card col-state">
                  <EmptyState
                    title="Bugun operatsiya yo'q"
                    description="Birinchi to'lov qabul qilinganidan so'ng bu yerda ko'rinadi."
                    icon="receipt"
                  />
                </div>
              )}
            </section>

            {/* 6. Day Close Action */}
            <Link
              to="/collector/day-close"
              className="col-day-close-btn"
              onClick={() => haptic("light")}
            >
              <div className="col-day-close-icon">
                <Icon name="flag" size={18} />
              </div>
              <span className="col-day-close-text">Kunni yakunlash</span>
              <Icon name="chevron-right" size={18} className="col-row-arrow" />
            </Link>
          </>
        ) : null}
      </div>
    </Page>
  );
}

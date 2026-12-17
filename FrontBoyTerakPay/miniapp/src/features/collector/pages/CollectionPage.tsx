/**
 * Yig'im bo'limi — COLLECTION HUB (17, 28-bo'limlar).
 *
 * Bu shunchaki tranzaksiyalar ro'yxati EMAS. Pattachi kun davomida shu
 * ekranga qaytadi, shuning uchun bu yerda:
 *   1) bugungi holat,
 *   2) ikkita asosiy amal (QR va naqd),
 *   3) yig'im bilan bog'liq BARCHA bo'limlarga ko'rinadigan menyu.
 *
 * Menyu ataylab ro'yxat ko'rinishida: har bir bo'lim nomi bilan va, kerak
 * bo'lsa, kutayotgan ishlar soni bilan ko'rinadi — foydalanuvchi URL
 * bilishi shart emas (53-bo'lim).
 */

import { Link } from "react-router-dom";

import { paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { ActivityList } from "@/features/collector/components/ActivityList";
import { CollectionHero } from "@/features/collector/components/CollectionHero";
import { Page, Stack } from "@/features/collector/components/Page";
import { SectionHeader } from "@/features/collector/components/ui";
import type { Dashboard } from "@/features/collector/types";
import { useResource } from "@/shared/lib/useResource";
import { BlockSkeleton, EmptyState, RetryState } from "@/shared/ui/states";
import { Icon, type IconName } from "@/shared/ui/icons";

export function CollectionPage() {
  const { sector } = useCollector();
  const dashboard = useResource<Dashboard>(paths.dashboard(sector));
  const data = dashboard.data;

  const menu: {
    to: string;
    label: string;
    hint: string;
    icon: IconName;
    tone: "mint" | "blue" | "red" | "amber" | "gray";
    badge?: number;
  }[] = data
    ? [
        { to: "/collector/debtors", label: "Qarzdorlar", hint: `${data.debt.debtor_count} ta savdo joyi`, icon: "alert-circle", tone: "red", badge: data.debt.debtor_count },
        {
          to: "/collector/cash-confirmations",
          label: "Naqd tasdiqlar",
          hint: data.pending.cash_confirmations ? "Tasdiq kutilmoqda" : "Hammasi tasdiqlangan",
          icon: "check-circle",
          tone: "amber",
          badge: data.pending.cash_confirmations,
        },
        { to: "/collector/route", label: "Yig'im marshruti", hint: `${data.route.done} / ${data.route.total} joy`, icon: "map-pin", tone: "blue" },
        { to: "/collector/collection/history", label: "Yig'im tarixi", hint: "Bugun · hafta · oy", icon: "receipt", tone: "gray" },
        { to: "/collector/cashbox", label: "Kassaga topshirish", hint: "Qo'lingizdagi naqd", icon: "bank", tone: "mint" },
      ]
    : [];

  return (
    <Page title="Yig'im" subtitle="Bugungi to'lovlar va yig'im bo'limlari">
      {dashboard.loading && !data ? (
        <Stack gap="lg">
          <BlockSkeleton height={214} />
          <div className="grid grid-cols-2 gap-2">
            <BlockSkeleton height={64} />
            <BlockSkeleton height={64} />
          </div>
          <BlockSkeleton height={300} />
        </Stack>
      ) : dashboard.error ? (
        <RetryState
          description={dashboard.error.message}
          requestId={dashboard.error.requestId}
          code={dashboard.error.code}
          status={dashboard.error.status}
          onRetry={dashboard.reload}
        />
      ) : data ? (
        <Stack gap="lg">
          <CollectionHero
            summary={data.collection}
            asOf={data.as_of}
            debtRecoveredTiyin={data.debt_recovered_today_tiyin}
          />

          {/*
            Ikkita asosiy amal — eng katta va eng oson bosiladigan.
            QR to'q aksent (birlamchi), naqd — ikkilamchi: bir ekranda
            ikkita teng «birlamchi» tugma bo'lishi mumkin emas.
          */}
          <div className="col-cta-grid" role="group" aria-label="To'lov qabul qilish">
            <Link to="/collector/shops?intent=qr" className="col-cta primary">
              <span className="col-cta-icon" aria-hidden="true">
                <Icon name="qr" size={20} />
              </span>
              <span className="col-cta-text">
                <strong>QR orqali</strong>
                <span>Onlayn to'lov</span>
              </span>
            </Link>
            <Link to="/collector/shops?intent=cash" className="col-cta">
              <span className="col-cta-icon" aria-hidden="true">
                <Icon name="cash" size={20} />
              </span>
              <span className="col-cta-text">
                <strong>Naqd orqali</strong>
                <span>Qo'lda qabul</span>
              </span>
            </Link>
          </div>

          <section aria-labelledby="collection-sections-title">
            <SectionHeader id="collection-sections-title" title="Bo'limlar" />
            <ul className="col-list">
              {menu.map((item) => (
                <li key={item.to}>
                  <Link
                    to={item.to}
                    className="col-list-row"
                    aria-label={item.badge ? `${item.label}, ${item.badge} ta` : item.label}
                  >
                    <span className={`col-list-icon ${item.tone}`} aria-hidden="true">
                      <Icon name={item.icon} size={18} />
                    </span>
                    <span className="col-list-main">
                      <span className="col-list-title">{item.label}</span>
                      <span className="col-list-sub">{item.hint}</span>
                    </span>
                    {item.badge ? (
                      <span className={`col-list-badge ${item.tone === "amber" ? "amber" : ""}`} aria-hidden="true">
                        {item.badge > 99 ? "99+" : item.badge}
                      </span>
                    ) : null}
                    <Icon name="chevron-right" size={18} className="col-row-arrow" />
                  </Link>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="collection-recent-title">
            <SectionHeader
              id="collection-recent-title"
              title="So'nggi operatsiyalar"
              action={
                <Link to="/collector/collection/history" className="col-section-action">
                  Barchasi
                </Link>
              }
            />
            {data.recent.length ? (
              <ActivityList rows={data.recent} />
            ) : (
              <div className="col-card col-state">
                <EmptyState
                  title="Hali yig'im yo'q"
                  description="Qabul qilingan to'lovlar shu yerda ko'rinadi."
                  icon="receipt"
                />
              </div>
            )}
          </section>
        </Stack>
      ) : null}
    </Page>
  );
}

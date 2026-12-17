/**
 * Savdo joyim — Sotuvchining bozordagi savdo joyi va shartnoma ma'lumotlari.
 *
 * To'liq qayta qurilgan mobil interfeys:
 * - Yangi Boyterak yashil dizayn tizimi (Home va To'lovlar bilan bir xil uslub)
 * - 28 ta taqdim etilgan illustratsiya va grafikalarni integratsiya qilish
 * - Qatlamli bozor manzarasi (Marketplace Place Hero)
 * - 2x2 shartnoma va joy holati ko'rinishi
 * - Pattachi kontakt kartasi va to'g'ridan-to'g'ri qo'ng'iroq qilish tugmasi
 * - Kunlik tarif va uning tarixi
 * - Haqiqiy API ma'lumotlari (soxtalashtirilmagan)
 */

import { useMemo } from "react";

// Vizual assetlar importi
import alertCircleImg from "@/assets/seller/joyim/alert_circle.webp";
import calendarIconImg from "@/assets/seller/joyim/calendar_icon.webp";
import cardBgImg from "@/assets/seller/joyim/card_background.webp";
import checkCircleImg from "@/assets/seller/joyim/check_circle.webp";
import clockIconImg from "@/assets/seller/joyim/clock_icon.webp";
import documentCheckImg from "@/assets/seller/joyim/document_check.webp";
import historyCalendarImg from "@/assets/seller/joyim/history_calendar.webp";
import infoIconImg from "@/assets/seller/joyim/info_icon.webp";
import joyimHeroSceneImg from "@/assets/seller/joyim/joyim_hero_scene.webp";
import leafShadowImg from "@/assets/seller/joyim/leaf_shadow.webp";
import leavesFloatingImg from "@/assets/seller/joyim/leaves_floating.webp";
import leavesLeftImg from "@/assets/seller/joyim/leaves_left.webp";
import leavesRightImg from "@/assets/seller/joyim/leaves_right.webp";
import listDocumentImg from "@/assets/seller/joyim/list_document.webp";
import locationPinImg from "@/assets/seller/joyim/location_pin.webp";
import mapMarkerImg from "@/assets/seller/joyim/map_marker.webp";
import marketGateBgImg from "@/assets/seller/joyim/market_gate_background.webp";
import phoneIconImg from "@/assets/seller/joyim/phone_icon.webp";
import plantDecoImg from "@/assets/seller/joyim/plant_deco.webp";
import shopStallMainImg from "@/assets/seller/joyim/shop_stall_main.webp";
import skyBgImg from "@/assets/seller/joyim/sky_background.webp";
import statusActiveImg from "@/assets/seller/joyim/status_active.webp";
import statusPendingImg from "@/assets/seller/joyim/status_pending.webp";
import statusPreviousImg from "@/assets/seller/joyim/status_previous.webp";
import statusWarningImg from "@/assets/seller/joyim/status_warning.webp";
import storeIconImg from "@/assets/seller/joyim/store_icon.webp";
import tariffCoinsImg from "@/assets/seller/joyim/tariff_coins.webp";
import userAvatarImg from "@/assets/seller/joyim/user_avatar.webp";
import walletIconImg from "@/assets/seller/joyim/wallet_icon.webp";

/** Barcha taqdim etilgan va integratsiya qilingan Joyim assetlari xaritasi */
export const JOYIM_ASSETS = {
  alertCircle: alertCircleImg,
  calendarIcon: calendarIconImg,
  cardBg: cardBgImg,
  checkCircle: checkCircleImg,
  clockIcon: clockIconImg,
  documentCheck: documentCheckImg,
  historyCalendar: historyCalendarImg,
  infoIcon: infoIconImg,
  joyimHeroScene: joyimHeroSceneImg,
  leafShadow: leafShadowImg,
  leavesFloating: leavesFloatingImg,
  leavesLeft: leavesLeftImg,
  leavesRight: leavesRightImg,
  listDocument: listDocumentImg,
  locationPin: locationPinImg,
  mapMarker: mapMarkerImg,
  marketGateBg: marketGateBgImg,
  phoneIcon: phoneIconImg,
  plantDeco: plantDecoImg,
  shopStallMain: shopStallMainImg,
  skyBg: skyBgImg,
  statusActive: statusActiveImg,
  statusPending: statusPendingImg,
  statusPrevious: statusPreviousImg,
  statusWarning: statusWarningImg,
  storeIcon: storeIconImg,
  tariffCoins: tariffCoinsImg,
  userAvatar: userAvatarImg,
  walletIcon: walletIconImg,
};

import { paths } from "@/features/seller/api";
import type { RateHistoryRow } from "@/features/seller/api";
import { SellerBrandHeader } from "@/features/seller/components/SellerBrandHeader";
import { Page } from "@/features/seller/components/SellerShell";
import { ShopSwitcher } from "@/features/seller/components/ShopSwitcher";
import "@/features/seller/home/tokens.css";
import { useSeller } from "@/features/seller/SellerContext";
import "@/features/seller/shop/joyim.css";
import type { SellerShop } from "@/features/seller/types";
import { formatDate, formatDateFull } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { BlockSkeleton, EmptyState, RetryState } from "@/shared/ui/states";

type ShopResponse = SellerShop & { rate_history: RateHistoryRow[] };

function contractStatusLabel(status: string): string {
  return { ACTIVE: "Amalda", ENDED: "Tugagan", CANCELLED: "Bekor qilingan" }[status] ?? status;
}

function placeStatusLabel(status: string): string {
  return { AVAILABLE: "Bo'sh", OCCUPIED: "Band", CLOSED: "Yopilgan" }[status] ?? status;
}

/* =====================================================================
   PAGE INTRO — Sarlavha va yumaloq faol holat nishoni
   ===================================================================== */
function PageIntro({
  contractStatus,
  hasShop,
}: {
  contractStatus?: string;
  hasShop: boolean;
}) {
  const isActive = contractStatus === "ACTIVE";
  const isEnded = contractStatus === "ENDED" || contractStatus === "CANCELLED";

  return (
    <div className="joyim-intro">
      <div className="joyim-intro-copy">
        <h1 className="joyim-intro-title">Savdo joyim</h1>
        <p className="joyim-intro-subtitle">Savdo joyingiz haqidagi ma’lumotlar</p>
      </div>

      {hasShop ? (
        <div
          className={`joyim-status-chip ${
            isActive ? "active" : isEnded ? "ended" : "warning"
          }`}
        >
          <img src={storeIconImg} alt="" className="joyim-status-chip-icon" aria-hidden="true" />
          <span className="joyim-status-chip-text">
            {isActive ? "Faol savdo joyi" : contractStatusLabel(contractStatus ?? "")}
          </span>
          <span className={`joyim-status-dot ${isActive ? "pulse" : ""}`} />
        </div>
      ) : null}
    </div>
  );
}

/* =====================================================================
   PLACE HERO — Birlashgan bozor manzarasi bilan asosiy vitrina
   ===================================================================== */
function PlaceHero({ data }: { data: SellerShop }) {
  return (
    <div className="joyim-hero" role="region" aria-label="Savdo joyi vitrinasi">
      {/* DOM matn va ma'lumotlar qatlami (chap ustun) */}
      <div className="joyim-hero-body">
        <div className="joyim-hero-top">
          <span className="joyim-hero-badge">SAVDO JOYI</span>
          <h2 className="joyim-hero-code" title={data.market_place_code}>
            {data.market_place_code}
          </h2>
          <div className="joyim-hero-location">
            <span>
              {data.sector_name} · {data.market_name}
            </span>
          </div>
        </div>

        {/* Kunlik ijara oq kartasi */}
        <div className="joyim-rent-surface">
          <img src={walletIconImg} alt="" className="joyim-rent-wallet" aria-hidden="true" />
          <div className="joyim-rent-info">
            <span className="joyim-rent-label">Kunlik ijara</span>
            <strong className="joyim-rent-amount">
              {formatUzs(data.daily_rate_tiyin, { withCurrency: true })}
            </strong>
          </div>
        </div>
      </div>

      {/* O'ng tarafdagi birlashgan bozor manzarasi (media_1789543353849.png bilan 1:1) */}
      <div className="joyim-hero-scene" aria-hidden="true">
        <img
          src={joyimHeroSceneImg}
          alt=""
          className="joyim-scene-composite"
        />
      </div>
    </div>
  );
}

/* =====================================================================
   LOCATION CARD — Sektor va joylashuv konteksti
   ===================================================================== */
function LocationCard({ data }: { data: SellerShop }) {
  return (
    <div className="joyim-location-card">
      <img src={mapMarkerImg} alt="" className="joyim-location-marker" aria-hidden="true" />
      <div className="joyim-location-copy">
        <span className="joyim-location-heading">Bozor va sektor</span>
        <span className="joyim-location-detail">
          {data.market_name}, {data.sector_name}
        </span>
      </div>
      <span className="joyim-location-badge">
        Sektor: {data.sector_code}
      </span>
    </div>
  );
}

/* =====================================================================
   CONTRACT OVERVIEW — 2x2 shartnoma va joy holati to'plami
   ===================================================================== */
function ContractOverview({ data }: { data: SellerShop }) {
  const isActive = data.contract_status === "ACTIVE";
  const isEnded = data.contract_status === "ENDED" || data.contract_status === "CANCELLED";

  return (
    <section className="joyim-section" aria-labelledby="contract-overview-heading">
      <div className="joyim-section-header">
        <h3 id="contract-overview-heading" className="joyim-section-title">
          Joy holati va shartnoma
        </h3>
      </div>

      <div className="joyim-contract-wrap">
        <img src={cardBgImg} alt="" className="joyim-card-bg-art" aria-hidden="true" />

        <div className="joyim-contract-grid">
          {/* Katak 1: Shartnoma holati */}
          <div className="joyim-cell">
            <div className="joyim-cell-top">
              <img src={documentCheckImg} alt="" className="joyim-cell-icon" aria-hidden="true" />
              <span className="joyim-cell-badge">
                {isActive ? (
                  <img src={checkCircleImg} alt="Tasdiqlangan" className="joyim-status-icon-mini" />
                ) : (
                  <img src={alertCircleImg} alt="Ogohlantirish" className="joyim-status-icon-mini" />
                )}
              </span>
            </div>
            <span className="joyim-cell-label">Holati</span>
            <strong className="joyim-cell-value">
              {contractStatusLabel(data.contract_status)}
            </strong>
            <span className="joyim-cell-desc">
              {isActive
                ? "Savdo qilish mumkin"
                : isEnded
                ? "Shartnoma yakunlangan"
                : "Holati tekshirilmoqda"}
            </span>
          </div>

          {/* Katak 2: Boshlangan sana */}
          <div className="joyim-cell">
            <div className="joyim-cell-top">
              <img src={calendarIconImg} alt="" className="joyim-cell-icon" aria-hidden="true" />
            </div>
            <span className="joyim-cell-label">Boshlangan sana</span>
            <strong className="joyim-cell-value">
              {formatDateFull(data.start_date)}
            </strong>
            <span className="joyim-cell-desc">Shartnoma tuzilgan</span>
          </div>

          {/* Katak 3: Tugash sanasi */}
          <div className="joyim-cell">
            <div className="joyim-cell-top">
              <img src={clockIconImg} alt="" className="joyim-cell-icon" aria-hidden="true" />
            </div>
            <span className="joyim-cell-label">Tugash sanasi</span>
            <strong className="joyim-cell-value">
              {data.end_date ? formatDateFull(data.end_date) : "Muddatsiz"}
            </strong>
            <span className="joyim-cell-desc">
              {data.end_date ? "Muddati belgilangan" : "Doimiy amal qiladi"}
            </span>
          </div>

          {/* Katak 4: Joy holati */}
          <div className="joyim-cell">
            <div className="joyim-cell-top">
              <img src={storeIconImg} alt="" className="joyim-cell-icon" aria-hidden="true" />
            </div>
            <span className="joyim-cell-label">Joy holati</span>
            <strong className="joyim-cell-value">
              {placeStatusLabel(data.market_place_status)}
            </strong>
            <span className="joyim-cell-desc">
              {data.market_place_status === "OCCUPIED"
                ? "Sizga biriktirilgan"
                : "Joy holati"}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}

/* =====================================================================
   PATTACHI SECTION — Mas'ul xodim bilan tezkor bog'lanish
   ===================================================================== */
function PattachiCard({ collector }: { collector: SellerShop["collector"] }) {
  if (!collector) {
    return (
      <section className="joyim-section" aria-labelledby="pattachi-heading">
        <h3 id="pattachi-heading" className="joyim-section-title">
          Pattachi ma’lumotlari
        </h3>
        <div className="joyim-collector-card">
          <img src={userAvatarImg} alt="" className="joyim-collector-avatar" aria-hidden="true" />
          <div className="joyim-collector-info">
            <p className="joyim-collector-name">Pattachi biriktirilmagan</p>
            <p className="joyim-collector-hint">
              Ushbu sektor uchun pattachi ma'lumoti tez orada yangilanadi.
            </p>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="joyim-section" aria-labelledby="pattachi-heading">
      <h3 id="pattachi-heading" className="joyim-section-title">
        Pattachi ma’lumotlari
      </h3>

      <div className="joyim-collector-card">
        <img src={userAvatarImg} alt="" className="joyim-collector-avatar" aria-hidden="true" />
        <div className="joyim-collector-info">
          <p className="joyim-collector-name">{collector.full_name}</p>
          <a
            href={`tel:${collector.phone}`}
            className="joyim-collector-phone"
            onClick={() => haptic("light")}
          >
            {collector.phone}
          </a>
          <p className="joyim-collector-hint">
            Naqd to‘lovni shu pattachiga topshirasiz.
          </p>
        </div>

        <a
          href={`tel:${collector.phone}`}
          className="joyim-call-btn"
          aria-label={`Pattachiga qo'ng'iroq qilish: ${collector.full_name}`}
          onClick={() => haptic("medium")}
        >
          <img src={phoneIconImg} alt="" className="joyim-call-icon" aria-hidden="true" />
        </a>
      </div>
    </section>
  );
}

/* =====================================================================
   TARIFF SECTION & EXPLANATION — Joriy tarif va tushuntirish
   ===================================================================== */
function TariffSection({ data }: { data: SellerShop }) {
  return (
    <section className="joyim-section" aria-labelledby="tariff-heading">
      <h3 id="tariff-heading" className="joyim-section-title">
        Tarif ma’lumotlari
      </h3>

      <div className="joyim-tariff-card">
        <div className="joyim-tariff-top">
          <div className="joyim-tariff-main">
            <img src={tariffCoinsImg} alt="" className="joyim-tariff-coins" aria-hidden="true" />
            <div className="joyim-tariff-copy">
              <span className="joyim-tariff-label">Kunlik ijara tarifi</span>
              <strong className="joyim-tariff-value">
                {formatUzs(data.daily_rate_tiyin, { withCurrency: true })}
              </strong>
            </div>
          </div>

          <div className="joyim-tariff-doc-badge">
            <img src={listDocumentImg} alt="" className="joyim-list-doc-icon" aria-hidden="true" />
            <span>ID: {data.contract_public_id.slice(0, 8)}</span>
          </div>
        </div>

        <div className="joyim-tariff-explanation">
          <img src={infoIconImg} alt="" className="joyim-info-icon" aria-hidden="true" />
          <p className="joyim-explanation-text">
            Kunlik ijara tarifi bozor ma'muriyati qaroriga binoan tasdiqlanadi va savdo joyi toifasiga qarab belgilanadi.
          </p>
        </div>
      </div>
    </section>
  );
}

/* =====================================================================
   TARIFF HISTORY — O'zgarishlar tarixi va holat nishonlari
   ===================================================================== */
function TariffHistory({ history }: { history: RateHistoryRow[] }) {
  const sorted = useMemo(() => {
    return [...history].sort(
      (a, b) => new Date(b.valid_from).getTime() - new Date(a.valid_from).getTime()
    );
  }, [history]);

  return (
    <section className="joyim-section" aria-labelledby="history-heading">
      <div className="joyim-section-header">
        <div className="flex items-center gap-2">
          <img src={historyCalendarImg} alt="" className="joyim-history-heading-icon" aria-hidden="true" />
          <h3 id="history-heading" className="joyim-section-title">
            Tarif tarixi
          </h3>
        </div>
      </div>

      <div className="joyim-history-card">
        {sorted.length === 0 ? (
          <div className="joyim-empty-history">
            Tarif o‘zgarishlari tarixi mavjud emas.
          </div>
        ) : (
          <ul className="joyim-history-list">
            {sorted.map((rate) => {
              const isCurrent = rate.is_current;
              const isFuture =
                !isCurrent && new Date(rate.valid_from).getTime() > Date.now();
              const isAdjustment =
                !isCurrent &&
                Boolean(rate.reason && /oshir|kamayt|jarima|qayta/i.test(rate.reason));

              let statusImg = statusPreviousImg;
              let chipClass = "previous";
              let chipLabel = "Oldingi";

              if (isCurrent) {
                statusImg = statusActiveImg;
                chipClass = "current";
                chipLabel = "Joriy";
              } else if (isFuture) {
                statusImg = statusPendingImg;
                chipClass = "pending";
                chipLabel = "Kutilmoqda";
              } else if (isAdjustment) {
                statusImg = statusWarningImg;
                chipClass = "warning";
                chipLabel = "O‘zgarish";
              }

              return (
                <li key={`${rate.valid_from}-${rate.amount_tiyin}`} className="joyim-history-item">
                  <div className="joyim-history-left">
                    <img
                      src={statusImg}
                      alt={chipLabel}
                      className="joyim-rate-status-img"
                    />
                    <div className="joyim-rate-meta">
                      <span className="joyim-rate-dates">
                        {formatDate(rate.valid_from)} —{" "}
                        {rate.valid_to ? formatDate(rate.valid_to) : "hozirgacha"}
                      </span>
                      {rate.reason ? (
                        <span className="joyim-rate-reason" title={rate.reason}>
                          {rate.reason}
                        </span>
                      ) : null}
                    </div>
                  </div>

                  <div className="joyim-history-right">
                    <span className="joyim-rate-amount">
                      {formatUzs(rate.amount_tiyin, { withCurrency: true })}
                    </span>
                    <span className={`joyim-rate-chip ${chipClass}`}>{chipLabel}</span>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}

/* =====================================================================
   SELLER SHOP PAGE — Asosiy konteyner
   ===================================================================== */
export function SellerShopPage() {
  const { contract, shops } = useSeller();
  const shop = useResource<ShopResponse>(contract ? paths.shop(contract) : null);
  const data = shop.data;

  if (!contract) {
    return (
      <Page
        title="Savdo joyim"
        header={<SellerBrandHeader />}
      >
        <div className="seller-joyim-theme">
          <PageIntro hasShop={false} />
          <EmptyState
            title="Savdo joyi yo'q"
            description="Faol shartnomangiz topilmadi. Bozor ma'muriyatiga murojaat qiling."
            icon="store"
          />
        </div>
      </Page>
    );
  }

  return (
    <Page
      title="Savdo joyim"
      header={<SellerBrandHeader />}
    >
      <div className="seller-joyim-theme">
        {/* Sarlavha va kirish */}
        <PageIntro contractStatus={data?.contract_status} hasShop={Boolean(data)} />

        {/* Bir nechta do'kon bo'lsa almashtirgich */}
        {shops.length > 1 ? (
          <div className="flex justify-end -mt-1">
            <ShopSwitcher />
          </div>
        ) : null}

        {/* Yuklanish holati */}
        {shop.loading && !data ? (
          <div className="space-y-4">
            <BlockSkeleton height={280} />
            <BlockSkeleton height={56} />
            <BlockSkeleton height={180} />
            <BlockSkeleton height={96} />
            <BlockSkeleton height={140} />
          </div>
        ) : shop.error ? (
          /* Xato holati */
          <RetryState
            description={shop.error.message}
            requestId={shop.error.requestId}
            code={shop.error.code}
            status={shop.error.status}
            onRetry={shop.reload}
          />
        ) : data ? (
          /* Asosiy kontent */
          <>
            {/* 1. Asosiy bozor vitrinasi */}
            <PlaceHero data={data} />

            {/* 2. Sektor va joylashuv konteksti */}
            <LocationCard data={data} />

            {/* 3. 2x2 Shartnoma va joy holati to'plami */}
            <ContractOverview data={data} />

            {/* 4. Pattachi kontakt kartasi */}
            <PattachiCard collector={data.collector} />

            {/* 5. Tarif ma'lumotlari va tushuntirish */}
            <TariffSection data={data} />

            {/* 6. Tarif tarixi */}
            <TariffHistory history={data.rate_history ?? []} />
          </>
        ) : null}
      </div>
    </Page>
  );
}

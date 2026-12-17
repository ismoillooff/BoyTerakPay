/**
 * Savdo joyi kartasi (13-bo'lim).
 *
 * Pattachiga kerak bo'ladigan hamma narsa bir ekranda: kim, qancha qarz,
 * qaysi kunlar to'lanmagan, oxirgi to'lovlar va tez amallar.
 */

import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";

import { collectorApi, paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { IssueSheet } from "@/features/collector/components/IssueSheet";
import { Page, Stack } from "@/features/collector/components/Page";
import { PaymentSheet } from "@/features/collector/components/PaymentSheet";
import { SectionHeader } from "@/features/collector/components/ui";
import type { ShopDetail, ShopRow } from "@/features/collector/types";
import { formatDate, formatDateTime, relativeDays } from "@/shared/lib/format";
import { useAction, useResource } from "@/shared/lib/useResource";
import { formatUzs } from "@/shared/lib/money";
import { Icon } from "@/shared/ui/icons";
import { Sheet } from "@/shared/ui/sheet";
import { BlockSkeleton, InlineError, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

const VISIT_RESULTS = [
  { value: "SELLER_ABSENT", label: "Sotuvchi yo'q" },
  { value: "SHOP_CLOSED", label: "Savdo joyi yopiq" },
  { value: "REFUSED_TO_PAY", label: "To'lashdan bosh tortdi" },
  { value: "SKIPPED", label: "Keyinroq kelaman" },
];

export function ShopDetailPage() {
  const { publicId = "" } = useParams();
  const { sector } = useCollector();
  const detail = useResource<ShopDetail>(paths.shop(publicId, sector));

  const [payMethod, setPayMethod] = useState<"qr" | "cash" | null>(null);
  const [paying, setPaying] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [markingVisit, setMarkingVisit] = useState(false);

  const data = detail.data;

  /**
   * To'lov oynasi `ShopRow` shaklini kutadi. Ikkala ekran bir xil
   * komponentdan foydalanadi — to'lov mantiqi ikki joyda takrorlanmasin.
   */
  const shopRow = useMemo<ShopRow | null>(() => {
    if (!data || !data.has_contract || !data.money) return null;
    return {
      market_place_public_id: data.market_place_public_id,
      market_place_code: data.market_place_code,
      collection_order: data.collection_order,
      sector_code: data.sector_code,
      sector_name: data.sector_name,
      market_name: data.market_name,
      contract_public_id: data.contract_public_id ?? null,
      tenant_name: data.tenant?.name ?? null,
      tenant_phone: data.tenant?.phone ?? null,
      daily_rate_tiyin: data.daily_rate_tiyin ?? 0,
      today_amount_tiyin: data.money.today_amount_tiyin,
      today_due_tiyin: data.money.today_due_tiyin,
      previous_debt_tiyin: data.money.previous_debt_tiyin,
      total_due_tiyin: data.money.total_due_tiyin,
      today_status: data.money.today_status,
      today_charge_public_id: data.money.today_charge_public_id,
      unpaid_charge_count: data.money.unpaid_charge_count,
      oldest_unpaid_date: data.money.oldest_unpaid_date,
      overdue_days: data.money.overdue_days,
      visit_result: data.visit_result ?? null,
      has_open_qr: false,
      has_waiting_cash: false,
      place_status: data.place_status,
    };
  }, [data]);

  const visit = useAction(async (result: string) => {
    const response = await collectorApi.recordVisit(publicId, { result });
    setMarkingVisit(false);
    detail.reload();
    return response;
  });

  return (
    <Page title={data?.market_place_code ?? "Savdo joyi"} back>
      {detail.loading && !data ? (
        <Stack gap="lg">
          <BlockSkeleton height={132} />
          <BlockSkeleton height={176} />
          <div className="grid grid-cols-2 gap-2">
            <BlockSkeleton height={64} />
            <BlockSkeleton height={64} />
          </div>
          <BlockSkeleton height={180} />
        </Stack>
      ) : detail.error ? (
        <RetryState
          title={
            detail.error.status === 404
              ? "Ushbu savdo joyi sizga biriktirilmagan."
              : undefined
          }
          description={detail.error.message}
          requestId={detail.error.requestId}
          code={detail.error.code}
          status={detail.error.status}
          onRetry={detail.reload}
        />
      ) : data ? (
        <Stack gap="lg">
          <section className="col-card" aria-label="Savdo joyi ma'lumotlari">
            <div className="col-card-head">
              <div>
                <p className="col-card-title" style={{ fontSize: 22, lineHeight: "27px" }}>
                  {data.market_place_code}
                </p>
                <p className="col-card-sub">
                  {data.sector_name} · {data.market_name}
                </p>
              </div>
              <StatusChip status={data.money?.today_status ?? "VACANT"} />
            </div>

            {data.tenant ? (
              <div className="col-card-foot" style={{ display: "block" }}>
                <div className="flex items-center gap-3">
                  <span className="col-list-icon mint" aria-hidden="true">
                    <Icon name="user" size={18} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="col-list-title" style={{ whiteSpace: "normal" }}>
                      {data.tenant.name}
                    </p>
                    <p className="col-list-sub">
                      Kunlik ijara {formatUzs(data.daily_rate_tiyin ?? 0)}
                      {data.start_date ? ` · ${formatDate(data.start_date)} dan` : ""}
                    </p>
                  </div>
                  {data.tenant.phone ? (
                    <a
                      href={`tel:${data.tenant.phone}`}
                      className="col-icon-btn"
                      aria-label={`Qo'ng'iroq qilish: ${data.tenant.phone}`}
                    >
                      <Icon name="phone" size={18} />
                    </a>
                  ) : null}
                </div>
              </div>
            ) : (
              <p className="col-card-foot text-[var(--color-muted)]">
                Bu savdo joyida amaldagi shartnoma yo'q.
              </p>
            )}
          </section>

          {data.money ? (
            <section
              className={`col-hero-card ${data.money.total_due_tiyin > 0 ? "is-danger" : ""}`}
              aria-labelledby="shop-debt-title"
            >
              <div className="col-hero-top">
                <span className="col-hero-chip" id="shop-debt-title">
                  <Icon name={data.money.total_due_tiyin > 0 ? "alert-circle" : "check-circle"} size={13} />
                  <span>{data.money.total_due_tiyin > 0 ? "Jami qarz" : "Qarz yo'q"}</span>
                </span>
              </div>
              <strong className="col-hero-amount">
                {formatUzs(data.money.total_due_tiyin, { withCurrency: false })}
                <small> so'm</small>
              </strong>
              {/* 3 ustun telefonda sig'mas edi («48 750 000» 320px'da ekrandan
                  chiqardi) — «Jami» alohida, hero raqami sifatida. */}
              <dl className="col-hero-split">
                <div className="col-hero-split-col">
                  <dt className="col-hero-split-lbl">Bugungi</dt>
                  <dd className="col-hero-split-val">
                    {formatUzs(data.money.today_due_tiyin, { withCurrency: false })}
                    <small> so'm</small>
                  </dd>
                </div>
                <div className="col-hero-split-col">
                  <dt className="col-hero-split-lbl">Oldingi</dt>
                  <dd className="col-hero-split-val">
                    {formatUzs(data.money.previous_debt_tiyin, { withCurrency: false })}
                    <small> so'm</small>
                  </dd>
                </div>
              </dl>
              {data.money.overdue_days > 0 && data.money.total_due_tiyin > 0 ? (
                <p className="col-hero-debt-note">
                  <span className="col-hero-debt-mark" aria-hidden="true" style={{ color: "#b42318" }}>
                    <Icon name="clock" size={11} />
                  </span>
                  <span>
                    {relativeDays(data.money.overdue_days)} qarzdor
                    {data.money.oldest_unpaid_date
                      ? ` · ${formatDate(data.money.oldest_unpaid_date)} dan`
                      : ""}
                  </span>
                </p>
              ) : null}
            </section>
          ) : null}

          {/*
            Asosiy amallar KO'RINADIGAN joyda: pattachi savdo joyi kartasini
            ochganda nima qilishini qidirib yurmasligi kerak (16-bo'lim).
            To'lov tugmalari qarz bo'lmasa ko'rsatilmaydi — bosishga narsa
            qolmaganda tugma faqat xato bosishga imkon berardi.
          */}
          {shopRow && shopRow.total_due_tiyin > 0 ? (
            <div className="col-cta-grid" role="group" aria-label="To'lov olish">
              <button
                type="button"
                className="col-cta primary"
                aria-label="QR"
                onClick={() => {
                  setPayMethod("qr");
                  setPaying(true);
                }}
              >
                <span className="col-cta-icon" aria-hidden="true">
                  <Icon name="qr" size={20} />
                </span>
                <span className="col-cta-text">
                  <strong>QR</strong>
                  <span>Onlayn to'lov</span>
                </span>
              </button>
              <button
                type="button"
                className="col-cta"
                aria-label="Naqd"
                onClick={() => {
                  setPayMethod("cash");
                  setPaying(true);
                }}
              >
                <span className="col-cta-icon" aria-hidden="true">
                  <Icon name="cash" size={20} />
                </span>
                <span className="col-cta-text">
                  <strong>Naqd</strong>
                  <span>Qo'lda qabul</span>
                </span>
              </button>
            </div>
          ) : null}

          <div className="col-tool-grid">
            <button type="button" className="col-tool" onClick={() => setReporting(true)}>
              <Icon name="alert-triangle" size={18} />
              <span>Muammo</span>
            </button>
            <button type="button" className="col-tool" onClick={() => setMarkingVisit(true)}>
              <Icon name="map-pin" size={18} />
              <span>Tashrif</span>
            </button>
            <a href="#shop-history" className="col-tool">
              <Icon name="receipt" size={18} />
              <span>Tarix</span>
            </a>
          </div>

          {data.charges.length ? (
            <section aria-labelledby="shop-charges-title">
              <SectionHeader
                id="shop-charges-title"
                title="To'lanmagan kunlar"
                hint={`${data.charges.length} ta kun`}
              />
              <ul className="col-list">
                {data.charges.map((charge) => (
                  <li key={charge.public_id} className="col-list-row">
                    <span className="col-list-icon red" aria-hidden="true">
                      <Icon name="calendar" size={17} />
                    </span>
                    <span className="col-list-main">
                      <span className="col-list-title">{formatDate(charge.billing_date)}</span>
                      <span className="col-list-chip"><StatusChip status={charge.status} /></span>
                    </span>
                    <span className="col-list-side">
                      <span className="col-list-amount">{formatUzs(charge.due_tiyin)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {data.payments.length ? (
            <section id="shop-history" className="scroll-mt-20" aria-labelledby="shop-payments-title">
              <SectionHeader id="shop-payments-title" title="To'lovlar tarixi" />
              <ul className="col-list">
                {data.payments.map((payment) => (
                  <li key={payment.public_id} className="col-list-row">
                    <span
                      className={`col-list-icon ${payment.method === "CASH" ? "mint" : "blue"}`}
                      aria-hidden="true"
                    >
                      <Icon name={payment.method === "CASH" ? "cash" : "qr"} size={17} />
                    </span>
                    <span className="col-list-main">
                      <span className="col-list-title">{formatDateTime(payment.created_at)}</span>
                      <span className="col-list-sub is-wrap">
                        {payment.method === "CASH" ? "Naqd" : "Online"}
                        {payment.collector_name ? ` · ${payment.collector_name}` : ""}
                      </span>
                      <span className="col-list-chip"><StatusChip status={payment.status} /></span>
                    </span>
                    <span className="col-list-side">
                      <span className="col-list-amount">{formatUzs(payment.amount_tiyin)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ) : (
            <p id="shop-history" className="col-count scroll-mt-20">Hali to'lov qabul qilinmagan.</p>
          )}

          {data.open_issues.length ? (
            <section aria-labelledby="shop-issues-title">
              <SectionHeader id="shop-issues-title" title="Ochiq muammolar" />
              <ul className="space-y-2">
                {data.open_issues.map((issue) => (
                  <li key={issue.public_id} className="col-card tone-amber">
                    <div className="col-card-head">
                      <p className="col-card-title" style={{ fontSize: 14.5 }}>
                        {issue.category}
                      </p>
                      <StatusChip status={issue.status} />
                    </div>
                    {issue.description ? (
                      <p className="col-card-sub" style={{ marginTop: 4 }}>
                        {issue.description}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </Stack>
      ) : null}

      <PaymentSheet
        shop={shopRow}
        open={paying}
        method={payMethod}
        onClose={() => {
          setPaying(false);
          setPayMethod(null);
        }}
        onPaid={detail.reload}
      />

      <IssueSheet
        open={reporting}
        onClose={() => setReporting(false)}
        marketPlace={publicId}
        marketPlaceCode={data?.market_place_code}
        onCreated={detail.reload}
      />

      <Sheet
        open={markingVisit}
        onClose={() => setMarkingVisit(false)}
        title="Tashrif natijasi"
        subtitle="Bu operatsion belgi — qarzga ta'sir qilmaydi."
      >
        <div className="space-y-2 pb-2">
          {visit.error ? (
            <InlineError message={visit.error.message} requestId={visit.error.requestId} />
          ) : null}
          {VISIT_RESULTS.map((option) => (
            <button
              key={option.value}
              type="button"
              className="col-option"
              disabled={visit.pending}
              onClick={() => void visit.run(option.value)}
            >
              <span className="font-semibold">{option.label}</span>
              <Icon name="chevron-right" size={18} className="col-row-arrow" />
            </button>
          ))}
        </div>
      </Sheet>
    </Page>
  );
}

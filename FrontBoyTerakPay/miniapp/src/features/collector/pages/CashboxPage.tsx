/**
 * Kassa bo'limi (31–36-bo'limlar).
 *
 * Eng muhim raqam — QO'LDAGI NAQD. U pattachining javobgarligidagi
 * pul: kun oxirida shu summa kassaga topshirilishi kerak.
 *
 * Raqam SERVERDA hisoblanadi (F-5) va bu yerda faqat ko'rsatiladi.
 */

import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { collectorApi, paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import {
  AmountField,
  somToTiyin,
  tiyinToSomText,
} from "@/features/collector/components/AmountField";
import { Page, Stack } from "@/features/collector/components/Page";
import { Callout, SectionHeader } from "@/features/collector/components/ui";
import type { CashBalance, HandoverRow } from "@/features/collector/types";
import { usePagedList } from "@/features/collector/usePagedList";
import { formatDate } from "@/shared/lib/format";
import { newIdempotencyKey } from "@/shared/lib/idempotency";
import { useAction, useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { formatUzs } from "@/shared/lib/money";
import { Icon } from "@/shared/ui/icons";
import { Button, ChipRow } from "@/shared/ui/primitives";
import { Sheet } from "@/shared/ui/sheet";
import {
  BlockSkeleton,
  EmptyState,
  InlineError,
  ListSkeleton,
  RetryState,
} from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

const FILTERS = [
  { value: "", label: "Barchasi" },
  { value: "PENDING", label: "Tasdiq kutilmoqda" },
  { value: "CONFIRMED", label: "Tasdiqlangan" },
  { value: "DISPUTED", label: "Nizoli" },
];

export function CashboxPage() {
  const { sector } = useCollector();
  const balance = useResource<CashBalance>(paths.cashBalance(sector));
  const [status, setStatus] = useState("");
  const historyPath = useMemo(() => paths.handovers({ status }), [status]);
  const history = usePagedList<HandoverRow>(historyPath);

  // Ochiq (tasdiq kutayotgan yoki nizodagi) topshiriqlar ALOHIDA so'raladi:
  // ular tarix filtri qanday bo'lishidan qat'i nazar ko'rinishi kerak
  // (22-bo'lim) — aks holda pattachi «Tasdiqlangan» filtrini tanlab,
  // kutayotgan topshirig'ini umuman ko'rmay qolardi.
  const open = useResource<{ results: HandoverRow[] }>(
    paths.handovers({ status: "open" }),
  );

  const [creating, setCreating] = useState(false);
  const [amount, setAmount] = useState("");
  const [key, setKey] = useState(() => newIdempotencyKey("handover"));

  const data = balance.data;
  const available = data?.available_to_hand_over_tiyin ?? 0;

  const create = useAction(async () => {
    const result = await collectorApi.createHandover({
      amount_tiyin: somToTiyin(amount),
      idempotency_key: key,
    });
    haptic("success");
    setCreating(false);
    balance.reload();
    history.reload();
    return result;
  });

  const openSheet = () => {
    setAmount(tiyinToSomText(available));
    setKey(newIdempotencyKey("handover"));
    create.clearError();
    setCreating(true);
  };

  return (
    <Page title="Kassa" subtitle="Qo'limdagi naqd va kassaga topshirish">
      <Stack gap="lg">
        {balance.loading && !data ? (
          <BlockSkeleton height={250} />
        ) : balance.error ? (
          <RetryState
            description={balance.error.message}
            requestId={balance.error.requestId}
            code={balance.error.code}
            status={balance.error.status}
            onRetry={balance.reload}
          />
        ) : data ? (
          <>
            {/*
              Hero ICHIDA karta yo'q — raqamlar ajratgich bilan bo'linadi
              va asosiy amal ham shu yerda. Auditda hero ostida yana
              to'liq kenglikdagi ko'k tugma bor edi: ikkita ko'k blok
              e'tibor uchun kurashardi.
            */}
            <section className="col-hero-card" aria-labelledby="cashbox-hero-title">
              <div className="col-hero-glow" aria-hidden="true" />
              <div className="col-hero-top">
                <span className="col-hero-chip" id="cashbox-hero-title">
                  <Icon name="cash" size={13} />
                  <span>Mening naqd pulim</span>
                </span>
                {data.unhanded_payment_count > 0 ? (
                  <span className="col-hero-date">{data.unhanded_payment_count} ta to'lov</span>
                ) : null}
              </div>

              <div className="col-hero-amount-wrap">
                <strong
                  className="col-hero-amount"
                  style={data.in_hand_tiyin < 0 ? { color: "#ffe4e2" } : undefined}
                >
                  {formatUzs(data.in_hand_tiyin, { withCurrency: false })}
                  <small> so'm</small>
                </strong>
                <span className="col-hero-rate-sub">qo'limda</span>
              </div>

              <dl className="col-hero-split">
                <div className="col-hero-split-col">
                  <dt className="col-hero-split-lbl">Bugun qabul qilindi</dt>
                  <dd className="col-hero-split-val">
                    {formatUzs(data.received_today_tiyin, { withCurrency: false })}
                    <small> so'm</small>
                  </dd>
                </div>
                <div className="col-hero-split-col">
                  <dt className="col-hero-split-lbl">Bugun topshirildi</dt>
                  <dd className="col-hero-split-val">
                    {formatUzs(data.handed_over_today_tiyin, { withCurrency: false })}
                    <small> so'm</small>
                  </dd>
                </div>
              </dl>

              {data.pending_handover_tiyin > 0 ? (
                <p className="col-hero-debt-note">
                  <span className="col-hero-debt-mark" aria-hidden="true">
                    <Icon name="clock" size={11} />
                  </span>
                  <span>
                    <b>{formatUzs(data.pending_handover_tiyin)}</b> kassir tasdig'ini kutmoqda —
                    bu summani qayta topshirib bo'lmaydi.
                  </span>
                </p>
              ) : null}

              {data.disputed_handover_tiyin > 0 ? (
                <p className="col-hero-debt-note" style={{ background: "rgb(180 35 24 / .35)" }}>
                  <span className="col-hero-debt-mark" aria-hidden="true" style={{ color: "#b42318" }}>
                    <Icon name="alert-triangle" size={11} />
                  </span>
                  <span>
                    Nizodagi topshiriq: <b>{formatUzs(data.disputed_handover_tiyin)}</b>
                  </span>
                </p>
              ) : null}

              <button
                type="button"
                disabled={available <= 0}
                onClick={openSheet}
                className="col-hero-cta"
              >
                <Icon name="bank" size={18} />
                Kassaga topshirish
              </button>
            </section>

            {available <= 0 && data.in_hand_tiyin > 0 ? (
              <Callout tone="pending">
                Qo'lingizdagi naqd allaqachon topshirilgan va kassir
                tasdig'ini kutmoqda.
              </Callout>
            ) : null}
          </>
        ) : null}

        {(open.data?.results ?? []).length ? (
          <section aria-labelledby="cashbox-open-title">
            <SectionHeader
              id="cashbox-open-title"
              title="Ochiq topshiriqlar"
              hint="Kassir tasdig'i yoki ma'muriyat qarori kutilmoqda"
            />
            <div className="space-y-2.5">
              {(open.data?.results ?? []).map((handover) => (
                <OpenHandoverCard key={handover.public_id} handover={handover} />
              ))}
            </div>
          </section>
        ) : null}

        <section aria-labelledby="cashbox-history-title">
          <SectionHeader id="cashbox-history-title" title="Topshirishlar tarixi" />
          <div className="mb-2.5">
            <ChipRow options={FILTERS} value={status} onChange={setStatus} />
          </div>

          {history.loading ? (
            <ListSkeleton rows={3} />
          ) : history.error ? (
            <RetryState
              description={history.error.message}
              requestId={history.error.requestId}
              code={history.error.code}
              status={history.error.status}
              onRetry={history.reload}
            />
          ) : history.items.length === 0 ? (
            <div className="col-card col-state">
            <EmptyState
              title="Topshirish yo'q"
              description="Hali kassaga topshirish amalga oshirilmagan."
              icon="bank"
            />
            </div>
          ) : (
            <>
              <ul className="col-list">
                {history.items.map((handover) => (
                  <li key={handover.public_id}>
                    <Link to={`/collector/cashbox/${handover.public_id}`} className="col-list-row">
                      <span className="col-list-icon mint" aria-hidden="true">
                        <Icon name="bank" size={17} />
                      </span>
                      <span className="col-list-main">
                        <span className="col-list-title">{handover.reference}</span>
                        <span className="col-list-sub is-wrap">
                          {formatDate(handover.business_date)} · {handover.payment_count} ta to'lov
                        </span>
                        {handover.status === "DISPUTED" ? (
                          <span className="col-list-sub" style={{ color: "#b54708", whiteSpace: "normal" }}>
                            Kassir farq qayd etdi — ma'muriyat hal qiladi.
                          </span>
                        ) : null}
                        <span className="col-list-chip"><StatusChip status={handover.status} /></span>
                      </span>
                      <span className="col-list-side">
                        <span className="col-list-amount">{formatUzs(handover.amount_tiyin)}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
              {history.hasMore ? (
                <Button
                  variant="secondary"
                  className="mt-2.5"
                  loading={history.loadingMore}
                  onClick={() => void history.loadMore()}
                >
                  Yana yuklash
                </Button>
              ) : null}
            </>
          )}
        </section>
      </Stack>

      <Sheet
        open={creating}
        onClose={() => setCreating(false)}
        dismissable={!create.pending}
        title="Kassaga topshirish"
        footer={
          <>
            {create.error ? (
              <InlineError
                message={create.error.message}
                requestId={create.error.requestId}
                code={create.error.code}
                status={create.error.status}
              />
            ) : null}
            <Button
              loading={create.pending}
              disabled={somToTiyin(amount) <= 0 || somToTiyin(amount) > available}
              onClick={() => void create.run()}
            >
              Topshirishni yaratish
            </Button>
          </>
        }
      >
        <div className="space-y-4 pb-2">
          <div className="col-card" style={{ background: "var(--col-mint)", borderColor: "rgb(8 122 91 / .14)", boxShadow: "none" }}>
            <p className="col-card-sub" style={{ marginTop: 0 }}>Topshirish mumkin bo'lgan summa</p>
            <strong className="col-card-amount" style={{ marginTop: 2, color: "var(--col-green-deep)" }}>
              {formatUzs(available, { withCurrency: false })}
              <small> so'm</small>
            </strong>
          </div>

          <AmountField value={amount} onChange={setAmount} max={available} />

          <Button variant="secondary" size="sm" className="w-full" onClick={() => setAmount(tiyinToSomText(available))}>
            To'liq topshirish
          </Button>

          <Callout tone="info">
            Topshiriq kassir tasdiqlagandan keyin qo'lingizdagi naqd
            kamayadi. Tasdiqgacha bu summani qayta topshirib bo'lmaydi.
          </Callout>
        </div>
      </Sheet>
    </Page>
  );
}


/**
 * Ochiq topshiriq kartasi (22-bo'lim).
 *
 * Tasdiq kutayotgan yoki nizodagi topshiriq — pattachi javobgarligidagi
 * pulning eng noaniq holati. U tarix ro'yxatining ichida yo'qolib
 * ketmasligi kerak, shuning uchun alohida va katta ko'rsatiladi.
 */
function OpenHandoverCard({ handover }: { handover: HandoverRow }) {
  const disputed = handover.status === "DISPUTED";
  return (
    <Link
      to={`/collector/cashbox/${handover.public_id}`}
      className={`col-card ${disputed ? "tone-amber" : "tone-pending"}`}
    >
      <div className="col-card-head">
        <div>
          <p className="col-card-title">{handover.reference}</p>
          <p className="col-card-sub">
            {formatDate(handover.business_date)} · {handover.payment_count} ta to'lov
          </p>
        </div>
        <StatusChip status={handover.status} />
      </div>

      <strong className="col-card-amount">
        {formatUzs(handover.amount_tiyin, { withCurrency: false })}
        <small> so'm</small>
      </strong>

      <div className="col-card-foot">
        <span style={{ color: disputed ? "#b54708" : "#4338ca" }}>
          {disputed
            ? "Kassir farq qayd etdi — ma'muriyat hal qiladi"
            : "Kassir tasdig'i kutilmoqda"}
        </span>
        <span className="col-card-link">
          Batafsil
          <Icon name="chevron-right" size={16} />
        </span>
      </div>
    </Link>
  );
}

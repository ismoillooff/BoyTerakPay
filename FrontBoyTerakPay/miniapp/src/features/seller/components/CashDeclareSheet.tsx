/**
 * «Naqd berdim» oynasi (18, 74-bo'limlar).
 *
 * QAT'IY QOIDA (F-10): bu amal TO'LOV EMAS. U pattachiga yuboriladigan
 * DA'VO: «men naqd berdim». Qarz faqat pattachi qabul qilganini
 * tasdiqlagandan keyin kamayadi.
 *
 * Shu sabab muvaffaqiyat ekrani ham «to'lov qabul qilindi» demaydi —
 * u aniq qilib «tasdiq kutilmoqda» deydi. Aks holda sotuvchi qarzi
 * yopilgan deb o'ylab ketardi.
 *
 * Takroriy so'rovga yo'l qo'yilmaydi: oyna ochilganda kutilayotgan so'rovlar
 * API'dan QAYTA olinadi; bor bo'lsa forma o'rniga «So'rov yuborildi»
 * ko'rinadi. Backend ham ikkinchisini 409 bilan rad etadi.
 */

import { type ReactNode, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { sellerApi } from "@/features/seller/api";
import { useSeller } from "@/features/seller/SellerContext";
import type { CashDeclarationRow, SellerDebt } from "@/features/seller/types";
import {
  CASH_PENDING_MESSAGE,
  CASH_STATUS_LABEL,
  CASH_STATUS_TONE,
  useCashRequests,
} from "@/features/seller/useCashRequests";
import { formatDateTime } from "@/shared/lib/format";
import { newIdempotencyKey } from "@/shared/lib/idempotency";
import { formatUzs } from "@/shared/lib/money";
import { useAction } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { Money } from "@/shared/ui/money";
import { Button } from "@/shared/ui/primitives";
import { Sheet } from "@/shared/ui/sheet";
import { BlockSkeleton, InlineError } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";
import { showToast } from "@/shared/ui/toast";

const TIYIN_IN_SOM = 100;

export function CashDeclareSheet({
  open,
  onClose,
  debt,
  onDeclared,
}: {
  open: boolean;
  onClose: () => void;
  debt: SellerDebt | null;
  onDeclared: () => void;
}) {
  const { contract, shop } = useSeller();
  // Oyna har ochilganda — yangi so'rov (lokal holatga tayanmaymiz).
  const requests = useCashRequests(contract, open);
  const [choice, setChoice] = useState<"today" | "total" | "custom">("today");
  const [custom, setCustom] = useState("");
  const [key, setKey] = useState(() => newIdempotencyKey("cash"));
  const [done, setDone] = useState<number | null>(null);
  // «So'rov yuborildi» oynasidan «Naqd to'ladim» bosildi — qo'shimcha so'rov formasi.
  const [additional, setAdditional] = useState(false);

  // Holat FAQAT oyna ochilganda tiklanadi. `debt` bog'liqlikda bo'lmasligi
  // shart: yuborilgach ota sahifa qarzni qayta yuklaydi (yangi obyekt) va
  // bu effekt «Pattachi tasdig'i kutilmoqda» ekranini o'chirib, formani faol
  // «Naqd berdim» tugmasi bilan qaytarib qo'yardi (takroriy so'rov xavfi).
  const debtRef = useRef(debt);
  debtRef.current = debt;
  useEffect(() => {
    if (!open) return;
    const current = debtRef.current;
    setChoice(current && current.today_due_tiyin > 0 ? "today" : "total");
    setCustom("");
    setKey(newIdempotencyKey("cash"));
    setDone(null);
    setAdditional(false);
  }, [open]);

  const todayDue = debt?.today_due_tiyin ?? 0;
  const totalDue = debt?.total_due_tiyin ?? 0;
  const amount =
    choice === "today"
      ? todayDue
      : choice === "total"
        ? totalDue
        : Number(custom.replace(/\D/g, "") || 0) * TIYIN_IN_SOM;

  const declare = useAction(async () => {
    const result = await sellerApi.declareCash({
      amount_tiyin: amount,
      contract,
      idempotency_key: key,
      ...(additional ? { additional: true } : {}),
    });
    haptic("success");
    setDone(result.amount_tiyin);
    showToast("So'rov pattachiga yuborildi.");
    // Oynaning o'z nusxasi ham yangilansin — keyingi ochilishda eski
    // «kutilayotgan yo'q» holati ko'rinmasin.
    requests.reload();
    onDeclared();
    return result;
  });

  // Server «kutilayotgan bor» dedi (boshqa qurilma / eski ekran) — holatni yangilaymiz.
  const conflict = declare.error?.status === 409;
  useEffect(() => {
    if (conflict) requests.reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conflict]);

  if (done !== null) {
    return (
      <Sheet open={open} onClose={onClose} title="Pattachi tasdig'i kutilmoqda">
        <div className="py-4 text-center">
          <div className="mx-auto mb-3 flex h-16 w-16 items-center justify-center rounded-full bg-[color-mix(in_srgb,var(--color-pending)_16%,transparent)] text-3xl">
            ⏳
          </div>
          <Money tiyin={done} size="xl" currency className="block" />
          <p className="mt-3 text-[14px] font-medium">
            Xabar pattachiga yuborildi.
          </p>
          <p className="mt-2 rounded-xl bg-[var(--color-surface)] px-4 py-3 text-left text-[13px] text-[var(--color-muted)]">
            Pattachi pulni olganini tasdiqlagandan keyin qarzingiz
            kamayadi. Tasdiqlanmaguncha bu summa to'lov hisoblanmaydi.
          </p>
        </div>
        <div className="pb-2">
          <Button onClick={onClose}>Yopish</Button>
        </div>
      </Sheet>
    );
  }

  // Oyna qayta ochilganda `data` — OLDINGI ochilishdagi nusxa (masalan, hali
  // so'rov yuborilmagan payt). Server «kutilayotgan yo'q» deb qayta
  // tasdiqlamaguncha forma ko'rsatilmaydi: aks holda yuborilgan so'rovdan
  // keyin «Naqd berdim» tugmasi bir lahza yana faol bo'lib qolardi.
  const verifying = requests.loading || requests.refreshing;
  // Tekshiruv so'rovi xato bersa — forma ochiladi (oldingidek); takroriy
  // so'rovni baribir backend 409 bilan rad etadi.
  if ((!requests.data && !requests.error) || (verifying && !requests.hasPending && !additional)) {
    return (
      <Sheet open={open} onClose={onClose} title="Naqd berdim">
        <BlockSkeleton height={160} />
      </Sheet>
    );
  }

  if (requests.hasPending && !additional) {
    return (
      <PendingRequestsSheet
        open={open}
        onClose={onClose}
        rows={requests.pending}
        resolved={requests.recentResolved}
        total={requests.pendingCount}
        totalAmount={requests.pendingAmount}
        contract={contract}
        onPayMore={() => setAdditional(true)}
        onChanged={() => {
          requests.reload();
          onDeclared();
        }}
      />
    );
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      dismissable={!declare.pending}
      title="Naqd berdim"
      subtitle={
        shop
          ? `${shop.market_place_code} · ${shop.collector?.full_name ?? "pattachi"}`
          : undefined
      }
      footer={
        <>
          {declare.error ? (
            <InlineError
              message={declare.error.message}
              requestId={declare.error.requestId}
            />
          ) : null}
          <Button
            disabled={amount <= 0 || declare.pending || verifying}
            loading={declare.pending}
            onClick={() => void declare.run()}
          >
            {declare.pending ? "Yuborilmoqda..." : "Naqd berdim"}
          </Button>
        </>
      }
    >
      <div className="space-y-2.5 pb-2">
        {additional ? (
          <p className="rounded-xl bg-[var(--color-partial-soft)] px-4 py-3 text-[13px] font-medium text-[var(--color-partial)]">
            Avvalgi {requests.pendingCount} ta so'rovingiz hali pattachi tasdig'ini kutmoqda.
            Bu summa alohida yangi so'rov bo'lib yuboriladi.
          </p>
        ) : null}
        <Option
          selected={choice === "today"}
          disabled={todayDue <= 0}
          label="Bugungi to'lov"
          value={formatUzs(todayDue)}
          onSelect={() => setChoice("today")}
        />
        <Option
          selected={choice === "total"}
          disabled={totalDue <= 0}
          label="Jami qarz"
          value={formatUzs(totalDue)}
          onSelect={() => setChoice("total")}
        />
        <Option
          selected={choice === "custom"}
          label="Boshqa summa"
          value=""
          onSelect={() => setChoice("custom")}
        />
        {choice === "custom" ? (
          <input
            inputMode="numeric"
            value={custom}
            onChange={(event) => setCustom(event.target.value.replace(/\D/g, ""))}
            placeholder="Summa (so'm)"
            aria-label="Summa (so'm)"
            className="w-full rounded-xl bg-[var(--color-surface)] px-4 py-3.5 text-[22px] font-bold tabular-nums outline-none ring-1 ring-inset ring-[var(--color-border)] focus:ring-2 focus:ring-[var(--color-accent)]"
          />
        ) : null}

        <p className="pt-1 text-[13px] text-[var(--color-muted)]">
          Naqd pulni pattachiga topshirgandan <b>keyin</b> yuboring.
          Pattachi tasdiqlamaguncha qarzingiz o'zgarmaydi.
        </p>
      </div>
    </Sheet>
  );
}

function Option({
  selected,
  disabled = false,
  label,
  value,
  onSelect,
}: {
  selected: boolean;
  disabled?: boolean;
  label: string;
  value: string;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onSelect}
      className={`flex min-h-[56px] w-full items-center justify-between rounded-xl px-4 text-left transition disabled:opacity-40 ${
        selected
          ? "bg-[var(--color-accent)] text-[var(--color-accent-text)]"
          : "bg-[var(--color-surface)]"
      }`}
    >
      <span className="text-[15px] font-semibold">{label}</span>
      <span className="tabular-nums">{value}</span>
    </button>
  );
}


/**
 * Kutilayotgan so'rov bor — yangi yuborish o'rniga holat va ro'yxat.
 *
 * Kutilayotganlar va oxirgi HAL QILINGANLAR alohida bo'limlarda: bir xil
 * summadagi tasdiqlangan so'rov «kutilmoqda» ro'yxatidagi boshqa (eski)
 * so'rov bilan adashtirilmasin. Sotuvchi o'z so'rovini qaytarib olishi mumkin.
 */
function PendingRequestsSheet({
  open,
  onClose,
  rows,
  resolved,
  total,
  totalAmount,
  contract,
  onPayMore,
  onChanged,
}: {
  open: boolean;
  onClose: () => void;
  rows: CashDeclarationRow[];
  resolved: CashDeclarationRow[];
  total: number;
  totalAmount: number;
  contract?: string;
  /** Qo'shimcha naqd to'lov — summa formasi ochiladi. */
  onPayMore: () => void;
  /** So'rov qaytarib olindi — ro'yxat va qarz qayta olinadi. */
  onChanged: () => void;
}) {
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="So'rov yuborildi"
      footer={
        <>
          <Button onClick={onPayMore}>Naqd to'ladim</Button>
          <Link
            to="/seller/payments/cash-declarations"
            onClick={onClose}
            className="flex min-h-[52px] items-center justify-center rounded-xl bg-[var(--color-surface)] px-4 text-center text-[15px] font-semibold"
          >
            So'rovlarim
          </Link>
        </>
      }
    >
      <div className="space-y-2.5 pb-2">
        <p className="rounded-xl bg-[var(--color-partial-soft)] px-4 py-3 text-[13px] font-medium text-[var(--color-partial)]">
          {CASH_PENDING_MESSAGE}
        </p>
        <div className="flex items-center justify-between px-1 text-[13px]">
          <span className="font-semibold">Jami {total} ta so'rov kutilmoqda</span>
          <Money tiyin={totalAmount} size="md" currency />
        </div>
        {total > rows.length ? (
          <p className="px-1 text-[12px] text-[var(--color-muted)]">
            Oxirgi {rows.length} tasi ko'rsatilgan — hammasi «So'rovlarim» bo'limida.
          </p>
        ) : null}
        {rows.map((row) => (
          <RequestRow key={row.public_id} row={row}>
            <CancelRequestButton publicId={row.public_id} onCancelled={onChanged} />
          </RequestRow>
        ))}
        {total > 1 ? <CancelAllButton total={total} contract={contract} onCancelled={onChanged} /> : null}

        {resolved.length ? (
          <>
            <p className="px-1 pt-2 text-[13px] font-semibold">Oxirgi ko'rib chiqilganlar</p>
            {resolved.map((row) => (
              <RequestRow key={row.public_id} row={row} />
            ))}
          </>
        ) : null}
        <p className="pt-1 text-[13px] text-[var(--color-muted)]">
          Yana naqd pul bergan bo'lsangiz, «Naqd to'ladim» orqali summani yuboring.
        </p>
      </div>
    </Sheet>
  );
}

function RequestRow({ row, children }: { row: CashDeclarationRow; children?: ReactNode }) {
  return (
    <div className="rounded-xl bg-[var(--color-surface)] px-4 py-3" data-testid="cash-request-row">
      <div className="flex items-center justify-between gap-3">
        <Money tiyin={row.amount_tiyin} size="md" currency />
        <StatusChip
          status={row.status}
          label={CASH_STATUS_LABEL[row.status] ?? row.status}
          tone={CASH_STATUS_TONE[row.status]}
        />
      </div>
      <p className="mt-1 text-[12px] text-[var(--color-muted)]">
        {formatDateTime(row.declared_at)} · Pattachi: {row.collector_name}
      </p>
      {children}
    </div>
  );
}

/**
 * «Qaytarib olish» — ikki bosqichli (tasodifiy bosishdan himoya).
 * Faqat kutilayotgan so'rovga: to'lov yaratilmagan, qarz o'zgarmaydi.
 */
export function CancelRequestButton({
  publicId,
  onCancelled,
}: {
  publicId: string;
  onCancelled: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const cancel = useAction(async () => {
    await sellerApi.cancelCash(publicId);
    haptic("success");
    showToast("So'rov qaytarib olindi.");
    onCancelled();
  });
  return (
    <div className="mt-2">
      {cancel.error ? <InlineError message={cancel.error.message} requestId={cancel.error.requestId} /> : null}
      {confirming ? (
        <div className="flex items-center gap-2">
          <span className="flex-1 text-[12px] text-[var(--color-muted)]">Pul berilmaganmi? Qaytarib olasizmi?</span>
          <button type="button" className="min-h-[36px] rounded-lg px-3 text-[13px] font-medium" onClick={() => setConfirming(false)}>
            Yo'q
          </button>
          <button
            type="button"
            disabled={cancel.pending}
            className="min-h-[36px] rounded-lg bg-[var(--color-unpaid-soft)] px-3 text-[13px] font-semibold text-[var(--color-unpaid)] disabled:opacity-50"
            onClick={() => void cancel.run()}
          >
            {cancel.pending ? "..." : "Ha, qaytarib olish"}
          </button>
        </div>
      ) : (
        <button
          type="button"
          className="min-h-[36px] text-[13px] font-medium text-[var(--color-unpaid)]"
          onClick={() => setConfirming(true)}
        >
          So'rovni qaytarib olish
        </button>
      )}
    </div>
  );
}

function CancelAllButton({
  total,
  contract,
  onCancelled,
}: {
  total: number;
  contract?: string;
  onCancelled: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const cancel = useAction(async () => {
    const result = await sellerApi.cancelPendingCash(contract);
    haptic("success");
    showToast(`${result.cancelled} ta so'rov qaytarib olindi.`);
    setConfirming(false);
    onCancelled();
  });
  return (
    <div className="rounded-xl border border-dashed border-[var(--color-border)] px-4 py-3">
      {cancel.error ? <InlineError message={cancel.error.message} requestId={cancel.error.requestId} /> : null}
      {confirming ? (
        <>
          <p className="text-[13px]">
            Barcha {total} ta kutilayotgan so'rov qaytarib olinadi. Pattachi ularni endi tasdiqlay olmaydi.
          </p>
          <div className="mt-2 flex gap-2">
            <Button variant="secondary" onClick={() => setConfirming(false)}>Yo'q</Button>
            <Button variant="danger" loading={cancel.pending} disabled={cancel.pending} onClick={() => void cancel.run()}>
              Ha, hammasini
            </Button>
          </div>
        </>
      ) : (
        <button
          type="button"
          className="min-h-[36px] w-full text-center text-[13px] font-medium text-[var(--color-unpaid)]"
          onClick={() => setConfirming(true)}
        >
          Barcha {total} ta so'rovni qaytarib olish
        </button>
      )}
    </div>
  );
}

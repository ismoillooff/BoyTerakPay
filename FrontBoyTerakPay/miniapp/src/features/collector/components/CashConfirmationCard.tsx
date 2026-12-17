/**
 * Naqd tasdiqlash kartasi (18–20-bo'limlar).
 *
 * Sotuvchi «naqd berdim» dedi — pattachi tasdiqlashi kerak. Bu MOLIYAVIY
 * qaror, shuning uchun:
 *   * ikkala tugma ham bir xil vaznda emas — «qabul qildim» asosiy,
 *     «olmadim» ikkilamchi, lekin ikkalasi ham aniq ko'rinadi;
 *   * rad etishda sabab so'raladi va yozuv o'chirilmaydi.
 */

import { useState } from "react";

import { collectorApi } from "@/features/collector/api";
import type { CashDeclarationRow } from "@/features/collector/types";
import { formatDateTime } from "@/shared/lib/format";
import { useAction } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { formatUzs } from "@/shared/lib/money";
import { Icon } from "@/shared/ui/icons";
import { Button } from "@/shared/ui/primitives";
import { Sheet } from "@/shared/ui/sheet";
import { InlineError } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

const REJECTION_REASONS = [
  { value: "NOT_RECEIVED", label: "Pulni olmadim" },
  { value: "WRONG_AMOUNT", label: "Noto'g'ri summa" },
  { value: "WRONG_COLLECTOR", label: "Noto'g'ri pattachi" },
  { value: "OTHER", label: "Boshqa" },
];

export function CashConfirmationCard({
  declaration,
  onResolved,
}: {
  declaration: CashDeclarationRow;
  onResolved: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState(REJECTION_REASONS[0].value);
  const [note, setNote] = useState("");

  const waiting = declaration.status === "WAITING_COLLECTOR_CONFIRMATION";

  const confirm = useAction(async () => {
    const result = await collectorApi.confirmCash(declaration.public_id);
    haptic("success");
    setConfirming(false);
    onResolved();
    return result;
  });

  const reject = useAction(async () => {
    const result = await collectorApi.rejectCash(declaration.public_id, {
      reason,
      note,
    });
    haptic("warning");
    setRejecting(false);
    onResolved();
    return result;
  });

  return (
    <>
      <article className={`col-card ${waiting ? "tone-pending" : ""}`}>
        <div className="col-card-head">
          <div>
            <p className="col-card-title">{declaration.market_place_code ?? "—"}</p>
            <p className="col-card-sub">{declaration.tenant_name}</p>
          </div>
          <StatusChip status={declaration.status} />
        </div>

        <strong className="col-card-amount">
          {formatUzs(declaration.amount_tiyin, { withCurrency: false })}
          <small> so'm</small>
        </strong>

        <p className="col-card-sub" style={{ marginTop: 4 }}>
          {formatDateTime(declaration.declared_at)} ·{" "}
          {declaration.source !== "SELLER"
            ? "Siz qabul qilgansiz"
            : declaration.declared_by && declaration.declared_by !== declaration.tenant_name
              ? `${declaration.declared_by}: «Naqd berdim»`
              : "Sotuvchi: «Naqd berdim»"}
        </p>

        {declaration.rejection_note ? (
          <p className="col-card-sub" style={{ marginTop: 6, color: "#344054" }}>
            Izoh: {declaration.rejection_note}
          </p>
        ) : null}

        {waiting ? (
          <div className="col-card-foot" style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 8 }}>
            <Button variant="secondary" size="sm" className="min-h-[44px]" onClick={() => setRejecting(true)}>
              Olmadim
            </Button>
            <Button variant="success" size="sm" className="min-h-[44px]" onClick={() => setConfirming(true)}>
              Qabul qildim
            </Button>
          </div>
        ) : null}
      </article>

      {/* Tasdiqlash — ikkinchi bosqich. Bitta tasodifiy bosish pulni
          qabul qilingan deb yozmasligi kerak (17-bo'lim). */}
      <Sheet
        open={confirming}
        onClose={() => setConfirming(false)}
        dismissable={!confirm.pending}
        title="Naqd qabul qilish"
        subtitle={`${declaration.market_place_code ?? ""} · ${declaration.tenant_name}`}
        footer={
          <>
            {confirm.error ? (
              <InlineError
                message={confirm.error.message}
                requestId={confirm.error.requestId}
              />
            ) : null}
            <Button
              variant="success"
              loading={confirm.pending}
              onClick={() => void confirm.run()}
            >
              Qabul qildim
            </Button>
            <Button
              variant="ghost"
              disabled={confirm.pending}
              onClick={() => setConfirming(false)}
            >
              Bekor
            </Button>
          </>
        }
      >
        <div className="py-2 text-center">
          <strong className="col-card-amount" style={{ marginTop: 0, fontSize: "clamp(28px, 9vw, 36px)" }}>
            {formatUzs(declaration.amount_tiyin, { withCurrency: false })}
            <small> so'm</small>
          </strong>
          <p className="mt-4 text-[15px] font-medium">
            Naqd pulni haqiqatan qabul qilganingizni tasdiqlaysizmi?
          </p>
          <p className="mt-2 text-[13px] text-[var(--color-muted)]">
            Tasdiqlangandan keyin bu summa sizning qo'lingizdagi naqd
            hisobiga qo'shiladi.
          </p>
        </div>
      </Sheet>

      <Sheet
        open={rejecting}
        onClose={() => setRejecting(false)}
        dismissable={!reject.pending}
        title="Naqdni olmaganingizni bildiring"
        subtitle="Sabab ma'muriyatga yuboriladi va yozuv saqlanadi."
        footer={
          <>
            {reject.error ? (
              <InlineError
                message={reject.error.message}
                requestId={reject.error.requestId}
              />
            ) : null}
            <Button
              variant="danger"
              loading={reject.pending}
              onClick={() => void reject.run()}
            >
              Olmadim
            </Button>
            <Button
              variant="ghost"
              disabled={reject.pending}
              onClick={() => setRejecting(false)}
            >
              Bekor
            </Button>
          </>
        }
      >
        <fieldset className="space-y-2 pb-2">
          <legend className="sr-only">Rad etish sababi</legend>
          {REJECTION_REASONS.map((option) => {
            const selected = reason === option.value;
            return (
              <label key={option.value} className={`col-option ${selected ? "is-selected" : ""}`}>
                <input
                  type="radio"
                  name="rejection-reason"
                  value={option.value}
                  checked={selected}
                  onChange={() => setReason(option.value)}
                  className="sr-only"
                />
                <span className="text-[15px] font-semibold">{option.label}</span>
                <span className="col-option-mark" aria-hidden="true">
                  {selected ? <Icon name="check" size={13} /> : null}
                </span>
              </label>
            );
          })}

          <textarea
            value={note}
            onChange={(event) => setNote(event.target.value)}
            rows={3}
            maxLength={300}
            placeholder="Qo'shimcha izoh (ixtiyoriy)"
            aria-label="Qo'shimcha izoh"
            className="w-full rounded-[14px] bg-[var(--color-card)] px-4 py-3 text-[15px] outline-none ring-1 ring-inset ring-[var(--color-border)] focus:ring-2 focus:ring-[var(--color-accent)]"
          />
        </fieldset>
      </Sheet>
    </>
  );
}

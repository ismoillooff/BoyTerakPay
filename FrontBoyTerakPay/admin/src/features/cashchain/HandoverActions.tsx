/**
 * Kutilayotgan topshiriq amallari: qabul qilish, nizo ochish, bekor qilish.
 *
 * Qabul qiluvchi — tizimga kirgan foydalanuvchi (u kassir sifatida auditga
 * yoziladi). Qabul va bekor qilish topshiriq raqamini qo'lda kiritib
 * tasdiqlanadi; nizoda sanalgan summa va izoh majburiy. Summalar tiyinda
 * yuboriladi. Backend `handover.confirm` / `cash.dispute_resolve` ni tekshiradi.
 */

import { useState, type FormEvent } from "react";

import { useToast } from "@/components/Toast";
import { Button, Field, InlineAlert, Input, Modal, Textarea } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError, api } from "@/lib/api";
import { formatMoney, uzsToTiyin } from "@/lib/money";

export interface PendingHandover {
  public_id: string;
  reference: string;
  collector: string;
  amount_tiyin: number;
  status: string;
}

type Mode = "accept" | "dispute" | "cancel";

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Amal bajarilmadi.";
}

export function HandoverActions({ row, onDone, size = "sm" }: { row: PendingHandover; onDone: () => void; size?: "sm" | "md" }) {
  const { can, session } = useAuth();
  const [mode, setMode] = useState<Mode | null>(null);
  if (row.status !== "PENDING") return null;
  const canConfirm = can("handover.confirm");
  const canCancel = can("cash.dispute_resolve");
  if (!canConfirm && !canCancel) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
      {canConfirm ? <Button size={size} onClick={() => setMode("accept")}>Qabul qilish</Button> : null}
      {canConfirm ? <Button size={size} variant="secondary" onClick={() => setMode("dispute")}>Summa mos emas</Button> : null}
      {canCancel ? <Button size={size} variant="ghost" onClick={() => setMode("cancel")}>Bekor qilish</Button> : null}
      {mode ? (
        <HandoverModal mode={mode} row={row} actor={session?.user.full_name ?? ""} onClose={() => setMode(null)} onDone={() => { setMode(null); onDone(); }} />
      ) : null}
    </div>
  );
}

function HandoverModal({ mode, row, actor, onClose, onDone }: { mode: Mode; row: PendingHandover; actor: string; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [confirmation, setConfirmation] = useState("");
  const [counted, setCounted] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const countedTiyin = counted ? uzsToTiyin(counted) : null;
  const ready =
    mode === "accept" ? confirmation === row.reference
    : mode === "cancel" ? confirmation === row.reference && note.trim().length >= 3
    : countedTiyin !== null && countedTiyin !== row.amount_tiyin && note.trim().length >= 3;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      if (mode === "accept") {
        await api.post(`/admin/handovers/${row.public_id}/accept/`, { confirmation });
        toast.success(`${row.reference} qabul qilindi — kassaga kirim yozildi`);
      } else if (mode === "dispute") {
        await api.post(`/admin/handovers/${row.public_id}/dispute/`, { counted_amount_tiyin: countedTiyin, note: note.trim() });
        toast.success(`${row.reference} bo'yicha nizo ochildi`);
      } else {
        await api.post(`/admin/handovers/${row.public_id}/cancel/`, { confirmation, reason: note.trim() });
        toast.success(`${row.reference} bekor qilindi`);
      }
      onDone();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  const title = { accept: "Topshiriqni qabul qilish", dispute: "Summa mos emas — nizo ochish", cancel: "Topshiriqni bekor qilish" }[mode];
  const description = {
    accept: `${row.collector} ${formatMoney(row.amount_tiyin)} topshirmoqda. Qabul qilgach kassaga kirim yoziladi va pattachi qoldig'i kamayadi. Qabul qiluvchi: ${actor || "siz"}.`,
    dispute: "Pul kassaga kirmaydi va pattachi javobgarligida qoladi. Nizoni keyin «Nizolar» bo'limida mas'ul xodim hal qiladi.",
    cancel: "Topshiriq bekor qilinadi, pul pattachi qo'lida qoladi. Bu amal auditga sabab bilan yoziladi.",
  }[mode];

  return (
    <Modal
      open
      onClose={onClose}
      title={title}
      description={description}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Yopish</Button>
          <Button type="submit" form="handover-action" variant={mode === "accept" ? "primary" : "danger"} loading={busy} disabled={!ready}>Tasdiqlash</Button>
        </>
      }
    >
      <form id="handover-action" onSubmit={submit} className="space-y-4">
        {mode === "dispute" ? (
          <>
            <Field label={`Sanalgan summa (so'm) — e'lon: ${formatMoney(row.amount_tiyin)}`} required>
              <Input inputMode="decimal" value={counted} onChange={(e) => setCounted(e.target.value)} autoFocus />
            </Field>
            {countedTiyin !== null && countedTiyin === row.amount_tiyin ? (
              <InlineAlert tone="warning">Summa mos — nizo emas, «Qabul qilish» ni tanlang.</InlineAlert>
            ) : countedTiyin !== null ? (
              <p className="num text-xs text-[var(--color-danger)]">Farq: {formatMoney(countedTiyin - row.amount_tiyin)}</p>
            ) : null}
          </>
        ) : null}
        {mode !== "accept" ? (
          <Field label={mode === "dispute" ? "Izoh" : "Sabab"} required hint="Kamida 3 belgi">
            <Textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          </Field>
        ) : null}
        {mode !== "dispute" ? (
          <Field label={`Tasdiqlash uchun topshiriq raqamini kiriting: ${row.reference}`} required>
            <Input value={confirmation} onChange={(e) => setConfirmation(e.target.value.trim())} autoComplete="off" autoFocus={mode === "accept"} />
          </Field>
        ) : null}
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

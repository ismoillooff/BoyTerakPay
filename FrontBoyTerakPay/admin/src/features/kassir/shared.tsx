/**
 * Kassir paneli umumiy qismlari: holat belgisi, sahifa holati o'rami,
 * so'mdan tiyinga summa maydoni, qabul va nizo modallari.
 *
 * Pul faqat butun tiyinda yuboriladi (`uzsToTiyin`); float ishlatilmaydi.
 */

import { useState, type ReactNode } from "react";

import { ApiErrorState } from "@/components/ApiErrorState";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  EmptyState,
  Field,
  InlineAlert,
  Input,
  KeyValueGrid,
  Modal,
  NoResults,
  Select,
  TableSkeleton,
  Textarea,
} from "@/components/ui";
import { DISPUTE_REASONS, HANDOVER_STATUS_LABEL, type HandoverRow } from "@/features/kassir/types";
import { ApiError, api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { formatMoney, uzsToTiyin } from "@/lib/money";

export const BASE = "/cashier";

export function HandoverStatusBadge({ status }: { status: HandoverRow["status"] }) {
  const tone = { PENDING: "warning", CONFIRMED: "success", DISPUTED: "danger", CANCELLED: "neutral" } as const;
  return <Badge value={status} tone={tone[status]} label={HANDOVER_STATUS_LABEL[status]} />;
}

export function errorText(caught: unknown): string {
  if (caught instanceof ApiError) return caught.kind === "validation" || caught.status === 409 ? caught.message : caught.friendlyMessage;
  return "Kutilmagan xatolik yuz berdi.";
}

/** Ro'yxat holatlari: xato (403 → ruxsat yo'q) · yuklanmoqda · filtr natija bermadi · bo'sh. */
export function ListState({
  error,
  loading,
  empty,
  filtersActive,
  onRetry,
  onReset,
  emptyTitle,
  emptyDescription,
  children,
}: {
  error: ApiError | null;
  loading: boolean;
  empty: boolean;
  filtersActive?: boolean;
  onRetry: () => void;
  onReset?: () => void;
  emptyTitle: string;
  emptyDescription?: string;
  children: ReactNode;
}) {
  if (error) return <ApiErrorState error={error} onRetry={onRetry} />;
  if (loading) return <TableSkeleton rows={6} />;
  if (empty) return filtersActive ? <NoResults onReset={onReset} /> : <EmptyState title={emptyTitle} description={emptyDescription} />;
  return <>{children}</>;
}

/** So'mda kiritiladi, tiyinga aylantiriladi. */
export function useMoneyInput(initial = "") {
  const [raw, setRaw] = useState(initial);
  const tiyin = raw.trim() ? uzsToTiyin(raw) : null;
  const invalid = Boolean(raw.trim()) && (tiyin === null || tiyin < 0);
  return { raw, setRaw, tiyin, invalid };
}

// ---------------------------------------------------------------- qabul qilish
export function AcceptModal({
  handover,
  onClose,
  onDone,
}: {
  handover: HandoverRow | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const toast = useToast();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!handover) return null;

  async function submit() {
    if (!handover) return;
    setBusy(true);
    setError(null);
    try {
      await api.post(`${BASE}/handovers/${handover.public_id}/accept/`, { cashier_note: note.trim() });
      toast.success(`${handover.reference} qabul qilindi — ${formatMoney(handover.amount_tiyin)} kassaga kirim qilindi.`);
      setNote("");
      onDone();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={busy ? () => undefined : onClose}
      title="Topshiriqni qabul qilish"
      description="Pulni sanab, e'lon qilingan summaga mosligiga ishonch hosil qiling. Qabul qilingan topshiriq keyin o'zgartirilmaydi."
      footer={
        <>
          <Button variant="secondary" size="md" onClick={onClose} disabled={busy}>Bekor qilish</Button>
          <Button size="md" icon="check" onClick={submit} loading={busy}>Qabul qilish</Button>
        </>
      }
    >
      <KeyValueGrid
        items={[
          { label: "Topshiriq", value: handover.reference, mono: true },
          { label: "Pattachi", value: handover.collector_name },
          { label: "Summa", value: <span className="text-heading font-semibold">{formatMoney(handover.amount_tiyin)}</span>, numeric: true },
          { label: "Yuborilgan", value: formatDateTime(handover.created_at), numeric: true },
          ...(handover.note ? [{ label: "Pattachi izohi", value: handover.note }] : []),
        ]}
      />
      <div className="mt-4">
        <Field label="Izoh" hint="Ixtiyoriy — audit jurnalida saqlanadi">
          <Textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} rows={2} />
        </Field>
      </div>
      {error ? <InlineAlert tone="danger" className="mt-3">{error}</InlineAlert> : null}
    </Modal>
  );
}

// ---------------------------------------------------------------- nizo
export function DisputeModal({
  handover,
  onClose,
  onDone,
}: {
  handover: HandoverRow | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const toast = useToast();
  const counted = useMoneyInput();
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!handover) return null;

  const diff = counted.tiyin === null ? null : counted.tiyin - handover.amount_tiyin;
  const valid = counted.tiyin !== null && !counted.invalid && Boolean(reason) && note.trim().length >= 3;

  async function submit() {
    if (!handover || !valid || counted.tiyin === null) return;
    setBusy(true);
    setError(null);
    try {
      await api.post(`${BASE}/handovers/${handover.public_id}/dispute/`, {
        counted_amount_tiyin: counted.tiyin,
        reason,
        note: note.trim(),
      });
      toast.success(`${handover.reference} bo'yicha nizo ochildi. Administratorga xabar yuborildi.`);
      onDone();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={busy ? () => undefined : onClose}
      title="Nizo ochish"
      description="Pul kassaga kirim qilinmaydi va pattachi qoldig'i o'zgarmaydi — nizoni administrator hal qiladi."
      footer={
        <>
          <Button variant="secondary" size="md" onClick={onClose} disabled={busy}>Bekor qilish</Button>
          <Button variant="danger" size="md" icon="alert" onClick={submit} loading={busy} disabled={!valid}>Nizo ochish</Button>
        </>
      }
    >
      <KeyValueGrid
        items={[
          { label: "Topshiriq", value: handover.reference, mono: true },
          { label: "Pattachi", value: handover.collector_name },
          { label: "E'lon qilingan summa", value: formatMoney(handover.amount_tiyin), numeric: true },
        ]}
      />
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <Field
          label="Haqiqatda sanalgan summa (so'm)"
          required
          error={counted.invalid ? "Faqat raqam kiriting" : undefined}
          hint={diff === null ? "Masalan: 950000" : undefined}
        >
          <Input inputMode="decimal" value={counted.raw} onChange={(e) => counted.setRaw(e.target.value)} autoFocus />
        </Field>
        <div className="min-w-0">
          <span className="mb-1.5 block text-body font-medium">Farq</span>
          <p
            aria-live="polite"
            className={`num flex h-9 items-center rounded-[var(--radius-control)] bg-[var(--color-surface-sunken)] px-3 text-title font-semibold ${
              diff === null ? "text-[var(--color-ink-muted)]" : diff < 0 ? "text-[var(--color-money-negative)]" : diff > 0 ? "text-[var(--color-warning)]" : ""
            }`}
          >
            {diff === null ? "—" : `${diff > 0 ? "+" : diff < 0 ? "−" : ""}${formatMoney(Math.abs(diff))}`}
          </p>
        </div>
        <Field label="Nizo sababi" required>
          <Select value={reason} onChange={(e) => setReason(e.target.value)}>
            <option value="">Tanlang</option>
            {DISPUTE_REASONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
          </Select>
        </Field>
        <div className="sm:col-span-2">
          <Field label="Izoh" required hint="Kamida 3 belgi — administrator shu izoh asosida qaror qiladi">
            <Textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} rows={2} />
          </Field>
        </div>
      </div>
      {diff === 0 ? (
        <InlineAlert tone="warning" className="mt-3">Sanalgan summa e'lon bilan bir xil — nizo o'rniga qabul qilishni ko'rib chiqing.</InlineAlert>
      ) : null}
      {error ? <InlineAlert tone="danger" className="mt-3">{error}</InlineAlert> : null}
    </Modal>
  );
}

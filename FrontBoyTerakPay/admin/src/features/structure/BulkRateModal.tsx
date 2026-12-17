/**
 * Ommaviy tarif o'zgarishi: sektor yoki bozor bo'yicha.
 *
 * Avval PREVIEW (hech narsa yozilmaydi) — har shartnoma uchun eski/yangi
 * tarif va o'tkazib yuborilish sababi. Qo'llash alohida tasdiq bilan; backend
 * har shartnomani `change_rate()` orqali bitta tranzaksiyada o'zgartiradi —
 * biri xato bo'lsa, hech biri o'zgarmaydi. O'tgan (hisoblangan) kunlar
 * hech qachon o'zgarmaydi.
 */

import { useState } from "react";

import { MarketSelect, SectorSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { StatGrid } from "@/components/StatGrid";
import { useToast } from "@/components/Toast";
import { Button, Field, InlineAlert, Input, Modal, Segmented, Table, Td, Th, Tr } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { todayIso } from "@/lib/format";
import { formatMoney, uzsToTiyin } from "@/lib/money";
import type { BulkRatePreview } from "@/lib/types";

export function BulkRateModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [market, setMarket] = useState("");
  const [sector, setSector] = useState("");
  const [mode, setMode] = useState<"set" | "percent">("percent");
  const [value, setValue] = useState("");
  const [validFrom, setValidFrom] = useState(todayIso());
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<BulkRatePreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const numeric = mode === "set" ? uzsToTiyin(value) : /^-?\d+$/.test(value.trim()) ? Number(value.trim()) : null;
  const body = {
    ...(sector ? { sector_id: Number(sector) } : { market_id: Number(market) }),
    mode,
    ...(mode === "set" ? { amount_tiyin: numeric } : { percent: numeric }),
    valid_from: validFrom,
  };
  const inputsReady = Boolean((sector || market) && numeric !== null && validFrom);

  function invalidate() {
    setPreview(null);
    setError(null);
  }

  async function run(apply: boolean) {
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<BulkRatePreview & { applied?: number }>("/admin/rates/bulk-change/", { ...body, preview: !apply, reason: reason.trim() });
      if (apply) {
        toast.success(`${result.applied ?? 0} ta shartnoma tarifi o'zgartirildi`);
        onDone();
      } else {
        setPreview(result);
      }
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.friendlyMessage : "Amal bajarilmadi.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      size="lg"
      onClose={onClose}
      title="Ommaviy tarif o'zgarishi"
      description="Tanlangan sektor yoki bozordagi barcha faol shartnomalar uchun yangi stavka davri. Avval natijani ko'rib chiqing."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Bekor qilish</Button>
          {preview ? (
            <Button variant="danger" loading={busy} disabled={!preview.summary.eligible || reason.trim().length < 3} onClick={() => void run(true)}>
              {preview.summary.eligible} ta shartnomaga qo'llash
            </Button>
          ) : (
            <Button loading={busy} disabled={!inputsReady} onClick={() => void run(false)}>Natijani ko'rish</Button>
          )}
        </>
      }
    >
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Bozor" required><MarketSelect value={market} onChange={(v) => { setMarket(v); setSector(""); invalidate(); }} allLabel="Tanlang" /></Field>
          <Field label="Sektor" hint="Bo'sh qolsa — butun bozor"><SectorSelect marketId={market} value={sector} onChange={(v) => { setSector(v); invalidate(); }} allLabel="Butun bozor" /></Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Usul">
            <Segmented
              label="Usul"
              value={mode}
              onChange={(v) => { setMode(v as "set" | "percent"); setValue(""); invalidate(); }}
              options={[{ value: "percent", label: "Foiz" }, { value: "set", label: "Aniq summa" }]}
            />
          </Field>
          <Field label={mode === "set" ? "Yangi kunlik tarif (so'm)" : "O'zgarish (%), masalan 10 yoki -5"} required>
            <Input inputMode={mode === "set" ? "decimal" : "numeric"} value={value} onChange={(e) => { setValue(e.target.value); invalidate(); }} />
          </Field>
          <Field label="Amal qilish sanasi" required>
            <Input type="date" min={todayIso()} value={validFrom} onChange={(e) => { setValidFrom(e.target.value); invalidate(); }} />
          </Field>
        </div>
        {mode === "percent" ? <p className="text-xs text-[var(--color-ink-muted)]">Foizda yangi tarif butun so'mgacha yaxlitlanadi.</p> : null}

        {preview ? (
          <>
            <StatGrid
              columns={4}
              items={[
                { label: "Shartnomalar", value: preview.summary.contracts },
                { label: "O'zgaradi", value: preview.summary.eligible, tone: "positive" },
                { label: "Kunlik farq", value: formatMoney(preview.summary.daily_delta_tiyin) },
                { label: "Oylik farq (30 kun)", value: formatMoney(preview.summary.monthly_delta_tiyin) },
              ]}
            />
            <div className="scrollbar-thin max-h-72 overflow-auto rounded-[var(--radius-control)] border border-[var(--color-line)]">
              <Table>
                <thead><tr><Th>Joy</Th><Th>Sotuvchi</Th><Th align="right">Hozir</Th><Th align="right">Yangi</Th><Th align="right">Farq</Th><Th>Izoh</Th></tr></thead>
                <tbody>
                  {(preview.results ?? []).map((row) => (
                    <Tr key={row.contract_public_id}>
                      <Td className="num">{row.place}</Td>
                      <Td className="text-xs">{row.seller}</Td>
                      <Td align="right"><MoneyCell tiyin={row.current_tiyin} /></Td>
                      <Td align="right"><MoneyCell tiyin={row.new_tiyin} className="font-medium" /></Td>
                      <Td align="right"><MoneyCell tiyin={row.delta_tiyin} tone="auto" zeroDash /></Td>
                      <Td className="text-xs">{row.eligible ? "o'zgaradi" : <span className="text-[var(--color-warning)]">{row.skip_reason}</span>}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </div>
            <Field label="Sabab" required hint="Har bir shartnoma auditiga «Ommaviy: …» bilan yoziladi">
              <Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={180} />
            </Field>
          </>
        ) : null}
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </div>
    </Modal>
  );
}

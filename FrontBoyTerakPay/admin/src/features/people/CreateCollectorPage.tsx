/** «Pattachi qo'shish» — pattachi faqat biriktirilgan sektorlarni ko'radi. */

import { useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { Icon } from "@/components/Icon";
import { useToast } from "@/components/Toast";
import { Button, Card, Field, FormActions, FormSection, InlineAlert, Input, PageHeader, Select } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { StructureMarket } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export function CreateCollectorPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const { data: structure, loading } = useApi<{ markets: StructureMarket[] }>(
    "/admin/structure/",
  );

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [marketId, setMarketId] = useState("");
  const [sectorIds, setSectorIds] = useState<number[]>([]);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const markets = structure?.markets ?? [];
  const sectors = useMemo(
    () => markets.find((m) => String(m.id) === marketId)?.sectors ?? [],
    [markets, marketId],
  );

  function toggle(id: number) {
    setSectorIds((current) =>
      current.includes(id) ? current.filter((s) => s !== id) : [...current, id],
    );
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (sectorIds.length === 0) {
      setError("Kamida bitta sektor tanlang.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.post("/admin/collectors/", {
        full_name: fullName,
        phone,
        market_id: Number(marketId),
        sector_ids: sectorIds,
        notes,
      });
      toast.success(`${fullName} qo'shildi.`);
      navigate("/collectors");
    } catch (caught) {
      const message =
        caught instanceof ApiError
          ? caught.kind === "validation"
            ? caught.message
            : caught.friendlyMessage
          : "Xatolik yuz berdi.";
      setError(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Pattachi qo'shish"
        description="Pattachi faqat unga biriktirilgan sektorlarni ko'radi — bu backendda majburlanadi"
      />

      <Card className="max-w-4xl">
        <form onSubmit={handleSubmit} noValidate>
          <FormSection title="Pattachi" description="Telefon — login. Pattachi botda shu raqam bilan o'zini tasdiqlaydi.">
            <Field label="F.I.SH" required>
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} required autoFocus />
            </Field>
            <Field label="Telefon" hint="Har qanday formatda: 90 123 45 67" required>
              <Input type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+998 __ ___ __ __" required />
            </Field>
          </FormSection>

          <FormSection
            title="Hudud"
            description="Pattachi faqat biriktirilgan sektorlardagi savdo joylarini ko'radi va faqat ulardan naqd qabul qiladi."
          >
            <Field label="Bozor" required>
              <Select
                value={marketId}
                onChange={(e) => {
                  setMarketId(e.target.value);
                  setSectorIds([]);
                }}
                disabled={loading}
                required
              >
                <option value="">Tanlang</option>
                {markets.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="hidden sm:block" aria-hidden="true" />

            <fieldset className="min-w-0 sm:col-span-2">
              <legend className="mb-1.5 flex w-full items-center justify-between text-body font-medium">
                <span>
                  Sektorlar
                  <span className="ml-0.5 text-[var(--color-danger)]" aria-hidden="true">*</span>
                </span>
                {sectors.length ? (
                  <span className="num text-caption font-normal text-[var(--color-ink-muted)]" aria-live="polite">
                    {sectorIds.length} / {sectors.length} tanlandi
                  </span>
                ) : null}
              </legend>
              {sectors.length === 0 ? (
                <p className="rounded-[var(--radius-control)] border border-dashed border-[var(--color-line-strong)] px-3 py-2.5 text-body text-[var(--color-ink-muted)]">
                  Avval bozorni tanlang — uning sektorlari shu yerda chiqadi.
                </p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {sectors.map((sector) => {
                    const active = sectorIds.includes(sector.id);
                    return (
                      <button
                        key={sector.id}
                        type="button"
                        aria-pressed={active}
                        onClick={() => toggle(sector.id)}
                        className={`inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-control)] border px-3 text-body transition-colors duration-150 ${
                          active
                            ? "border-[var(--color-brand)] bg-[var(--color-brand-soft)] font-medium text-[var(--color-brand-ink)]"
                            : "border-[var(--color-line)] bg-[var(--color-surface)] text-[var(--color-ink-soft)] hover:border-[var(--color-line-strong)]"
                        }`}
                      >
                        <Icon name={active ? "check" : "plus"} size={13} />
                        {sector.code} — {sector.name}
                      </button>
                    );
                  })}
                </div>
              )}
            </fieldset>

            <div className="sm:col-span-2">
              <Field label="Izoh" hint="Ixtiyoriy">
                <Input value={notes} onChange={(e) => setNotes(e.target.value)} />
              </Field>
            </div>
          </FormSection>

          {error ? (
            <InlineAlert tone="danger" className="mt-4">
              {error}
            </InlineAlert>
          ) : null}

          <FormActions>
            <Button type="button" variant="secondary" onClick={() => navigate("/collectors")} disabled={busy}>
              Bekor qilish
            </Button>
            <Button type="submit" loading={busy} icon="check">
              Pattachini yaratish
            </Button>
          </FormActions>
        </form>
      </Card>
    </>
  );
}

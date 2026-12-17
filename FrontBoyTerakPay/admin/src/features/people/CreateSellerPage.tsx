/** «Sotuvchi qo'shish» — User + Tenant + Shartnoma + Rol bitta tranzaksiyada. */

import { useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { useToast } from "@/components/Toast";
import { Button, Card, Field, FormActions, FormSection, InlineAlert, Input, PageHeader, Select } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { todayIso } from "@/lib/format";
import { formatUzs, uzsToTiyin } from "@/lib/money";
import type { StructureMarket } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export function CreateSellerPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const { data: structure, loading } = useApi<{ markets: StructureMarket[] }>(
    "/admin/structure/",
  );

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [marketId, setMarketId] = useState("");
  const [sectorId, setSectorId] = useState("");
  const [placeId, setPlaceId] = useState("");
  const [rate, setRate] = useState("");
  const [startDate, setStartDate] = useState(todayIso());
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const markets = structure?.markets ?? [];
  const sectors = useMemo(
    () => markets.find((m) => String(m.id) === marketId)?.sectors ?? [],
    [markets, marketId],
  );
  // Faqat BO'SH joylar — band joyga ikkinchi shartnoma ochilmaydi.
  const places = useMemo(
    () =>
      (sectors.find((s) => String(s.id) === sectorId)?.places ?? []).filter(
        (p) => !p.is_occupied,
      ),
    [sectors, sectorId],
  );

  const rateTiyin = uzsToTiyin(rate);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (rateTiyin === null || rateTiyin <= 0) {
      setError("Kunlik ijara summasi noto'g'ri.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.post("/admin/sellers/", {
        full_name: fullName,
        phone,
        market_place_id: Number(placeId),
        daily_rate_tiyin: rateTiyin,
        start_date: startDate,
        notes,
      });
      toast.success(`${fullName} qo'shildi. Endi u botda telefonini tasdiqlaydi.`);
      navigate("/sellers");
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
        title="Sotuvchi qo'shish"
        description="Hisob yaratiladi va «Taklif qilingan» holatida turadi. Sotuvchi Telegram botda telefonini tasdiqlagach faollashadi."
      />

      <Card className="max-w-4xl">
        <form onSubmit={handleSubmit} noValidate>
          <FormSection title="Sotuvchi" description="Telefon — login. Sotuvchi botda shu raqam bilan o'zini tasdiqlaydi.">
            <Field label="F.I.SH" required>
              <Input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
                autoFocus
              />
            </Field>
            <Field label="Telefon" hint="Har qanday formatda: 90 123 45 67" required>
              <Input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+998 __ ___ __ __"
                required
              />
            </Field>
          </FormSection>

          <FormSection title="Savdo joyi" description="Faqat bo'sh joylar ko'rsatiladi — band joyga ikkinchi shartnoma ochilmaydi.">
            <Field label="Bozor" required>
              <Select
                value={marketId}
                onChange={(e) => {
                  setMarketId(e.target.value);
                  setSectorId("");
                  setPlaceId("");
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
            <Field label="Sektor" required>
              <Select
                value={sectorId}
                onChange={(e) => {
                  setSectorId(e.target.value);
                  setPlaceId("");
                }}
                disabled={!marketId}
                required
              >
                <option value="">Tanlang</option>
                {sectors.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} — {s.name}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="sm:col-span-2">
              <Field
                label="Savdo joyi"
                hint={sectorId ? `${places.length} ta bo'sh joy` : undefined}
                required
              >
                <Select
                  value={placeId}
                  onChange={(e) => setPlaceId(e.target.value)}
                  disabled={!sectorId}
                  required
                >
                  <option value="">Tanlang</option>
                  {places.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
          </FormSection>

          <FormSection title="Ijara shartlari" description="Kunlik hisoblash shu summa va sanadan boshlanadi.">
            <Field
              label="Kunlik ijara"
              hint={
                rateTiyin !== null && rateTiyin > 0
                  ? `${formatUzs(rateTiyin)} so'm / kun`
                  : "so'mda, masalan 50000"
              }
              error={rate && rateTiyin === null ? "Faqat raqam kiriting" : undefined}
              required
            >
              <Input
                inputMode="decimal"
                value={rate}
                onChange={(e) => setRate(e.target.value)}
                placeholder="50000"
                required
              />
            </Field>
            <Field label="Ijara boshlanish sanasi" required>
              <Input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                required
              />
            </Field>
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
            <Button type="button" variant="secondary" onClick={() => navigate("/sellers")} disabled={busy}>
              Bekor qilish
            </Button>
            <Button type="submit" loading={busy} icon="check">
              Sotuvchini yaratish
            </Button>
          </FormActions>
        </form>
      </Card>
    </>
  );
}

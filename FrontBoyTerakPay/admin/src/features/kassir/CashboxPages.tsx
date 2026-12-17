import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { DateRangeFilter } from "@/components/DateRangeFilter";
import { MoneyCell } from "@/components/MoneyCell";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  Card,
  Field,
  FilterBar,
  FormActions,
  FormSection,
  InlineAlert,
  Input,
  MetricCard,
  PageHeader,
  Pagination,
  Section,
  Select,
  Table,
  Td,
  Textarea,
  Th,
  Tr,
  Truncate,
} from "@/components/ui";
import { BASE, ListState, errorText, useMoneyInput } from "@/features/kassir/shared";
import type { DepositRow, KassirCollector, LedgerRow, Page } from "@/features/kassir/types";
import { api, qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { formatDateTime, todayIso } from "@/lib/format";
import { formatMoney, formatUzs, uzsToTiyin } from "@/lib/money";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;
const TYPE_TONE: Record<string, "success" | "online" | "warning" | "danger"> = {
  HANDOVER: "success", DEPOSIT: "online", ADJUSTMENT: "warning", REVERSAL: "danger",
};

// ================================================================ kassa jurnali
export function KassirCashboxPage() {
  const [from, setFrom] = useUrlParam("date_from");
  const [to, setTo] = useUrlParam("date_to");
  const [type, setType] = useUrlParam("type");
  const [collector, setCollector] = useUrlParam("collector");
  const [minUzs, setMinUzs] = useUrlParam("min");
  const [maxUzs, setMaxUzs] = useUrlParam("max");
  const [page, setPage] = useUrlParam("page", "1");
  const amountMin = minUzs ? uzsToTiyin(minUzs) : null;
  const amountMax = maxUzs ? uzsToTiyin(maxUzs) : null;

  const list = useApi<Page<LedgerRow> & { balance_tiyin: number; types: Array<{ value: string; label: string }> }>(
    `${BASE}/cashbox/entries/${qs({ date_from: from, date_to: to, type, collector, amount_min: amountMin ?? "", amount_max: amountMax ?? "", page })}`,
  );
  const collectors = useApi<{ results: KassirCollector[] }>(`${BASE}/collectors/`);
  const rows = list.data?.results ?? [];
  const active = [from, to, type, collector, minUzs, maxUzs].filter(Boolean).length;
  function reset() {
    for (const set of [setFrom, setTo, setType, setCollector, setMinUzs, setMaxUzs]) set("");
  }

  return (
    <>
      <PageHeader title="Kassa jurnali" description="Har bir kirim va chiqim — o'zgartirilmaydi va o'chirilmaydi. Qoldiq jurnal yig'indisidan hisoblanadi." />
      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <MetricCard label="Joriy kassa qoldig'i" icon="cashbox" tone="cash" loading={list.initialLoading}
          value={list.data ? formatUzs(list.data.balance_tiyin) : "—"} unit="so'm" />
      </div>
      <Card padded={false}>
        <FilterBar activeCount={active} onReset={reset} resultCount={list.data?.count ?? null}>
          <Select className="w-44" aria-label="Amal turi" value={type} onChange={(e) => { setType(e.target.value); setPage("1"); }}>
            <option value="">Barcha turlar</option>
            {(list.data?.types ?? []).map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
          </Select>
          <Select className="w-52" aria-label="Pattachi" value={collector} onChange={(e) => { setCollector(e.target.value); setPage("1"); }}>
            <option value="">Barcha pattachilar</option>
            {(collectors.data?.results ?? []).map((c) => <option key={c.public_id} value={c.public_id}>{c.full_name}</option>)}
          </Select>
          <Input className="w-32" inputMode="decimal" placeholder="Min so'm" aria-label="Minimal summa (so'm)" value={minUzs} onChange={(e) => { setMinUzs(e.target.value); setPage("1"); }} />
          <Input className="w-32" inputMode="decimal" placeholder="Max so'm" aria-label="Maksimal summa (so'm)" value={maxUzs} onChange={(e) => { setMaxUzs(e.target.value); setPage("1"); }} />
          <DateRangeFilter from={from} to={to} onChange={(n) => { setFrom(n.from); setTo(n.to); setPage("1"); }} />
        </FilterBar>
        <ListState error={list.error} loading={list.initialLoading} empty={!rows.length} filtersActive={active > 0}
          onRetry={list.reload} onReset={reset} emptyTitle="Kassa jurnali bo'sh" emptyDescription="Birinchi topshiriq qabul qilinganda yozuv paydo bo'ladi.">
          <Table sticky>
            <caption className="sr-only">Kassa jurnali</caption>
            <thead>
              <tr><Th>Vaqt</Th><Th>Amal</Th><Th align="right">Kirim</Th><Th align="right">Chiqim</Th><Th align="right">Qoldiq</Th><Th>Manba</Th><Th>Kim</Th><Th>Izoh</Th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <Tr key={r.public_id}>
                  <Td className="num whitespace-nowrap text-caption">{formatDateTime(r.created_at)}</Td>
                  <Td><Badge value={r.entry_type} tone={TYPE_TONE[r.entry_type] ?? "neutral"} label={r.entry_type_label} /></Td>
                  <Td align="right"><MoneyCell tiyin={r.in_tiyin} tone="positive" zeroDash /></Td>
                  <Td align="right"><MoneyCell tiyin={r.out_tiyin} tone="negative" zeroDash /></Td>
                  <Td align="right"><MoneyCell tiyin={r.balance_after_tiyin} className="font-semibold" /></Td>
                  <Td className="text-caption">
                    {r.source?.type === "HANDOVER" && r.source.public_id ? (
                      <Link to={`/kassir/handovers/${r.source.public_id}`} className="font-mono text-[var(--color-brand)] hover:underline">{r.source.label}</Link>
                    ) : r.source ? <span>{r.source.label}</span> : "—"}
                    {r.source?.collector_name ? <span className="block text-[var(--color-ink-muted)]">{r.source.collector_name}</span> : null}
                  </Td>
                  <Td className="text-caption">{r.actor_name}</Td>
                  <Td className="text-caption"><Truncate max="16rem">{r.note}</Truncate></Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination count={list.data?.count ?? 0} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(p) => setPage(String(p))} />
        </ListState>
      </Card>
    </>
  );
}

// ================================================================ bankka topshirish
function newKey() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `dep-${Date.now()}-${Math.random()}`;
}

export function KassirBankDepositsPage() {
  const toast = useToast();
  const [page, setPage] = useState(1);
  const list = useApi<Page<DepositRow> & { balance_tiyin: number }>(`${BASE}/bank-deposits/${qs({ page })}`);
  const amount = useMoneyInput();
  const [date, setDate] = useState(todayIso());
  const [doc, setDoc] = useState("");
  const [recipient, setRecipient] = useState("");
  const [note, setNote] = useState("");
  // Bir forma = bitta idempotentlik kaliti: ikki marta bosish ikki chiqim yaratmaydi.
  const [key, setKey] = useState(newKey);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const balance = list.data?.balance_tiyin ?? null;

  const problems = useMemo(() => {
    const p: Record<string, string> = {};
    if (amount.invalid) p.amount = "Faqat raqam kiriting";
    else if (amount.tiyin !== null && amount.tiyin <= 0) p.amount = "Summa musbat bo'lishi kerak";
    else if (amount.tiyin !== null && balance !== null && amount.tiyin > balance) p.amount = `Kassada ${formatMoney(balance)} bor — undan ko'p topshirib bo'lmaydi`;
    if (date > todayIso()) p.date = "Kelajak sana bo'lishi mumkin emas";
    return p;
  }, [amount.invalid, amount.tiyin, balance, date]);
  const ready = amount.tiyin !== null && amount.tiyin > 0 && doc.trim().length >= 2 && recipient.trim().length >= 2 && !Object.keys(problems).length;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!ready || amount.tiyin === null) return;
    setBusy(true);
    setError(null);
    try {
      await api.post(`${BASE}/bank-deposits/`, {
        amount_tiyin: amount.tiyin, deposited_on: date, document_reference: doc.trim(),
        recipient: recipient.trim(), note: note.trim(), idempotency_key: key,
      });
      toast.success(`${formatMoney(amount.tiyin)} bankka topshirildi — kassadan chiqim yozildi.`);
      amount.setRaw(""); setDoc(""); setRecipient(""); setNote(""); setDate(todayIso());
      setKey(newKey());
      list.reload();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  const rows = list.data?.results ?? [];
  return (
    <>
      <PageHeader title="Bankka topshirish" description="Kassadagi naqdni bankka (inkassatsiya) topshirish. Kassadan chiqim sifatida yoziladi va audit jurnalida qoladi." />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card>
          <form onSubmit={submit} noValidate>
            <FormSection title="Topshirish" description={balance === null ? "Kassa qoldig'i yuklanmoqda…" : `Kassada: ${formatMoney(balance)}`}>
              <Field label="Summa (so'm)" required error={problems.amount}>
                <Input inputMode="decimal" value={amount.raw} onChange={(e) => amount.setRaw(e.target.value)} placeholder="Masalan: 5000000" />
              </Field>
              <Field label="Sana" required error={problems.date}>
                <Input type="date" value={date} max={todayIso()} onChange={(e) => setDate(e.target.value)} />
              </Field>
              <Field label="Hujjat / kvitansiya raqami" required hint="Bank ko'chirmasi bilan solishtirish uchun">
                <Input value={doc} onChange={(e) => setDoc(e.target.value)} maxLength={100} />
              </Field>
              <Field label="Kimga topshirildi" required hint="Bank, filial yoki inkassator F.I.Sh.">
                <Input value={recipient} onChange={(e) => setRecipient(e.target.value)} maxLength={100} />
              </Field>
              <div className="sm:col-span-2">
                <Field label="Izoh" hint="Ixtiyoriy">
                  <Textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} rows={2} />
                </Field>
              </div>
            </FormSection>
            {error ? <InlineAlert tone="danger" className="mt-4">{error}</InlineAlert> : null}
            <FormActions>
              <Button type="submit" size="md" icon="wallet" loading={busy} disabled={!ready}>
                {amount.tiyin ? `${formatMoney(amount.tiyin)} topshirish` : "Topshirish"}
              </Button>
            </FormActions>
          </form>
        </Card>
        <Section title="Oxirgi topshirishlar" bodyClassName="p-0">
          <ListState error={list.error} loading={list.initialLoading} empty={!rows.length} onRetry={list.reload}
            emptyTitle="Hali bankka topshirilmagan">
            <Table>
              <thead><tr><Th>Vaqt</Th><Th align="right">Summa</Th><Th>Hujjat</Th><Th>Kim</Th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <Tr key={r.public_id}>
                    <Td className="num text-caption">{formatDateTime(r.created_at)}</Td>
                    <Td align="right"><MoneyCell tiyin={r.amount_tiyin} tone="online" className="font-semibold" /></Td>
                    <Td className="text-caption"><Truncate max="16rem">{r.note}</Truncate></Td>
                    <Td className="text-caption">{r.actor_name}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={list.data?.count ?? 0} page={page} pageSize={PAGE_SIZE} onChange={setPage} />
          </ListState>
        </Section>
      </div>
    </>
  );
}

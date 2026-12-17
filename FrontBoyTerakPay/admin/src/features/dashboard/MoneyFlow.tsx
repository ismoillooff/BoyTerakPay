/**
 * Pul oqimi diagrammasi (Sankey uslubida, yengil SVG).
 *
 *   Sotuvchilar ─┬─ Click ──┐
 *                ├─ Payme ──┼─ Online (provayder)
 *                ├─ Boshqa ─┘
 *                └─ Naqd ── Pattachilar ── Kassaga topshirildi ── Kassa
 *
 * Davr oqimlari (tushum, topshirildi) va JORIY qoldiqlar (qo'ldagi naqd,
 * yo'ldagi topshiriq, kassa balansi) alohida belgilangan — ularni bir
 * chiziqda qo'shish noto'g'ri bo'lardi.
 */

import { Link } from "react-router-dom";

import type { MoneyFlow } from "@/lib/analytics";
import { formatUzs, formatUzsShort } from "@/lib/money";

interface Node {
  key: string;
  label: string;
  value: number;
  color: string;
  href?: string;
  note?: string;
}

function NodeCard({ node, total }: { node: Node; total: number }) {
  const share = total > 0 ? Math.round((node.value / total) * 100) : null;
  const inner = (
    <>
      <span className="flex items-center gap-1.5 text-[11.5px] text-[var(--color-ink-soft)]">
        <span className="h-2 w-2 rounded-sm" style={{ background: node.color }} aria-hidden="true" />
        {node.label}
      </span>
      <span className="num block text-[14px] font-semibold">{formatUzsShort(node.value)}</span>
      {node.note ? <span className="block text-[10.5px] text-[var(--color-ink-muted)]">{node.note}</span> : share !== null ? (
        <span className="num block text-[10.5px] text-[var(--color-ink-muted)]">{share}%</span>
      ) : null}
    </>
  );
  const cls = "block rounded-md border border-[var(--color-line)] bg-[var(--color-surface)] px-2.5 py-1.5";
  return node.href ? (
    <Link to={node.href} className={`${cls} hover:border-[var(--color-line-strong)]`} title={`${node.label}: ${formatUzs(node.value)} so'm`}>
      {inner}
    </Link>
  ) : (
    <div className={cls} title={`${node.label}: ${formatUzs(node.value)} so'm`}>{inner}</div>
  );
}

function Band({ value, max, color }: { value: number; max: number; color: string }) {
  const thickness = max > 0 ? Math.max(2, Math.round((value / max) * 22)) : 2;
  return (
    <div className="flex min-w-3 flex-1 items-center" aria-hidden="true">
      <div className="w-full rounded-full" style={{ height: thickness, background: color, opacity: value > 0 ? 0.55 : 0.15 }} />
    </div>
  );
}

export function MoneyFlowDiagram({ data, query }: { data: MoneyFlow; query: string }) {
  const f = data.flow;
  const total = f.total_tiyin;
  const max = Math.max(total, 1);
  const channels: Node[] = [
    { key: "CLICK", label: "Click", value: f.click_tiyin, color: "var(--color-series-click)", href: `/payments?provider=CLICK&status=CONFIRMED&${query}` },
    { key: "PAYME", label: "Payme", value: f.payme_tiyin, color: "var(--color-series-payme)", href: `/payments?provider=PAYME&status=CONFIRMED&${query}` },
    ...(f.other_online_tiyin ? [{ key: "OTHER", label: "Boshqa online", value: f.other_online_tiyin, color: "var(--color-series-other)" }] : []),
    { key: "CASH", label: "Naqd", value: f.cash_tiyin, color: "var(--color-series-cash)", href: `/payments?method=CASH&status=CONFIRMED&${query}` },
  ];
  const chain = data.cash_chain;

  return (
    <div>
      <div className="scrollbar-thin overflow-x-auto pb-1">
        <div className="grid min-w-[760px] grid-cols-[150px_minmax(24px,1fr)_150px_minmax(24px,1fr)_minmax(150px,1.2fr)] items-center gap-y-2">
          {/* 1-ustun: sotuvchilar */}
          <div className="self-center" style={{ gridColumn: 1, gridRow: `1 / span ${channels.length}` }}>
            <NodeCard node={{ key: "sellers", label: "Sotuvchilar to'ladi", value: total, color: "var(--color-series-total)", note: "davrdagi tushum" }} total={0} />
          </div>
          {channels.map((node, index) => (
            <div key={node.key} className="contents">
              <div style={{ gridColumn: 2, gridRow: index + 1 }}>
                <Band value={node.value} max={max} color={node.color} />
              </div>
              <div style={{ gridColumn: 3, gridRow: index + 1 }}>
                <NodeCard node={node} total={total} />
              </div>
              <div style={{ gridColumn: 4, gridRow: index + 1 }}>
                <Band value={node.value} max={max} color={node.color} />
              </div>
              <div style={{ gridColumn: 5, gridRow: index + 1 }}>
                {node.key === "CASH" ? (
                  chain ? (
                    <div className="flex flex-wrap items-center gap-1.5 text-[11.5px]">
                      <span className="rounded-md border border-dashed border-[var(--color-line-strong)] px-2 py-1">
                        Topshirildi (davr) <b className="num">{formatUzsShort(f.handed_over_confirmed_tiyin ?? 0)}</b>
                      </span>
                      <span aria-hidden="true">→</span>
                      <span className="rounded-md border border-dashed border-[var(--color-line-strong)] px-2 py-1">
                        Kassaga kirim <b className="num">{formatUzsShort(f.cashbox_inflow_tiyin ?? 0)}</b>
                      </span>
                    </div>
                  ) : (
                    <span className="text-[11.5px] text-[var(--color-ink-muted)]">Naqd zanjiri bu qamrovda mavjud emas</span>
                  )
                ) : node.key === "CLICK" ? (
                  <span className="text-[11.5px] text-[var(--color-ink-muted)]">Online — provayder orqali to'g'ridan-to'g'ri hisobga</span>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      </div>
      {chain ? (
        <div className="mt-4 grid gap-2 border-t border-[var(--color-line)] pt-3 sm:grid-cols-4">
          {[
            { label: "Pattachilar qo'lida", value: chain.collector_cash_in_hand_tiyin, href: "/collectors?sort=-cash_in_hand_tiyin" },
            { label: "Yo'lda (kutilayotgan topshiriq)", value: chain.pending_handovers_tiyin, href: "/handovers?status=PENDING" },
            { label: "Nizoli topshiriq", value: chain.disputed_handovers_tiyin, href: "/handovers?status=DISPUTED" },
            { label: "Kassa balansi", value: chain.cashbox_balance_tiyin, href: "/cashbox" },
          ].map((item) => (
            <Link key={item.label} to={item.href} className="rounded-md px-2 py-1.5 hover:bg-[var(--color-surface-muted)]">
              <span className="block text-[11.5px] text-[var(--color-ink-muted)]">{item.label}</span>
              <span className="num block text-[14px] font-semibold">{formatUzs(item.value)} <span className="text-[11px] font-normal text-[var(--color-ink-muted)]">so'm</span></span>
            </Link>
          ))}
          <p className="text-[11px] text-[var(--color-ink-muted)] sm:col-span-4">
            Pastdagi qiymatlar — joriy qoldiq (davrga bog'liq emas). Yuqoridagi oqim — tanlangan davr.
          </p>
        </div>
      ) : null}
    </div>
  );
}

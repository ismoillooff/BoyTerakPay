import { Link } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { MoneyCell } from "@/components/MoneyCell";
import { ButtonLink, EmptyState, InlineAlert, MetricCard, PageHeader, Section, Skeleton } from "@/components/ui";
import { BASE, HandoverStatusBadge } from "@/features/kassir/shared";
import type { HandoverRow, KassirDashboard } from "@/features/kassir/types";
import { formatAgo, formatDateTime } from "@/lib/format";
import { formatUzs } from "@/lib/money";
import { useApi } from "@/lib/useApi";

function RecentList({ rows, empty }: { rows: HandoverRow[]; empty: string }) {
  if (!rows.length) return <EmptyState compact icon="check" title={empty} />;
  return (
    <ul className="divide-y divide-[var(--color-line-soft)]">
      {rows.map((h) => (
        <li key={h.public_id}>
          <Link to={`/kassir/handovers/${h.public_id}`} className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-[var(--color-surface-muted)]">
            <span className="min-w-0">
              <span className="block truncate text-body font-medium">{h.collector_name}</span>
              <span className="block text-caption text-[var(--color-ink-muted)]">
                <span className="font-mono">{h.reference}</span> · {formatDateTime(h.confirmed_at ?? h.disputed_at ?? h.created_at)}
              </span>
            </span>
            <span className="flex shrink-0 flex-col items-end gap-1">
              <MoneyCell tiyin={h.amount_tiyin} className="text-body font-semibold" />
              <HandoverStatusBadge status={h.status} />
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function KassirDashboardPage() {
  const { data, initialLoading, error, reload, refreshing } = useApi<KassirDashboard>(`${BASE}/dashboard/`, { refreshMs: 60_000 });

  if (error) return <Section title="Dashboard"><ApiErrorState error={error} onRetry={reload} /></Section>;
  const d = data;
  const loading = initialLoading;

  return (
    <>
      <PageHeader
        title="Bugungi kassa"
        description={d ? `${d.as_of.split("-").reverse().join(".")} holatiga${refreshing ? " · yangilanmoqda…" : ""}` : "Yuklanmoqda…"}
        actions={
          <>
            <ButtonLink to="/kassir/handovers?status=PENDING" variant="primary" size="md" icon="handover">Topshiriqlarni qabul qilish</ButtonLink>
            <ButtonLink to="/kassir/bank-deposits" size="md" icon="wallet">Bankka topshirish</ButtonLink>
            <ButtonLink to="/kassir/day-close" size="md" icon="report">Kunni yopish</ButtonLink>
          </>
        }
      />

      {d && d.stale_pending_count > 0 ? (
        <InlineAlert tone="warning" className="mb-4" title={`${d.stale_pending_count} ta topshiriq 24 soatdan beri kutilmoqda`}>
          Eng eskisi {formatAgo(d.oldest_pending_at)} yuborilgan. <Link to="/kassir/handovers?status=PENDING" className="font-medium text-[var(--color-brand)] hover:underline">Ko'rib chiqish</Link>
        </InlineAlert>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <MetricCard label="Bugun qabul qilindi" icon="check" tone="positive" loading={loading}
          value={d ? formatUzs(d.today_received_tiyin) : "—"} unit="so'm" hint={d ? `${d.confirmed_today.count} ta topshiriq` : undefined} href="/kassir/cashbox" />
        <MetricCard label="Kutilayotgan topshiriqlar" icon="clock" tone={d?.pending.count ? "warning" : "muted"} loading={loading}
          value={d ? d.pending.count : "—"} hint={d ? `${formatUzs(d.pending.amount_tiyin)} so'm yo'lda` : undefined} href="/kassir/handovers?status=PENDING" />
        <MetricCard label="Nizoli topshiriqlar" icon="dispute" tone={d?.disputed.count ? "negative" : "muted"} loading={loading}
          value={d ? d.disputed.count : "—"} hint={d ? `${formatUzs(d.disputed.amount_tiyin)} so'm` : undefined} href="/kassir/disputes" />
        <MetricCard label="Kassa qoldig'i" icon="cashbox" tone="cash" loading={loading}
          value={d ? formatUzs(d.cashbox_balance_tiyin) : "—"} unit="so'm" href="/kassir/cashbox" />
        <MetricCard label="Bugun bankka topshirildi" icon="wallet" tone="online" loading={loading}
          value={d ? formatUzs(d.deposited_today_tiyin) : "—"} unit="so'm" href="/kassir/bank-deposits" />
        <MetricCard label="O'qilmagan xabarlar" icon="bell" tone={d?.unread_notifications ? "warning" : "muted"} loading={loading}
          value={d ? d.unread_notifications : "—"} href="/kassir/notifications" />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Section title="Oxirgi qabul qilinganlar" bodyClassName="p-0"
          actions={<Link to="/kassir/handovers?status=CONFIRMED" className="-my-1 inline-flex min-h-6 items-center text-caption font-medium text-[var(--color-brand)] hover:underline">Barchasi</Link>}>
          {loading ? <div className="space-y-2 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
            : <RecentList rows={d?.recent_confirmed ?? []} empty="Hali qabul qilingan topshiriq yo'q" />}
        </Section>
        <Section title="Oxirgi nizolar" bodyClassName="p-0"
          actions={<Link to="/kassir/disputes?state=all" className="-my-1 inline-flex min-h-6 items-center text-caption font-medium text-[var(--color-brand)] hover:underline">Barchasi</Link>}>
          {loading ? <div className="space-y-2 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
            : <RecentList rows={d?.recent_disputes ?? []} empty="Nizo yo'q" />}
        </Section>
      </div>
    </>
  );
}

/**
 * Shaxsga bog'liq audit: hisobi ustidagi amallar, u o'zi bajargan amallar va
 * uning pul yozuvlari (topshiriq, naqd e'lon). Backend: `GET admin/users/<uuid>/audit/`.
 */

import { useState } from "react";

import { ApiErrorState } from "@/components/ApiErrorState";
import { Card, EmptyState, FilterBar, NoPermission, Pagination, Segmented, Select, TableSkeleton } from "@/components/ui";
import { AuditTable, useAuditLabels } from "@/features/audit/AuditPage";
import { AUDIT_CHANNEL_OPTIONS } from "@/features/audit/channels";
import { useAuth } from "@/features/auth/AuthProvider";
import { qs } from "@/lib/api";
import type { AuditRow, Paginated } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

export function UserAuditPanel({ userId }: { userId: string }) {
  const { can } = useAuth();
  const allowed = can("audit.view");
  const labels = useAuditLabels();
  const [category, setCategory] = useState("all");
  const [channel, setChannel] = useState("");
  const [page, setPage] = useState(1);
  const { data, initialLoading, error, reload } = useApi<Paginated<AuditRow>>(
    allowed
      ? `/admin/users/${userId}/audit/${qs({ category: category === "all" ? "" : category, channel, page, page_size: PAGE_SIZE })}`
      : null,
  );

  if (!allowed) return <Card><NoPermission description="Audit tarixi audit.view ruxsatini talab qiladi." /></Card>;

  return (
    <Card padded={false}>
      <FilterBar resultCount={data?.count ?? null}>
        <Segmented
          label="Audit turi"
          value={category}
          onChange={(value) => { setCategory(value); setPage(1); }}
          options={[
            { value: "all", label: "Barchasi" },
            { value: "money", label: "Pul" },
            { value: "roles", label: "Rol va hisob" },
            { value: "access", label: "Kirish" },
          ]}
        />
        {/* Faoliyat timeline: Telegram callback / Mini App / admin amali alohida. */}
        <Select className="w-44" aria-label="Kanal" value={channel} onChange={(e) => { setChannel(e.target.value); setPage(1); }}>
          <option value="">Barcha kanallar</option>
          {AUDIT_CHANNEL_OPTIONS.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </Select>
      </FilterBar>
      {error ? (
        <ApiErrorState error={error} title="Audit yuklanmadi" onRetry={reload} />
      ) : initialLoading ? (
        <TableSkeleton rows={6} />
      ) : !data?.results.length ? (
        <EmptyState compact title="Hodisa yo'q" description="Bu turdagi audit yozuvi topilmadi." />
      ) : (
        <>
          <AuditTable rows={data.results} labels={labels} />
          <Pagination count={data.count} page={page} pageSize={PAGE_SIZE} onChange={setPage} />
        </>
      )}
    </Card>
  );
}

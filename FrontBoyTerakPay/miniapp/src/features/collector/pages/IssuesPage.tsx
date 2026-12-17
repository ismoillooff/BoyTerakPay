/**
 * Murojaatlar (27-bo'lim).
 *
 * Pattachi o'zi yuborgan muammolarni va ularning holatini kuzatadi —
 * «yubordim va yo'qoldi» hissi bo'lmasligi kerak.
 */

import { useMemo, useState } from "react";

import { paths } from "@/features/collector/api";
import { IssueSheet } from "@/features/collector/components/IssueSheet";
import { Page, Stack } from "@/features/collector/components/Page";
import { Callout, SectionHeader } from "@/features/collector/components/ui";
import type { IssueMeta, IssueRow } from "@/features/collector/types";
import { usePagedList } from "@/features/collector/usePagedList";
import { formatDateTime } from "@/shared/lib/format";
import { useResource } from "@/shared/lib/useResource";
import { Icon } from "@/shared/ui/icons";
import { ChipRow } from "@/shared/ui/primitives";
import { EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

const FILTERS = [
  { value: "open", label: "Ochiq" },
  { value: "RESOLVED", label: "Hal qilingan" },
  { value: "", label: "Barchasi" },
];

export function IssuesPage() {
  const [status, setStatus] = useState("open");
  const [creating, setCreating] = useState(false);

  const path = useMemo(() => paths.issues({ status }), [status]);
  const list = usePagedList<IssueRow>(path);
  // Kategoriya nomlari — IssueSheet ishlatadigan o'sha backend ro'yxatidan.
  const meta = useResource<IssueMeta>(paths.issuesMeta());
  const categoryLabel = (value: string) =>
    meta.data?.categories.find((item) => item.value === value)?.label ?? value;

  return (
    <Page title="Murojaatlar" subtitle="Ma'muriyatga bildirilgan masalalar" back>
      <Stack gap="lg">
        <button type="button" className="col-cta primary" onClick={() => setCreating(true)}>
          <span className="col-cta-icon" aria-hidden="true">
            <Icon name="plus" size={20} />
          </span>
          <span className="col-cta-text">
            <strong>Muammo bildirish</strong>
            <span>Ma'muriyatga xabar yuboring</span>
          </span>
        </button>

        <section aria-labelledby="issues-list-title">
          <SectionHeader
            id="issues-list-title"
            title="Mening murojaatlarim"
            hint={!list.loading && !list.error ? `${list.count} ta murojaat` : undefined}
          />
          <div className="mb-2.5">
            <ChipRow options={FILTERS} value={status} onChange={setStatus} />
          </div>

          {list.loading ? (
            <ListSkeleton rows={3} />
          ) : list.error ? (
            <RetryState
              description={list.error.message}
              requestId={list.error.requestId}
              code={list.error.code}
              status={list.error.status}
              onRetry={list.reload}
            />
          ) : list.items.length === 0 ? (
            <div className="col-card col-state">
              <EmptyState
                title={status === "open" ? "Ochiq murojaat yo'q" : "Murojaat topilmadi"}
                description={
                  status === "open"
                    ? "Muammo bo'lsa, yuqoridagi tugma orqali bildiring."
                    : "Boshqa holatni tanlab ko'ring."
                }
                icon="inbox"
              />
            </div>
          ) : (
            <>
              <ul className="space-y-2.5">
                {list.items.map((issue) => (
                  <li
                    key={issue.public_id}
                    className={`col-card ${issue.status === "RESOLVED" ? "" : "tone-amber"}`}
                  >
                    <div className="col-card-head">
                      <div>
                        <p className="col-card-title" style={{ fontSize: 15 }}>
                          {categoryLabel(issue.category)}
                        </p>
                        <p className="col-card-sub">
                          {issue.market_place_code
                            ? `${issue.market_place_code}${issue.tenant_name ? ` · ${issue.tenant_name}` : ""}`
                            : "Sektor bo'yicha"}
                        </p>
                      </div>
                      <StatusChip status={issue.status} />
                    </div>
                    {issue.description ? (
                      <p className="mt-2 text-[13.5px] leading-[19px] text-[#344054]" style={{ overflowWrap: "break-word" }}>
                        {issue.description}
                      </p>
                    ) : null}
                    {issue.resolution_note ? (
                      <div className="mt-3">
                        <Callout tone="success" icon="message" title="Ma'muriyat javobi">
                          {issue.resolution_note}
                        </Callout>
                      </div>
                    ) : null}
                    <p className="col-card-foot" style={{ color: "var(--col-muted)", fontWeight: 600 }}>
                      <span>Yuborildi: {formatDateTime(issue.created_at)}</span>
                      {issue.resolved_at ? <span>Hal: {formatDateTime(issue.resolved_at)}</span> : null}
                    </p>
                  </li>
                ))}
              </ul>
              {list.hasMore ? (
                <button
                  type="button"
                  className="col-btn secondary mt-2.5"
                  disabled={list.loadingMore}
                  onClick={() => void list.loadMore()}
                >
                  {list.loadingMore ? <span className="col-btn-spinner" aria-hidden="true" /> : null}
                  Yana yuklash
                </button>
              ) : null}
            </>
          )}
        </section>
      </Stack>

      <IssueSheet
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={list.reload}
      />
    </Page>
  );
}

/**
 * Qarz tafsiloti (33-bo'lim).
 *
 * Sotuvchiga «qancha qarzim bor» degan bitta raqam yetarli emas — u
 * QAYSI KUNLAR to'lanmaganini ko'rishi kerak. Aks holda hisob-kitob
 * bahsli bo'lib qoladi.
 */

import { useState } from "react";

import { paths } from "@/features/seller/api";
import { Page, Stack } from "@/features/seller/components/SellerShell";
import { CashDeclareSheet } from "@/features/seller/components/CashDeclareSheet";
import { useSeller } from "@/features/seller/SellerContext";
import { useCashRequests } from "@/features/seller/useCashRequests";
import { SellerPaymentSection } from "@/features/seller/SellerPaymentSection";
import type { SellerDebtResponse } from "@/features/seller/types";
import { formatDate } from "@/shared/lib/format";
import { useResource } from "@/shared/lib/useResource";
import { Money } from "@/shared/ui/money";
import { Button, Card } from "@/shared/ui/primitives";
import { Sheet } from "@/shared/ui/sheet";
import { BlockSkeleton, EmptyState, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

export function SellerDebtPage() {
  const { contract } = useSeller();
  const debt = useResource<SellerDebtResponse>(paths.debt(contract));
  const [paying, setPaying] = useState(false);
  const [declaring, setDeclaring] = useState(false);
  const cash = useCashRequests(contract);

  const summary = debt.data?.summary ?? null;
  const days = debt.data?.unpaid_days ?? [];

  return (
    <Page title="Qarz tafsiloti" back>
      {debt.loading && !debt.data ? (
        <Stack>
          <BlockSkeleton height={150} />
          <BlockSkeleton height={200} />
        </Stack>
      ) : debt.error ? (
        <RetryState
          description={debt.error.message}
          requestId={debt.error.requestId}
          code={debt.error.code}
          status={debt.error.status}
          onRetry={debt.reload}
        />
      ) : summary ? (
        <Stack gap="lg">
          <Card tone={summary.total_due_tiyin > 0 ? "unpaid" : "paid"}>
            <p className="text-[12px] font-bold uppercase tracking-wide text-[var(--color-muted)]">
              Jami qarz
            </p>
            <Money
              tiyin={summary.total_due_tiyin}
              size="hero"
              currency
              className="mt-1 block"
            />
            <dl className="mt-3 space-y-1.5 border-t border-[var(--color-border)] pt-3 text-[13px]">
              <Row label="Bugungi" tiyin={summary.today_due_tiyin} />
              <Row label="Oldingi kunlar" tiyin={summary.previous_debt_tiyin} />
              <Row label="Avans" tiyin={summary.available_credit_tiyin} />
            </dl>
            {summary.overdue_days > 0 && summary.total_due_tiyin > 0 ? (
              <p className="mt-3 text-[13px] font-semibold text-[var(--color-unpaid)]">
                {summary.overdue_days} kundan beri qarzdorsiz
              </p>
            ) : null}
          </Card>

          {summary.total_due_tiyin > 0 ? (
            <div className="grid grid-cols-2 gap-2">
              <Button onClick={() => setPaying(true)}>To'lash</Button>
              <Button variant="secondary" onClick={() => setDeclaring(true)} disabled={cash.loading && !cash.data}>
                {cash.hasPending ? "So'rov yuborildi" : "Naqd berdim"}
              </Button>
            </div>
          ) : null}

          {days.length ? (
            <section>
              <p className="mb-2 px-1 text-[13px] font-bold uppercase tracking-wide text-[var(--color-muted)]">
                To'lanmagan kunlar
              </p>
              <ul className="divide-y divide-[var(--color-border)] overflow-hidden rounded-[var(--radius-card)] bg-[var(--color-card)] shadow-[var(--shadow-card)]">
                {days.map((day) => (
                  <li
                    key={day.public_id}
                    className="flex items-center justify-between px-4 py-3"
                  >
                    <span className="text-[14px]">{formatDate(day.billing_date)}</span>
                    <span className="flex items-center gap-3">
                      <Money tiyin={day.amount_tiyin} size="md" />
                      <StatusChip status={day.status} />
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ) : (
            <EmptyState
              title="Qarz yo'q"
              description="Barcha kunlar to'langan"
              icon="check-circle"
            />
          )}
        </Stack>
      ) : null}

      <Sheet open={paying} onClose={() => setPaying(false)} title="To'lash">
        <div className="pb-2">
          <SellerPaymentSection contract={contract} />
          <Button variant="ghost" className="mt-3" onClick={() => setPaying(false)}>
            Yopish
          </Button>
        </div>
      </Sheet>

      <CashDeclareSheet
        open={declaring}
        onClose={() => {
          setDeclaring(false);
          cash.reload();
        }}
        debt={summary}
        onDeclared={() => {
          debt.reload();
          cash.reload();
        }}
      />
    </Page>
  );
}

function Row({ label, tiyin }: { label: string; tiyin: number }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-[var(--color-muted)]">{label}</dt>
      <dd>
        <Money tiyin={tiyin} size="md" />
      </dd>
    </div>
  );
}

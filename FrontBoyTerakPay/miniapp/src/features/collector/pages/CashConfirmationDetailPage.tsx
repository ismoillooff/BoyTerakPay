/**
 * Bitta naqd e'loni — Telegram bildirishnomasidagi «ILOVADA KO'RISH»
 * tugmasi shu yerga olib keladi (`/app/collector/cash-confirmations/<uuid>`).
 *
 * Kirish huquqi backendda: e'lon boshqa pattachiniki bo'lsa 404 — ekran
 * «topilmadi» deydi (mavjudlik fakti oshkor qilinmaydi).
 */

import { Link, useParams } from "react-router-dom";

import { paths } from "@/features/collector/api";
import { CashConfirmationCard } from "@/features/collector/components/CashConfirmationCard";
import { Page, Stack } from "@/features/collector/components/Page";
import type { CashDeclarationRow } from "@/features/collector/types";
import { useResource } from "@/shared/lib/useResource";
import { Icon } from "@/shared/ui/icons";
import { BlockSkeleton, EmptyState, RetryState } from "@/shared/ui/states";

export function CashConfirmationDetailPage() {
  const { publicId = "" } = useParams();
  const detail = useResource<CashDeclarationRow>(paths.cashConfirmation(publicId));
  const data = detail.data;

  return (
    <Page title="Naqd e'loni" back backTo="/collector/cash-confirmations">
      {detail.loading && !data ? (
        <BlockSkeleton height={220} />
      ) : detail.error?.status === 404 ? (
        <div className="col-card col-state">
          <EmptyState
            title="E'lon topilmadi"
            description="Bu naqd e'loni sizga yo'naltirilmagan yoki mavjud emas."
            icon="inbox"
          />
        </div>
      ) : detail.error ? (
        <RetryState
          description={detail.error.message}
          requestId={detail.error.requestId}
          code={detail.error.code}
          status={detail.error.status}
          onRetry={detail.reload}
        />
      ) : data ? (
        <Stack gap="lg">
          <CashConfirmationCard declaration={data} onResolved={detail.reload} />
          <Link to="/collector/cash-confirmations" className="col-card col-list-row" style={{ padding: "0 14px" }}>
            <span className="col-list-icon amber" aria-hidden="true">
              <Icon name="check-circle" size={18} />
            </span>
            <span className="col-list-main">
              <span className="col-list-title">Barcha naqd tasdiqlar</span>
              <span className="col-list-sub">Kutilayotgan va ko'rib chiqilgan e'lonlar</span>
            </span>
            <Icon name="chevron-right" size={18} className="col-row-arrow" />
          </Link>
        </Stack>
      ) : null}
    </Page>
  );
}

/**
 * Navigatsiyada bor, lekin hali qurilmagan bo'lim. `ComingSoon` emas:
 * foydalanuvchi bo'lim nima qilishini va hozircha qayerga qarashni ko'radi.
 * Endpoint faqat kodda (nav.ts: `planned.endpoint`) — UI'da ko'rinmaydi.
 */

import type { NavItem } from "@/app/nav";
import { Card, NoPermission, PageHeader, PlannedState } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";

export function PlannedPage({ item }: { item: NavItem }) {
  const { can } = useAuth();
  const info = item.planned;
  if (!info) return null;
  return (
    <>
      <PageHeader title={item.label} description={info.description} />
      <Card padded={false}>
        {item.permission && !can(item.permission) ? (
          <NoPermission />
        ) : (
          <PlannedState
            title="Bo'lim tayyorlanmoqda"
            description="Bu yerda ko'rinadigan ma'lumotlar tizimda allaqachon yig'ilmoqda — ko'rish oynasi keyingi yangilanishda qo'shiladi."
            capabilities={info.capabilities}
            alternatives={info.alternatives}
          />
        )}
      </Card>
    </>
  );
}

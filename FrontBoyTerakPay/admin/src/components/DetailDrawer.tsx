/**
 * Ro'yxatdan chiqmasdan tafsilotni ochish.
 *
 * `ui.tsx: Drawer` ustida: yuklash, xato va bo'sh holatni o'zi boshqaradi,
 * ya'ni har bir chaqiruv joyida qaytarilmaydi.
 */

import type { ReactNode } from "react";

import { Drawer, ErrorState, Skeleton } from "@/components/ui";
import type { ApiError } from "@/lib/api";

export function DetailDrawer({
  open,
  onClose,
  title,
  subtitle,
  loading = false,
  error,
  onRetry,
  footer,
  width,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  subtitle?: ReactNode;
  loading?: boolean;
  error?: ApiError | null;
  onRetry?: () => void;
  footer?: ReactNode;
  width?: string;
  children: ReactNode;
}) {
  return (
    <Drawer open={open} onClose={onClose} title={title} subtitle={subtitle} footer={error ? undefined : footer} width={width}>
      {error ? (
        <ErrorState
          compact
          title="Tafsilot yuklanmadi"
          description={error.friendlyMessage}
          requestId={error.requestId}
          onRetry={onRetry}
        />
      ) : loading ? (
        <div className="space-y-3" aria-busy="true">
          <Skeleton className="h-6 w-2/3" />
          <Skeleton className="h-20" />
          <Skeleton className="h-32" />
        </div>
      ) : (
        children
      )}
    </Drawer>
  );
}

/**
 * API xatosini to'g'ri holatga aylantirish: 403 → «ruxsat yo'q», tarmoq →
 * «aloqa yo'q», qolgani → qayta urinish tugmali xato. Har sahifada bir xil.
 */

import { ErrorState, NoPermission } from "@/components/ui";
import type { ApiError } from "@/lib/api";

export function ApiErrorState({
  error,
  title = "Ma'lumotlarni yuklab bo'lmadi",
  onRetry,
  compact = false,
}: {
  error: ApiError;
  title?: string;
  onRetry?: () => void;
  compact?: boolean;
}) {
  if (error.kind === "forbidden") return <NoPermission compact={compact} />;
  if (error.kind === "network") {
    return (
      <ErrorState
        compact={compact}
        title="Server bilan aloqa yo'q"
        description="Internet aloqasini tekshiring va qayta urinib ko'ring."
        onRetry={onRetry}
      />
    );
  }
  return <ErrorState compact={compact} title={title} description={error.friendlyMessage} requestId={error.requestId} onRetry={onRetry} />;
}

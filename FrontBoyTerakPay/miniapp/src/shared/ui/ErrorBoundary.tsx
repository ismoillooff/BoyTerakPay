/**
 * Panel darajasidagi xato to'sig'i.
 *
 * Mini App Telegram ichida ishlaydi: render vaqtidagi istisno yuz berganda
 * foydalanuvchi OQ EKRAN ko'radi — ilova «buzilgan»dek tuyuladi va u
 * sotuvchi/pattachi uchun ish to'xtashi degani. Amalda bunday istisno
 * backend javobining shakli o'zgarganda paydo bo'ladi.
 *
 * Shuning uchun har bir panel shu to'siq ichida render qilinadi: xato
 * o'qiladigan ekran bo'lib chiqadi va «Qayta urinish» tugmasi bor.
 */

import { Component, type ErrorInfo, type ReactNode } from "react";

import { Button } from "@/shared/ui/primitives";
import { ErrorState } from "@/shared/ui/states";

interface Props {
  children: ReactNode;
  /** Qiymat o'zgarsa xato tozalanadi (odatda `location.pathname`). */
  resetKey?: string;
}

export class ErrorBoundary extends Component<Props, { error: Error | null }> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidUpdate(prev: Props) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null });
    }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Ekranda kutilmagan xatolik:", error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <ErrorState
        title="Ekranni ko'rsatib bo'lmadi"
        description="Kutilmagan xatolik yuz berdi. Qayta urinib ko'ring — muammo takrorlansa ma'muriyatga xabar bering."
        action={
          <Button variant="secondary" onClick={() => window.location.reload()}>
            Qayta urinish
          </Button>
        }
      />
    );
  }
}

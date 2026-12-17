/**
 * Sahifa darajasidagi xato to'sig'i.
 *
 * Nima uchun kerak: React'da render vaqtidagi istisno butun daraxtni
 * yechadi — natijada admin oq ekran ko'radi va nima bo'lganini bilmaydi.
 * Amalda bu holat backend javobining shakli o'zgarganda yuz beradi (yangi
 * frontend eski backend bilan ishlaganda), ya'ni eng yomon paytda.
 *
 * Shuning uchun har bir bo'lim shu to'siq ichida render qilinadi: qobiq
 * (yon menyu, sarlavha) tirik qoladi, xato o'qiladigan matn bo'lib chiqadi
 * va admin boshqa bo'limga o'tib ishlashda davom etadi.
 *
 * `resetKey` (yo'l) o'zgarganda holat tozalanadi — aks holda bir sahifadagi
 * xato navigatsiyadan keyin ham osilib turardi.
 */

import { Component, type ErrorInfo, type ReactNode } from "react";

import { Button, Card } from "@/components/ui";
import { Icon } from "@/components/Icon";

interface Props {
  children: ReactNode;
  /** Qiymat o'zgarsa xato holati tozalanadi (odatda `location.pathname`). */
  resetKey?: string;
}

interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidUpdate(prev: Props) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null });
    }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Konsol — yagona kanal: tashqi xato yig'uvchi ulanmagan, lekin
    // brauzer konsolida to'liq stack qolishi shart.
    console.error("Bo'limda kutilmagan xatolik:", error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <Card>
        <div className="px-6 py-12 text-center" role="alert">
          <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-[var(--color-danger-soft)] text-[var(--color-danger)]">
            <Icon name="alert" size={18} />
          </div>
          <p className="text-[13.5px] font-medium">Bo'limni ko'rsatib bo'lmadi</p>
          <p className="mx-auto mt-1 max-w-md text-[13px] text-[var(--color-ink-soft)]">
            Sahifada kutilmagan xatolik yuz berdi. Boshqa bo'limlar ishlaydi —
            qayta urinib ko'ring yoki administratorga xabar bering.
          </p>
          <div className="mt-4 flex justify-center gap-2">
            <Button variant="secondary" size="sm" icon="refresh" onClick={() => this.setState({ error: null })}>
              Qayta urinish
            </Button>
            <Button variant="secondary" size="sm" onClick={() => window.location.reload()}>
              Sahifani yangilash
            </Button>
          </div>
          <p className="mt-4 font-mono text-[11px] text-[var(--color-ink-muted)]">{error.message}</p>
        </div>
      </Card>
    );
  }
}

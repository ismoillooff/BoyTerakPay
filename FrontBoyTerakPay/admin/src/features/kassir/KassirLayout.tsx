/**
 * Kassir paneli karkasi (`/kassir/*`): alohida menyu, yuqori panel, mobil menyu.
 *
 * Faqat CASHIER roli. Bu UX chegarasi — haqiqiy cheklov backendda
 * (`IsCashier` + bozor qamrovi, qamrovdan tashqari obyekt 404).
 */

import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { Icon, type IconName } from "@/components/Icon";
import { IconButton, NoPermission, useFocusTrap } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { BASE } from "@/features/kassir/shared";
import { useApi } from "@/lib/useApi";

interface MenuItem {
  to: string;
  label: string;
  icon: IconName;
  end?: boolean;
}

const KASSIR_MENU: MenuItem[] = [
  { to: "/kassir", label: "Dashboard", icon: "dashboard", end: true },
  { to: "/kassir/handovers", label: "Topshirishlar", icon: "handover" },
  { to: "/kassir/cashbox", label: "Kassa jurnali", icon: "cashbox" },
  { to: "/kassir/bank-deposits", label: "Bankka topshirish", icon: "wallet" },
  { to: "/kassir/collectors", label: "Pattachilar", icon: "collector" },
  { to: "/kassir/disputes", label: "Nizolar", icon: "dispute" },
  { to: "/kassir/day-close", label: "Kunlik hisobot", icon: "report" },
  { to: "/kassir/notifications", label: "Bildirishnomalar", icon: "bell" },
  { to: "/kassir/profile", label: "Profil", icon: "user" },
];

interface Counts {
  pending: { count: number };
  disputed: { count: number };
  unread_notifications: number;
}

function Menu({ counts, onNavigate }: { counts: Counts | null; onNavigate?: () => void }) {
  const badge: Record<string, number | undefined> = {
    "/kassir/handovers": counts?.pending.count,
    "/kassir/disputes": counts?.disputed.count,
    "/kassir/notifications": counts?.unread_notifications,
  };
  return (
    <nav aria-label="Kassir menyusi" className="flex h-full flex-col">
      <div className="flex h-14 shrink-0 items-center gap-2.5 border-b border-[var(--color-line)] px-4">
        <span className="flex h-8 w-8 items-center justify-center rounded-md bg-[var(--color-primary)] text-[13px] font-bold text-white" aria-hidden="true">B</span>
        <div className="leading-tight">
          <p className="text-title font-semibold">Boyterak Pay</p>
          <p className="text-caption text-[var(--color-ink-muted)]">Kassir paneli</p>
        </div>
      </div>
      <ul className="scrollbar-thin flex-1 space-y-0.5 overflow-y-auto p-2">
        {KASSIR_MENU.map((item) => {
          const count = badge[item.to];
          return (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.end}
                onClick={onNavigate}
                className={({ isActive }) =>
                  `flex h-10 items-center gap-3 rounded-[var(--radius-control)] px-3 text-[14px] transition-colors ${
                    isActive
                      ? "bg-[var(--color-nav-active)] font-semibold text-[var(--color-ink)]"
                      : "text-[var(--color-ink-soft)] hover:bg-[var(--color-nav-hover)] hover:text-[var(--color-ink)]"
                  }`
                }
              >
                <Icon name={item.icon} size={18} />
                <span className="flex-1 truncate">{item.label}</span>
                {count ? (
                  <span className="num rounded-full bg-[var(--color-danger)] px-1.5 text-[11px] font-semibold leading-5 text-white" aria-label={`${count} ta`}>
                    {count > 99 ? "99+" : count}
                  </span>
                ) : null}
              </NavLink>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function KassirLayout() {
  const { hasRole, session, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  const isCashier = hasRole("CASHIER");
  const counts = useApi<Counts>(isCashier ? `${BASE}/dashboard/` : null, { refreshMs: 60_000 });
  useFocusTrap(panel, open, () => setOpen(false));
  useEffect(() => setOpen(false), [location.pathname]);

  const current = KASSIR_MENU.slice().reverse().find((m) => location.pathname === m.to || location.pathname.startsWith(`${m.to}/`));
  useEffect(() => {
    document.title = `${current?.label ?? "Kassir"} — Boyterak Pay kassir`;
  }, [current?.label]);

  if (!isCashier) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[var(--color-canvas)] p-4">
        <div className="w-full max-w-md rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)]">
          <NoPermission
            title="Kassir paneli faqat kassirlar uchun"
            description="Hisobingizda Kassir roli yo'q. Boshqaruv paneliga qayting yoki administratorga murojaat qiling."
            action={<a href="/" className="text-body font-medium text-[var(--color-brand)] hover:underline">Boshqaruv paneliga</a>}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-[var(--color-canvas)]">
      <a href="#kassir-main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-[70] focus:rounded-[var(--radius-control)] focus:bg-[var(--color-surface)] focus:px-3 focus:py-2">
        Asosiy mazmunga o'tish
      </a>
      <aside className="sticky top-0 hidden h-screen w-[248px] shrink-0 border-r border-[var(--color-line)] bg-[var(--color-nav)] lg:block">
        <Menu counts={counts.data} />
      </aside>

      {open ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-[rgb(14_23_38/0.45)]" onClick={() => setOpen(false)} aria-hidden="true" />
          <div ref={panel} role="dialog" aria-modal="true" aria-label="Kassir menyusi" tabIndex={-1} className="animate-fade-up absolute left-0 top-0 h-full w-[280px] max-w-[85vw] bg-[var(--color-nav)] outline-none">
            <Menu counts={counts.data} onNavigate={() => setOpen(false)} />
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-[var(--color-line)] bg-[var(--color-surface)] px-3 sm:px-5">
          <IconButton icon="menu" label="Menyuni ochish" size="md" className="lg:hidden" tooltip={false} onClick={() => setOpen(true)} />
          <p className="min-w-0 flex-1 truncate text-heading font-semibold" aria-hidden="true">{current?.label ?? "Kassir"}</p>
          <IconButton
            icon="bell"
            label="Bildirishnomalar"
            size="md"
            badge={counts.data?.unread_notifications}
            onClick={() => navigate("/kassir/notifications")}
          />
          <span className="hidden max-w-[12rem] truncate text-body font-medium sm:block">{session?.user.full_name}</span>
          <IconButton
            icon="logout"
            label="Chiqish"
            size="md"
            onClick={async () => {
              await logout();
              navigate("/login", { replace: true });
            }}
          />
        </header>
        <main id="kassir-main" tabIndex={-1} className="min-w-0 flex-1 px-3 py-4 outline-none sm:px-5 sm:py-5">
          <div className="mx-auto max-w-[1400px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}

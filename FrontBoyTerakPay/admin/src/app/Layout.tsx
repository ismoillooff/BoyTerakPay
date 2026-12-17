/**
 * Panel karkasi: yig'iladigan yon menyu (holati eslab qolinadi), mobil/planshet
 * drawer va ikki qatorli yuqori panel:
 *   1) sticky: menyu tugmasi · global qidiruv · bildirishnomalar · profil
 *   2) kontekst: breadcrumbs · bozor · davr (davr faqat unga bog'liq sahifada)
 * Ikki qator — 768–1280px da filtrlar qidiruv bilan bitta qatorga siqilmasin.
 * Menyu havolalari global filtrlarni (davr, bozor) o'zi bilan olib yuradi.
 *
 * Menyu ikki qavatli (nav.ts ga qarang): kundalik bo'limlar doim ro'yxatda,
 * qolganlari "Qo'shimcha" ostidagi yig'iladigan guruhlarda. Guruh holati
 * eslab qolinadi, lekin joriy sahifa ichida bo'lsa guruh o'zi ochiladi.
 */

import { useEffect, useId, useRef, useState } from "react";
import { Navigate, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { NAV, NAV_GROUPS, NAV_MORE_LABEL, navItemFor, type NavGroup, type NavItem } from "@/app/nav";
import { PlannedPage } from "@/app/PlannedPage";
import { Icon, type IconName } from "@/components/Icon";
import { Popover } from "@/components/Popover";
import { GlobalSearch } from "@/components/shell/GlobalSearch";
import { MarketControl } from "@/components/shell/MarketControl";
import { NotificationCenter } from "@/components/shell/NotificationCenter";
import { PeriodControl } from "@/components/shell/PeriodControl";
import { Breadcrumbs, IconButton, useFocusTrap, type Crumb } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { carryGlobalParams } from "@/lib/filters";
import { useApi } from "@/lib/useApi";

interface OpsSummary {
  stale_payments: number;
  pending_handovers: number;
  open_disputes: number;
  open_support: number;
  open_issues: number;
}

const COLLAPSE_KEY = "boyterakpay.admin.sidebar";
const GROUPS_KEY = "boyterakpay.admin.sidebar.groups";

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
}

/** Ochiq guruhlar: `{ [NavGroup]: true }`. Buzilgan qiymat — bo'sh holat. */
function readOpenGroups(): Partial<Record<NavGroup, boolean>> {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(GROUPS_KEY) ?? "null");
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    return parsed as Partial<Record<NavGroup, boolean>>;
  } catch {
    return {};
  }
}

const LINK_BASE = "mb-px flex items-center gap-2.5 rounded-md text-[13px] transition-colors duration-150 focus-visible:outline-offset-[-2px]";
const LINK_IDLE = "text-[var(--color-ink-soft)] hover:bg-[var(--color-nav-hover)] hover:text-[var(--color-ink)]";
const LINK_ACTIVE = "bg-[var(--color-nav-active)] font-medium text-[var(--color-ink)]";

function CountBadge({ value }: { value: number }) {
  return (
    <span className="num shrink-0 rounded-full bg-[var(--color-danger)] px-1.5 text-[10.5px] font-semibold leading-[18px] text-white">
      {value > 99 ? "99+" : value}
    </span>
  );
}

/** Menyu havolasi. Yig'ilgan menyuda faqat ikonka + tooltip qoladi. */
function NavRow({
  item,
  badge,
  carry,
  collapsed,
  nested = false,
  onNavigate,
}: {
  item: NavItem;
  badge?: number;
  carry: string;
  collapsed: boolean;
  nested?: boolean;
  onNavigate?: () => void;
}) {
  return (
    <li className="group relative">
      <NavLink
        to={`${item.to}${carry}`}
        end={item.to === "/"}
        onClick={onNavigate}
        aria-label={collapsed ? `${item.label}${badge ? `, ${badge} ta` : ""}` : undefined}
        className={({ isActive }) =>
          `${LINK_BASE} ${collapsed ? "h-9 justify-center" : `h-8 ${nested ? "pl-2 pr-2.5" : "px-2.5"}`} ${isActive ? LINK_ACTIVE : LINK_IDLE}`
        }
      >
        <span className="relative shrink-0">
          <Icon name={item.icon} size={nested && !collapsed ? 16 : 17} />
          {collapsed && badge ? (
            <span className="absolute -right-1.5 -top-1 h-2 w-2 rounded-full bg-[var(--color-danger)]" aria-hidden="true" />
          ) : null}
        </span>
        {collapsed ? null : <span className="flex-1 truncate">{item.label}</span>}
        {!collapsed && item.planned ? (
          <span className="rounded-[var(--radius-badge)] border border-[var(--color-line)] px-1 text-[10px] font-medium leading-4 text-[var(--color-ink-soft)]" title="Tez orada">
            tez orada
          </span>
        ) : null}
        {!collapsed && badge ? <CountBadge value={badge} /> : null}
      </NavLink>
      {collapsed ? (
        <span
          role="tooltip"
          className="pointer-events-none absolute left-full top-1/2 z-50 ml-2 -translate-y-1/2 whitespace-nowrap rounded-md bg-[var(--color-ink)] px-2 py-1 text-xs text-white opacity-0 shadow-[var(--shadow-pop)] transition-opacity group-focus-within:opacity-100 group-hover:opacity-100"
        >
          {item.label}
          {badge ? ` · ${badge}` : ""}
        </span>
      ) : null}
    </li>
  );
}

/**
 * Yig'iladigan guruh. Tugma — haqiqiy `<button>`, shuning uchun Enter/Space
 * va fokus brauzerdan tekin keladi; `aria-expanded` + `aria-controls` ro'yxatni
 * tugmaga bog'laydi. Yopiq guruh ichidagi badge'lar sarlavhada jamlanadi.
 */
function NavGroupRow({
  label,
  icon,
  items,
  badges,
  carry,
  open,
  hasActive,
  onToggle,
  onNavigate,
}: {
  label: string;
  icon: IconName;
  items: NavItem[];
  badges: Record<string, number | undefined>;
  carry: string;
  open: boolean;
  hasActive: boolean;
  onToggle: () => void;
  onNavigate?: () => void;
}) {
  const panelId = useId();
  const total = items.reduce((sum, item) => sum + (badges[item.to] ?? 0), 0);
  return (
    <li className="mb-px">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls={panelId}
        className={`${LINK_BASE} h-8 w-full px-2.5 ${hasActive && !open ? "bg-[var(--color-nav-hover)] font-medium text-[var(--color-ink)]" : LINK_IDLE}`}
      >
        <Icon name={icon} size={17} className="shrink-0" />
        <span className="flex-1 truncate text-left">{label}</span>
        {total ? <CountBadge value={total} /> : null}
        <Icon
          name="chevron-down"
          size={14}
          className={`shrink-0 text-[var(--color-ink-muted)] transition-transform duration-150 ${open ? "" : "-rotate-90"}`}
        />
      </button>
      <ul id={panelId} hidden={!open} className="ml-[19px] border-l border-[var(--color-line)] pl-1">
        {items.map((item) => (
          <NavRow key={item.to} item={item} badge={badges[item.to]} carry={carry} collapsed={false} nested onNavigate={onNavigate} />
        ))}
      </ul>
    </li>
  );
}

function SectionLabel({ children }: { children: string }) {
  return (
    <p className="px-2.5 pb-1 pt-1 text-[10.5px] font-semibold uppercase tracking-[0.06em] text-[var(--color-ink-muted)]">
      {children}
    </p>
  );
}

function Sidebar({
  collapsed,
  onToggle,
  onNavigate,
  badges,
  items,
  openGroups,
  onToggleGroup,
  mobile = false,
}: {
  collapsed: boolean;
  onToggle?: () => void;
  onNavigate?: () => void;
  badges: Record<string, number | undefined>;
  items: NavItem[];
  openGroups: Partial<Record<NavGroup, boolean>>;
  onToggleGroup: (group: NavGroup) => void;
  mobile?: boolean;
}) {
  const location = useLocation();
  const carry = carryGlobalParams(location.search);
  const activeGroup = navItemFor(location.pathname)?.group;

  // Ruxsati bor bo'lgan element qolmagan guruh butunlay tushib qoladi.
  const groups = NAV_GROUPS.map((group) => ({ ...group, items: items.filter((item) => item.group === group.key) })).filter(
    (group) => group.items.length > 0,
  );
  const pinned = groups.filter((group) => group.section === "pinned");
  const more = groups.filter((group) => group.section === "more");

  return (
    <nav aria-label="Asosiy menyu" className="flex h-full flex-col">
      <div className={`flex h-14 shrink-0 items-center border-b border-[var(--color-line)] ${collapsed ? "justify-center px-2" : "justify-between px-4"}`}>
        {collapsed ? (
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-[var(--color-primary)] text-[13px] font-bold text-white" aria-label="Boyterak Pay">
            B
          </span>
        ) : (
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-md bg-[var(--color-primary)] text-[13px] font-bold text-white" aria-hidden="true">
              B
            </span>
            <div className="leading-tight">
              <p className="text-[14px] font-semibold text-[var(--color-ink)]">Boyterak Pay</p>
              <p className="text-[11px] text-[var(--color-ink-soft)]">Boshqaruv paneli</p>
            </div>
          </div>
        )}
        {!mobile && !collapsed && onToggle ? (
          <button
            type="button"
            onClick={onToggle}
            className="rounded-md p-1.5 text-[var(--color-ink-soft)] hover:bg-[var(--color-nav-hover)] hover:text-[var(--color-ink)]"
            aria-label="Menyuni yig'ish"
          >
            <Icon name="panel-left" size={16} />
          </button>
        ) : null}
      </div>

      <div className="scrollbar-thin flex-1 overflow-y-auto px-2 py-3">
        {collapsed ? (
          // Yig'ilgan menyu — ikonkalar ustuni: dropdown o'rniga guruhlar orasida chiziq.
          groups.map((group, index) => (
            <ul key={group.key} className={index ? "mt-1.5 border-t border-[var(--color-line)] pt-1.5" : ""}>
              {group.items.map((item) => (
                <NavRow key={item.to} item={item} badge={badges[item.to]} carry={carry} collapsed onNavigate={onNavigate} />
              ))}
            </ul>
          ))
        ) : (
          <>
            {pinned.map((group) => (
              <div key={group.key} className="mb-2">
                <SectionLabel>{group.label}</SectionLabel>
                <ul>
                  {group.items.map((item) => (
                    <NavRow key={item.to} item={item} badge={badges[item.to]} carry={carry} collapsed={false} onNavigate={onNavigate} />
                  ))}
                </ul>
              </div>
            ))}
            {more.length ? (
              <div className="mb-2">
                <SectionLabel>{NAV_MORE_LABEL}</SectionLabel>
                <ul>
                  {more.map((group) => (
                    <NavGroupRow
                      key={group.key}
                      label={group.label}
                      icon={group.icon}
                      items={group.items}
                      badges={badges}
                      carry={carry}
                      open={openGroups[group.key] ?? false}
                      hasActive={activeGroup === group.key}
                      onToggle={() => onToggleGroup(group.key)}
                      onNavigate={onNavigate}
                    />
                  ))}
                </ul>
              </div>
            ) : null}
          </>
        )}
      </div>

      {!mobile && collapsed && onToggle ? (
        <button
          type="button"
          onClick={onToggle}
          className="mx-2 mb-3 flex h-9 items-center justify-center rounded-md text-[var(--color-ink-soft)] hover:bg-[var(--color-nav-hover)] hover:text-[var(--color-ink)]"
          aria-label="Menyuni kengaytirish"
        >
          <Icon name="chevron-right" size={16} />
        </button>
      ) : null}
    </nav>
  );
}

function ProfileMenu() {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const name = session?.user.full_name ?? "?";
  return (
    <Popover
      label="Profil"
      width="w-64"
      trigger={({ open, toggle, id }) => (
        <button
          type="button"
          onClick={toggle}
          aria-expanded={open}
          aria-controls={id}
          aria-label="Profil menyusi"
          className="flex items-center gap-2 rounded-[var(--radius-control)] py-1 pl-1 pr-1.5 hover:bg-[var(--color-surface-sunken)]"
        >
          <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--color-brand-soft)] text-[12px] font-semibold text-[var(--color-brand-ink)]" aria-hidden="true">
            {name.slice(0, 1).toUpperCase()}
          </span>
          <span className="hidden max-w-[9rem] truncate text-[13px] font-medium xl:block">{name}</span>
          <Icon name="chevron-down" size={14} className="hidden text-[var(--color-ink-muted)] xl:block" />
        </button>
      )}
    >
      {(close) => (
        <div className="p-1.5">
          <div className="px-2.5 py-2">
            <p className="text-[13px] font-semibold">{name}</p>
            <p className="num text-xs text-[var(--color-ink-muted)]">{session?.user.phone_normalized}</p>
            <div className="mt-2 flex flex-wrap gap-1">
              {session?.roles.map((role) => (
                <span key={role} className="rounded bg-[var(--color-surface-sunken)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--color-ink-soft)]">
                  {role}
                </span>
              ))}
            </div>
          </div>
          <div className="my-1 border-t border-[var(--color-line)]" />
          <button
            type="button"
            onClick={async () => {
              close();
              await logout();
              navigate("/login", { replace: true });
            }}
            className="flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-left text-[13px] text-[var(--color-danger)] hover:bg-[var(--color-danger-soft)]"
          >
            <Icon name="logout" size={16} />
            Chiqish
          </button>
        </div>
      )}
    </Popover>
  );
}

const DETAIL_LABEL: Record<string, string> = { new: "Yangi" };

/** Joriy yo'l uchun breadcrumbs: guruh → bo'lim → (tafsilot). */
function crumbsFor(pathname: string, current: NavItem | undefined, carry: string): Crumb[] {
  if (!current) return [{ label: "Panel" }];
  if (current.to === "/") return [{ label: "Asosiy" }, { label: current.label }];
  const group = NAV_GROUPS.find((g) => g.key === current.group)?.label ?? "Panel";
  const crumbs: Crumb[] = [{ label: group }, { label: current.label, to: `${current.to}${carry}` }];
  if (pathname !== current.to) {
    const rest = pathname.slice(current.to.length + 1).split("/")[0] ?? "";
    crumbs.push({ label: DETAIL_LABEL[rest] ?? "Tafsilot" });
  }
  return crumbs;
}

function MobileNav({
  open,
  onClose,
  badges,
  items,
  openGroups,
  onToggleGroup,
}: {
  open: boolean;
  onClose: () => void;
  badges: Record<string, number | undefined>;
  items: NavItem[];
  openGroups: Partial<Record<NavGroup, boolean>>;
  onToggleGroup: (group: NavGroup) => void;
}) {
  const panel = useRef<HTMLDivElement>(null);
  useFocusTrap(panel, open, onClose);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 lg:hidden">
      <div className="absolute inset-0 bg-[rgb(14_23_38/0.45)]" onClick={onClose} aria-hidden="true" />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label="Asosiy menyu"
        tabIndex={-1}
        className="animate-fade-up absolute left-0 top-0 h-full w-[272px] max-w-[85vw] bg-[var(--color-nav)] outline-none"
      >
        <Sidebar
          collapsed={false}
          mobile
          onNavigate={onClose}
          badges={badges}
          items={items}
          openGroups={openGroups}
          onToggleGroup={onToggleGroup}
        />
        <button
          type="button"
          onClick={onClose}
          aria-label="Menyuni yopish"
          className="absolute right-2 top-3 rounded-md p-1.5 text-[var(--color-ink-soft)] hover:bg-[var(--color-nav-hover)] hover:text-[var(--color-ink)]"
        >
          <Icon name="x" size={18} />
        </button>
      </div>
    </div>
  );
}

/** Admin paneliga tegishli rollar — faqat CASHIER bo'lsa, kassir paneliga yo'naltiriladi. */
const ADMIN_ROLES = ["OWNER", "SUPER_ADMIN", "MARKET_ADMIN", "FINANCE_ADMIN", "SECTOR_MANAGER", "AUDITOR"];

export function Layout() {
  const { hasRole } = useAuth();
  if (hasRole("CASHIER") && !hasRole(...ADMIN_ROLES)) return <Navigate to="/kassir" replace />;
  return <AdminLayout />;
}

function AdminLayout() {
  const { can } = useAuth();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [menuOpen, setMenuOpen] = useState(false);
  const [openGroups, setOpenGroups] = useState(readOpenGroups);
  const { data: ops } = useApi<OpsSummary>(can("report.view") ? "/admin/operations/summary/" : null, { refreshMs: 120_000 });

  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSE_KEY, collapsed ? "1" : "0");
    } catch {
      // Saqlash bloklangan — holat faqat shu sahifada.
    }
  }, [collapsed]);

  useEffect(() => {
    try {
      localStorage.setItem(GROUPS_KEY, JSON.stringify(openGroups));
    } catch {
      // Saqlash bloklangan — holat faqat shu sahifada.
    }
  }, [openGroups]);

  useEffect(() => setMenuOpen(false), [location.pathname]);

  // Joriy sahifa yig'ilgan guruh ichida bo'lsa, guruh o'zi ochiladi.
  const activeGroup = navItemFor(location.pathname)?.group;
  useEffect(() => {
    if (!activeGroup) return;
    setOpenGroups((prev) => (prev[activeGroup] ? prev : { ...prev, [activeGroup]: true }));
  }, [activeGroup]);

  const badges: Record<string, number | undefined> = {
    "/reconciliation": ops?.stale_payments,
    "/handovers": ops?.pending_handovers,
    "/disputes": ops?.open_disputes,
    "/support": ops?.open_support,
    "/issues": ops?.open_issues,
  };
  const visible = NAV.filter((item) => !item.hidden && (!item.permission || can(item.permission)));
  const toggleGroup = (group: NavGroup) => setOpenGroups((prev) => ({ ...prev, [group]: !prev[group] }));
  const current = navItemFor(location.pathname);
  const carry = carryGlobalParams(location.search);
  const crumbs = crumbsFor(location.pathname, current, carry);
  const planned = current?.planned && location.pathname === current.to ? current : null;

  const lastCrumb = crumbs[crumbs.length - 1]?.label;
  const pageTitle = current ? `${current.label}${lastCrumb && lastCrumb !== current.label ? ` · ${lastCrumb}` : ""} — Boyterak Pay` : "Boyterak Pay";
  useEffect(() => {
    document.title = pageTitle;
  }, [pageTitle]);

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-[70] focus:rounded-[var(--radius-control)] focus:bg-[var(--color-surface)] focus:px-3 focus:py-2 focus:shadow-[var(--shadow-pop)]">
        Asosiy mazmunga o'tish
      </a>
      <aside
        aria-label="Yon menyu"
        className={`sticky top-0 hidden h-screen shrink-0 border-r border-[var(--color-line)] bg-[var(--color-nav)] transition-[width] duration-200 lg:block print:hidden ${
          collapsed ? "w-[60px]" : "w-[240px]"
        }`}
      >
        <Sidebar
          collapsed={collapsed}
          onToggle={() => setCollapsed((v) => !v)}
          badges={badges}
          items={visible}
          openGroups={openGroups}
          onToggleGroup={toggleGroup}
        />
      </aside>

      <MobileNav
        open={menuOpen}
        onClose={() => setMenuOpen(false)}
        badges={badges}
        items={visible}
        openGroups={openGroups}
        onToggleGroup={toggleGroup}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-[var(--color-line)] bg-[var(--color-surface)] print:hidden">
          <div className="flex h-14 items-center gap-2 px-3 sm:gap-3 sm:px-5 xl:px-6">
            <IconButton icon="menu" label="Menyuni ochish" size="md" className="lg:hidden" tooltip={false} onClick={() => setMenuOpen(true)} />
            <div className="flex min-w-0 flex-1">
              <GlobalSearch />
            </div>
            <div className="flex items-center gap-1 sm:gap-1.5">
              <NotificationCenter />
              <span className="mx-1 hidden h-5 w-px bg-[var(--color-line)] sm:block" aria-hidden="true" />
              <ProfileMenu />
            </div>
          </div>
        </header>

        <div className="flex min-h-11 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-[var(--color-line)] bg-[var(--color-surface)] px-3 py-1.5 sm:px-5 xl:px-6 print:hidden">
          <Breadcrumbs items={crumbs} className="min-w-0 flex-1" />
          <div className="flex flex-wrap items-center gap-2" aria-label="Global filtrlar" role="group">
            <MarketControl />
            {current?.usesPeriod ? <PeriodControl /> : null}
          </div>
        </div>

        <main id="main" tabIndex={-1} className="min-w-0 flex-1 px-3 py-4 outline-none sm:px-5 sm:py-5 xl:px-6 print:p-0">
          <div className="mx-auto max-w-[1600px]">{planned ? <PlannedPage item={planned} /> : <Outlet />}</div>
        </main>
      </div>
    </div>
  );
}

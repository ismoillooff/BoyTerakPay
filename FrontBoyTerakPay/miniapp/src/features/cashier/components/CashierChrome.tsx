import { useEffect, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useCashier } from "../CashierContext";
import { bindBackButton } from "@/shared/telegram/webapp";
import { BottomNavigation, HomeHeader, MobileHeader, initialsOf, type NavItem } from "@/shared/ui/shell";

export function CashierBottomNav() {
  const { pending } = useCashier();
  const items: NavItem[] = [
    { to: "/cashier", label: "Bosh", icon: "home", end: true },
    { to: "/cashier/handovers", label: "Qabul", icon: "download", badge: pending },
    { to: "/cashier/cashbox", label: "Kassa", icon: "bank" },
    { to: "/cashier/history", label: "Tarix", icon: "receipt" },
    { to: "/cashier/profile", label: "Profil", icon: "user" },
  ];
  return <BottomNavigation items={items} />;
}
export function CashierPage({ title, back = false, children, home = false }: { title: string; back?: boolean; children: ReactNode; home?: boolean }) {
  const navigate = useNavigate(); const { me, unread } = useCashier();
  useEffect(() => back ? bindBackButton(() => navigate(-1)) : undefined, [back, navigate]);
  const header = home ? <HomeHeader greeting="Assalomu alaykum," name={me?.user.full_name ?? "…"} context={me?.markets.map(m => m.name).join(" · ")} unread={unread} notificationsTo="/cashier/notifications" profileTo="/cashier/profile" initials={initialsOf(me?.user.full_name)} /> : <MobileHeader title={title} back={back} unread={unread} notificationsTo="/cashier/notifications" profileTo="/cashier/profile" initials={initialsOf(me?.user.full_name)} />;
  return <>{header}<main className="page-in pb-nav mx-auto max-w-[520px] px-4 pt-3">{children}</main></>;
}

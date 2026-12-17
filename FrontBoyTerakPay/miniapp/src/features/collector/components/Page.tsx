/**
 * Sahifa qobig'i.
 *
 * Har bir ekran shu komponent ichida bo'ladi, shunda:
 *   * sarlavha va bildirishnoma belgisi hamma joyda bir xil;
 *   * pastki navigatsiya ostidagi bo'sh joy (`pb-dock-nav`) unutilmaydi;
 *   * ichki ekranlarda Telegram'ning O'Z «orqaga» tugmasi ishlaydi.
 */

import { useEffect, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";

import { CollectorHeader } from "@/features/collector/components/CollectorHeader";
import { bindBackButton } from "@/shared/telegram/webapp";

export function Page({
  title,
  subtitle,
  back = false,
  backTo,
  action,
  header,
  bleed = false,
  children,
}: {
  title: string;
  /** Sarlavha ostidagi qisqa izoh (bir qator). */
  subtitle?: string;
  /** Sarlavha o'ng tomonidagi qo'shimcha amal (qo'ng'iroqdan oldin). */
  action?: ReactNode;
  /** Ichki ekran — Telegram BackButton ko'rsatiladi. */
  back?: boolean;
  backTo?: string;
  /** Sarlavha o'rniga boshqa blok (bosh ekrandagi salomlashish). */
  header?: ReactNode;
  /** Kontent chetdan-chetga (ro'yxat bloklari o'z otступini beradi). */
  bleed?: boolean;
  children: ReactNode;
}) {
  const navigate = useNavigate();

  useEffect(() => {
    if (!back) return;
    return bindBackButton(() => {
      if (backTo) navigate(backTo);
      else navigate(-1);
    });
  }, [back, backTo, navigate]);

  return (
    <>
      {header ?? (
        <CollectorHeader title={title} subtitle={subtitle} back={back} backTo={backTo} action={action} />
      )}
      <main
        className={`page-in pb-dock-nav mx-auto max-w-[520px] ${
          bleed ? "" : "px-4"
        } pt-3 collector-page`}
      >
        {children}
      </main>
    </>
  );
}

/** Ekran ichidagi mustaqil bo'lim (sarlavha + kontent orasidagi masofa). */
export function Stack({
  children,
  gap = "md",
}: {
  children: ReactNode;
  gap?: "sm" | "md" | "lg";
}) {
  const spacing = gap === "sm" ? "space-y-2" : gap === "lg" ? "space-y-5" : "space-y-3";
  return <div className={spacing}>{children}</div>;
}

/**
 * Responsive layout auditi — brauzer ichida o'lchanadigan umumiy tekshiruvlar.
 *
 * Har bir ekran/viewport uchun bir xil savollar:
 *   * hujjat gorizontal siljiydimi (scrollWidth > clientWidth);
 *   * qaysi element ekran chetidan chiqib ketgan (kesuvchi ota-onasiz);
 *   * sahifa OXIRIGACHA aylantirilganda interaktiv element pastki menyu /
 *     boshqa pastga yopishgan qatlam ostida qoladimi (elementFromPoint);
 *   * ochiq dialog/varaq ekrandan chiqadimi va uning tugmalariga yetib
 *     bo'ladimi;
 *   * touch target juda kichikmi (WCAG 2.2 AA: 24px).
 *
 * Natija — oddiy JSON: testlar undan assertion qiladi, probe esa hisobot
 * uchun yig'adi.
 */

import type { Page } from "@playwright/test";

export interface LayoutAudit {
  viewport: { width: number; height: number };
  /** `scrollWidth - clientWidth` (0 bo'lishi kerak). */
  docOverflowPx: number;
  /** Ekran chetidan chiqqan elementlar (kesuvchi ota-onasi yo'q). */
  offscreen: string[];
  /** Pastga yopishgan qatlam ostida qolgan interaktiv elementlar. */
  covered: string[];
  /** 24px dan kichik touch target'lar. */
  tinyTargets: string[];
  /** Dialog/varaq muammolari. */
  dialogs: string[];
}

/** Kirish animatsiyalari (varaq slide-up va h.k.) tugashini kutadi — oraliq kadr o'lchanmasin. */
export async function settleAnimations(page: Page) {
  await page.waitForFunction(
    () => document.getAnimations().every((a) => a.playState !== "running" || (a.effect?.getTiming().iterations ?? 1) === Infinity),
    undefined,
    { timeout: 3_000 },
  ).catch(() => undefined);
}

export async function auditLayout(page: Page, { scrollToEnd = true } = {}): Promise<LayoutAudit> {
  await settleAnimations(page);
  if (scrollToEnd) {
    await page.evaluate(() => {
      // Ichki aylanuvchi <main> bo'lsa ham, oynaning o'zi ham oxiriga.
      window.scrollTo(0, document.documentElement.scrollHeight);
    });
    // Sticky/fixed qatlamlar joylashib olsin.
    await page.waitForTimeout(120);
  }
  return page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const vh = window.innerHeight;

    const describe = (el: Element): string => {
      const text = (el.textContent ?? "").replace(/\s+/g, " ").trim().slice(0, 40);
      const label = el.getAttribute("aria-label");
      const cls = typeof (el as HTMLElement).className === "string"
        ? (el as HTMLElement).className.split(/\s+/).filter(Boolean).slice(0, 3).join(".")
        : "";
      return `${el.tagName.toLowerCase()}${cls ? "." + cls : ""}${label ? `[aria-label="${label}"]` : ""}${text ? ` «${text}»` : ""}`;
    };

    const visible = (el: Element) => {
      const style = getComputedStyle(el);
      if (style.visibility === "hidden" || style.display === "none" || Number(style.opacity) === 0) return false;
      // Faqat ekran o'quvchisi uchun (sr-only, skip-link) — vizual emas.
      // Ularning hujjatni kengaytirishi esa `docOverflowPx` da baribir ushlanadi.
      if (el.closest(".sr-only")) return false;
      const r = el.getBoundingClientRect();
      return r.width > 1 && r.height > 1;
    };

    /**
     * Gorizontal SCROLL konteyner ichidami (chip qatori, jadval o'rami) —
     * u yerda chetdan chiqish normal: foydalanuvchi suradi.
     * `overflow: hidden/clip` bu ro'yxatga KIRMAYDI: u kontentni jimgina
     * qirqadi va aynan shunday xato (sotuvchi bosh sahifasi) yashirinadi.
     */
    const inScroller = (el: Element) => {
      for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        const ox = getComputedStyle(p).overflowX;
        if (ox === "auto" || ox === "scroll") return true;
      }
      return false;
    };

    /** `text-overflow: ellipsis` bilan ATAYLAB qisqartirilgan matn ichida. */
    const ellipsized = (el: Element) => {
      for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        const cs = getComputedStyle(p);
        if (cs.textOverflow === "ellipsis" && cs.overflowX !== "visible") return true;
      }
      return false;
    };

    /** Dekorativ element (rasm, ikon, aria-hidden) — ataylab chetga chiqishi mumkin. */
    const decorative = (el: Element) => {
      if (el.closest("[aria-hidden=true], svg, img, picture, canvas")) return true;
      if (getComputedStyle(el).pointerEvents === "none") return true;
      const interactive = el.matches("a, button, input, select, textarea, [role=button]");
      const text = Array.from(el.childNodes).some((n) => n.nodeType === Node.TEXT_NODE && (n.textContent ?? "").trim());
      return !interactive && !text && el.children.length === 0;
    };

    // ---- 1. hujjat overflow
    const docOverflowPx = Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth);

    // ---- 2. ekrandan chiqqan (yoki yashirin qirqilgan) elementlar
    const offscreen: string[] = [];
    for (const el of Array.from(document.body.querySelectorAll("*"))) {
      if (!visible(el) || decorative(el) || inScroller(el) || ellipsized(el)) continue;
      // Sahifa bo'ylab fixed/sticky bo'lmagan, lekin yopiq dialog ostidagi
      // kontent ham tekshiriladi — u baribir ko'rinadi.
      const r = el.getBoundingClientRect();
      if (r.right <= vw + 1 && r.left >= -1) continue;
      // Ota-ona ham chiqib ketgan bo'lsa — faqat eng tashqi aybdorni yozamiz.
      const parent = el.parentElement;
      if (parent && parent !== document.body && !decorative(parent)) {
        const pr = parent.getBoundingClientRect();
        if (pr.right > vw + 1 || pr.left < -1) continue;
      }
      offscreen.push(`${describe(el)} (left=${Math.round(r.left)}, right=${Math.round(r.right)}, vw=${vw})`);
      if (offscreen.length >= 8) break;
    }

    // ---- 3. pastki qatlam ostida qolgan interaktiv elementlar
    const interactive = Array.from(
      document.querySelectorAll("a[href], button, input:not([type=hidden]), select, textarea, [role=button]"),
    ).filter((el) => visible(el) && !(el as HTMLButtonElement).disabled);

    const isPinned = (el: Element) => {
      for (let p: Element | null = el; p; p = p.parentElement) {
        const pos = getComputedStyle(p).position;
        if (pos === "fixed" || pos === "sticky") return p;
      }
      return null;
    };

    const covered: string[] = [];
    for (const el of interactive) {
      if (isPinned(el)) continue; // menyuning o'zi / sarlavha tugmalari
      const r = el.getBoundingClientRect();
      const cx = r.left + r.width / 2;
      const cy = r.top + r.height / 2;
      if (cy < 0 || cy > vh || cx < 0 || cx > vw) continue;
      const hit = document.elementFromPoint(cx, cy);
      if (!hit || el.contains(hit) || hit.contains(el)) continue;
      const pinned = isPinned(hit);
      if (!pinned) continue;
      const pr = pinned.getBoundingClientRect();
      // Faqat PASTGA yopishgan qatlam (menyu, action bar) — yuqoridagi
      // sticky sarlavha scroll paytida tabiiy ravishda ustidan o'tadi.
      if (pr.top < vh / 2) continue;
      covered.push(`${describe(el)} ← ${describe(pinned).slice(0, 60)}`);
      if (covered.length >= 8) break;
    }

    // ---- 4. touch target
    const tinyTargets: string[] = [];
    for (const el of interactive) {
      if (el.matches("input[type=radio], input[type=checkbox]")) continue;
      // Matn ichidagi inline havola — WCAG 2.5.8 istisnosi.
      if (el.tagName === "A" && getComputedStyle(el).display === "inline") continue;
      const r = el.getBoundingClientRect();
      if (r.width < 24 || r.height < 24) {
        tinyTargets.push(`${describe(el)} (${Math.round(r.width)}×${Math.round(r.height)})`);
        if (tinyTargets.length >= 8) break;
      }
    }

    // ---- 5. dialog / varaq
    const dialogs: string[] = [];
    for (const dialog of Array.from(document.querySelectorAll("[role=dialog], [role=alertdialog], dialog[open]"))) {
      if (!visible(dialog)) continue;
      const r = dialog.getBoundingClientRect();
      const name = dialog.getAttribute("aria-label") ?? describe(dialog).slice(0, 40);
      if (r.top < -1 || r.bottom > vh + 1) dialogs.push(`«${name}» ekran balandligidan chiqdi (top=${Math.round(r.top)}, bottom=${Math.round(r.bottom)}, vh=${vh})`);
      if (r.left < -1 || r.right > vw + 1) dialogs.push(`«${name}» ekran kengligidan chiqdi`);
      for (const button of Array.from(dialog.querySelectorAll("button, a[href]"))) {
        if (!visible(button)) continue;
        const br = button.getBoundingClientRect();
        if (br.top >= 0 && br.bottom <= vh + 1) continue;
        // Aylantiriladigan ichki qism ichida bo'lsa — yetib bo'ladi.
        let scrollable = false;
        for (let p = button.parentElement; p && p !== dialog.parentElement; p = p.parentElement) {
          const oy = getComputedStyle(p).overflowY;
          if ((oy === "auto" || oy === "scroll") && p.scrollHeight > p.clientHeight) { scrollable = true; break; }
        }
        if (!scrollable) dialogs.push(`«${name}»: ${describe(button)} ko'rinish maydonidan tashqarida va unga aylantirib yetib bo'lmaydi`);
      }
    }

    return { viewport: { width: vw, height: vh }, docOverflowPx, offscreen, covered, tinyTargets, dialogs };
  });
}

/**
 * Element HAQIQATAN bosiladimi: ko'rinish maydonida va markazida aynan
 * o'zi turibdi (ustida menyu/overlay yo'q). `null` — hammasi joyida.
 */
export async function hitTestProblem(page: Page, locator: ReturnType<Page["locator"]>): Promise<string | null> {
  await settleAnimations(page);
  const handle = await locator.elementHandle();
  if (!handle) return "element topilmadi";
  // Foydalanuvchi kabi: elementni ekran o'rtasiga aylantiramiz (qisman
  // ko'ringan, lekin menyu ostida qolgan tugma ham shunday bosiladi).
  // Pastki padding yetarliligi alohida — `auditLayout().covered` da.
  await handle.evaluate((el) => el.scrollIntoView({ block: "center", inline: "nearest" }));
  await page.waitForTimeout(80);
  return handle.evaluate((el) => {
    const r = el.getBoundingClientRect();
    if (r.bottom > window.innerHeight + 1 || r.top < -1) return `ko'rinish maydonidan tashqarida (top=${Math.round(r.top)}, bottom=${Math.round(r.bottom)}, vh=${window.innerHeight})`;
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (hit && (el.contains(hit) || hit.contains(el))) return null;
    return `ustini yopgan: ${hit ? `${hit.tagName.toLowerCase()}.${String((hit as HTMLElement).className).slice(0, 60)}` : "hech narsa"}`;
  });
}

export const RESPONSIVE_VIEWPORTS = [
  { width: 320, height: 568 },
  { width: 360, height: 640 },
  { width: 390, height: 844 },
  { width: 414, height: 896 },
  { width: 768, height: 1024 },
  { width: 1024, height: 768 },
  { width: 1366, height: 768 },
  { width: 1440, height: 900 },
] as const;

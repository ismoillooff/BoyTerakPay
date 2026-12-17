/**
 * Pastki menyu CTA'ni yopmasligi uchun CSS kafolatlari (regressiya).
 * jsdom layout hisoblamaydi, shuning uchun qoidalar manba CSS'dan tekshiriladi.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(__dirname, "../../../styles/index.css"), "utf8");
const collector = readFileSync(resolve(__dirname, "../../../features/collector/collector.css"), "utf8");
const token = (name: string) => Number(css.match(new RegExp(`--${name}:\\s*(\\d+)`))?.[1]);

describe("pastki menyu qatlamlari", () => {
  it("qatlam tartibi: sticky < menyu < sheet < toast", () => {
    expect(token("z-sticky")).toBeLessThan(token("z-nav"));
    expect(token("z-nav")).toBeLessThan(token("z-sheet"));
    expect(token("z-sheet")).toBeLessThan(token("z-toast"));
  });

  it("safe-area iOS env() va Telegram o'zgaruvchisini birga hisobga oladi", () => {
    expect(css).toMatch(/--safe-bottom:\s*max\(env\(safe-area-inset-bottom, 0px\), var\(--tg-safe-area-inset-bottom, 0px\)\)/);
  });

  it("sahifa pastki bo'shlig'i menyu + safe-area + 16px", () => {
    expect(css).toMatch(/\.pb-nav \{\s*padding-bottom: calc\(var\(--bottom-nav-height\) \+ var\(--safe-bottom\) \+ 16px\);/);
  });

  it("pattachi menyusi — sotuvchi kabi 68px dock, safe-area ichiga siqilmaydi, sheet'dan pastda", () => {
    const block = (sel: string) => collector.slice(collector.indexOf(`${sel} {`), collector.indexOf("}", collector.indexOf(`${sel} {`)));
    const nav = block(".col-bottom-nav");
    expect(nav).toContain("box-sizing: content-box");
    expect(nav).toContain("z-index: var(--z-nav)");
    expect(nav).toContain("max(8px, var(--safe-bottom))");
    expect(block(".col-nav-dock")).toContain("height: 68px");
  });

  it("pattachi sahifa pastki bo'shlig'i dock + safe-area dan katta", () => {
    expect(css).toMatch(/\.pb-dock-nav \{\s*padding-bottom: calc\(68px \+ max\(8px, var\(--safe-bottom\)\) \+ 20px\);/);
  });

  it("toast offseti umumiy token: oddiy menyuda 60px, dock bo'lsa dock + 12px", () => {
    const toast = readFileSync(resolve(__dirname, "../toast.tsx"), "utf8");
    expect(toast).toContain('bottom: "var(--toast-offset)"');
    expect(css).toMatch(/:root \{\s*--toast-offset: calc\(var\(--bottom-nav-height\) \+ var\(--safe-bottom\) \+ 16px\);/);
    expect(css).toMatch(/html\.has-dock-nav \{\s*--toast-offset: calc\(68px \+ max\(8px, var\(--safe-bottom\)\) \+ 12px\);/);
  });
});

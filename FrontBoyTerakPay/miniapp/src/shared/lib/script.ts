/**
 * Ilova yozuvi: o'zbek lotin (asosiy) yoki kirill.
 *
 * Barcha matnlar kodda LOTIN yozuvida. Kirill tanlanganda alohida tarjima
 * fayllari yuritilmaydi — ekrandagi matn DOM darajasida qoidalar asosida
 * transliteratsiya qilinadi. Shu sababli serverdan kelgan xabarlar
 * (xatolar, bildirishnomalar) ham avtomatik kirillda ko'rinadi.
 *
 * React matnni yangilasa (`nodeValue` yoki yangi tugun), MutationObserver
 * uni qayta o'giradi. Asl lotin matn WeakMap'da saqlanadi — lotinga qaytishda
 * sahifani qayta yuklash shart emas.
 *
 * O'girilmaydi: `data-no-translit` / `translate="no"` ichidagi matn,
 * input/textarea qiymatlari, URL/e-mail, raqam yopishgan so'zlar,
 * KATTA HARFLI qisqartmalar (QR, UZS) va brend nomlari.
 */

import { useSyncExternalStore } from "react";

export type Script = "latn" | "cyrl";

const STORAGE_KEY = "boyterak:script";
const APOSTROPHES = "'ʻʼ’‘`";

const SINGLE: Record<string, string> = {
  a: "а", b: "б", c: "ц", d: "д", f: "ф", g: "г", h: "ҳ", i: "и",
  j: "ж", k: "к", l: "л", m: "м", n: "н", o: "о", p: "п", q: "қ",
  r: "р", s: "с", t: "т", u: "у", v: "в", w: "в", x: "х", y: "й", z: "з",
};
const Y_PAIRS: Record<string, string> = { o: "ё", u: "ю", a: "я", e: "е" };
const VOWELS = "aeiou";

/** Lotinda qolishi kerak bo'lgan brend va xorijiy nomlar (kichik harfda). */
const KEEP = new Set([
  "payme", "click", "telegram", "boyterak", "pay", "uzcard", "humo",
  "visa", "mastercard", "uzum", "nyrosoft",
]);

const isApostrophe = (ch: string | undefined) => !!ch && APOSTROPHES.includes(ch);
const caseLike = (src: string, out: string) => (src !== src.toLowerCase() ? out.toUpperCase() : out);

function transliterateWord(word: string): string {
  let out = "";
  for (let i = 0; i < word.length; i++) {
    const ch = word[i];
    const lower = ch.toLowerCase();
    const next = word[i + 1];
    const nextLower = next?.toLowerCase();

    if ((lower === "o" || lower === "g") && isApostrophe(next)) {
      out += caseLike(ch, lower === "o" ? "ў" : "ғ");
      i++;
    } else if (lower === "s" && nextLower === "h") {
      out += caseLike(ch, "ш");
      i++;
    } else if (lower === "c" && nextLower === "h") {
      out += caseLike(ch, "ч");
      i++;
    } else if (
      lower === "y" &&
      nextLower &&
      nextLower in Y_PAIRS &&
      // «yo'l» → «йўл», «ёл» emas: o' — alohida harf.
      !(nextLower === "o" && isApostrophe(word[i + 2]))
    ) {
      out += caseLike(ch, Y_PAIRS[nextLower]);
      i++;
    } else if (lower === "e") {
      const prev = word[i - 1]?.toLowerCase();
      out += caseLike(ch, i === 0 || (prev && VOWELS.includes(prev)) ? "э" : "е");
    } else if (isApostrophe(ch)) {
      out += "ъ";
    } else {
      out += SINGLE[lower] ? caseLike(ch, SINGLE[lower]) : ch;
    }
  }
  return out;
}

const WORD_RE = /[A-Za-z][A-Za-z'ʻʼ’‘`]*/g;
const DIGIT = /[0-9]/;

/** Matndagi o'zbek lotin so'zlarini kirillga o'giradi. */
export function toCyrillic(text: string): string {
  return text.replace(WORD_RE, (match, offset: number, source: string) => {
    // Oxiridagi apostrof — tirnoq belgisi, harf emas.
    const word = match.replace(/['ʻʼ’‘`]+$/, "");
    const tail = match.slice(word.length);
    const prev = source[offset - 1] ?? "";
    const next = source[offset + word.length] ?? "";
    const next2 = source[offset + word.length + 1] ?? "";

    const technical =
      DIGIT.test(prev) || (prev !== "" && "@/\\_.#".includes(prev)) ||
      DIGIT.test(next) || (next !== "" && "@/\\_".includes(next)) ||
      (next === "." && /[A-Za-z]/.test(next2)) ||
      (next === ":" && next2 === "/");
    const acronym = word.length > 1 && word === word.toUpperCase();

    if (technical || acronym || KEEP.has(word.toLowerCase())) return match;
    return transliterateWord(word) + tail;
  });
}

/* ------------------------------------------------------------------ */
/* Tanlov holati                                                       */
/* ------------------------------------------------------------------ */

function readStored(): Script {
  try {
    return localStorage.getItem(STORAGE_KEY) === "cyrl" ? "cyrl" : "latn";
  } catch {
    return "latn";
  }
}

let current: Script = "latn";
const listeners = new Set<() => void>();

export function getScript(): Script {
  return current;
}

export function setScript(next: Script): void {
  if (next === current) return;
  current = next;
  try {
    localStorage.setItem(STORAGE_KEY, next);
  } catch {
    /* Saqlab bo'lmasa ham joriy sessiyada ishlayveradi. */
  }
  apply();
  listeners.forEach((fn) => fn());
}

export function useScript(): [Script, (next: Script) => void] {
  const value = useSyncExternalStore(
    (fn) => {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    getScript,
    getScript,
  );
  return [value, setScript];
}

/* ------------------------------------------------------------------ */
/* DOM transliteratsiyasi                                              */
/* ------------------------------------------------------------------ */

const ATTRS = ["placeholder", "aria-label", "title", "alt"];
const SKIP_SELECTOR =
  "[data-no-translit],[translate='no'],script,style,textarea,code,pre,[contenteditable='true']";

type Pair = { orig: string; out: string };
const textState = new WeakMap<Text, Pair>();
const attrState = new WeakMap<Element, Map<string, Pair>>();
let observer: MutationObserver | null = null;

function skipped(el: Element | null): boolean {
  return !el || el.closest(SKIP_SELECTOR) !== null;
}

function convertText(node: Text): void {
  if (skipped(node.parentElement)) return;
  const value = node.nodeValue ?? "";
  const state = textState.get(node);
  if (state && state.out === value) return;
  const out = toCyrillic(value);
  if (out === value) {
    textState.delete(node);
    return;
  }
  textState.set(node, { orig: value, out });
  node.nodeValue = out;
}

function convertAttr(el: Element, name: string): void {
  const value = el.getAttribute(name);
  if (value === null || skipped(el)) return;
  let map = attrState.get(el);
  const state = map?.get(name);
  if (state && state.out === value) return;
  const out = toCyrillic(value);
  if (out === value) {
    map?.delete(name);
    return;
  }
  if (!map) attrState.set(el, (map = new Map()));
  map.set(name, { orig: value, out });
  el.setAttribute(name, out);
}

function convertTree(root: Node): void {
  if (root.nodeType === Node.TEXT_NODE) {
    convertText(root as Text);
    return;
  }
  if (root.nodeType !== Node.ELEMENT_NODE) return;
  const el = root as Element;
  if (skipped(el)) return;
  ATTRS.forEach((name) => convertAttr(el, name));
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.nodeType === Node.TEXT_NODE) convertText(node as Text);
    else ATTRS.forEach((name) => convertAttr(node as Element, name));
  }
}

function revertTree(root: Element): void {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let node: Node | null = root; node; node = walker.nextNode()) {
    if (node.nodeType === Node.TEXT_NODE) {
      const text = node as Text;
      const state = textState.get(text);
      if (state && text.nodeValue === state.out) text.nodeValue = state.orig;
      textState.delete(text);
    } else {
      const el = node as Element;
      attrState.get(el)?.forEach((state, name) => {
        if (el.getAttribute(name) === state.out) el.setAttribute(name, state.orig);
      });
      attrState.delete(el);
    }
  }
}

function onMutations(mutations: MutationRecord[]): void {
  for (const m of mutations) {
    if (m.type === "characterData") convertText(m.target as Text);
    else if (m.type === "attributes" && m.attributeName) convertAttr(m.target as Element, m.attributeName);
    else m.addedNodes.forEach(convertTree);
  }
}

function apply(): void {
  document.documentElement.lang = current === "cyrl" ? "uz-Cyrl" : "uz-Latn";
  if (current === "cyrl") {
    if (!observer) {
      observer = new MutationObserver(onMutations);
      observer.observe(document.body, {
        subtree: true,
        childList: true,
        characterData: true,
        attributes: true,
        attributeFilter: ATTRS,
      });
    }
    convertTree(document.body);
  } else {
    observer?.disconnect();
    observer = null;
    revertTree(document.body);
  }
}

/** Ilova ishga tushganda bir marta chaqiriladi. */
export function initScript(): void {
  current = readStored();
  apply();
}

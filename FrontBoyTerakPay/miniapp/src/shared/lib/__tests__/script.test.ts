import { afterEach, describe, expect, it } from "vitest";

import { initScript, setScript, toCyrillic } from "@/shared/lib/script";

describe("toCyrillic", () => {
  it.each([
    ["To'lov", "Тўлов"],
    ["Yig'im", "Йиғим"],
    ["yo'l", "йўл"],
    ["Shartnoma", "Шартнома"],
    ["Bugun kirim", "Бугун кирим"],
    ["ma'lumot", "маълумот"],
    ["Eslatma", "Эслатма"],
    ["Yangi to'lov boshlang.", "Янги тўлов бошланг."],
    ["yozuv", "ёзув"],
    ["Qisman to'langan", "Қисман тўланган"],
    ["Ilovani yopish", "Иловани ёпиш"],
    ["ish", "иш"],
    ["mayda", "майда"],
    ["o'qituvchi", "ўқитувчи"],
  ])("%s → %s", (latin, cyrillic) => {
    expect(toCyrillic(latin)).toBe(cyrillic);
  });

  it("texnik matn, qisqartma va brendlarni o'zgartirmaydi", () => {
    expect(toCyrillic("QR orqali Payme yoki Click")).toBe("QR орқали Payme ёки Click");
    expect(toCyrillic("boyterak.nyrosoft.uz")).toBe("boyterak.nyrosoft.uz");
    expect(toCyrillic("v1.0.0")).toBe("v1.0.0");
    expect(toCyrillic("12 500 so'm")).toBe("12 500 сўм");
    expect(toCyrillic("3-sahifa")).toBe("3-саҳифа");
  });
});

describe("DOM yozuvi", () => {
  afterEach(() => {
    setScript("latn");
    document.body.innerHTML = "";
  });

  it("kirillga o'giradi va lotinga qaytaradi", async () => {
    document.body.innerHTML = `<p id="a">To'lov</p><input id="i" placeholder="Qidirish" /><span data-no-translit>O'zbekcha</span>`;
    initScript();
    setScript("cyrl");
    expect(document.getElementById("a")!.textContent).toBe("Тўлов");
    expect(document.getElementById("i")!.getAttribute("placeholder")).toBe("Қидириш");
    expect(document.querySelector("span")!.textContent).toBe("O'zbekcha");

    const added = document.createElement("b");
    added.textContent = "Yangi";
    document.body.appendChild(added);
    await new Promise((r) => setTimeout(r, 0));
    expect(added.textContent).toBe("Янги");

    setScript("latn");
    expect(document.getElementById("a")!.textContent).toBe("To'lov");
    expect(document.getElementById("i")!.getAttribute("placeholder")).toBe("Qidirish");
    expect(document.documentElement.lang).toBe("uz-Latn");
  });
});

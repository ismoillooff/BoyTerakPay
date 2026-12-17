import { describe, expect, it } from "vitest";
import { formatUzs, uzsToTiyin } from "../money";

describe("integer money parser", () => {
  it("so'mni tiyinga floating point ishlatmasdan aylantiradi", () => {
    expect(uzsToTiyin("1 000,25")).toBe(100025);
    expect(uzsToTiyin("0.01")).toBe(1);
  });
  it("noto'g'ri va manfiy qiymatlarni rad etadi", () => {
    expect(uzsToTiyin("1.001")).toBeNull();
    expect(uzsToTiyin("-10")).toBeNull();
  });
  it("tiyinni aniq formatlaydi", () => expect(formatUzs(100025)).toBe("1 000,25"));
});

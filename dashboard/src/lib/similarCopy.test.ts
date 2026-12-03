// The reading bar for the first layer of the "Cases like this" page, fixed in the design spec of 2026-11-10 before
// the copy was written: short sentences, no jargon word, "bail" explained at its first appearance, and a school
// reading grade of 5 or lower by the Flesch-Kincaid formula.
import { describe, expect, it } from "vitest";
import { PLAIN, plainText } from "./similarCopy";

const JARGON = ["anticipatory", "adjusted", "standardised", "standardized", "interval", "confidence", "stratum", "cohort",
  "rule-recovered", "sensitivity", "jurisdiction", "precedent", "statistical", "percentage", "probability", "model-validated",
  "dataset", "algorithm", "regression", "bootstrap", "variance"];

const sentences = (text: string) => text.split(/(?<=[.!?:])\s+/).map((s) => s.trim()).filter(Boolean);
const words = (s: string) => s.split(/\s+/).filter((w) => /[A-Za-z0-9]/.test(w));
const syllables = (w: string) => {
  const t = w.toLowerCase().replace(/[^a-z]/g, "").replace(/e$/, "");
  const m = t.match(/[aeiouy]+/g);
  return Math.max(1, m ? m.length : 1);
};

function grade(all: string[]) {
  const ss = all.flatMap(sentences);
  const ws = ss.flatMap(words);
  const syl = ws.reduce((a, w) => a + syllables(w), 0);
  return 0.39 * (ws.length / ss.length) + 11.8 * (syl / ws.length) - 15.59;
}

describe("plain-language layer", () => {
  const all = plainText();
  const ss = all.flatMap(sentences);

  it("uses short sentences", () => {
    const lengths = ss.map((s) => words(s).length);
    expect(Math.max(...lengths), ss[lengths.indexOf(Math.max(...lengths))]).toBeLessThanOrEqual(16);
    expect(lengths.reduce((a, b) => a + b, 0) / lengths.length).toBeLessThanOrEqual(9);
  });

  it("reads at about school grade 5 or lower", () => {
    expect(grade(all)).toBeLessThanOrEqual(5);
  });

  it("holds no jargon word", () => {
    const text = all.join(" ").toLowerCase();
    for (const word of JARGON) expect(text, word).not.toContain(word);
  });

  it("explains bail the first time it appears", () => {
    const first = all.find((s) => /\bbail\b/i.test(s))!;
    expect(first).toMatch(/is called bail/);
  });

  it("states every number with a sentence beside it, and never promises an outcome", () => {
    expect(PLAIN.answer(85)).toContain("85");
    expect(PLAIN.range(82, 88)).toContain("82");
    const text = all.join(" ").toLowerCase();
    for (const bad of ["will get", "will be granted", "will be denied", "chance", "likely", "predict", "you should", "your case"]) expect(text, bad).not.toContain(bad);
  });

  it("says plainly what the page cannot do", () => {
    expect(PLAIN.cannot.join(" ")).toMatch(/not legal advice/);
    expect(`${PLAIN.cannot.join(" ")} ${PLAIN.help}`).toMatch(/ask a lawyer/);
    expect(PLAIN.help).toContain("15100");
  });
});

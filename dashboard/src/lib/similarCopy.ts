// The first layer of the "Cases like this" page, in plain words. Every string a reader with no legal background sees comes from here, and
// similarCopy.test.ts holds it to a reading bar fixed beforehand (design spec 2026-11-10): short sentences, no jargon
// word, and "bail" explained the first time it appears. Official names live in similar.ts and in the detail layer.
// Wording revised the same day after three independent reviews (plain language, accessibility, privacy).

export const PLAIN = {
  oneLine: "Sometimes a person is said to have broken a law. A judge decides if they can stay at home until the case ends. Staying at home is called bail. This page counts how judges decided old cases.",
  stepsTitle: "How this works",
  steps: [
    { head: "What happens", body: "A judge decides if the person can stay at home until the case is over. If not, the person stays in jail. Staying at home is called bail." },
    { head: "What we did", body: "A computer program read old court orders. It sorted each one as a yes or a no. Then we counted." },
    { head: "What you can do", body: "Pick a court and a kind of case. See what happened before. Then you can ask why." },
  ],
  scope: "We group cases only by court, kind of case and kind of bail. We do not look at what happened in each case.",
  pickerTitle: "Pick a case to look at",
  court: "Which court?",
  courtHint: "A court is where judges decide. These are High Courts.",
  category: "What kind of case?",
  bail: "Which kind of bail?",
  bailHint: "Bail means staying at home until the case ends.",
  yesMeans: "Yes means the judge let the person stay at home. No means the person stayed in jail.",
  aboutOld: "This is about old cases only. It is not a number for anyone's case today. Each case is different.",
  legendYes: "Filled circle: got a yes.",
  legendNo: "Empty circle: got a no.",
  othersTitle: "The same kind of case in other courts",
  othersLead: "Different courts show different numbers. We do not know why. A grown-up can ask why. This does not say who is right.",
  carefulTitle: "Careful! This number is not exact.",
  carefulLead: "Here is why.",
  computers: "A computer program read each court order. It can make mistakes. No person has read them all.",
  gapNote: "Look at all kinds of cases together. Courts look more or less different, depending on how we count.",
  jharkhandTag: "many counted as yes from the word bail",
  keralaTag: "some kinds of bail worked out from the words",
  readTitle: "Read the real orders",
  readLead: "Lawyers can open the real court orders here. They are written in legal English.",
  readNote: "The list is built from a different file. Its counts can differ.",
  cannotTitle: "What this page cannot do",
  cannot: ["It only counts old cases.", "It cannot tell what a judge will decide in any case, today or later.", "It cannot tell anyone what to do in their own case.", "It is not legal advice."],
  help: "For a real case, ask a lawyer. Free legal help: call 15100 (NALSA).",
  noNumber: "We show no number for this group. It may be too small. Or it may sit next to a very small group.",
  tryOther: "Try another kind of bail, or another kind of case.",
  answer: (r: number) => `Think of 100 old cases like this. Each ended with a clear yes or no. About ${r} got a yes.`,
  counted: (n: string) => `We counted ${n} old cases that ended with a clear yes or no.`,
  range: (lo: number, hi: number) => `A different set of old cases could give anything from ${lo} to ${hi} out of 100.`,
  other: (court: string, r: number, n: string) => `${court}: about ${r} out of 100, from ${n} cases.`,
  otherNone: (court: string) => `${court}: too few cases to show.`,
  clear: (court: string, share: number) => `In ${court}, about ${share} out of 100 old cases of all kinds had a clear answer. We left out the rest.`,
  kerala: "In Kerala, many orders do not say which kind of bail. We worked it out from the words. We may have got some wrong.",
  strict: (r: number, n: string) => `Leave out the ones we had to work out. Then the number is ${r} out of 100. That uses only ${n} cases.`,
  strictSmall: "Leave out the ones we had to work out. Then too few cases are left to show a number.",
  jharkhand: (n: number) => `In Jharkhand, many orders say only the word bail. We counted those as a yes. We read ${n} of them to check. All ${n} said yes.`,
  recorded: (r: number) => `Leave out the orders that say only the word bail. Then the number is ${r} out of 100.`,
  recordedSmall: "Leave out the orders that say only the word bail. Then too few cases are left to show a number.",
  gap: (lo: number, hi: number) => `The highest court and the lowest court can be far apart. The gap is ${lo} to ${hi} out of 100, depending on how we count. This is not the number for the case you picked.`,
  years: (lo: number, hi: number) => `The old cases are from ${lo} to ${hi}.`,
};

/** Every sentence a young reader can see, with sample numbers filled in, in reading order. */
export function plainText(): string[] {
  const k = PLAIN;
  return [
    k.oneLine, k.stepsTitle, ...k.steps.flatMap((s) => [s.head, s.body]), k.scope, k.years(2020, 2025), k.pickerTitle,
    k.court, k.courtHint, k.category, k.bail, k.bailHint,
    k.answer(85), k.yesMeans, k.legendYes, k.legendNo, k.counted("1,234"), k.range(82, 88), k.aboutOld, k.noNumber, k.tryOther,
    k.othersTitle, k.othersLead, k.other("Kerala", 77, "402"), k.otherNone("Kerala"),
    k.carefulTitle, k.carefulLead, k.clear("Kerala", 72), k.kerala, k.strict(77, "236"), k.strictSmall, k.jharkhand(150),
    k.recorded(71), k.recordedSmall, k.gapNote, k.gap(9, 26), k.computers, k.readTitle, k.readLead, k.readNote,
    k.cannotTitle, ...k.cannot, k.help,
  ];
}

export const pct = (x: number | null | undefined, digits = 0): string =>
  x == null || !Number.isFinite(x) ? "n/a" : `${(x * 100).toFixed(digits)}%`;

export const pp = (x: number | null | undefined, digits = 1): string =>
  x == null || !Number.isFinite(x) ? "n/a" : `${x >= 0 ? "+" : "−"}${Math.abs(x).toFixed(digits)} points`;

export const int = (x: number | null | undefined): string =>
  x == null || !Number.isFinite(x) ? "n/a" : Math.round(x).toLocaleString("en-US");

export const num = (x: number | null | undefined, digits = 3): string =>
  x == null || !Number.isFinite(x) ? "n/a" : x.toFixed(digits);

export const signed = (x: number, digits = 3): string => `${x >= 0 ? "+" : "−"}${Math.abs(x).toFixed(digits)}`;

export const BAND_LABEL: Record<string, string> = {
  under_6m: "Under 6 months",
  "6_12m": "6 to 12 months",
  over_12m: "Over 12 months",
  not_recorded: "Not recorded",
};

export const ARM_LABEL: Record<string, string> = {
  constant: "Always the base rate",
  tfidf_lr: "Bag-of-words model, raw",
  tfidf_lr_platt: "Bag-of-words model, recalibrated (baseline)",
  tfidf_lr_isotonic: "Bag-of-words model, isotonic",
  laya_zero: "Open decision model, zero-shot",
  laya_ft: "Open decision model, fine-tuned",
};
export const FORM_LABEL: Record<string, string> = { raw: "as released", val_platt: "recalibrated on validation data" };

const MODEL_ARMS = new Set(["laya_zero", "laya_ft"]);
/** Name of an arm in a given form. Only the open model has an "as released" form; the baselines are reported as fitted. */
export const armName = (arm: string, form: string): string =>
  `${ARM_LABEL[arm] ?? arm}${MODEL_ARMS.has(arm) ? `, ${FORM_LABEL[form] ?? form}` : ""}`;

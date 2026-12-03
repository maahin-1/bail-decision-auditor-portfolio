import type { DecisionArm } from "../types";
import { ARM_LABEL } from "./format";

/** How the probabilities of an arm were produced. A raw probability arm is never called recalibrated. */
export function probabilityForm(arm: DecisionArm): string {
  if (arm.form === "val_platt") return "recalibrated on the validation data";
  if (arm.arm === "tfidf_lr_platt") return "Platt-recalibrated, as fitted for this arm";
  if (arm.arm === "tfidf_lr_isotonic") return "isotonic-recalibrated, as fitted for this arm";
  if (arm.arm === "constant") return "the base rate, no model";
  return "as fitted or released, not recalibrated";
}

/** Cases that fall in the bins of the plotted arm: the sample count the diagram and its table rest on. */
export const binnedCases = (arm: DecisionArm): number => arm.reliability.reduce((sum, b) => sum + b.n, 0);

/** The figures that describe the SELECTED arm, in one place so the summary, the table and the diagram cannot describe different arms. */
export function selectedFigures(arm: DecisionArm, testCases: number) {
  return {
    name: ARM_LABEL[arm.arm] ?? arm.arm,            // the probability form is stated separately, so it is not repeated in the name
    form: probabilityForm(arm),
    brier: arm.brier,
    ece: arm.ece,
    macro_f1: arm.macro_f1,
    accuracy: arm.accuracy,
    cases: binnedCases(arm),
    testCases,
    complete: binnedCases(arm) === testCases,
  };
}

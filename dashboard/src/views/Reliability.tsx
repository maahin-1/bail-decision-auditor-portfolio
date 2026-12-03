import { useState } from "react";
import { useData } from "../data";
import { Card, Chip, ChartFrame, DataTable, PageHeader, verdictTone } from "../components/ui";
import { PowerCurve } from "../components/charts/PowerCurve";
import { ReliabilityDiagram } from "../components/charts/Reliability";
import { DecisionBars } from "../components/charts/DecisionBars";
import { armName, num, pct } from "../lib/format";
import { selectedFigures } from "../lib/reliabilityCopy";

export function ReliabilityView() {
  const { bundle } = useData();
  const { scorecard, power, decision } = bundle.reliability;
  const failed = scorecard.filter((r) => r.verdict === "failed").length;
  const pending = scorecard.filter((r) => r.verdict === "not_measured").length;
  const withBins = decision.arms.filter((a) => a.reliability.length);
  const [armKey, setArmKey] = useState(`${decision.baseline_arm}|raw`);
  const arm = withBins.find((a) => `${a.arm}|${a.form}` === armKey) ?? withBins[0];
  const base = decision.arms.find((a) => a.arm === decision.baseline_arm && a.form === "raw")!;
  const shown = selectedFigures(arm, decision.split_sizes.test);
  const isBase = arm.arm === base.arm && arm.form === base.form;
  const tuned = decision.arms.find((a) => a.arm === "laya_ft" && a.form === "val_platt")?.vs_baseline?.difference ?? 0;
  const anyMet = Object.values(decision.bar_verdicts).some((v) => v === "passes");

  return (
    <>
      <PageHeader
        title="Reliability"
        lead={<>Every check run on the data and models behind these results, with the bar set in advance where there was one. {failed} failed{pending ? `, ${pending} not done yet` : ""}. A failed check is shown, not hidden.</>}
      />

      <Card data-reveal className="mb-8">
        <DataTable
          caption="Scorecard of checks"
          rowKey={(r) => r.check}
          rows={scorecard}
          columns={[
            { key: "check", label: "Check", render: (r) => <span className="font-medium">{r.check}</span> },
            { key: "measured", label: "Measured", render: (r) => r.measured },
            { key: "bar", label: "Bar set in advance", render: (r) => r.bar },
            { key: "verdict", label: "Result", render: (r) => <Chip tone={verdictTone(r.verdict)}>{r.verdict_label}</Chip>, sort: (r) => r.verdict },
            { key: "recorded", label: "Recorded", render: (r) => <span className="text-muted-ink">{r.recorded}</span> },
          ]}
        />
      </Card>

      <div className="mb-8 grid grid-cols-1 items-start gap-6 xl:grid-cols-2">
        <ChartFrame
          title="Chance of detecting a real gap"
          summary={<>Planted gaps of 10, 20 and 30 points were added to the real data structure. A 20-point gap was flagged in {pct(power.curve.find((c) => c.points === 20)?.main)} of trials and confirmed as a headline finding in {pct(power.curve.find((c) => c.points === 20)?.robust)}. Finding nothing does not show the courts are consistent.</>}
          note={`${power.trials} simulated trials per gap. With no gap added, a region was flagged in ${pct(power.null.any_main_flag_rate)} of trials and a headline finding in ${pct(power.null.any_robust_flag_rate)}.`}
          table={
            <DataTable caption="Detection chance by gap size" rowKey={(r) => String(r.points)} rows={power.curve}
              columns={[
                { key: "p", label: "Gap (points)", align: "n", render: (r) => r.points },
                { key: "m", label: "Flagged", align: "n", render: (r) => pct(r.main) },
                { key: "r", label: "Confirmed as headline", align: "n", render: (r) => pct(r.robust) },
              ]} />
          }
        >
          <PowerCurve power={power} />
        </ChartFrame>

        <ChartFrame
          title="Does stated confidence match what happened?"
          summary={
            <>
              <span data-selected-arm>Shown: {shown.name} ({shown.form}). Brier score {num(shown.brier)}, calibration error {num(shown.ece)}, macro-F1 {num(shown.macro_f1)}, accuracy {num(shown.accuracy, 2)}, on the {shown.testCases} held-out cases. {shown.complete ? `The diagram's bins hold all ${shown.cases} of them.` : `The diagram's bins hold ${shown.cases} of them.`}</span>{" "}
              <span data-baseline-comparison>
                {isBase ? "This is the baseline the other models are compared with." : `Baseline for comparison, not the model shown: ${armName(base.arm, base.form)}, Brier score ${num(base.brier)}, calibration error ${num(base.ece)}.`}
              </span>{" "}
              Dots on the dashed diagonal mean stated confidence matched the observed rate.
            </>
          }
          note="Dot size shows how many cases fell in the bin. Choose another model to compare."
          table={
            <DataTable caption={`Reliability bins, ${shown.name}`} rowKey={(r) => String(r.bin)} rows={arm.reliability}
              columns={[
                { key: "b", label: "Bin", align: "n", render: (r) => r.bin + 1 },
                { key: "n", label: "Cases", align: "n", render: (r) => r.n },
                { key: "c", label: "Stated confidence", align: "n", render: (r) => pct(r.mean_confidence, 1) },
                { key: "o", label: "Share granted", align: "n", render: (r) => pct(r.observed_rate, 1) },
              ]} />
          }
        >
          <label className="mb-3 block text-sm">
            <span className="mr-2 font-medium">Model</span>
            <select value={armKey} onChange={(e) => setArmKey(e.target.value)} className="min-h-11 max-w-full rounded-md border border-border-strong bg-card px-3">
              {withBins.map((a) => (
                <option key={`${a.arm}|${a.form}`} value={`${a.arm}|${a.form}`}>{armName(a.arm, a.form)}</option>
              ))}
            </select>
          </label>
          <ReliabilityDiagram arm={arm} label={`${shown.name}, ${shown.form}`} />
        </ChartFrame>
      </div>

      <ChartFrame
        title="Did an open decision model improve on the baseline?"
        summary={<>Bar set in advance: a Brier improvement of at least {decision.min_brier_improvement} with an interval above zero. {anyMet ? "At least one version of the open model met it." : "Neither version of the open model met it."} The recalibrated fine-tuned model was {Math.abs(tuned).toFixed(3)} {tuned < 0 ? "worse" : "better"} than the baseline.</>}
        note={decision.caveats.join(" ")}
        table={
          <DataTable caption="Comparison with the baseline on the held-out cases" rowKey={(r) => `${r.arm}|${r.form}`}
            rows={decision.arms}
            columns={[
              { key: "a", label: "Model", render: (r) => armName(r.arm, r.form) },
              { key: "b", label: "Brier", align: "n", render: (r) => num(r.brier), sort: (r) => r.brier },
              { key: "e", label: "Calibration error", align: "n", render: (r) => num(r.ece), sort: (r) => r.ece },
              { key: "f", label: "Macro-F1", align: "n", render: (r) => num(r.macro_f1), sort: (r) => r.macro_f1 },
              { key: "d", label: "Change vs baseline", align: "n", render: (r) => r.vs_baseline ? num(r.vs_baseline.difference) : "reference" },
              { key: "v", label: "Verdict", render: (r) => r.verdict ?? "reference" },
            ]} />
        }
      >
        <DecisionBars arms={decision.arms} target={decision.min_brier_improvement} />
      </ChartFrame>
    </>
  );
}

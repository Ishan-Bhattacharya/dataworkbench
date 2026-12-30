import type {
  EffectKind,
  Estimate,
  Finding,
  Json,
  TestData,
} from "../engine/contracts";
import { pValue, statistic } from "../format";

const EFFECTS: Record<EffectKind, string> = {
  cohen_d: "Effect size (Cohen's d)",
  rank_biserial: "Effect size (rank-biserial r)",
  omega_squared: "Effect size (omega squared)",
  epsilon_squared: "Effect size (epsilon squared)",
  cramer_v: "Effect size (Cramér's V)",
  r: "Effect size (r)",
};

function limit(value: Json): string {
  if (value === "inf") {
    return "infinity";
  }
  return statistic(value);
}

function oddsRatio(value: Json): string {
  if (value === "inf") {
    return "Infinite";
  }
  return statistic(value);
}

function brief(value: number): string {
  return value.toLocaleString("en-US", { maximumFractionDigits: 1 });
}

function statisticText({ statistic_name, statistic: value, df }: Finding): string {
  let name = statistic_name ?? "";
  if (df.length > 0) {
    name += `(${df.map(brief).join(", ")})`;
  }
  return `${name} = ${statistic(value)}`;
}

function intervalText(estimate: Estimate | null): string {
  if (estimate === null || estimate.low === null || estimate.high === null) {
    return "Not available for this test";
  }
  const limits = `${statistic(estimate.low)} to ${limit(estimate.high)}`;
  if (estimate.method === null) {
    return limits;
  }
  return `${limits} (${estimate.method})`;
}

export function detailsOf({
  finding,
  used_rows,
  matching_rows,
}: TestData): [string, string][] {
  const { effect, estimate } = finding;
  const rows: [string, string][] = [
    [EFFECTS[effect.kind], `${statistic(effect.value)} (${effect.size})`],
  ];
  if (estimate?.kind === "odds_ratio") {
    rows.push(["Odds ratio", oddsRatio(estimate.value)]);
  }
  rows.push(["95% interval", intervalText(estimate)]);
  if (finding.statistic_name !== null) {
    rows.push(["Test statistic", statisticText(finding)]);
  }
  const used = used_rows.toLocaleString("en-US");
  rows.push(
    ["p-value", pValue(finding.p_value)],
    ["Rows used", `${used} of ${matching_rows.toLocaleString("en-US")}`],
  );
  return rows;
}

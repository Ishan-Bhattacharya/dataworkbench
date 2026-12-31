import type {
  Json,
  NumericSummary,
  ProfileData,
  TextSummary,
} from "../engine/contracts";
import { formatSpan, plural, statistic, withShare } from "../format";

type Row = [string, string];

export const MISSING = "Not available";

export function known(value: Json): string {
  if (value === null) {
    return MISSING;
  }
  return statistic(value);
}

function describeNumbers(numeric: NumericSummary, count: number): Row[] {
  let outliers = MISSING;
  if (numeric.outliers !== null) {
    outliers = withShare(numeric.outliers, count);
  }
  let middle = MISSING;
  if (numeric.p5 !== null && numeric.p95 !== null) {
    middle = `${statistic(numeric.p5)} to ${statistic(numeric.p95)}`;
  }
  return [
    ["Mean", known(numeric.mean)],
    ["Median", known(numeric.median)],
    ["Std. dev.", known(numeric.std)],
    ["Sum", known(numeric.sum)],
    ["25%", known(numeric.q1)],
    ["75%", known(numeric.q3)],
    ["IQR", known(numeric.iqr)],
    ["5% to 95%", middle],
    ["Skewness", known(numeric.skewness)],
    ["Excess kurtosis", known(numeric.kurtosis)],
    ["Zeros", withShare(numeric.zeros, count)],
    ["Negative", withShare(numeric.negatives, count)],
    ["Outliers", outliers],
  ];
}

function characters(length: number | null): string {
  if (length === null) {
    return MISSING;
  }
  return plural(length, "character");
}

function describeText(text: TextSummary, profile: ProfileData): Row[] {
  const rows: Row[] = [
    ["Shortest text", characters(text.shortest)],
    ["Longest text", characters(text.longest)],
    ["Average length", known(text.mean_length)],
    ["Empty or spaces", withShare(text.empty, profile.count)],
  ];
  const [first] = profile.top_values;
  if (first !== undefined) {
    rows.push(["Most common value", withShare(first.count, profile.count)]);
  }
  return rows;
}

export function statisticsOf(profile: ProfileData): Row[] {
  const { count, numeric, text, span_seconds, true_count } = profile;
  const rows: Row[] = [
    ["Filled", count.toLocaleString("en-US")],
    ["Blank", withShare(profile.null_count, profile.matching_rows)],
  ];
  if (profile.nan_count > 0) {
    rows.push(["NaN", withShare(profile.nan_count, profile.matching_rows)]);
  }
  if (profile.distinct === null) {
    return rows;
  }
  rows.push(["Unique", profile.distinct.toLocaleString("en-US")]);
  if (numeric !== null) {
    rows.push(...describeNumbers(numeric, count));
  }
  if (text !== null) {
    rows.push(...describeText(text, profile));
  }
  if (true_count !== null) {
    rows.push(["True", withShare(true_count, count)]);
    rows.push(["False", withShare(count - true_count, count)]);
  }
  rows.push(["Min", statistic(profile.minimum)], ["Max", statistic(profile.maximum)]);
  if (span_seconds !== null) {
    rows.push(["Time span", formatSpan(span_seconds)]);
  }
  return rows;
}

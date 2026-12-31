import type {
  CellData,
  MomentPlace,
  NumberPlace,
  RangeData,
  TextDetails,
} from "../engine/contracts";
import { formatSpan, plural, range, statistic, withShare } from "../format";
import { known, MISSING } from "./statistics";

type Row = [string, string];

const WEEKDAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
const ENDINGS = new Map([
  ["one", "st"],
  ["two", "nd"],
  ["few", "rd"],
]);
const ORDINALS = new Intl.PluralRules("en-US", { type: "ordinal" });
const VERDICTS = { low: "Low", high: "High", no: "No" };

function signed(value: number | null): string {
  if (value === null) {
    return MISSING;
  }
  if (value > 0) {
    return `+${statistic(value)}`;
  }
  return statistic(value);
}

function percentileText(percentile: number): string {
  if (percentile > 99.99) {
    return "> 99.99";
  }
  if (percentile < 0.01) {
    return "< 0.01";
  }
  return percentile.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

function place(position: number, word: string): string {
  if (position === 1) {
    return word;
  }
  const ending = ENDINGS.get(ORDINALS.select(position)) ?? "th";
  return `${position.toLocaleString("en-US")}${ending} ${word}`;
}

function rankText(below: number, above: number, cell: CellData): string {
  let words: [string, string] = ["lowest", "highest"];
  if (cell.moment !== null) {
    words = ["earliest", "latest"];
  }
  const [first, last] = words;
  let rank = place(below + 1, first);
  if (above < below) {
    rank = place(above + 1, last);
  }
  const text = `${rank} of ${cell.count.toLocaleString("en-US")}`;
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function describeNumber(number: NumberPlace): Row[] {
  let outlier = MISSING;
  if (number.outlier !== null) {
    outlier = VERDICTS[number.outlier];
  }
  let normal = MISSING;
  if (number.low !== null && number.high !== null) {
    normal = range(number.low, number.high);
  }
  return [
    ["Outlier", outlier],
    ["Normal range", normal],
    ["From mean", signed(number.from_mean)],
    ["Std. dev. from mean", signed(number.deviations)],
    ["From median", signed(number.from_median)],
  ];
}

function away(seconds: number): string {
  if (seconds === 0) {
    return "Same";
  }
  if (seconds > 0) {
    return `${formatSpan(seconds)} later`;
  }
  return `${formatSpan(-seconds)} earlier`;
}

function gap(seconds: number | null, direction: 1 | -1): string {
  if (seconds === null) {
    return "None";
  }
  return away(seconds * direction);
}

function describeMoment(moment: MomentPlace): Row[] {
  return [
    ["Weekday", WEEKDAYS[moment.weekday - 1] ?? MISSING],
    ["From median", away(moment.from_median_seconds)],
    ["Previous date", statistic(moment.previous)],
    ["Gap to previous", gap(moment.previous_seconds, -1)],
    ["Next date", statistic(moment.next)],
    ["Gap to next", gap(moment.next_seconds, 1)],
  ];
}

function describeText(text: TextDetails): Row[] {
  let spaces = "No";
  if (text.stray_spaces) {
    spaces = "Yes";
  }
  return [
    ["Length", plural(text.length, "character")],
    ["Stray spaces", spaces],
    ["Similar values", text.similar_values.toLocaleString("en-US")],
  ];
}

function describeGap(cell: CellData, equal: number): Row[] {
  if (cell.state === "nan") {
    return [["NaN in column", withShare(equal, cell.matching_rows)]];
  }
  const rows: Row[] = [["Blank in column", withShare(equal, cell.matching_rows)]];
  if (cell.blank_in_row !== null && cell.columns_in_row !== null) {
    rows.push(["Blank in row", withShare(cell.blank_in_row, cell.columns_in_row)]);
  }
  return rows;
}

export function cellRows(cell: CellData): Row[] {
  const { equal, below, above, percentile, number, moment, text } = cell;
  if (equal === null) {
    return [];
  }
  if (cell.state !== "value") {
    return describeGap(cell, equal);
  }
  const rows: Row[] = [];
  if (percentile !== null && below !== null && above !== null) {
    rows.push(["Percentile", percentileText(percentile)]);
    rows.push(["Rank", rankText(below, above, cell)]);
  }
  if (number !== null) {
    rows.push(...describeNumber(number));
  }
  if (moment !== null) {
    rows.push(...describeMoment(moment));
  }
  if (text !== null) {
    rows.push(...describeText(text));
  }
  rows.push(["Cells with this value", withShare(equal, cell.count)]);
  return rows;
}

export function rangeRows(range: RangeData): Row[] {
  const { cells, filled, blank, nan, numbers, dates } = range;
  const rows: Row[] = [];
  if (numbers !== null) {
    rows.push(["Sum", known(numbers.sum)], ["Average", known(numbers.mean)]);
    rows.push(["Min", statistic(numbers.minimum)], ["Max", statistic(numbers.maximum)]);
    rows.push(["Numbers", numbers.count.toLocaleString("en-US")]);
  }
  if (dates !== null) {
    rows.push(["Earliest", statistic(dates.earliest)]);
    rows.push(["Latest", statistic(dates.latest)]);
    rows.push(["Dates", dates.count.toLocaleString("en-US")]);
  }
  rows.push(["Cells", cells.toLocaleString("en-US")]);
  rows.push(["Filled", withShare(filled, cells)], ["Blank", withShare(blank, cells)]);
  if (nan > 0) {
    rows.push(["NaN", withShare(nan, cells)]);
  }
  return rows;
}

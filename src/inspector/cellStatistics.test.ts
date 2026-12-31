import { expect, test } from "vitest";

import type { CellData, RangeData } from "../engine/contracts";
import { CELL, RANGE } from "../engine/fake";
import { cellRows, rangeRows } from "./cellStatistics";

function shown(change: Partial<CellData>): Record<string, string> {
  return Object.fromEntries(cellRows({ ...CELL, ...change }));
}

function describesNumbers(): void {
  expect(shown({})).toEqual({
    Percentile: "92.86",
    Rank: "Highest of 7",
    Outlier: "High",
    "Normal range": "-437.5 to 1,062.5",
    "From mean": "+837.1",
    "Std. dev. from mean": "+2.93",
    "From median": "+930",
    "Cells with this value": "1 (14.3%)",
  });
}
test("a number shows its place, verdict and distances", describesNumbers);

function ranksFromTheNearestEnd(): void {
  const ranks: [number, number, string][] = [
    [0, 6, "Lowest of 7"],
    [1, 990, "2nd lowest of 7"],
    [990, 2, "3rd highest of 7"],
    [10, 990, "11th lowest of 7"],
    [2000, 1000, "1,001st highest of 7"],
  ];
  for (const [below, above, rank] of ranks) {
    expect(shown({ below, above })["Rank"]).toBe(rank);
  }
}
test("the rank counts from the nearest end", ranksFromTheNearestEnd);

function neverRoundsToTheEnds(): void {
  expect(shown({ percentile: 99.99995 })["Percentile"]).toBe("> 99.99");
  expect(shown({ percentile: 0.00005 })["Percentile"]).toBe("< 0.01");
}
test("a percentile never rounds to 0 or 100", neverRoundsToTheEnds);

function describesMissing(): void {
  const number = {
    from_mean: null,
    from_median: 0,
    deviations: null,
    low: null,
    high: null,
    outlier: null,
  };
  expect(shown({ number })).toMatchObject({
    Outlier: "Not available",
    "Normal range": "Not available",
    "From mean": "Not available",
    "From median": "0",
  });
}
test("a missing figure is never shown as zero", describesMissing);

function describesDates(): void {
  const moment = {
    weekday: 7,
    from_median_seconds: -90_000,
    previous: "2024-01-01",
    previous_seconds: 86_400,
    next: null,
    next_seconds: null,
  };
  expect(shown({ number: null, moment, below: 1, above: 5 })).toMatchObject({
    Rank: "2nd earliest of 7",
    Weekday: "Sunday",
    "From median": "1 day 1:00:00 earlier",
    "Previous date": "2024-01-01",
    "Gap to previous": "1 day earlier",
    "Next date": "–",
    "Gap to next": "None",
  });
}
test("a date shows its weekday and neighbours", describesDates);

function describesText(): void {
  const text = { length: 5, stray_spaces: true, similar: [], similar_values: 2 };
  const none = { number: null, percentile: null, below: null, above: null };
  expect(shown({ ...none, text })).toEqual({
    Length: "5 characters",
    "Stray spaces": "Yes",
    "Similar values": "2",
    "Cells with this value": "1 (14.3%)",
  });
}
test("a text shows its length and spaces", describesText);

function describesGaps(): void {
  const blank = { state: "blank", blank_in_row: 2, columns_in_row: 4 } as const;
  expect(shown(blank)).toEqual({
    "Blank in column": "1 (12.5%)",
    "Blank in row": "2 (50.0%)",
  });
  expect(shown({ state: "nan", equal: 2 })).toEqual({ "NaN in column": "2 (25.0%)" });
  expect(shown({ equal: null })).toEqual({});
}
test("a blank or NaN cell only shows how many there are", describesGaps);

function rangeShown(change: Partial<RangeData>): Record<string, string> {
  return Object.fromEntries(rangeRows({ ...RANGE, ...change }));
}

function describesRanges(): void {
  expect(rangeShown({})).toEqual({
    Sum: "1,500",
    Average: "500",
    Min: "250",
    Max: "800",
    Numbers: "3",
    Cells: "6",
    Filled: "5 (83.3%)",
    Blank: "1 (16.7%)",
  });
  const dates = { count: 2, earliest: "2024-01-01", latest: "2024-01-03" };
  expect(rangeShown({ numbers: null, dates, nan: 1 })).toEqual({
    Earliest: "2024-01-01",
    Latest: "2024-01-03",
    Dates: "2",
    Cells: "6",
    Filled: "5 (83.3%)",
    Blank: "1 (16.7%)",
    NaN: "1 (16.7%)",
  });
  const numbers = { count: 2, sum: null, mean: null, minimum: "-inf", maximum: "inf" };
  expect(rangeShown({ numbers })).toMatchObject({
    Sum: "Not available",
    Average: "Not available",
    Min: "-inf",
  });
}
test("a range shows totals only for numbers and dates", describesRanges);

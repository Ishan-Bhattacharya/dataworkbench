import { expect, test } from "vitest";

import type { ProfileData } from "../engine/contracts";
import { PROFILE } from "../engine/fake";
import { statisticsOf } from "./statistics";

function shown(change: Partial<ProfileData>): Record<string, string> {
  return Object.fromEntries(statisticsOf({ ...PROFILE, ...change }));
}

function describesNumbers(): void {
  expect(shown({})).toMatchObject({
    "25%": "200",
    "75%": "625",
    IQR: "425",
    "5% to 95%": "129 to 800",
    Skewness: "0.3",
    "Excess kurtosis": "-1.6",
    Zeros: "0",
    Negative: "0",
    Outliers: "1 (14.3%)",
  });
}
test("numbers show spread, shape and outliers", describesNumbers);

function describesMissingNumbers(): void {
  const { numeric } = PROFILE;
  if (numeric === null) {
    throw new Error("the example column holds numbers");
  }
  const none = { mean: null, p5: null, skewness: null, kurtosis: null, outliers: null };
  expect(shown({ numeric: { ...numeric, ...none } })).toMatchObject({
    Mean: "Not available",
    "5% to 95%": "Not available",
    Skewness: "Not available",
    "Excess kurtosis": "Not available",
    Outliers: "Not available",
  });
}
test("a missing statistic is never shown as zero", describesMissingNumbers);

function describesText(): void {
  const text = { shortest: 0, longest: 12, mean_length: 4.5, empty: 1 };
  const top_values = [{ value: "East", count: 3 }];
  const found = shown({ numeric: null, text, top_values });
  expect(found).toMatchObject({
    "Shortest text": "0 characters",
    "Longest text": "12 characters",
    "Average length": "4.5",
    "Empty or spaces": "1 (14.3%)",
    "Most common value": "3 (42.9%)",
  });
  expect(found).not.toHaveProperty("Skewness");
}
test("text shows lengths and its most common share", describesText);

function describesOtherTypes(): void {
  expect(shown({ numeric: null, span_seconds: 604800 })).toMatchObject({
    "Time span": "7 days",
  });
  expect(shown({ numeric: null, true_count: 6 })).toMatchObject({
    True: "6 (85.7%)",
    False: "1 (14.3%)",
  });
}
test("dates show their span and true/false columns their shares", describesOtherTypes);

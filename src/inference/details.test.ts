import { expect, test } from "vitest";

import type { Finding } from "../engine/contracts";
import { FINDING } from "../engine/fake";
import { detailsOf } from "./details";

function details(changes: Partial<Finding>): Record<string, string> {
  const question = {
    kind: "two_numbers" as const,
    x: "price",
    y: "qty",
    test: "pearson" as const,
  };
  const finding = { ...FINDING, ...changes };
  return Object.fromEntries(
    detailsOf({ question, matching_rows: 8, used_rows: 7, finding }),
  );
}

const ESTIMATE = {
  kind: "correlation" as const,
  value: 0.9504,
  low: 0.9477,
  high: 0.953,
  distance: null,
  method: null,
};

function keepsNarrowIntervals(): void {
  expect(details({ estimate: ESTIMATE })["95% interval"]).toBe("0.9477 to 0.953");
}
test("a narrow correlation interval keeps its two ends apart", keepsNarrowIntervals);

function readsInfiniteOdds(): void {
  const odds = { ...ESTIMATE, kind: "odds_ratio" as const, value: "inf" };
  const estimate = { ...odds, low: 2.5, high: "inf", method: "exact" };
  const shown = details({ estimate, statistic_name: null, statistic: null });
  expect(shown["Odds ratio"]).toBe("Infinite");
  expect(shown["95% interval"]).toBe("2.5 to infinity (exact)");
  expect(shown["Test statistic"]).toBeUndefined();
}
test("an infinite odds ratio is readable", readsInfiniteOdds);

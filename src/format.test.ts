import { expect, test } from "vitest";

import { formatSpan, pValue, withShare } from "./format";

test.each([
  [604800, "7 days"],
  [97200, "1 day 3:00:00"],
  [3661, "1:01:01"],
  [0, "0:00:00"],
  [0.25, "0.25 s"],
])("%d seconds read as %s", showsSpan);

function showsSpan(seconds: number, text: string): void {
  expect(formatSpan(seconds)).toBe(text);
}

function neverShowsZeroChance(): void {
  expect([0, 0.00009, 0.04213, 1].map(pValue)).toEqual([
    "< 0.0001",
    "< 0.0001",
    "0.0421",
    "1",
  ]);
}
test("a p-value is never shown as zero", neverShowsZeroChance);

function keepsRareVisible(): void {
  expect(withShare(1, 20_000)).toBe("1 (< 0.1%)");
  expect(withShare(1, 1000)).toBe("1 (0.1%)");
  expect(withShare(0, 1000)).toBe("0");
}
test("a rare value is never shown as 0%", keepsRareVisible);

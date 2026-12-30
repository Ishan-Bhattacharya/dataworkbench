import { expect, test } from "vitest";

import { formatSpan } from "./format";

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

import { expect, test } from "vitest";

import type { Pair } from "../engine/contracts";
import { cellValue, describePair, shade } from "./correlation";

const PAIR: Pair = { x: "price", y: "qty", rows: 7, value: 0.8249, reason: null };

test.each<[Partial<Pair>, string]>([
  [{}, "price and qty: 0.82, 7 rows"],
  [
    { value: null, reason: "constant" },
    "price and qty: not available, a column has only one value, 7 rows",
  ],
  [
    { value: null, reason: "infinite" },
    "price and qty: not available, a column holds infinite or extreme values, 7 rows",
  ],
  [
    { value: null, reason: "too_few", rows: 1 },
    "price and qty: not available, fewer than two rows have both, 1 row",
  ],
])("a pair is described with its rows: %o", describes);

function describes(change: Partial<Pair>, text: string): void {
  expect(describePair({ ...PAIR, ...change })).toBe(text);
}

function shadesBySign(): void {
  expect(shade(null)).toBeUndefined();
  expect(shade(1)).toMatch(/^rgb\(51 140 237 \/ /);
  expect(shade(-1)).toMatch(/^rgb\(231 102 36 \/ /);
  expect(shade(0.2)).not.toBe(shade(0.9));
}
test("colour shows the sign and strength", shadesBySign);

function hidesNegativeZero(): void {
  expect(cellValue(-0.001)).toBe("0.00");
  expect(cellValue(-0.5)).toBe("-0.50");
  expect(cellValue(null)).toBe("n/a");
}
test("a tiny negative value is not shown as minus zero", hidesNegativeZero);

import { expect, test } from "vitest";

import { clicked } from "./marks";

const A = { series: 0, point: 0 };
const B = { series: 0, point: 1 };
const C = { series: 1, point: 1 };

function clicksAlone(): void {
  expect(clicked([], [A], false)).toEqual([A]);
  expect(clicked([A, B], [C], false)).toEqual([C]);
  expect(clicked([A, B], [B], false)).toEqual([B]);
  expect(clicked([B], [B], false)).toEqual([]);
}
test("a click selects one mark, and a second click clears it", clicksAlone);

function clicksWithShift(): void {
  expect(clicked([A], [B, C], true)).toEqual([A, B, C]);
  expect(clicked([A, B], [B, C], true)).toEqual([A, B, C]);
  expect(clicked([A, B, C], [B, C], true)).toEqual([A]);
}
test("Shift adds marks and takes chosen ones away", clicksWithShift);

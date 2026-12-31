import { expect, test } from "vitest";

import { isSelected, neighbour, toSelection } from "./selection";

const MASK = btoa(String.fromCharCode(0b1000_0010, 0b0000_0001));
const SELECTION = toSelection({
  matching_rows: 10,
  selected_rows: 3,
  hidden_rows: 0,
  mask: MASK,
});

function readsBits(): void {
  const rows = [];
  for (let row = 0; row < 12; row += 1) {
    if (isSelected(SELECTION, row)) {
      rows.push(row);
    }
  }
  expect(rows).toEqual([1, 7, 8]);
}
test("each bit is one row, lowest first", readsBits);

function movesAround(): void {
  expect(neighbour(SELECTION, -1, 1)).toBe(1);
  expect(neighbour(SELECTION, 1, 1)).toBe(7);
  expect(neighbour(SELECTION, 8, 1)).toBe(1);
  expect(neighbour(SELECTION, 1, -1)).toBe(8);
}
test("next and previous wrap around", movesAround);

function handlesNothing(): void {
  const none = toSelection({
    matching_rows: 0,
    selected_rows: 0,
    hidden_rows: 0,
    mask: "",
  });
  expect(neighbour(none, -1, 1)).toBe(-1);
}
test("an empty selection stays where it is", handlesNothing);

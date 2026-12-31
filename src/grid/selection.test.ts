import { expect, test } from "vitest";

import {
  gridSelection,
  isSelected,
  neighbour,
  rangeOf,
  toSelection,
} from "./selection";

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

function keepsTheCell(): void {
  const columns = [
    { name: "price", dtype: "Int64" },
    { name: "region", dtype: "String" },
  ];
  const place = { column: "region", row: 7, range: null };
  expect(gridSelection(place, columns, 8)?.current?.cell).toEqual([1, 7]);
  expect(gridSelection(place, columns, 7)).toBeNull();
  expect(gridSelection({ ...place, column: "gone" }, columns, 8)).toBeNull();
  expect(gridSelection(null, columns, 8)).toBeNull();
}
test("the grid highlights the remembered cell while it exists", keepsTheCell);

function keepsTheRange(): void {
  const columns = [
    { name: "price", dtype: "Int64" },
    { name: "region", dtype: "String" },
    { name: "qty", dtype: "Int64" },
  ];
  const area = { x: 1, y: 2, width: 2, height: 6 };
  const range = rangeOf(area, columns);
  expect(range).toEqual({ columns: ["region", "qty"], row: 2, rows: 6 });
  const place = { column: "qty", row: 2, range };
  expect(gridSelection(place, columns, 8)?.current?.range).toEqual(area);
  const shorter = { ...area, height: 3 };
  expect(gridSelection(place, columns, 5)?.current?.range).toEqual(shorter);
  expect(rangeOf({ x: 1, y: 2, width: 1, height: 1 }, columns)).toBeNull();
}
test("a range is remembered and ends with the last row", keepsTheRange);

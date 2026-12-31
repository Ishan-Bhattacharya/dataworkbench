import { CompactSelection, type GridSelection } from "@glideapps/glide-data-grid";
import { expect, test } from "vitest";

import type { PageData } from "../engine/contracts";
import { clearedItem, editAt } from "./edit";
import { NOTHING } from "./selection";

const COLUMNS = [
  { name: "qty", dtype: "Int64" },
  { name: "region", dtype: "String" },
];
const PAGE: PageData = {
  total_rows: 50,
  matching_rows: 2,
  columns: COLUMNS,
  row_ids: [41, 7],
  rows: [
    [3, "East"],
    [null, "North"],
  ],
};
const LOADED = new Map([[0, PAGE]]);

function namesTheRowShown(): void {
  expect(editAt(LOADED, COLUMNS, [1, 1], "West")).toEqual({
    rowId: 7,
    column: "region",
    value: "West",
  });
}
test("an edit goes to the row on screen, not its position", namesTheRowShown);

function blanksAnEmptyEntry(): void {
  expect(editAt(LOADED, COLUMNS, [0, 0], "")).toEqual({
    rowId: 41,
    column: "qty",
    value: null,
  });
}
test("an empty entry blanks the cell", blanksAnEmptyEntry);

function ignoresNoChange(): void {
  expect(editAt(LOADED, COLUMNS, [0, 0], "3")).toBeNull();
  expect(editAt(LOADED, COLUMNS, [0, 1], "")).toBeNull();
}
test("an unchanged entry is not an edit", ignoresNoChange);

function ignoresUnloadedRows(): void {
  expect(editAt(LOADED, COLUMNS, [0, 200], "1")).toBeNull();
  expect(editAt(LOADED, COLUMNS, [5, 0], "1")).toBeNull();
}
test("a cell that is not loaded cannot be edited", ignoresUnloadedRows);

function selected(width: number, height: number): GridSelection {
  const range = { x: 1, y: 4, width, height };
  return { ...NOTHING, current: { cell: [1, 4], range, rangeStack: [] } };
}

function clearsOneCellOnly(): void {
  expect(clearedItem(selected(1, 1))).toEqual([1, 4]);
  expect(clearedItem(selected(2, 1))).toBeNull();
  expect(clearedItem(selected(1, 2))).toBeNull();
  const column = CompactSelection.fromSingleSelection(0);
  expect(clearedItem({ ...NOTHING, columns: column })).toBeNull();
  expect(clearedItem({ ...selected(1, 1), rows: column })).toBeNull();
  expect(clearedItem(NOTHING)).toBeNull();
}
test("delete clears one cell and never a range", clearsOneCellOnly);

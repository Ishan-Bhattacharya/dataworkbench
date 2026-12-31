import {
  CompactSelection,
  GridCellKind,
  type GridSelection,
} from "@glideapps/glide-data-grid";
import { expect, test } from "vitest";

import type { PageData } from "../engine/contracts";
import { cellAt, clearedItem, editFor, originAt, originOf, placed } from "./edit";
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

function editAt(
  loaded: Map<number, PageData>,
  columns: PageData["columns"],
  item: [number, number],
  text: string,
): ReturnType<typeof editFor> {
  const origin = originAt(loaded, columns, item);
  if (origin === null) {
    return null;
  }
  return editFor(origin, text);
}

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

function leavesOtherTypesAlone(): void {
  const columns = [{ name: "tags", dtype: "List(String)" }];
  const rows = [[["a"]]];
  const page = { ...PAGE, columns, row_ids: [3], rows };
  expect(editAt(new Map([[0, page]]), columns, [0, 0], "")).toBeNull();
}
test("a cell of another type is never blanked", leavesOtherTypesAlone);

function showsWhatIsSaving(): void {
  const pending = { rowId: 7, column: "region", value: "West" };
  expect(cellAt(LOADED, COLUMNS, [1, 1], pending)).toBe("West");
  expect(cellAt(LOADED, COLUMNS, [1, 0], pending)).toBe("East");
  expect(cellAt(LOADED, COLUMNS, [0, 1], pending)).toBeNull();
  expect(cellAt(LOADED, COLUMNS, [1, 1], null)).toBe("North");
  expect(cellAt(LOADED, COLUMNS, [1, 200], pending)).toBeUndefined();
}
test("the cell being saved shows its new text", showsWhatIsSaving);

const SHOWN = {
  kind: GridCellKind.Text,
  data: "3",
  displayData: "3",
  allowOverlay: true,
} as const;

function keepsTheRowTheEditorOpenedOn(): void {
  const open = placed(SHOWN, originAt(LOADED, COLUMNS, [0, 0]), false);
  const origin = originOf({ ...open });
  expect(origin).not.toBeNull();
  const resorted = { ...PAGE, row_ids: [7, 41], rows: [PAGE.rows[1] ?? []] };
  expect(originAt(new Map([[0, resorted]]), COLUMNS, [0, 0])?.rowId).toBe(7);
  expect(origin && editFor(origin, "9")).toEqual({
    rowId: 41,
    column: "qty",
    value: "9",
  });
}
test("an open editor writes to the row it opened on", keepsTheRowTheEditorOpenedOn);

function opensNoEditorWhileSaving(): void {
  expect(placed(SHOWN, null, true)).toHaveProperty("allowOverlay", false);
  expect(placed(SHOWN, null, false)).toHaveProperty("allowOverlay", true);
}
test("no editor opens while an edit saves", opensNoEditorWhileSaving);

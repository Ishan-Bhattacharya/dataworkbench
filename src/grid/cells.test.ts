import { GridCellKind } from "@glideapps/glide-data-grid";
import { expect, test } from "vitest";

import { kindOf, statistic } from "../format";
import { blocksFor, toCell, toColumns } from "./cells";
import { toFilter } from "./FilterBar";

const BLANK = { bgCell: "#ffffff" };

function coversVisibleRows(): void {
  expect(blocksFor(0, 30)).toEqual([0]);
  expect(blocksFor(190, 30)).toEqual([0, 1]);
  expect(blocksFor(999_990, 10)).toEqual([4999, 5000]);
}
test("only the blocks on screen are requested", coversVisibleRows);

function tellsBlanksApart(): void {
  expect(toCell(undefined, "Int64", BLANK).kind).toBe(GridCellKind.Loading);
  expect(toCell(null, "String", BLANK)).toMatchObject({
    data: "",
    displayData: "NULL",
  });
  expect(toCell("NULL", "String", BLANK)).toMatchObject({ data: "NULL" });
  expect(toCell("", "String", BLANK)).toMatchObject({ displayData: "" });
}
test("loading, blank and empty cells look different", tellsBlanksApart);

function keepsPrecision(): void {
  const cell = toCell("9007199254740993", "Int64", BLANK);
  expect(cell).toMatchObject({
    displayData: "9007199254740993",
    contentAlign: "right",
  });
  expect(toCell(false, "Boolean", BLANK)).toMatchObject({ displayData: "false" });
  expect(toCell([1, null], "List(Int64)", BLANK)).toMatchObject({
    displayData: "[1,null]",
  });
}
test("values are shown as the engine sent them", keepsPrecision);

function neverRoundsWholeNumbers(): void {
  const values = [999_999_957, 500194479876543, -686, 0, 412.857142857, 0.000123456];
  expect(values.map(statistic)).toEqual([
    "999,999,957",
    "500,194,479,876,543",
    "-686",
    "0",
    "412.8571",
    "0.0001235",
  ]);
  expect(statistic("9007199254740993")).toBe("9007199254740993");
  expect(statistic(1.5e300)).toBe("1.5e+300");
}
test("statistics never round a whole number", neverRoundsWholeNumbers);

function marksSort(): void {
  const columns = [
    { name: "a", dtype: "Int64" },
    { name: "b", dtype: "String" },
  ];
  const sort = [{ column: "b", descending: true }];
  const shown = toColumns(columns, sort, new Map([["a", 90]]));
  expect(shown).toMatchObject([
    { id: "a", title: "a", width: 90 },
    { id: "b", title: "b ↓", width: 150 },
  ]);
}
test("the sorted column is marked", marksSort);

function recognisesTypes(): void {
  const types = [
    "UInt64",
    "Decimal(precision=10, scale=2)",
    "Datetime(time_unit='us')",
  ];
  expect(types.map(kindOf)).toEqual(["number", "number", "time"]);
  expect(kindOf("List(Int64)")).toBe("other");
}
test("engine types map to kinds", recognisesTypes);

function buildsFilters(): void {
  const ok = { name: "ok", dtype: "Boolean" };
  expect(toFilter(ok, "eq", "false")).toEqual({
    column: "ok",
    operator: "eq",
    value: false,
  });
  expect(toFilter(ok, "is_null", "x")).toEqual({ column: "ok", operator: "is_null" });
}
test("filters carry the value type the engine expects", buildsFilters);

function opensEditableTypes(): void {
  for (const dtype of ["String", "Int64", "Boolean", "Date"]) {
    for (const value of ["1", null]) {
      const cell = toCell(value, dtype, BLANK);
      expect(cell).toMatchObject({ allowOverlay: true });
      expect(cell).not.toHaveProperty("readonly");
    }
  }
}
test("cells of editable types open for typing", opensEditableTypes);

function keepsOtherTypesReadOnly(): void {
  for (const dtype of ["List(Int64)", "Binary", "Duration(time_unit='us')"]) {
    expect(toCell([1], dtype, BLANK)).toMatchObject({ readonly: true });
    expect(toCell(null, dtype, BLANK)).toMatchObject({ allowOverlay: false });
  }
  expect(toCell(undefined, "Int64", BLANK)).toMatchObject({ allowOverlay: false });
}
test("other types and loading cells cannot be edited", keepsOtherTypesReadOnly);

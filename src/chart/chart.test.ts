import { expect, test } from "vitest";

import type { ChartData, ColumnInfo } from "../engine/contracts";
import {
  DEFAULT_CHOICES,
  pinned,
  replacements,
  titleOf,
  toChoices,
  toSpec,
} from "./choices";
import { toFigure } from "./figure";
import { toPicture } from "./image";
import { PALETTES } from "../theme";

const { dark, light } = PALETTES;

const COLUMNS: ColumnInfo[] = [
  { name: "id", dtype: "Int64" },
  { name: "day", dtype: "Date" },
  { name: "clock", dtype: "Time" },
  { name: "region", dtype: "String" },
  { name: "tags", dtype: "List(String)" },
];

function startsUseful(): void {
  const bar = toSpec(DEFAULT_CHOICES, COLUMNS, null);
  expect(bar).toEqual({ kind: "bar", x: "region", measure: "count" });
  const line = toSpec({ ...DEFAULT_CHOICES, kind: "line" }, COLUMNS, "clock");
  expect(line?.x).toBe("day");
}
test("the first chart uses a fitting column", startsUseful);

function followsSelection(): void {
  expect(toSpec(DEFAULT_CHOICES, COLUMNS, "id")?.x).toBe("id");
  const chosen = { ...DEFAULT_CHOICES, x: "day" };
  expect(toSpec(chosen, COLUMNS, "id")?.x).toBe("day");
  expect(toSpec(DEFAULT_CHOICES, COLUMNS, "tags")?.x).toBe("region");
}
test("the chart follows the selected column until one is chosen", followsSelection);

function dropsMissingColumns(): void {
  const old = {
    ...DEFAULT_CHOICES,
    measure: "sum" as const,
    x: "gone",
    y: "region",
    color: "gone",
  };
  expect(toSpec(old, COLUMNS, null)).toEqual({
    kind: "bar",
    x: "region",
    y: "id",
    measure: "sum",
  });
  const text = [{ name: "region", dtype: "String" }];
  expect(toSpec(old, text, null)).toBeNull();
  expect(toSpec({ ...old, kind: "histogram" }, text, null)).toBeNull();
}
test("columns that vanished or changed type are replaced", dropsMissingColumns);

function namesCharts(): void {
  const total = { kind: "bar", x: "region", y: "id", measure: "sum" } as const;
  expect(titleOf({ ...total, color: "day" })).toBe(
    "Sum of id by region, coloured by day",
  );
  expect(titleOf({ kind: "scatter", x: "a", y: "b" })).toBe("b against a");
  expect(titleOf({ kind: "histogram", x: "a" })).toBe("Distribution of a");
}
test("titles say what is drawn", namesCharts);

const SPLIT: ChartData = {
  axis: "category",
  matching_rows: 3,
  plotted_rows: 3,
  categories: ["<b>x</b>"],
  series: [
    {
      group: "value",
      name: "Other",
      x: ["<b>x</b>"],
      y: ["9223372036854775808"],
      x_end: [],
    },
    { group: "value", name: null, x: ["<b>x</b>"], y: [1], x_end: [] },
    { group: "other", name: null, x: ["<b>x</b>"], y: [1], x_end: [] },
  ],
};

function drawsBars(): void {
  const spec = { kind: "bar", x: "r", y: "n", measure: "sum", color: "c" } as const;
  const { data, layout } = toFigure(SPLIT, spec, dark);
  expect(data).toMatchObject([
    {
      name: "Other",
      hovertext: [expect.stringContaining("n: 9223372036854775808<br>c: Other")],
    },
    { name: "Blank" },
    { name: "All other values", marker: { color: "#98a1b5" } },
  ]);
  expect(layout).toMatchObject({
    barmode: "relative",
    showlegend: true,
    xaxis: { type: "category", ticktext: ["&lt;b&gt;x&lt;/b&gt;"] },
  });
  const average = toFigure(SPLIT, { ...spec, measure: "mean" }, dark);
  expect(average.layout.barmode).toBe("group");
}
test("bars keep exact values, group names and literal text", drawsBars);

function placesBins(): void {
  const series = { group: "all", name: null } as const;
  const bins = { ...series, x: [0, 10], x_end: [10, 20], y: [3, 4] };
  const chart: ChartData = { ...SPLIT, axis: "number", categories: [], series: [bins] };
  const spec = { kind: "histogram", x: "n" } as const;
  expect(toFigure(chart, spec, dark).data).toMatchObject([
    { x: [5, 15], width: [10, 10], y: [3, 4] },
  ]);
  const single = { ...chart, series: [{ ...bins, x: [7], x_end: [7], y: [3] }] };
  expect(toFigure(single, spec, dark).data[0]).not.toHaveProperty("width");
}
test("histogram bars cover their intervals", placesBins);

function keepsLocalTime(): void {
  const at = ["2024-01-01T05:30:00+05:30", "2024-01-02"];
  const chart: ChartData = {
    ...SPLIT,
    axis: "time",
    series: [{ group: "all", name: null, x: at, y: [1, 2], x_end: [] }],
  };
  const { data } = toFigure(chart, { kind: "line", x: "at", measure: "count" }, dark);
  expect(data).toMatchObject([{ x: ["2024-01-01T05:30:00", "2024-01-02"] }]);
}
test("times are drawn as the column shows them", keepsLocalTime);

function shortensNames(): void {
  const names = ["Customer with a long name 17", "Customer with a long name 18"];
  const chart: ChartData = { ...SPLIT, categories: names, series: [] };
  const { layout } = toFigure(chart, { kind: "bar", x: "who", measure: "count" }, dark);
  expect(layout.xaxis?.ticktext).toEqual(["Customer … name 17", "Customer … name 18"]);
}
test("long names that start alike stay distinct", shortensNames);

function marksPoints(): void {
  const spec = { kind: "bar", x: "r", measure: "count", color: "c" } as const;
  const { data } = toFigure(SPLIT, spec, dark, [
    { series: 1, point: 0, x: "<b>x</b>" },
  ]);
  expect(data).toMatchObject([
    { selectedpoints: [] },
    { selectedpoints: [0] },
    { selectedpoints: [] },
  ]);
  expect(toFigure(SPLIT, spec, dark).data[0]).not.toHaveProperty("selectedpoints");
}
test("only the chosen marks stay bright", marksPoints);

function restoresChoices(): void {
  const spec = { kind: "scatter", x: "id", y: "id", color: "region" } as const;
  expect(toSpec(toChoices(spec), COLUMNS, "day")).toEqual(spec);
  const count = { kind: "bar", x: "region", measure: "count" } as const;
  expect(toSpec(toChoices(count), COLUMNS, "id")).toEqual(count);
  const held = pinned({ ...DEFAULT_CHOICES, y: "id" }, count);
  expect(toSpec(held, COLUMNS, "id")).toEqual(count);
  expect(held.y).toBe("id");
}
test("a saved or selected chart keeps its columns", restoresChoices);

function explainsReplacements(): void {
  const choices = { ...DEFAULT_CHOICES, x: "old", color: "gone" };
  expect(replacements(choices, { kind: "bar", x: "region" })).toEqual([
    "old no longer fits this plot. Showing region instead.",
    "gone can no longer be used for colour.",
  ]);
  const same = { kind: "bar", x: "old", color: "gone" } as const;
  expect(replacements(choices, same)).toEqual([]);
}
test("a replaced column of a saved chart is named", explainsReplacements);

function explainsPicture(): void {
  const figure = toFigure(SPLIT, { kind: "bar", x: "r", measure: "count" }, dark);
  const { layout } = toPicture(
    figure,
    "Rows by <r>",
    ["Left out 2 rows.", "a < b"],
    dark.panel,
  );
  expect(layout).toMatchObject({
    paper_bgcolor: "#151a26",
    title: {
      text: "Rows by &lt;r&gt;",
      subtitle: { text: "Left out 2 rows.<br>a &lt; b" },
    },
  });
}
test("a picture carries its title and notes", explainsPicture);

function usesTheme(): void {
  const spec = { kind: "bar", x: "r", measure: "count" } as const;
  const { layout, data } = toFigure(SPLIT, { ...spec, color: "c" }, light);
  expect(layout.font?.color).toBe(light.muted);
  expect(data[0]).toMatchObject({ marker: { color: light.series[0] } });
  const picture = toPicture({ layout, data }, "Rows", [], light.panel);
  expect(picture.layout.paper_bgcolor).toBe(light.panel);
}
test("a plot and its picture use the colours of the theme", usesTheme);

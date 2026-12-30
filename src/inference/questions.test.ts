import { expect, test } from "vitest";

import type { ColumnInfo } from "../engine/contracts";
import {
  alternativeTo,
  columnsFor,
  DEFAULT_TEST,
  labelsOf,
  testsFor,
  toQuestion,
  type TestChoices,
} from "./questions";

const COLUMNS: ColumnInfo[] = [
  { name: "price", dtype: "Float64" },
  { name: "qty", dtype: "Int64" },
  { name: "region", dtype: "String" },
  { name: "paid", dtype: "Boolean" },
  { name: "day", dtype: "Date" },
];
const LABELS = ["East", "West", "North"];

function ask(changes: Partial<TestChoices>, columns = COLUMNS): object | string {
  return toQuestion({ ...DEFAULT_TEST, ...changes }, columns, null, LABELS);
}

function startsReady(): void {
  expect(ask({})).toEqual({
    kind: "two_groups",
    column: "price",
    group: "region",
    first: "East",
    second: "West",
    test: "welch",
  });
  expect(ask({ kind: "many_groups" })).toEqual({
    kind: "many_groups",
    column: "price",
    group: "region",
    test: "welch_anova",
  });
  expect(ask({ kind: "paired" })).toEqual({
    kind: "paired",
    first: "price",
    second: "qty",
    test: "t",
  });
  expect(ask({ kind: "two_categories" })).toMatchObject({
    first: "region",
    second: "paid",
  });
  expect(ask({ kind: "two_numbers", number: "qty" })).toMatchObject({
    x: "qty",
    y: "price",
  });
}
test("each question starts with columns that fit it", startsReady);

function neverRepeatsAColumn(): void {
  const same = { number: "qty", otherNumber: "qty" };
  expect(ask({ ...same, kind: "paired" })).toMatchObject({
    first: "qty",
    second: "price",
  });
  expect(ask({ number: "qty", category: "qty" })).toMatchObject({
    column: "price",
    group: "qty",
  });
  expect(ask({ firstGroup: "West", secondGroup: "West" })).toMatchObject({
    first: "West",
    second: "East",
  });
}
test("a question never uses the same column or group twice", neverRepeatsAColumn);

function readsValue(): void {
  expect(ask({ kind: "one_average", value: " -4.5 " })).toEqual({
    kind: "one_average",
    column: "price",
    value: -4.5,
    test: "t",
  });
  for (const value of ["", "  ", "cheap", "1e999"]) {
    expect(ask({ kind: "one_average", value })).toBe(
      "Enter the number to compare the average with.",
    );
  }
}
test("the value to compare with must be a number", readsValue);

function saysWhatIsMissing(): void {
  const text = COLUMNS.slice(2, 3);
  const numbers = COLUMNS.slice(0, 1);
  expect(ask({ kind: "one_average", value: "1" }, text)).toBe(
    "This question needs a number column.",
  );
  expect(ask({ kind: "paired" }, numbers)).toBe(
    "This question needs two number columns.",
  );
  expect(ask({}, numbers)).toBe(
    "This question needs a number column and a column of groups.",
  );
  expect(ask({ kind: "two_categories" }, text)).toBe(
    "This question needs two columns of groups.",
  );
  expect(toQuestion(DEFAULT_TEST, COLUMNS, null, ["East"])).toBe(
    "region has fewer than two groups in these rows.",
  );
}
test("a table without fitting columns says what is missing", saysWhatIsMissing);

function keepsOnlyFittingTests(): void {
  expect(ask({ test: "mann_whitney" })).toMatchObject({ test: "mann_whitney" });
  expect(ask({ test: "mann_whitney", kind: "paired" })).toMatchObject({ test: "t" });
  expect(testsFor("two_groups")).toHaveLength(3);
}
test("a test that does not fit the question is replaced", keepsOnlyFittingTests);

function suggestsAlternatives(): void {
  const shape = { kind: "shape" as const, passed: false, detail: "" };
  const spread = { ...shape, kind: "spread" as const };
  const rare = { ...shape, kind: "expected_counts" as const };
  expect(alternativeTo("welch", shape, [9])).toBe("mann_whitney");
  expect(alternativeTo("student", spread, [9])).toBe("welch");
  expect(alternativeTo("t", shape, [9])).toBe("wilcoxon");
  expect(alternativeTo("chi_square", rare, [1])).toBe("fisher");
  expect(alternativeTo("chi_square", rare, [2])).toBeNull();
  expect(alternativeTo("welch", { ...shape, passed: true }, [9])).toBeNull();
}
test("a failed check names a better test", suggestsAlternatives);

function offersEachLabelOnce(): void {
  const top_values = [
    { value: true, count: 3 },
    { value: null, count: 2 },
    { value: false, count: 1 },
  ];
  expect(labelsOf(top_values)).toEqual([true, false]);
}
test("blank cells are not a group", offersEachLabelOnce);

function offersOnlyFreeColumns(): void {
  const choices = { ...DEFAULT_TEST, number: "price", category: "qty" };
  const grouped = columnsFor(choices, COLUMNS, null).options;
  expect(grouped.number).toEqual([COLUMNS[0]]);
  const paired = columnsFor({ ...choices, kind: "paired" }, COLUMNS, null).options;
  expect(paired.number).toHaveLength(2);
  expect(paired.otherNumber).toEqual([COLUMNS[1]]);
}
test("a column in use is not offered twice", offersOnlyFreeColumns);

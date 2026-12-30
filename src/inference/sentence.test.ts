import { expect, test } from "vitest";

import type { Estimate, Finding, Question } from "../engine/contracts";
import { FINDING } from "../engine/fake";
import { sentenceOf } from "./sentence";

const NOTHING = 0.4;

function answer(question: Question, changes: Partial<Finding> = {}): string {
  const finding = { ...FINDING, ...changes };
  return sentenceOf({ question, matching_rows: 8, used_rows: 7, finding });
}

function estimate(
  value: number,
  low: number,
  high: number,
  distance: number | null = null,
): Estimate {
  return { kind: "difference", value, low, high, distance, method: null };
}

function linear(value: number, low: number, high: number): Estimate {
  return { ...estimate(value, low, high), kind: "correlation" };
}

function ranked(value: number, p_value = 0.01): Partial<Finding> {
  const effect = { kind: "rank_biserial" as const, value, size: "large" as const };
  return { estimate: null, effect, p_value };
}

const GROUPS = {
  kind: "two_groups" as const,
  column: "price",
  group: "region",
  first: "East",
  second: "West",
};

function comparesGroups(): void {
  const welch: Question = { ...GROUPS, test: "welch" };
  expect(answer(welch)).toBe(
    "East averages 42 more than West (95% interval: 31 to 53).",
  );
  expect(answer(welch, { estimate: estimate(-42, -53, -31) })).toBe(
    "East averages 42 less than West (95% interval: 31 to 53).",
  );
  expect(answer(welch, { estimate: estimate(2, -5, 9), p_value: NOTHING })).toBe(
    "No clear difference: East averages 2 more than West, but the 95% interval (-5 to 9) includes 0.",
  );
}
test("two groups are compared by their averages", comparesGroups);

function comparesRanks(): void {
  const ranks: Question = { ...GROUPS, test: "mann_whitney" };
  expect(answer(ranks, ranked(0.6))).toBe(
    "East tends to have higher values than West.",
  );
  expect(answer(ranks, ranked(-0.6))).toBe(
    "East tends to have lower values than West.",
  );
  expect(answer(ranks, ranked(0.1, NOTHING))).toBe(
    "No clear difference between East and West.",
  );
}
test("rank tests never mention averages", comparesRanks);

function comparesWithValue(): void {
  const question: Question = {
    kind: "one_average",
    column: "price",
    value: 400,
    test: "t",
  };
  expect(answer(question, { estimate: estimate(412, 405, 419, 12) })).toBe(
    "price averages 412, which is 12 above 400 (95% interval: 405 to 419).",
  );
  expect(answer(question, { estimate: estimate(390, 385, 395, -10) })).toBe(
    "price averages 390, which is 10 below 400 (95% interval: 385 to 395).",
  );
  const unclear = { estimate: estimate(412, 395, 429, 12), p_value: NOTHING };
  expect(answer(question, unclear)).toBe(
    "No clear difference: price averages 412, but the 95% interval (395 to 429) includes 400.",
  );
  const ranks: Question = { ...question, test: "wilcoxon" };
  expect(answer(ranks, ranked(-0.4))).toBe("price tends to be below 400.");
  expect(answer(ranks, ranked(0, NOTHING))).toBe(
    "No clear difference between price and 400.",
  );
}
test("an average is compared with a value", comparesWithValue);

function comparesColumns(): void {
  const question: Question = {
    kind: "paired",
    first: "after",
    second: "before",
    test: "t",
  };
  expect(answer(question, { estimate: estimate(3, 1, 5) })).toBe(
    "after is 3 higher than before on average (95% interval: 1 to 5).",
  );
  expect(answer(question, { estimate: estimate(-1, -4, 2), p_value: NOTHING })).toBe(
    "No clear difference: after is 1 lower than before on average, but the 95% interval (-2 to 4) includes 0.",
  );
  const ranks: Question = { ...question, test: "wilcoxon" };
  expect(answer(ranks, ranked(0.4))).toBe("after tends to be higher than before.");
}
test("two columns are compared row by row", comparesColumns);

function comparesManyGroups(): void {
  const question: Question = {
    kind: "many_groups",
    column: "price",
    group: "region",
    test: "welch_anova",
  };
  expect(answer(question)).toBe("At least one group's average differs.");
  expect(answer(question, { p_value: NOTHING })).toBe(
    "No clear difference between the groups.",
  );
  expect(answer({ ...question, test: "kruskal" })).toBe(
    "At least one group tends to have higher or lower values.",
  );
}
test("many groups are compared together", comparesManyGroups);

function relatesColumns(): void {
  const categories: Question = {
    kind: "two_categories",
    first: "region",
    second: "category",
    test: "chi_square",
  };
  expect(answer(categories)).toBe("region and category are related.");
  expect(answer(categories, { p_value: NOTHING })).toBe(
    "No clear relationship between region and category.",
  );
  const numbers: Question = {
    kind: "two_numbers",
    x: "price",
    y: "qty",
    test: "pearson",
  };
  expect(answer(numbers, { estimate: linear(0.8249, 0.6, 0.93) })).toBe(
    "price and qty rise together (r = 0.82, 95% interval: 0.6 to 0.93).",
  );
  expect(answer(numbers, { estimate: linear(-0.6, -0.8, -0.3) })).toBe(
    "As price rises, qty falls (r = -0.6, 95% interval: -0.8 to -0.3).",
  );
  const weak = { estimate: linear(-0.001, -0.1, 0.14), p_value: NOTHING };
  expect(answer(numbers, weak)).toBe(
    "price and qty show no clear relationship (r = -0.001, 95% interval: -0.1 to 0.14).",
  );
  const spearman = { ...linear(0.5, 0, 0), low: null, high: null };
  expect(answer({ ...numbers, test: "spearman" }, { estimate: spearman })).toBe(
    "price and qty rise together (r = 0.5).",
  );
}
test("relationships have a direction where one exists", relatesColumns);

const NUMBERS = {
  kind: "two_numbers" as const,
  x: "price",
  y: "qty",
  test: "pearson" as const,
};

function admitsDisagreement(): void {
  expect(answer(NUMBERS, { estimate: linear(0.96, -0.021, 0.999) })).toBe(
    "Borderline: the p-value and the 95% interval disagree about whether price and qty are related (r = 0.96, 95% interval: -0.021 to 0.999).",
  );
  const unclear = { estimate: linear(0.58, 0.003, 0.86), p_value: 0.0501 };
  expect(answer(NUMBERS, unclear)).toMatch(/^Borderline: /);
  const fisher: Question = {
    kind: "two_categories",
    first: "region",
    second: "paid",
    test: "fisher",
  };
  const odds = { ...estimate(7, 0.87, 40), kind: "odds_ratio" as const };
  expect(answer(fisher, { estimate: odds, p_value: 0.047 })).toBe(
    "Borderline: the p-value and the 95% interval disagree about whether region and paid are related.",
  );
  expect(answer(fisher, { estimate: { ...odds, low: 1.2, high: "inf" } })).toBe(
    "region and paid are related.",
  );
}
test("a p-value and an interval that disagree are reported", admitsDisagreement);

function keepsTinyCorrelations(): void {
  expect(answer(NUMBERS, { estimate: linear(0.003, 0.00104, 0.00496) })).toBe(
    "price and qty rise together (r = 0.003, 95% interval: 0.001 to 0.005).",
  );
  expect(answer(NUMBERS, { estimate: linear(0.9504, 0.9477, 0.953) })).toBe(
    "price and qty rise together (r = 0.95, 95% interval: 0.9477 to 0.953).",
  );
}
test("a correlation never loses the digits that matter", keepsTinyCorrelations);

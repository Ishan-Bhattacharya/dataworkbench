import { firstOf, isNumber } from "../chart/choices";
import type {
  Check,
  ColumnInfo,
  Json,
  Question,
  TestName,
  ValueCount,
} from "../engine/contracts";
import type { Choice } from "../fields";
import { kindOf } from "../format";

export type QuestionKind = Question["kind"];
export type Slot = "number" | "otherNumber" | "category" | "otherCategory";

export interface TestChoices {
  kind: QuestionKind;
  test: TestName | null;
  number: string | null;
  otherNumber: string | null;
  category: string | null;
  otherCategory: string | null;
  firstGroup: Json;
  secondGroup: Json;
  value: string;
}

export const DEFAULT_TEST: TestChoices = {
  kind: "two_groups",
  test: null,
  number: null,
  otherNumber: null,
  category: null,
  otherCategory: null,
  firstGroup: null,
  secondGroup: null,
  value: "",
};

export const QUESTIONS: Choice[] = [
  { value: "one_average", label: "Is the average different from a value?" },
  { value: "two_groups", label: "Do two groups differ?" },
  { value: "many_groups", label: "Do three or more groups differ?" },
  { value: "paired", label: "Did a value change between two columns?" },
  { value: "two_categories", label: "Are two categories related?" },
  { value: "two_numbers", label: "Do two numbers move together?" },
];

export const SLOTS: Record<QuestionKind, [Slot, string][]> = {
  one_average: [["number", "Number"]],
  two_groups: [
    ["number", "Number"],
    ["category", "Groups"],
  ],
  many_groups: [
    ["number", "Number"],
    ["category", "Groups"],
  ],
  paired: [
    ["number", "First column"],
    ["otherNumber", "Second column"],
  ],
  two_categories: [
    ["category", "First column"],
    ["otherCategory", "Second column"],
  ],
  two_numbers: [
    ["number", "First column"],
    ["otherNumber", "Second column"],
  ],
};

export const TEST_NAMES: Record<TestName, string> = {
  t: "t-test",
  wilcoxon: "Wilcoxon signed-rank",
  welch: "Welch's t-test",
  student: "Student's t-test",
  mann_whitney: "Mann-Whitney",
  welch_anova: "Welch's ANOVA",
  kruskal: "Kruskal-Wallis",
  chi_square: "Chi-square",
  fisher: "Fisher's exact (2 × 2)",
  pearson: "Pearson",
  spearman: "Spearman",
};

const TESTS = {
  one_average: ["t", "wilcoxon"],
  two_groups: ["welch", "student", "mann_whitney"],
  many_groups: ["welch_anova", "kruskal"],
  paired: ["t", "wilcoxon"],
  two_categories: ["chi_square", "fisher"],
  two_numbers: ["pearson", "spearman"],
} as const satisfies Record<QuestionKind, TestName[]>;

const SHAPE_FREE: Partial<Record<TestName, TestName>> = {
  t: "wilcoxon",
  welch: "mann_whitney",
  student: "mann_whitney",
  welch_anova: "kruskal",
  pearson: "spearman",
};

const MISSING: Record<QuestionKind, string> = {
  one_average: "This question needs a number column.",
  two_groups: "This question needs a number column and a column of groups.",
  many_groups: "This question needs a number column and a column of groups.",
  paired: "This question needs two number columns.",
  two_categories: "This question needs two columns of groups.",
  two_numbers: "This question needs two number columns.",
};

export function testsFor(kind: QuestionKind): Choice[] {
  function toChoice(name: TestName): Choice {
    return { value: name, label: TEST_NAMES[name] };
  }
  return TESTS[kind].map(toChoice);
}

function testOf<Kind extends QuestionKind>(
  kind: Kind,
  wanted: TestName | null,
): (typeof TESTS)[Kind][number] {
  const tests: readonly (typeof TESTS)[Kind][number][] = TESTS[kind];
  function isWanted(name: TestName): boolean {
    return name === wanted;
  }
  const test = tests.find(isWanted) ?? tests[0];
  if (test === undefined) {
    throw new Error(`no test answers ${kind}`);
  }
  return test;
}

export function alternativeTo(
  test: TestName,
  { kind, passed }: Check,
  df: number[],
): TestName | null {
  if (passed !== false) {
    return null;
  }
  if (kind === "spread") {
    return "welch";
  }
  if (kind === "shape") {
    return SHAPE_FREE[test] ?? null;
  }
  if (df[0] === 1) {
    return "fisher";
  }
  return null;
}

function isLabel({ dtype }: ColumnInfo): boolean {
  return ["text", "boolean"].includes(kindOf(dtype));
}

function isWhole({ dtype }: ColumnInfo): boolean {
  return /^U?Int/.test(dtype);
}

function without(columns: ColumnInfo[], name: string | undefined): ColumnInfo[] {
  function differs(column: ColumnInfo): boolean {
    return column.name !== name;
  }
  return columns.filter(differs);
}

export interface SlotColumns {
  options: Record<Slot, ColumnInfo[]>;
  used: Record<Slot, string | undefined>;
}

export function columnsFor(
  choices: TestChoices,
  columns: ColumnInfo[],
  selected: string | null,
): SlotColumns {
  const numbers = columns.filter(isNumber);
  const labels = [...columns.filter(isLabel), ...columns.filter(isWhole)];
  let grouping: string | null = null;
  if (labels.filter(isLabel).some(isSelected)) {
    grouping = selected;
  }
  function isSelected({ name }: ColumnInfo): boolean {
    return name === selected;
  }
  const category = firstOf([choices.category, grouping], labels);
  let measured = numbers;
  if (["two_groups", "many_groups"].includes(choices.kind)) {
    measured = without(numbers, category);
  }
  const number = firstOf([choices.number, selected], measured);
  const otherNumbers = without(numbers, number);
  const otherLabels = without(labels, category);
  return {
    options: {
      number: measured,
      otherNumber: otherNumbers,
      category: labels,
      otherCategory: otherLabels,
    },
    used: {
      number,
      otherNumber: firstOf([choices.otherNumber], otherNumbers),
      category,
      otherCategory: firstOf([choices.otherCategory], otherLabels),
    },
  };
}

export function labelsOf(values: ValueCount[]): Json[] {
  const labels: Json[] = [];
  for (const { value } of values) {
    if (value !== null) {
      labels.push(value);
    }
  }
  return labels;
}

export function groupsOf(
  { firstGroup, secondGroup }: TestChoices,
  labels: Json[],
): [Json, Json] | null {
  function choose(wanted: Json, taken: Json): Json {
    function isFree(label: Json): boolean {
      return label !== taken;
    }
    const free = labels.filter(isFree);
    if (free.includes(wanted)) {
      return wanted;
    }
    return free[0] ?? null;
  }
  const first = choose(firstGroup, null);
  const second = choose(secondGroup, first);
  if (first === null || second === null) {
    return null;
  }
  return [first, second];
}

function askTwoGroups(
  choices: TestChoices,
  column: string,
  group: string,
  labels: Json[] | string,
): Question | string {
  if (typeof labels === "string") {
    return labels;
  }
  const found = groupsOf(choices, labels);
  if (found === null) {
    return `${group} has fewer than two groups in these rows.`;
  }
  const [first, second] = found;
  const test = testOf("two_groups", choices.test);
  return { kind: "two_groups", column, group, first, second, test };
}

function askAverage(choices: TestChoices, column: string): Question | string {
  const text = choices.value.trim();
  const value = Number(text);
  if (text === "" || !Number.isFinite(value)) {
    return "Enter the number to compare the average with.";
  }
  const test = testOf("one_average", choices.test);
  return { kind: "one_average", column, value, test };
}

function askPair(
  kind: "paired" | "two_categories" | "two_numbers",
  wanted: TestName | null,
  first: string,
  second: string,
): Question {
  switch (kind) {
    case "paired":
      return { kind, first, second, test: testOf(kind, wanted) };
    case "two_categories":
      return { kind, first, second, test: testOf(kind, wanted) };
    case "two_numbers":
      return { kind, x: first, y: second, test: testOf(kind, wanted) };
  }
}

export function toQuestion(
  choices: TestChoices,
  columns: ColumnInfo[],
  selected: string | null,
  labels: Json[] | string,
): Question | string {
  const { kind, test } = choices;
  const { used } = columnsFor(choices, columns, selected);
  const [first = "", second = ""] = SLOTS[kind].map(columnIn);
  function columnIn([slot]: [Slot, string]): string | undefined {
    return used[slot];
  }
  if (first === "" || (second === "" && kind !== "one_average")) {
    return MISSING[kind];
  }
  switch (kind) {
    case "one_average":
      return askAverage(choices, first);
    case "two_groups":
      return askTwoGroups(choices, first, second, labels);
    case "many_groups":
      return { kind, column: first, group: second, test: testOf(kind, test) };
    default:
      return askPair(kind, test, first, second);
  }
}

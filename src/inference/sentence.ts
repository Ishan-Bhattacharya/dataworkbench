import type { Estimate, Finding, Json, Question, TestData } from "../engine/contracts";
import { cellText, range, statistic } from "../format";

const SURPRISING = 0.05;

function isClear({ p_value }: Finding): boolean {
  return p_value < SURPRISING;
}

function size(value: Json): string {
  if (typeof value === "number") {
    return statistic(Math.abs(value));
  }
  return statistic(value);
}

function isBelow(value: Json): boolean {
  return typeof value === "number" && value < 0;
}

function negative(value: Json): Json {
  if (typeof value === "number" && value !== 0) {
    return -value;
  }
  return value;
}

function choose(below: boolean, [low, high]: [string, string]): string {
  if (below) {
    return low;
  }
  return high;
}

function facing({ value, low, high }: Estimate): string {
  if (isBelow(value)) {
    return range(negative(high), negative(low));
  }
  return range(low, high);
}

function difference(
  finding: Finding,
  estimate: Estimate,
  describe: (amount: string, below: boolean) => string,
): string {
  const text = describe(size(estimate.value), isBelow(estimate.value));
  if (isClear(finding)) {
    return `${text} (95% interval: ${facing(estimate)}).`;
  }
  return `No clear difference: ${text}, but the 95% interval (${facing(estimate)}) includes 0.`;
}

interface Wording {
  averages: (amount: string, below: boolean) => string;
  ranks: (below: boolean) => string;
}

function groupWording(first: string, second: string): Wording {
  return {
    averages(amount, below) {
      const word = choose(below, ["less", "more"]);
      return `${first} averages ${amount} ${word} than ${second}`;
    },
    ranks(below) {
      const word = choose(below, ["lower", "higher"]);
      return `${first} tends to have ${word} values than ${second}.`;
    },
  };
}

function columnWording(first: string, second: string): Wording {
  return {
    averages(amount, below) {
      const word = choose(below, ["lower", "higher"]);
      return `${first} is ${amount} ${word} than ${second} on average`;
    },
    ranks(below) {
      const word = choose(below, ["lower", "higher"]);
      return `${first} tends to be ${word} than ${second}.`;
    },
  };
}

function comparison(
  finding: Finding,
  first: string,
  second: string,
  wordingOf: (first: string, second: string) => Wording,
): string {
  const { estimate, effect } = finding;
  const { averages, ranks } = wordingOf(first, second);
  if (estimate !== null) {
    return difference(finding, estimate, averages);
  }
  if (!isClear(finding)) {
    return `No clear difference between ${first} and ${second}.`;
  }
  return ranks(effect.value < 0);
}

function average(finding: Finding, column: string, value: number): string {
  const { estimate, effect } = finding;
  const wanted = statistic(value);
  if (estimate === null) {
    if (!isClear(finding)) {
      return `No clear difference between ${column} and ${wanted}.`;
    }
    const word = choose(effect.value < 0, ["below", "above"]);
    return `${column} tends to be ${word} ${wanted}.`;
  }
  const { low, high, distance } = estimate;
  const text = `${column} averages ${statistic(estimate.value)}`;
  const limits = range(low, high);
  if (!isClear(finding)) {
    return `No clear difference: ${text}, but the 95% interval (${limits}) includes ${wanted}.`;
  }
  const word = choose(isBelow(distance), ["below", "above"]);
  return `${text}, which is ${size(distance)} ${word} ${wanted} (95% interval: ${limits}).`;
}

function manyGroups(finding: Finding, test: string): string {
  if (!isClear(finding)) {
    return "No clear difference between the groups.";
  }
  if (test === "kruskal") {
    return "At least one group tends to have higher or lower values.";
  }
  return "At least one group's average differs.";
}

function correlation(value: Json): string {
  if (typeof value !== "number") {
    return statistic(value);
  }
  const size = Math.abs(value);
  if (size < 0.1) {
    return value.toLocaleString("en-US", { maximumSignificantDigits: 2 });
  }
  if (size > 0.99) {
    return statistic(value);
  }
  return statistic(Number(value.toFixed(2)));
}

function correlationRange(low: Json, high: Json): string {
  const ends = [low, high].map(correlation);
  if (ends[0] === ends[1]) {
    return range(low, high);
  }
  return ends.join(" to ");
}

const UNRELATED: Partial<Record<Estimate["kind"], number>> = {
  correlation: 0,
  odds_ratio: 1,
};

function isBorderline(finding: Finding): boolean {
  const { estimate } = finding;
  const middle = UNRELATED[estimate?.kind ?? "mean"];
  if (!estimate || middle === undefined || estimate.low === null) {
    return false;
  }
  const outside = Number(estimate.low) > middle || toNumber(estimate.high) < middle;
  return outside !== isClear(finding);
}

function toNumber(value: Json): number {
  if (value === "inf") {
    return Infinity;
  }
  return Number(value);
}

function borderline(first: string, second: string, shown = ""): string {
  return `Borderline: the p-value and the 95% interval disagree about whether ${first} and ${second} are related${shown}.`;
}

function strength(estimate: Estimate | null): string {
  if (estimate === null) {
    return "";
  }
  const { value, low, high } = estimate;
  const shown = `r = ${correlation(value)}`;
  if (low === null || high === null) {
    return ` (${shown})`;
  }
  return ` (${shown}, 95% interval: ${correlationRange(low, high)})`;
}

function twoNumbers(finding: Finding, x: string, y: string): string {
  const shown = strength(finding.estimate);
  if (isBorderline(finding)) {
    return borderline(x, y, shown);
  }
  if (!isClear(finding)) {
    return `${x} and ${y} show no clear relationship${shown}.`;
  }
  if (isBelow(finding.estimate?.value ?? null)) {
    return `As ${x} rises, ${y} falls${shown}.`;
  }
  return `${x} and ${y} rise together${shown}.`;
}

function twoCategories(finding: Finding, first: string, second: string): string {
  if (isBorderline(finding)) {
    return borderline(first, second);
  }
  if (isClear(finding)) {
    return `${first} and ${second} are related.`;
  }
  return `No clear relationship between ${first} and ${second}.`;
}

function describe(question: Question, finding: Finding): string {
  switch (question.kind) {
    case "one_average":
      return average(finding, question.column, question.value);
    case "two_groups":
      return comparison(
        finding,
        cellText(question.first),
        cellText(question.second),
        groupWording,
      );
    case "many_groups":
      return manyGroups(finding, question.test);
    case "paired":
      return comparison(finding, question.first, question.second, columnWording);
    case "two_categories":
      return twoCategories(finding, question.first, question.second);
    case "two_numbers":
      return twoNumbers(finding, question.x, question.y);
  }
}

export function sentenceOf({ question, finding }: TestData): string {
  return describe(question, finding);
}

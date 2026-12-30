import type { CorrelationData, Method, Pair } from "../engine/contracts";
import { plural } from "../format";

const STRONGEST = 0.6;
const REASONS = {
  too_few: "fewer than two rows have both",
  constant: "a column has only one value",
  infinite: "a column holds infinite or extreme values",
};

export const METHODS: Record<Method, string> = {
  pearson: "Pearson",
  spearman: "Spearman",
};

export function cellValue(value: number | null): string {
  if (value === null) {
    return "n/a";
  }
  const shown = value.toFixed(2);
  if (shown === "-0.00") {
    return "0.00";
  }
  return shown;
}

export function shade(value: number | null): string | undefined {
  if (value === null) {
    return undefined;
  }
  let color = "51 140 237";
  if (value < 0) {
    color = "231 102 36";
  }
  return `rgb(${color} / ${(Math.abs(value) * STRONGEST).toFixed(3)})`;
}

export function describePair({ x, y, rows, value, reason }: Pair): string {
  let result = cellValue(value);
  if (reason !== null) {
    result = `not available, ${REASONS[reason]}`;
  }
  return `${x} and ${y}: ${result}, ${plural(rows, "row")}`;
}

export type Lookup = (x: string, y: string) => Pair | undefined;

export function lookupOf({ pairs }: CorrelationData): Lookup {
  const found = new Map<string, Pair>();
  for (const pair of pairs) {
    const { x, y } = pair;
    found.set(JSON.stringify([x, y]), pair);
    found.set(JSON.stringify([y, x]), { ...pair, x: y, y: x });
  }
  return function find(x, y) {
    return found.get(JSON.stringify([x, y]));
  };
}

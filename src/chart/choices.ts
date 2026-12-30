import type { ChartKind, ChartSpec, ColumnInfo, Measure } from "../engine/contracts";
import { kindOf } from "../format";

export interface ChartChoices {
  kind: ChartKind;
  measure: Measure;
  x: string | null;
  y: string | null;
  color: string | null;
}

export const DEFAULT_CHOICES: ChartChoices = {
  kind: "bar",
  measure: "count",
  x: null,
  y: null,
  color: null,
};

export const MEASURES: Record<Measure, string> = {
  count: "Number of rows",
  sum: "Sum",
  mean: "Mean",
  median: "Median",
  min: "Minimum",
  max: "Maximum",
};

export interface Options {
  x: ColumnInfo[];
  y: ColumnInfo[];
  color: ColumnInfo[];
}

export function isNumber({ dtype }: ColumnInfo): boolean {
  return kindOf(dtype) === "number";
}

function isMoment({ dtype }: ColumnInfo): boolean {
  return dtype.startsWith("Date");
}

function isOrdered(column: ColumnInfo): boolean {
  return isNumber(column) || isMoment(column);
}

function isSimple({ dtype }: ColumnInfo): boolean {
  return kindOf(dtype) !== "other";
}

function isText({ dtype }: ColumnInfo): boolean {
  return kindOf(dtype) === "text";
}

const POSITIONS: Record<ChartKind, (column: ColumnInfo) => boolean> = {
  bar: isSimple,
  line: isOrdered,
  scatter: isNumber,
  histogram: isNumber,
};

export function optionsFor(kind: ChartKind, columns: ColumnInfo[]): Options {
  return {
    x: columns.filter(POSITIONS[kind]),
    y: columns.filter(isNumber),
    color: columns.filter(isSimple),
  };
}

export function firstOf(
  wanted: (string | null)[],
  allowed: ColumnInfo[],
): string | undefined {
  const names = new Set(allowed.map(nameOf));
  function isAllowed(name: string | null): boolean {
    return name !== null && names.has(name);
  }
  return wanted.find(isAllowed) ?? allowed[0]?.name;
}

function nameOf({ name }: ColumnInfo): string {
  return name;
}

export function usesMeasure(kind: ChartKind): boolean {
  return kind === "bar" || kind === "line";
}

function defaultPosition(kind: ChartKind, allowed: ColumnInfo[]): string | null {
  let preferred = allowed.find(isText);
  if (kind === "line") {
    preferred = allowed.find(isMoment);
  }
  return preferred?.name ?? null;
}

export function toSpec(
  choices: ChartChoices,
  columns: ColumnInfo[],
  selected: string | null,
): ChartSpec | null {
  const { kind, measure } = choices;
  const options = optionsFor(kind, columns);
  const x = firstOf([choices.x, selected, defaultPosition(kind, options.x)], options.x);
  if (x === undefined) {
    return null;
  }
  const spec: ChartSpec = { kind, x };
  if (usesMeasure(kind)) {
    spec.measure = measure;
  }
  if (kind === "scatter" || (usesMeasure(kind) && measure !== "count")) {
    const y = firstOf([choices.y], options.y);
    if (y === undefined) {
      return null;
    }
    spec.y = y;
  }
  const { color } = choices;
  if (color !== null && options.color.map(nameOf).includes(color)) {
    spec.color = color;
  }
  return spec;
}

export function toChoices(spec: ChartSpec): ChartChoices {
  const { kind, x, measure = "count", y = null, color = null } = spec;
  return { kind, x, measure, y, color };
}

export function pinned(choices: ChartChoices, { x, y }: ChartSpec): ChartChoices {
  return { ...choices, x, y: y ?? choices.y };
}

export function replacements(choices: ChartChoices, spec: ChartSpec): string[] {
  const notes: string[] = [];
  function compare(wanted: string | null, used: string | undefined): void {
    if (wanted !== null && used !== undefined && wanted !== used) {
      notes.push(`${wanted} no longer fits this chart. Showing ${used} instead.`);
    }
  }
  compare(choices.x, spec.x);
  compare(choices.y, spec.y);
  if (choices.color !== null && spec.color === undefined) {
    notes.push(`${choices.color} can no longer be used for colour.`);
  }
  return notes;
}

export function valueLabel({ kind, measure = "count", y = "" }: ChartSpec): string {
  if (kind === "scatter") {
    return y;
  }
  if (kind === "histogram" || measure === "count") {
    return MEASURES.count;
  }
  return `${MEASURES[measure]} of ${y}`;
}

export function titleOf(spec: ChartSpec): string {
  let title = `${valueLabel(spec)} by ${spec.x}`;
  if (spec.kind === "scatter") {
    title = `${valueLabel(spec)} against ${spec.x}`;
  }
  if (spec.kind === "histogram") {
    title = `Distribution of ${spec.x}`;
  }
  if (spec.color === undefined) {
    return title;
  }
  return `${title}, coloured by ${spec.color}`;
}

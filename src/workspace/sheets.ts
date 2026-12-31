import { DEFAULT_CHOICES, type ChartChoices } from "../chart/choices";
import type {
  ChartData,
  ChartSpec,
  Filter,
  Mark,
  Method,
  SortKey,
  Target,
} from "../engine/contracts";
import { DEFAULT_TEST, type TestChoices } from "../inference/questions";

export type CleaningTool = "fill" | "duplicates" | "type";
export type Result = "chart" | "correlation" | "tests";
export type Tool =
  | "filter"
  | "sort"
  | "cell"
  | "column"
  | "dataset"
  | "saveAs"
  | "savePlot"
  | Result
  | CleaningTool;

export interface DrawnChart {
  target: Target;
  filters: Filter[];
  chart: ChartData;
  spec: ChartSpec;
  notes: string[];
}

export interface Pick {
  drawn: DrawnChart;
  marks: Mark[];
  kept: boolean;
}

export interface RangePlace {
  columns: string[];
  row: number;
  rows: number;
}

export interface CellPlace {
  column: string;
  row: number;
  range: RangePlace | null;
}

export type Draft = Record<string, string>;

export interface GridPlace {
  top: number;
  left: number;
  widths: Map<string, number>;
  pick: Pick | null;
}

export interface Sheet {
  kind: "data" | "plot";
  datasetId: string | null;
  column: string | null;
  cell: CellPlace | null;
  filters: Filter[];
  sort: SortKey[];
  bottomOpen: boolean;
  tool: Tool;
  draft: Draft;
  result: Result;
  method: Method;
  test: TestChoices;
  chart: ChartChoices;
  savedChart: string | null;
  pick: Pick | null;
  grid: GridPlace;
}

export interface Sheets extends Sheet {
  sheet: string | null;
  sheets: string[];
  parked: Record<string, Sheet>;
}

export const BLANK: Sheet = {
  kind: "data",
  datasetId: null,
  column: null,
  cell: null,
  filters: [],
  sort: [],
  bottomOpen: true,
  tool: "column",
  draft: {},
  result: "chart",
  method: "pearson",
  test: DEFAULT_TEST,
  chart: DEFAULT_CHOICES,
  savedChart: null,
  pick: null,
  grid: { top: 0, left: 0, widths: new Map(), pick: null },
};

export const NO_SHEETS: Sheets = { ...BLANK, sheet: null, sheets: [], parked: {} };

export function dataSheetId(datasetId: string): string {
  return `data ${datasetId}`;
}

function contentOf(state: Sheet): Sheet {
  const { kind, datasetId, column, filters, sort, bottomOpen, tool } = state;
  const { cell, draft, result, method, test, chart, savedChart, pick, grid } = state;
  const view = { kind, datasetId, column, filters, sort, bottomOpen, tool };
  return { ...view, cell, draft, result, method, test, chart, savedChart, pick, grid };
}

export function sheetOf(state: Sheets, id: string): Sheet | undefined {
  if (id === state.sheet) {
    return contentOf(state);
  }
  return state.parked[id];
}

function without(parked: Record<string, Sheet>, id: string): Record<string, Sheet> {
  function isOther([key]: [string, Sheet]): boolean {
    return key !== id;
  }
  return Object.fromEntries(Object.entries(parked).filter(isOther));
}

export function showSheet(state: Sheets, id: string, content: Sheet): Sheets {
  let { sheets, parked } = state;
  if (state.sheet !== null) {
    parked = { ...parked, [state.sheet]: contentOf(state) };
  }
  if (!sheets.includes(id)) {
    sheets = [...sheets, id];
  }
  return { ...content, sheet: id, sheets, parked: without(parked, id) };
}

export function changeSheet(
  state: Sheets,
  id: string,
  changes: Partial<Sheet>,
): Partial<Sheets> {
  if (id === state.sheet) {
    return changes;
  }
  const found = state.parked[id];
  if (found === undefined) {
    return {};
  }
  return { parked: { ...state.parked, [id]: { ...found, ...changes } } };
}

export function finishTool(
  state: Sheets,
  id: string,
  tool: Tool,
  next: Tool,
): Partial<Sheets> {
  if (sheetOf(state, id)?.tool !== tool) {
    return {};
  }
  return changeSheet(state, id, { tool: next, draft: {} });
}

export function closeSheet(state: Sheets, id: string): Sheets {
  function isOther(other: string): boolean {
    return other !== id;
  }
  const sheets = state.sheets.filter(isOther);
  if (id !== state.sheet) {
    const { sheet } = state;
    return { ...contentOf(state), sheet, sheets, parked: without(state.parked, id) };
  }
  const next = sheets[state.sheets.indexOf(id)] ?? sheets.at(-1) ?? "";
  const content = state.parked[next];
  if (content === undefined) {
    return NO_SHEETS;
  }
  return { ...content, sheet: next, sheets, parked: without(state.parked, next) };
}

export function dataSheet(state: Sheets, datasetId: string): Sheet {
  const found = sheetOf(state, dataSheetId(datasetId));
  if (found !== undefined) {
    return found;
  }
  const bottomOpen = state.kind === "plot" || state.bottomOpen;
  return { ...BLANK, datasetId, bottomOpen };
}

export function savedPlotSheet(state: Sheets, chartId: string): string | undefined {
  function shows(id: string): boolean {
    const found = sheetOf(state, id);
    return found?.kind === "plot" && found.savedChart === chartId;
  }
  return state.sheets.find(shows);
}

export function forgetPlot(state: Sheets, chartId: string): Partial<Sheets> {
  function forget<Item extends Sheet>(sheet: Item): Item {
    if (sheet.savedChart === chartId) {
      return { ...sheet, savedChart: null };
    }
    return sheet;
  }
  function forgetEntry([id, sheet]: [string, Sheet]): [string, Sheet] {
    return [id, forget(sheet)];
  }
  const parked = Object.fromEntries(Object.entries(state.parked).map(forgetEntry));
  return { parked, savedChart: forget(state).savedChart };
}

export function moveSheet(state: Sheets, id: string, to: number): Partial<Sheets> {
  function isOther(other: string): boolean {
    return other !== id;
  }
  const last = state.sheets.length - 1;
  if (state.sheets.indexOf(id) === to || to < 0 || to > last) {
    return {};
  }
  return { sheets: state.sheets.filter(isOther).toSpliced(to, 0, id) };
}

export function keepData(state: Sheets, datasetIds: string[]): Sheets {
  let kept = state;
  for (const id of state.sheets) {
    const datasetId = sheetOf(state, id)?.datasetId ?? "";
    if (!datasetIds.includes(datasetId)) {
      kept = closeSheet(kept, id);
    }
  }
  return kept;
}

export function openData(state: Sheets): string[] {
  function dataOf(id: string): string {
    return sheetOf(state, id)?.datasetId ?? "";
  }
  return state.sheets.map(dataOf);
}

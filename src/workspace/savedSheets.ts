import {
  BLANK,
  NO_SHEETS,
  sheetOf,
  showSheet,
  type Sheet,
  type Sheets,
  type Tool,
} from "./sheets";

export interface OpenSheets extends Sheets {
  plots: number;
}

type Kept = Omit<Sheet, "cell" | "draft" | "pick" | "grid">;

interface Saved {
  format: number;
  plots: number;
  sheet: string | null;
  sheets: [string, Kept][];
}

const KEY = "sheets";
const FORMAT = 1;
const REOPENED: Tool[] = [
  "filter",
  "sort",
  "column",
  "dataset",
  "chart",
  "correlation",
  "tests",
];

function toKept(sheet: Sheet): Kept {
  const { kind, datasetId, column, filters, sort, bottomOpen } = sheet;
  const { result, method, test, chart, savedChart } = sheet;
  let { tool } = sheet;
  if (!REOPENED.includes(tool)) {
    tool = "column";
  }
  const view = { kind, datasetId, column, filters, sort, bottomOpen, tool };
  return { ...view, result, method, test, chart, savedChart };
}

export function writeSheets(state: OpenSheets): void {
  const { sheet, plots } = state;
  function toEntry(id: string): [string, Kept] {
    return [id, toKept(sheetOf(state, id) ?? BLANK)];
  }
  const saved: Saved = {
    format: FORMAT,
    plots,
    sheet,
    sheets: state.sheets.map(toEntry),
  };
  const text = JSON.stringify(saved);
  if (text !== localStorage.getItem(KEY)) {
    localStorage.setItem(KEY, text);
  }
}

function readSaved(): Saved | null {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "null") as Saved | null;
    if (saved?.format === FORMAT) {
      return saved;
    }
    return null;
  } catch {
    return null;
  }
}

export function readSheets(): OpenSheets {
  const saved = readSaved();
  if (saved === null) {
    return { ...NO_SHEETS, plots: 0 };
  }
  const { plots, sheet } = saved;
  let state = NO_SHEETS;
  for (const [id, kept] of saved.sheets) {
    state = showSheet(state, id, { ...BLANK, ...kept });
  }
  const shown = sheetOf(state, sheet ?? "");
  if (sheet !== null && shown !== undefined) {
    state = showSheet(state, sheet, shown);
  }
  return { ...state, plots };
}

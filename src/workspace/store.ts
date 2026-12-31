import { create, type StoreApi } from "zustand";
import { shallow } from "zustand/shallow";

import {
  DEFAULT_CHOICES,
  pinned,
  toChoices,
  type ChartChoices,
} from "../chart/choices";
import type {
  ChartKind,
  ChartSpec,
  Filter,
  Method,
  SavedChart,
  SheetInfo,
  SortKey,
} from "../engine/contracts";
import type { TestChoices } from "../inference/questions";
import {
  BLANK,
  changeSheet,
  closeSheet,
  dataSheet,
  dataSheetId,
  finishTool,
  forgetPlot,
  keepData,
  moveSheet,
  NO_SHEETS,
  openData,
  savedPlotSheet,
  sheetOf,
  showSheet,
  type CellPlace,
  type Draft,
  type Pick,
  type Result,
  type Sheet,
  type Sheets,
  type Tool,
} from "./sheets";

import { readSheets, writeSheets } from "./savedSheets";

export interface Workbook {
  path: string;
  sheets: SheetInfo[];
}

export type RibbonTab = "data" | "plot" | "transform" | "settings";

const RESULTS: Partial<Record<Tool, Result>> = {
  chart: "chart",
  savePlot: "chart",
  correlation: "correlation",
  tests: "tests",
};
const DESCRIBING: Tool[] = ["cell", "column", "dataset"];
const CLEANING: Tool[] = ["fill", "duplicates", "type"];
const PLOT_TOOLS: Tool[] = ["filter", "column", "dataset", "chart", "savePlot"];

export interface Workspace extends Sheets {
  plots: number;
  restored: boolean;
  ribbon: RibbonTab;
  ribbonOpen: boolean;
  fileOpen: boolean;
  workbook: Workbook | null;
  problem: string | null;
  notice: string | null;
  open: (datasetId: string) => void;
  openSheet: (id: string) => void;
  close: (id: string) => void;
  move: (id: string, to: number) => void;
  restore: (datasetIds: string[]) => void;
  change: (id: string, changes: Partial<Sheet>) => void;
  finish: (id: string, tool: Tool, next: Tool) => void;
  setDraft: (draft: Draft) => void;
  selectColumn: (column: string) => void;
  selectCell: (cell: CellPlace | null) => void;
  setFilters: (filters: Filter[]) => void;
  setSort: (sort: SortKey[]) => void;
  openRibbon: (ribbon: RibbonTab) => void;
  toggleRibbon: () => void;
  toggleBottom: () => void;
  showFile: (fileOpen: boolean) => void;
  askSheets: (workbook: Workbook | null) => void;
  chooseTool: (tool: Tool) => void;
  choosePlot: (kind: ChartKind) => void;
  chooseMethod: (method: Method) => void;
  chooseTest: (changes: Partial<TestChoices>) => void;
  openPair: (x: string, y: string) => void;
  choose: (changes: Partial<ChartChoices>) => void;
  openChart: (saved: SavedChart) => void;
  forgetChart: (chartId: string) => void;
  forgetData: (datasetId: string) => void;
  movePlotOut: (spec: ChartSpec) => void;
  movePlotDown: (spec: ChartSpec | null) => void;
  setPick: (pick: Pick | null) => void;
  showRows: () => void;
  report: (problem: string | null) => void;
  announce: (notice: string | null) => void;
}

type Update = Partial<Workspace>;

export const EMPTY = {
  ...NO_SHEETS,
  plots: 0,
  restored: false,
  ribbon: "data",
  ribbonOpen: true,
  fileOpen: false,
  workbook: null,
  problem: null,
  notice: null,
} satisfies Update;

function using(sheet: Sheet, tool: Tool): Partial<Sheet> {
  let { draft } = sheet;
  if (sheet.tool !== tool) {
    draft = {};
  }
  const result = RESULTS[tool];
  if (result === undefined) {
    return { tool, draft };
  }
  return { tool, draft, result, bottomOpen: true };
}

function redrawn({ pick }: Sheet): Partial<Sheet> {
  if (pick?.kept === true) {
    return { savedChart: null };
  }
  return { savedChart: null, pick: null };
}

function goToData(
  state: Workspace,
  changesFor: (sheet: Sheet) => Partial<Sheet>,
): Update {
  const { datasetId } = state;
  if (datasetId === null) {
    return {};
  }
  const sheet = dataSheet(state, datasetId);
  const content = { ...sheet, ...changesFor(sheet) };
  return showSheet(state, dataSheetId(datasetId), content);
}

function addPlot(state: Workspace, content: Partial<Sheet>): Update {
  const plots = state.plots + 1;
  const plot: Sheet = { ...BLANK, kind: "plot", tool: "chart", ...content };
  return { ...showSheet(state, `plot ${plots.toString()}`, plot), plots };
}

function goTo(state: Workspace, id: string): Update {
  const content = sheetOf(state, id);
  if (content === undefined) {
    return {};
  }
  return showSheet(state, id, content);
}

function moveOut(state: Workspace, spec: ChartSpec): Update {
  const { datasetId, column, filters, savedChart, result, bottomOpen } = state;
  let { pick, tool, draft } = state;
  if (RESULTS[tool] === "chart") {
    tool = "column";
    draft = {};
  }
  const chart = pinned(state.chart, spec);
  const plot = { datasetId, column, filters, chart, savedChart, pick };
  if (pick !== null) {
    pick = { ...pick, kept: true };
  }
  const hidden = result === "chart";
  const emptied = { chart: DEFAULT_CHOICES, savedChart: null };
  const left: Partial<Sheet> = { tool, draft, pick, ...emptied };
  const rest = { ...state, ...left, bottomOpen: bottomOpen && !hidden };
  const opened = savedPlotSheet(state, savedChart ?? "");
  if (opened !== undefined) {
    return goTo(rest, opened);
  }
  return addPlot(rest, plot);
}

function isOpen(state: Workspace, datasetId: string): boolean {
  return state.sheets.includes(dataSheetId(datasetId));
}

function replacedPlot(data: Sheet): Partial<Sheet> {
  const { datasetId, column, filters, chart } = data;
  return { datasetId, column, filters, chart };
}

function moveDown(state: Workspace, spec: ChartSpec | null): Update {
  const { sheet, datasetId, filters } = state;
  if (sheet === null || datasetId === null) {
    return {};
  }
  let { chart, savedChart } = state;
  if (spec !== null) {
    chart = pinned(chart, spec);
  }
  let next: Workspace = { ...state, ...closeSheet(state, sheet) };
  const data = dataSheet(next, datasetId);
  const notices: string[] = [];
  if (
    JSON.stringify(data.filters) !== JSON.stringify(filters) &&
    isOpen(state, datasetId)
  ) {
    savedChart = null;
    notices.push("The plot now uses the filters of its data.");
  }
  if (data.savedChart === null && !shallow(data.chart, DEFAULT_CHOICES)) {
    next = { ...next, ...addPlot(next, replacedPlot(data)) };
    notices.push("The plot that was there now has its own sheet.");
  }
  let { pick } = data;
  if (pick?.kept !== true) {
    pick = null;
  }
  let shown = filters;
  if (isOpen(state, datasetId)) {
    shown = data.filters;
  }
  const moved = { filters: shown, chart, savedChart, pick };
  const content = { ...data, ...using(data, "chart"), ...moved };
  const { plots } = next;
  const notice = notices.join(" ") || null;
  return { ...showSheet(next, dataSheetId(datasetId), content), plots, notice };
}

function build(set: StoreApi<Workspace>["setState"]): Workspace {
  function flipRibbon({ ribbonOpen }: Workspace): Update {
    return { ribbonOpen: !ribbonOpen };
  }
  function flipBottom({ bottomOpen }: Workspace): Update {
    return { bottomOpen: !bottomOpen };
  }
  return {
    ...EMPTY,
    open(datasetId) {
      function show(state: Workspace): Update {
        const id = dataSheetId(datasetId);
        return showSheet(state, id, dataSheet(state, datasetId));
      }
      set(show);
    },
    openSheet(id) {
      function show(state: Workspace): Update {
        return goTo(state, id);
      }
      set(show);
    },
    close(id) {
      function remove(state: Workspace): Update {
        return closeSheet(state, id);
      }
      set(remove);
    },
    move(id, to) {
      function place(state: Workspace): Update {
        return moveSheet(state, id, to);
      }
      set(place);
    },
    restore(datasetIds) {
      function reopen({ restored }: Workspace): Update {
        if (restored) {
          return {};
        }
        const saved = readSheets();
        const { plots } = saved;
        return { ...keepData(saved, datasetIds), plots, restored: true };
      }
      set(reopen);
    },
    change(id, changes) {
      function merge(state: Workspace): Update {
        return changeSheet(state, id, changes);
      }
      set(merge);
    },
    finish(id, tool, next) {
      function leave(state: Workspace): Update {
        return finishTool(state, id, tool, next);
      }
      set(leave);
    },
    setDraft(draft) {
      set({ draft });
    },
    selectColumn(column) {
      function follow({ tool }: Workspace): Update {
        if (DESCRIBING.includes(tool)) {
          return { column, cell: null, tool: "column" };
        }
        return { column, cell: null };
      }
      set(follow);
    },
    selectCell(cell) {
      function follow({ tool }: Workspace): Update {
        if (cell === null) {
          return { cell };
        }
        const { column } = cell;
        if (DESCRIBING.includes(tool)) {
          return { column, cell, tool: "cell" };
        }
        return { column, cell };
      }
      set(follow);
    },
    setFilters(filters) {
      function replace(state: Workspace): Update {
        return { ...redrawn(state), filters };
      }
      set(replace);
    },
    setSort(sort) {
      set({ sort });
    },
    openRibbon(ribbon) {
      set({ ribbon, ribbonOpen: true });
    },
    toggleRibbon() {
      set(flipRibbon);
    },
    toggleBottom() {
      set(flipBottom);
    },
    showFile(fileOpen) {
      set({ fileOpen });
    },
    askSheets(workbook) {
      set({ workbook });
    },
    chooseTool(tool) {
      function choices(sheet: Sheet): Partial<Sheet> {
        return using(sheet, tool);
      }
      function use(state: Workspace): Update {
        if (state.kind === "plot" && !PLOT_TOOLS.includes(tool)) {
          return goToData(state, choices);
        }
        return choices(state);
      }
      set(use);
    },
    choosePlot(kind) {
      function plot(state: Workspace): Update {
        const { chart } = state;
        if (chart.kind === kind) {
          return using(state, "chart");
        }
        const drawing = { ...using(state, "chart"), ...redrawn(state) };
        return { ...drawing, chart: { ...chart, kind } };
      }
      set(plot);
    },
    chooseMethod(method) {
      set({ method, bottomOpen: true });
    },
    chooseTest(changes) {
      function merge({ test }: Workspace): Update {
        return { test: { ...test, ...changes }, bottomOpen: true };
      }
      set(merge);
    },
    openPair(x, y) {
      function plot(state: Workspace): Update {
        const chart = { ...state.chart, kind: "scatter" as const, x, y };
        const drawing = { ...using(state, "chart"), ...redrawn(state) };
        return { ...drawing, chart, ribbon: "plot" };
      }
      set(plot);
    },
    choose(changes) {
      function merge(state: Workspace): Update {
        const chart = { ...state.chart, ...changes };
        return { ...redrawn(state), chart, bottomOpen: true };
      }
      set(merge);
    },
    openChart({ chart_id, dataset_id, parameters }) {
      function show(state: Workspace): Update {
        const opened = savedPlotSheet(state, chart_id);
        if (opened !== undefined) {
          return goTo(state, opened);
        }
        const chart = toChoices(parameters.chart);
        const { filters } = parameters;
        const saved = { datasetId: dataset_id, savedChart: chart_id };
        return addPlot(state, { ...saved, chart, filters });
      }
      set(show);
    },
    forgetChart(chartId) {
      function forget(state: Workspace): Update {
        return forgetPlot(state, chartId);
      }
      set(forget);
    },
    forgetData(datasetId) {
      function isOther(other: string): boolean {
        return other !== datasetId;
      }
      function forget(state: Workspace): Update {
        return keepData(state, openData(state).filter(isOther));
      }
      set(forget);
    },
    movePlotOut(spec) {
      function move(state: Workspace): Update {
        return moveOut(state, spec);
      }
      set(move);
    },
    movePlotDown(spec) {
      function move(state: Workspace): Update {
        return moveDown(state, spec);
      }
      set(move);
    },
    setPick(pick) {
      function keep({ chart }: Workspace): Update {
        if (pick === null) {
          return { pick };
        }
        return { pick, chart: pinned(chart, pick.drawn.spec) };
      }
      set(keep);
    },
    showRows() {
      function show(state: Workspace): Update {
        const { pick } = state;
        if (pick === null) {
          return {};
        }
        function chosen(): Partial<Sheet> {
          return { pick: { ...pick, kept: true } as Pick };
        }
        return goToData(state, chosen);
      }
      set(show);
    },
    report(problem) {
      set({ problem });
    },
    announce(notice) {
      set({ notice });
    },
  };
}

export const useWorkspace = create<Workspace>()(build);

function remember(state: Workspace): void {
  if (state.restored) {
    writeSheets(state);
  }
}

export function followSheets(): () => void {
  return useWorkspace.subscribe(remember);
}

export function isSameWork(before: Workspace, now: Workspace): boolean {
  const { ribbon, ribbonOpen, bottomOpen, fileOpen, workbook } = now;
  const { problem, notice } = now;
  const shown = { ribbon, ribbonOpen, bottomOpen, fileOpen, workbook };
  const layout = { ...shown, problem, notice };
  return !CLEANING.includes(now.tool) && shallow({ ...before, ...layout }, now);
}

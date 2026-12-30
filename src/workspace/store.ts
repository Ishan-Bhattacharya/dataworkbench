import { create, type StoreApi } from "zustand";

import {
  DEFAULT_CHOICES,
  pinned,
  toChoices,
  type ChartChoices,
} from "../chart/choices";
import type {
  ChartData,
  ChartSpec,
  Filter,
  Mark,
  Method,
  SavedChart,
  SortKey,
  Target,
} from "../engine/contracts";

export type Panel = "profile" | "fill" | "duplicates" | "type";
export type Inspected = "column" | "dataset";
export type Area = "chart" | "correlation";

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
}

interface Workspace {
  datasetId: string | null;
  column: string | null;
  filters: Filter[];
  sort: SortKey[];
  panel: Panel;
  inspecting: Inspected;
  area: Area;
  method: Method;
  filtering: boolean;
  charting: boolean;
  exporting: boolean;
  chart: ChartChoices;
  savedChart: string | null;
  pick: Pick | null;
  problem: string | null;
  notice: string | null;
  open: (datasetId: string) => void;
  selectColumn: (column: string) => void;
  setFilters: (filters: Filter[]) => void;
  setSort: (sort: SortKey[]) => void;
  show: (panel: Panel) => void;
  inspect: (inspecting: Inspected) => void;
  showArea: (area: Area) => void;
  chooseMethod: (method: Method) => void;
  openPair: (x: string, y: string) => void;
  toggleFiltering: () => void;
  toggleCharting: () => void;
  toggleExporting: () => void;
  choose: (changes: Partial<ChartChoices>) => void;
  openChart: (saved: SavedChart) => void;
  nameChart: (chartId: string | null) => void;
  setPick: (pick: Pick | null) => void;
  report: (problem: string | null) => void;
  announce: (notice: string | null) => void;
}

export const EMPTY = {
  datasetId: null,
  column: null,
  filters: [],
  sort: [],
  panel: "profile",
  inspecting: "column",
  area: "chart",
  method: "pearson",
  filtering: false,
  charting: false,
  exporting: false,
  chart: DEFAULT_CHOICES,
  savedChart: null,
  pick: null,
  problem: null,
  notice: null,
} satisfies Partial<Workspace>;

function build(set: StoreApi<Workspace>["setState"]): Workspace {
  function flip({ filtering }: Workspace): Partial<Workspace> {
    return { filtering: !filtering };
  }
  function flipChart({ charting }: Workspace): Partial<Workspace> {
    return { charting: !charting, pick: null };
  }
  function flipExport({ exporting }: Workspace): Partial<Workspace> {
    return { exporting: !exporting };
  }
  return {
    ...EMPTY,
    open(datasetId) {
      set({ ...EMPTY, datasetId });
    },
    selectColumn(column) {
      set({ column, inspecting: "column" });
    },
    setFilters(filters) {
      set({ filters, pick: null, savedChart: null });
    },
    setSort(sort) {
      set({ sort });
    },
    show(panel) {
      set({ panel });
    },
    inspect(inspecting) {
      set({ inspecting });
    },
    showArea(area) {
      set({ area });
    },
    chooseMethod(method) {
      set({ method });
    },
    openPair(x, y) {
      function plot({ chart }: Workspace): Partial<Workspace> {
        const pair = { ...chart, kind: "scatter" as const, x, y };
        return { chart: pair, area: "chart", pick: null, savedChart: null };
      }
      set(plot);
    },
    toggleFiltering() {
      set(flip);
    },
    toggleCharting() {
      set(flipChart);
    },
    toggleExporting() {
      set(flipExport);
    },
    choose(changes) {
      function merge({ chart }: Workspace): Partial<Workspace> {
        return { chart: { ...chart, ...changes }, pick: null, savedChart: null };
      }
      set(merge);
    },
    openChart({ chart_id, parameters }) {
      const { chart, filters } = parameters;
      set({ chart: toChoices(chart), filters, savedChart: chart_id, pick: null });
    },
    nameChart(savedChart) {
      set({ savedChart });
    },
    setPick(pick) {
      function keep({ chart }: Workspace): Partial<Workspace> {
        if (pick === null) {
          return { pick };
        }
        return { pick, chart: pinned(chart, pick.drawn.spec) };
      }
      set(keep);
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

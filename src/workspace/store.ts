import { create, type StoreApi } from "zustand";

import type { Filter, SortKey } from "../engine/contracts";

export type Panel = "profile" | "fill" | "duplicates" | "type";

interface Workspace {
  datasetId: string | null;
  column: string | null;
  filters: Filter[];
  sort: SortKey[];
  panel: Panel;
  filtering: boolean;
  problem: string | null;
  open: (datasetId: string) => void;
  selectColumn: (column: string) => void;
  setFilters: (filters: Filter[]) => void;
  setSort: (sort: SortKey[]) => void;
  show: (panel: Panel) => void;
  toggleFiltering: () => void;
  report: (problem: string | null) => void;
}

export const EMPTY = {
  datasetId: null,
  column: null,
  filters: [],
  sort: [],
  panel: "profile",
  filtering: false,
  problem: null,
} satisfies Partial<Workspace>;

function build(set: StoreApi<Workspace>["setState"]): Workspace {
  function flip({ filtering }: Workspace): Partial<Workspace> {
    return { filtering: !filtering };
  }
  return {
    ...EMPTY,
    open(datasetId) {
      set({ ...EMPTY, datasetId });
    },
    selectColumn(column) {
      set({ column });
    },
    setFilters(filters) {
      set({ filters });
    },
    setSort(sort) {
      set({ sort });
    },
    show(panel) {
      set({ panel });
    },
    toggleFiltering() {
      set(flip);
    },
    report(problem) {
      set({ problem });
    },
  };
}

export const useWorkspace = create<Workspace>()(build);

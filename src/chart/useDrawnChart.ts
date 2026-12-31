import { hashKey } from "@tanstack/react-query";

import type { ChartSpec } from "../engine/contracts";
import { useChart, type Shown } from "../engine/queries";
import type { DrawnChart } from "../workspace/sheets";
import { useWorkspace } from "../workspace/store";
import { toSpec } from "./choices";

export interface CurrentChart {
  spec: ChartSpec | null;
  drawn: DrawnChart | undefined;
  error: Error | null;
  stale: boolean;
}

export function isSameDrawing(one: DrawnChart, other: DrawnChart): boolean {
  function inputs({ target, spec, filters }: DrawnChart): string {
    return hashKey([target, spec, filters]);
  }
  return one === other || inputs(one) === inputs(other);
}

export function useDrawnChart({ view, columns }: Shown): CurrentChart {
  const { chart, column } = useWorkspace();
  const spec = toSpec(chart, columns, column);
  const found = useChart(view.target, spec, view.filters);
  if (spec === null) {
    return { spec, drawn: undefined, error: null, stale: false };
  }
  const { data, error, isPlaceholderData } = found;
  return { spec, drawn: data, error, stale: isPlaceholderData };
}

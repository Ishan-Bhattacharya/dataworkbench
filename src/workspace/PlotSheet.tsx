import type { ReactElement } from "react";

import { ChartResult } from "../chart/ChartResult";
import type { DatasetSummary } from "../engine/contracts";
import { useAnyPage } from "../engine/queries";
import { FilterChips } from "../grid/FilterBar";
import { Unfinished } from "../Outcome";
import { useView } from "./view";

export function PlotSheet({ dataset }: { dataset: DatasetSummary }): ReactElement {
  const view = useView(dataset);
  const { data, error, refetch } = useAnyPage(view);
  let content = <Unfinished error={error} retry={refetch} />;
  if (data !== undefined) {
    content = <ChartResult view={view} columns={data.columns} />;
  }
  return (
    <div className="flex h-full flex-col">
      <FilterChips />
      <div className="min-h-0 flex-1 bg-panel p-3">{content}</div>
    </div>
  );
}

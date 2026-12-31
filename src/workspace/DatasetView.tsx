import type { ReactElement } from "react";

import type { DatasetSummary } from "../engine/contracts";
import { DataGrid } from "../grid/DataGrid";
import { FilterChips } from "../grid/FilterBar";
import { useView } from "./view";

export function DatasetView({ dataset }: { dataset: DatasetSummary }): ReactElement {
  const view = useView(dataset);
  return (
    <div className="flex h-full flex-col">
      <FilterChips />
      <div className="min-h-0 flex-1">
        <DataGrid view={view} />
      </div>
    </div>
  );
}

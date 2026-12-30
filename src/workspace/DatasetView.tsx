import type { ReactElement } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";

import type { DatasetSummary } from "../engine/contracts";
import { useFirstPage, type View } from "../engine/queries";
import { DataGrid } from "../grid/DataGrid";
import { FilterChips, FilterForm } from "../grid/FilterBar";
import { ChangePanel } from "../inspector/ChangePanel";
import { ColumnProfile } from "../inspector/ColumnProfile";
import { useWorkspace } from "./store";

function Inspector({ view }: { view: View }): ReactElement {
  const { panel, column } = useWorkspace();
  const { data } = useFirstPage(view);
  if (panel !== "profile" && data !== undefined) {
    const key = `${panel} ${String(view.target.version)}`;
    return (
      <ChangePanel
        key={key}
        panel={panel}
        target={view.target}
        columns={data.columns}
      />
    );
  }
  if (column === null) {
    return <p className="p-4 text-muted">Select a column to see its profile.</p>;
  }
  return <ColumnProfile view={view} column={column} />;
}

export function DatasetView({ dataset }: { dataset: DatasetSummary }): ReactElement {
  const { filters, sort, filtering } = useWorkspace();
  const view: View = {
    target: { datasetId: dataset.dataset_id, version: dataset.current_version },
    filters,
    sort,
  };
  const { data } = useFirstPage(view);
  let form: ReactElement | null = null;
  if (filtering && data !== undefined) {
    form = <FilterForm columns={data.columns} />;
  }
  return (
    <Group orientation="horizontal" className="h-full">
      <Panel minSize="40">
        <div className="flex h-full flex-col">
          {form}
          <FilterChips />
          <div className="min-h-0 flex-1">
            <DataGrid view={view} />
          </div>
        </div>
      </Panel>
      <Separator className="w-px bg-line" />
      <Panel defaultSize="26" minSize="18">
        <aside aria-label="Inspector" className="h-full bg-panel">
          <Inspector view={view} />
        </aside>
      </Panel>
    </Group>
  );
}

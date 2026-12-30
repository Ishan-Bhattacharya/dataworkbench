import type { ReactElement } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";

import { ChartPanel } from "../chart/ChartPanel";
import type { DatasetSummary } from "../engine/contracts";
import { useFirstPage, type View } from "../engine/queries";
import { DataGrid } from "../grid/DataGrid";
import { FilterChips, FilterForm } from "../grid/FilterBar";
import { ChangePanel } from "../inspector/ChangePanel";
import { ColumnProfile } from "../inspector/ColumnProfile";
import { ExportForm } from "./ExportForm";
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
  const { filters, sort, filtering, charting, exporting } = useWorkspace();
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
  let exportForm: ReactElement | null = null;
  if (exporting) {
    exportForm = <ExportForm dataset={dataset} view={view} />;
  }
  let chart: ReactElement | null = null;
  if (charting && data !== undefined) {
    chart = (
      <>
        <Separator className="h-px bg-line" />
        <Panel id="chart" defaultSize="50" minSize="25">
          <ChartPanel view={view} columns={data.columns} />
        </Panel>
      </>
    );
  }
  return (
    <Group orientation="horizontal" className="h-full">
      <Panel minSize="40">
        <Group orientation="vertical" className="h-full">
          <Panel id="grid" minSize="25">
            <div className="flex h-full flex-col">
              {exportForm}
              {form}
              <FilterChips />
              <div className="min-h-0 flex-1">
                <DataGrid view={view} />
              </div>
            </div>
          </Panel>
          {chart}
        </Group>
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

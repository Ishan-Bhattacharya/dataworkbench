import type { ReactElement } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";

import { ChartPanel } from "../chart/ChartPanel";
import { CorrelationPanel } from "../chart/CorrelationPanel";
import type { ColumnInfo, DatasetSummary } from "../engine/contracts";
import { useFirstPage, type View } from "../engine/queries";
import { DataGrid } from "../grid/DataGrid";
import { FilterChips, FilterForm } from "../grid/FilterBar";
import { ChangePanel } from "../inspector/ChangePanel";
import { ColumnProfile } from "../inspector/ColumnProfile";
import { DatasetProfile } from "../inspector/DatasetProfile";
import { Tabs } from "../Tabs";
import { TestPanel } from "../inference/TestPanel";
import { ExportForm } from "./ExportForm";
import { useWorkspace, type Area, type Inspected } from "./store";

const INSPECTED: { value: Inspected; label: string }[] = [
  { value: "column", label: "Column" },
  { value: "dataset", label: "Dataset" },
];
const AREAS: { value: Area; label: string }[] = [
  { value: "chart", label: "Chart" },
  { value: "correlation", label: "Correlation" },
  { value: "tests", label: "Tests" },
];

function Profiles({ view }: { view: View }): ReactElement {
  const { column, inspecting, inspect } = useWorkspace();
  let content = <p className="p-4 text-muted">Select a column to see its profile.</p>;
  if (column !== null) {
    content = <ColumnProfile view={view} column={column} />;
  }
  if (inspecting === "dataset") {
    content = <DatasetProfile view={view} />;
  }
  return (
    <Tabs label="Profile" tabs={INSPECTED} selected={inspecting} onSelect={inspect}>
      {content}
    </Tabs>
  );
}

function Analysis({
  view,
  columns,
}: {
  view: View;
  columns: ColumnInfo[];
}): ReactElement {
  const { area, showArea } = useWorkspace();
  let content = <ChartPanel view={view} columns={columns} />;
  if (area === "correlation") {
    content = <CorrelationPanel view={view} />;
  }
  if (area === "tests") {
    content = <TestPanel view={view} columns={columns} />;
  }
  return (
    <Tabs label="Analysis" tabs={AREAS} selected={area} onSelect={showArea}>
      {content}
    </Tabs>
  );
}

function Inspector({ view }: { view: View }): ReactElement {
  const { panel } = useWorkspace();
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
  return <Profiles view={view} />;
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
          <Analysis view={view} columns={data.columns} />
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

import type { ReactElement, ReactNode } from "react";

import { firstOf, toSpec } from "../chart/choices";
import { ChartSettings } from "../chart/ChartSettings";
import { CorrelationSettings } from "../chart/CorrelationPanel";
import { SavePlot } from "../chart/SavePlot";
import type { ColumnInfo, DatasetSummary } from "../engine/contracts";
import { useAnyPage, type Shown, type View } from "../engine/queries";
import { named, SelectField, type Choice } from "../fields";
import { FilterForm } from "../grid/FilterBar";
import { TestSettings } from "../inference/TestPanel";
import { CellProfile } from "../inspector/CellProfile";
import { ChangePanel } from "../inspector/ChangePanel";
import { ColumnProfile } from "../inspector/ColumnProfile";
import { DatasetProfile } from "../inspector/DatasetProfile";
import { Unfinished } from "../Outcome";
import { SaveAsForm } from "./SaveAsForm";
import type { Tool } from "./sheets";
import { SortForm } from "./SortForm";
import { useWorkspace } from "./store";
import { useDraft } from "./useDraft";
import { useView } from "./view";

function Section({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}): ReactElement {
  return (
    <div className="h-full space-y-4 overflow-y-auto p-4">
      <h2 className="text-base font-semibold">{title}</h2>
      {children}
    </div>
  );
}

function toChoice({ name }: ColumnInfo): Choice {
  return named(name);
}

function PlotColumn({ view, columns }: Shown): ReactElement | null {
  const { column, chart } = useWorkspace();
  const [chosen, setChosen] = useDraft("column", "");
  const drawn = toSpec(chart, columns, column)?.x ?? null;
  const name = firstOf([chosen, column, drawn], columns);
  if (name === undefined) {
    return null;
  }
  const choices = columns.map(toChoice);
  return (
    <div className="flex h-full flex-col">
      <div className="px-4 pt-4">
        <SelectField
          label="Column"
          value={name}
          onChange={setChosen}
          choices={choices}
        />
      </div>
      <div className="min-h-0 flex-1">
        <ColumnProfile view={view} column={name} />
      </div>
    </div>
  );
}

function Column({ view }: { view: View }): ReactElement {
  const { kind, column } = useWorkspace();
  const { data, error, refetch } = useAnyPage(view);
  if (kind === "plot" && data === undefined) {
    return <Unfinished error={error} retry={refetch} />;
  }
  if (kind === "plot" && data !== undefined) {
    return <PlotColumn view={view} columns={data.columns} />;
  }
  if (column === null) {
    return <p className="p-4 text-muted">Select a column to see its profile.</p>;
  }
  return <ColumnProfile view={view} column={column} />;
}

function Settings({
  tool,
  shown,
}: {
  tool: Exclude<Tool, "cell" | "column" | "dataset" | "saveAs">;
  shown: Shown;
}): ReactElement {
  const { view, columns } = shown;
  switch (tool) {
    case "filter":
      return (
        <Section title="Filter">
          <FilterForm columns={columns} />
        </Section>
      );
    case "sort":
      return (
        <Section title="Sort">
          <SortForm columns={columns} />
        </Section>
      );
    case "correlation":
      return (
        <Section title="Correlation">
          <CorrelationSettings />
        </Section>
      );
    case "tests":
      return (
        <Section title="Tests">
          <TestSettings {...shown} />
        </Section>
      );
    case "chart":
      return (
        <Section title="Plot">
          <ChartSettings {...shown} />
        </Section>
      );
    case "savePlot":
      return (
        <Section title="Save plot">
          <SavePlot {...shown} />
        </Section>
      );
    default: {
      const key = `${tool} ${String(view.target.version)}`;
      return (
        <ChangePanel key={key} tool={tool} target={view.target} columns={columns} />
      );
    }
  }
}

export function Inspector({ dataset }: { dataset: DatasetSummary }): ReactElement {
  const { tool } = useWorkspace();
  const view = useView(dataset);
  const { data, error, refetch } = useAnyPage(view);
  if (tool === "cell") {
    return <CellProfile view={view} />;
  }
  if (tool === "column") {
    return <Column view={view} />;
  }
  if (tool === "dataset") {
    return (
      <Section title="Dataset">
        <DatasetProfile view={view} />
      </Section>
    );
  }
  if (tool === "saveAs") {
    return (
      <Section title="Save as data">
        <SaveAsForm dataset={dataset} view={view} />
      </Section>
    );
  }
  if (data === undefined) {
    return <Unfinished error={error} retry={refetch} />;
  }
  const shown = { view, columns: data.columns };
  return <Settings tool={tool} shown={shown} />;
}

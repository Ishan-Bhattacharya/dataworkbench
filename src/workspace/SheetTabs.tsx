import { ChartColumn, Table2, X, type LucideIcon } from "lucide-react";
import { useEffect, useRef, type ReactElement } from "react";

import { toSpec } from "../chart/choices";
import type { DatasetSummary, SavedChart } from "../engine/contracts";
import { useAnyPage, useSavedCharts } from "../engine/queries";
import { sheetOf, type Sheet } from "./sheets";
import { useWorkspace } from "./store";
import { useFlapDrag } from "./useFlapDrag";

interface Content {
  id: string;
  content: Sheet;
  dataset: DatasetSummary | undefined;
}

const KINDS = { bar: "Bar", line: "Line", scatter: "Scatter", histogram: "Histogram" };

function useDrawnColumn(
  { chart, column }: Sheet,
  dataset: DatasetSummary | undefined,
): string {
  const target = {
    datasetId: dataset?.dataset_id ?? "",
    version: dataset?.current_version ?? 1,
  };
  const { data } = useAnyPage({ target, filters: [], sort: [] });
  return toSpec(chart, data?.columns ?? [], column)?.x ?? chart.x ?? "unsaved";
}

function PlotFlap({ id, content, dataset }: Content): ReactElement {
  const { data: plots = [] } = useSavedCharts();
  const column = useDrawnColumn(content, dataset);
  function isShown({ chart_id }: SavedChart): boolean {
    return chart_id === content.savedChart;
  }
  const unsaved = `${KINDS[content.chart.kind]}: ${column}`;
  const name = plots.find(isShown)?.name ?? unsaved;
  const title = `${name} (${dataset?.name ?? ""})`;
  return <Flap id={id} name={name} title={title} Icon={ChartColumn} />;
}

function Flap({
  id,
  name,
  title,
  Icon,
}: {
  id: string;
  name: string;
  title: string;
  Icon: LucideIcon;
}): ReactElement {
  const { sheet, openSheet, close } = useWorkspace();
  const place = useRef<HTMLDivElement>(null);
  const active = id === sheet;
  function reveal(): void {
    if (active) {
      place.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }
  useEffect(reveal, [active]);
  function open(): void {
    openSheet(id);
  }
  function remove(): void {
    close(id);
  }
  let style = "flex max-w-56 shrink-0 items-center rounded-t-md border border-b-0";
  if (active) {
    style += " border-line bg-raised";
  } else {
    style += " border-transparent text-muted hover:text-ink";
  }
  return (
    <div ref={place} role="presentation" data-sheet={id} className={style}>
      <button
        type="button"
        role="tab"
        className="flex min-w-0 items-center gap-1.5 py-1 pl-2.5"
        aria-selected={active}
        title={title}
        onClick={open}
      >
        <Icon size={13} className="shrink-0" />
        <span className="truncate">{name}</span>
      </button>
      <button
        type="button"
        className="m-1 rounded-sm p-0.5 hover:bg-line"
        aria-label={`Close ${name}`}
        onClick={remove}
      >
        <X size={13} />
      </button>
    </div>
  );
}

export function SheetTabs({
  datasets,
}: {
  datasets: DatasetSummary[];
}): ReactElement | null {
  const state = useWorkspace();
  const drag = useFlapDrag();
  if (state.sheets.length === 0) {
    return null;
  }
  function toFlap(id: string): ReactElement | null {
    const content = sheetOf(state, id);
    if (content === undefined) {
      return null;
    }
    function isSource({ dataset_id }: DatasetSummary): boolean {
      return dataset_id === content?.datasetId;
    }
    const dataset = datasets.find(isSource);
    if (content.kind === "plot") {
      return <PlotFlap key={id} id={id} content={content} dataset={dataset} />;
    }
    const name = dataset?.name ?? "";
    return <Flap key={id} id={id} name={name} title={name} Icon={Table2} />;
  }
  return (
    <div
      role="tablist"
      aria-label="Sheets"
      className="flex shrink-0 overflow-x-auto border-b border-line bg-panel pt-1"
      {...drag}
    >
      {state.sheets.map(toFlap)}
    </div>
  );
}

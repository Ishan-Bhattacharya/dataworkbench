import { ChartColumn, Ellipsis, Table2, type LucideIcon } from "lucide-react";
import {
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
  type ReactElement,
} from "react";

import { describeError } from "../engine/client";
import type { DatasetSummary, SavedChart } from "../engine/contracts";
import {
  useDeleteChart,
  useDeleteData,
  useRenameChart,
  useRenameData,
  useSavedCharts,
} from "../engine/queries";
import { plural } from "../format";
import { ConfirmDelete } from "./ConfirmDelete";
import { Menu, type Action, type Place } from "./Menu";
import { NameField, type Rename } from "./NameField";
import { useWorkspace } from "./store";

function Item({
  name,
  detail,
  Icon,
  active,
  open,
  actions,
  removal,
  rename,
}: {
  name: string;
  detail: string;
  Icon: LucideIcon;
  active: boolean;
  open: () => void;
  actions: Action[];
  removal: Action[];
  rename: Rename;
}): ReactElement {
  const [renaming, setRenaming] = useState(false);
  const [place, setPlace] = useState<Place | null>(null);
  const opener = useRef<HTMLButtonElement>(null);
  function openBelow(event: MouseEvent<HTMLButtonElement>): void {
    const { left, bottom } = event.currentTarget.getBoundingClientRect();
    setPlace({ x: left, y: bottom });
  }
  function openHere(event: MouseEvent): void {
    event.preventDefault();
    setPlace({ x: event.clientX, y: event.clientY });
  }
  function close(): void {
    setPlace(null);
    opener.current?.focus();
  }
  function startRenaming(): void {
    setRenaming(true);
  }
  function stopRenaming(): void {
    setRenaming(false);
  }
  function press(event: KeyboardEvent): void {
    if (event.key === "F2") {
      startRenaming();
    }
  }
  const label = `Actions for ${name}`;
  const groups = [[...actions, { label: "Rename", run: startRenaming }], removal];
  let menu: ReactElement | null = null;
  if (place !== null) {
    menu = <Menu label={label} groups={groups} place={place} close={close} />;
  }
  let style = "flex items-center rounded-md";
  if (active) {
    style += " bg-accent/30";
  } else {
    style += " hover:bg-raised";
  }
  const isOpen = place !== null;
  if (renaming) {
    return (
      <li>
        <NameField name={name} rename={rename} close={stopRenaming} />
      </li>
    );
  }
  return (
    <li>
      <div className={style} onContextMenu={openHere}>
        <button
          type="button"
          className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left"
          aria-current={active}
          title={name}
          onClick={open}
          onKeyDown={press}
        >
          <Icon size={15} className="shrink-0 text-muted" />
          <span className="min-w-0 flex-1">
            <span className="block truncate">{name}</span>
            <span className="block truncate text-xs text-muted">{detail}</span>
          </span>
        </button>
        <button
          ref={opener}
          type="button"
          className="rounded-md p-1.5 text-muted hover:text-ink"
          aria-label={label}
          aria-haspopup="menu"
          aria-expanded={isOpen}
          onClick={openBelow}
        >
          <Ellipsis size={15} />
        </button>
      </div>
      {menu}
    </li>
  );
}

const LOST =
  "Its saved plots and undo history are deleted too, and any work running on it stops. This cannot be undone. Copies you saved and the files on your computer are kept.";

function DataItem({ dataset }: { dataset: DatasetSummary }): ReactElement {
  const state = useWorkspace();
  const { dataset_id: id, name, row_count } = dataset;
  const active = state.kind === "data" && state.datasetId === id;
  function open(): void {
    state.open(id);
  }
  function exportData(): void {
    open();
    state.showFile(true);
  }
  function saveCopy(): void {
    open();
    state.chooseTool("saveAs");
  }
  const target = { datasetId: id, version: dataset.current_version };
  const rename = useRenameData(target);
  const { mutate } = useDeleteData(target);
  const [asking, setAsking] = useState(false);
  function ask(): void {
    setAsking(true);
  }
  function stopAsking(): void {
    setAsking(false);
  }
  function remove(): void {
    mutate();
  }
  function transform(): void {
    open();
    state.openRibbon("transform");
  }
  const actions = [
    { label: "Open", run: open },
    { label: "Export", run: exportData },
    { label: "Save a copy", run: saveCopy },
    { label: "Transform", run: transform },
  ];
  const removal = [{ label: "Delete…", run: ask }];
  const detail = plural(row_count, "row");
  let question: ReactElement | null = null;
  if (asking) {
    question = (
      <ConfirmDelete name={name} detail={LOST} remove={remove} close={stopAsking} />
    );
  }
  return (
    <>
      <Item
        name={name}
        detail={detail}
        Icon={Table2}
        active={active}
        open={open}
        actions={actions}
        removal={removal}
        rename={rename}
      />
      {question}
    </>
  );
}

function PlotItem({
  saved,
  dataset,
}: {
  saved: SavedChart;
  dataset: DatasetSummary;
}): ReactElement {
  const state = useWorkspace();
  const target = {
    datasetId: dataset.dataset_id,
    version: dataset.current_version,
  };
  const rename = useRenameChart(target, saved.chart_id);
  const { mutate } = useDeleteChart(target);
  const active = state.kind === "plot" && state.savedChart === saved.chart_id;
  function open(): void {
    state.openChart(saved);
  }
  function exportPlot(): void {
    open();
    state.showFile(true);
  }
  function saveCopy(): void {
    open();
    state.chooseTool("savePlot");
  }
  function edit(): void {
    open();
    state.chooseTool("chart");
  }
  function remove(): void {
    mutate(saved.chart_id);
  }
  const actions = [
    { label: "Open", run: open },
    { label: "Export", run: exportPlot },
    { label: "Save a copy", run: saveCopy },
    { label: "Edit", run: edit },
  ];
  const removal = [{ label: "Delete", run: remove }];
  return (
    <Item
      name={saved.name}
      detail={dataset.name}
      Icon={ChartColumn}
      active={active}
      open={open}
      actions={actions}
      removal={removal}
      rename={rename}
    />
  );
}

function toDataItem(dataset: DatasetSummary): ReactElement {
  return <DataItem key={dataset.dataset_id} dataset={dataset} />;
}

export function Sidebar({ datasets }: { datasets: DatasetSummary[] }): ReactElement {
  const { data, error, refetch } = useSavedCharts();
  const plots = data ?? [];
  function retry(): void {
    void refetch();
  }
  function toPlotItem(saved: SavedChart): ReactElement | null {
    function isSource({ dataset_id }: DatasetSummary): boolean {
      return dataset_id === saved.dataset_id;
    }
    const dataset = datasets.find(isSource);
    if (dataset === undefined) {
      return null;
    }
    return <PlotItem key={saved.chart_id} saved={saved} dataset={dataset} />;
  }
  let failure: ReactElement | null = null;
  if (error !== null) {
    failure = (
      <div className="space-y-2 px-2">
        <p role="alert" className="text-danger select-text">
          {describeError(error)}
        </p>
        <button type="button" className="button" onClick={retry}>
          Try again
        </button>
      </div>
    );
  }
  return (
    <nav aria-label="Saved items" className="h-full overflow-y-auto bg-panel p-3">
      <section aria-label="Data">
        <ul>{datasets.map(toDataItem)}</ul>
      </section>
      <section aria-label="Plots">
        <ul>{plots.map(toPlotItem)}</ul>
        {failure}
      </section>
    </nav>
  );
}

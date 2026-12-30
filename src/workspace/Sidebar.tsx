import { Table2 } from "lucide-react";
import type { ReactElement } from "react";

import type { DatasetSummary } from "../engine/contracts";
import { useWorkspace } from "./store";

function DatasetItem({ dataset }: { dataset: DatasetSummary }): ReactElement {
  const { datasetId, open } = useWorkspace();
  const active = dataset.dataset_id === datasetId;
  function choose(): void {
    if (!active) {
      open(dataset.dataset_id);
    }
  }
  let style = "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left";
  if (active) {
    style += " bg-accent/30";
  } else {
    style += " hover:bg-raised";
  }
  return (
    <li>
      <button type="button" className={style} aria-current={active} onClick={choose}>
        <Table2 size={15} className="shrink-0 text-muted" />
        <span className="min-w-0 flex-1 truncate" title={dataset.name}>
          {dataset.name}
        </span>
        <span className="text-xs text-muted tabular-nums">
          {dataset.row_count.toLocaleString("en-US")}
        </span>
      </button>
    </li>
  );
}

function toItem(dataset: DatasetSummary): ReactElement {
  return <DatasetItem key={dataset.dataset_id} dataset={dataset} />;
}

export function Sidebar({ datasets }: { datasets: DatasetSummary[] }): ReactElement {
  return (
    <nav aria-label="Datasets" className="h-full overflow-y-auto bg-panel p-3">
      <h2 className="heading px-2 pb-2">Datasets ({datasets.length})</h2>
      <ul>{datasets.map(toItem)}</ul>
    </nav>
  );
}

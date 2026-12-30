import { X } from "lucide-react";
import type { ReactElement } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";

import { describeError } from "./engine/client";
import type { DatasetSummary } from "./engine/contracts";
import { useDatasets } from "./engine/queries";
import { JobStrip } from "./jobs/JobStrip";
import { DatasetView } from "./workspace/DatasetView";
import { Sidebar } from "./workspace/Sidebar";
import { useWorkspace } from "./workspace/store";
import { Toolbar } from "./workspace/Toolbar";

function Notice({ title, detail }: { title: string; detail: string }): ReactElement {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-2 p-8 text-center">
      <h1 className="text-lg font-semibold">{title}</h1>
      <p className="max-w-lg text-muted select-text">{detail}</p>
    </div>
  );
}

function Banner({
  role,
  style,
  text,
  dismiss,
}: {
  role: "alert" | "status";
  style: string;
  text: string;
  dismiss: () => void;
}): ReactElement {
  return (
    <div role={role} className={`flex items-start gap-3 border-b px-3 py-2 ${style}`}>
      <p className="flex-1 select-text">{text}</p>
      <button type="button" aria-label="Dismiss" onClick={dismiss}>
        <X size={16} />
      </button>
    </div>
  );
}

function Banners(): ReactElement {
  const { problem, report, notice, announce } = useWorkspace();
  function dismissProblem(): void {
    report(null);
  }
  function dismissNotice(): void {
    announce(null);
  }
  let failure: ReactElement | null = null;
  if (problem !== null) {
    failure = (
      <Banner
        role="alert"
        style="border-danger/40 bg-danger/15"
        text={problem}
        dismiss={dismissProblem}
      />
    );
  }
  let success: ReactElement | null = null;
  if (notice !== null) {
    success = (
      <Banner
        role="status"
        style="border-line bg-raised"
        text={notice}
        dismiss={dismissNotice}
      />
    );
  }
  return (
    <>
      {failure}
      {success}
    </>
  );
}

function Workspace({ datasets }: { datasets: DatasetSummary[] }): ReactElement {
  const { datasetId } = useWorkspace();
  function isOpen(dataset: DatasetSummary): boolean {
    return dataset.dataset_id === datasetId;
  }
  const dataset = datasets.find(isOpen);
  let main = (
    <Notice
      title="Open a dataset"
      detail="Choose one on the left, or import a CSV, TSV or Parquet file. Your files stay on this computer."
    />
  );
  if (dataset !== undefined) {
    main = <DatasetView key={dataset.dataset_id} dataset={dataset} />;
  }
  return (
    <div className="flex h-full flex-col">
      <Toolbar dataset={dataset} />
      <Banners />
      <Group orientation="horizontal" className="min-h-0 flex-1">
        <Panel defaultSize="18" minSize="12">
          <Sidebar datasets={datasets} />
        </Panel>
        <Separator className="w-px bg-line" />
        <Panel minSize="50">
          <main className="h-full">{main}</main>
        </Panel>
      </Group>
      <JobStrip />
    </div>
  );
}

export function App(): ReactElement {
  const { data, error } = useDatasets();
  if (error !== null) {
    return <Notice title="The engine is not running" detail={describeError(error)} />;
  }
  if (data === undefined) {
    return <Notice title="Starting…" detail="Opening your workspace." />;
  }
  return <Workspace datasets={data} />;
}

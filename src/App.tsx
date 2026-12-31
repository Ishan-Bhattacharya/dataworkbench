import { X } from "lucide-react";
import type { ReactElement } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";

import { describeError } from "./engine/client";
import type { DatasetSummary } from "./engine/contracts";
import { useDatasets } from "./engine/queries";
import { JobStrip } from "./jobs/JobStrip";
import { BottomPanel } from "./workspace/BottomPanel";
import { DatasetView } from "./workspace/DatasetView";
import { Inspector } from "./workspace/Inspector";
import { PlotSheet } from "./workspace/PlotSheet";
import { Ribbon } from "./workspace/Ribbon";
import { SheetTabs } from "./workspace/SheetTabs";
import { Sidebar } from "./workspace/Sidebar";
import { useWorkspace } from "./workspace/store";
import { TabRow } from "./workspace/TabRow";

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
  const { kind, sheet, datasetId, ribbonOpen, bottomOpen } = useWorkspace();
  function isOpen(dataset: DatasetSummary): boolean {
    return dataset.dataset_id === datasetId;
  }
  const dataset = datasets.find(isOpen);
  let main = (
    <Notice
      title="Open a dataset"
      detail="Import a file from the File menu, or choose data on the left. Your files stay on this computer."
    />
  );
  let right: ReactElement | null = null;
  let bottom: ReactElement | null = null;
  if (dataset !== undefined) {
    main = <DatasetView key={sheet} dataset={dataset} />;
    right = (
      <>
        <Separator className="w-px bg-line" />
        <Panel id="right" defaultSize="22" minSize="15">
          <aside aria-label="Inspector" className="h-full bg-panel">
            <Inspector key={sheet} dataset={dataset} />
          </aside>
        </Panel>
      </>
    );
  }
  if (dataset !== undefined && kind === "plot") {
    main = <PlotSheet key={sheet} dataset={dataset} />;
  }
  if (dataset !== undefined && kind === "data" && bottomOpen) {
    bottom = (
      <>
        <Separator className="h-px bg-line" />
        <Panel id="bottom" defaultSize="35" minSize="15">
          <BottomPanel key={sheet} dataset={dataset} />
        </Panel>
      </>
    );
  }
  let ribbon: ReactElement | null = null;
  if (ribbonOpen) {
    ribbon = <Ribbon dataset={dataset} />;
  }
  return (
    <div className="flex h-full flex-col">
      <TabRow dataset={dataset} />
      {ribbon}
      <Banners />
      <Group orientation="vertical" className="min-h-0 flex-1">
        <Panel id="top" minSize="25">
          <Group orientation="horizontal" className="h-full">
            <Panel id="left" defaultSize="16" minSize="10">
              <Sidebar datasets={datasets} />
            </Panel>
            <Separator className="w-px bg-line" />
            <Panel id="middle" minSize="35">
              <div className="flex h-full flex-col">
                <SheetTabs datasets={datasets} />
                <main className="min-h-0 flex-1">{main}</main>
              </div>
            </Panel>
            {right}
          </Group>
        </Panel>
        {bottom}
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

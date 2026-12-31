import { X } from "lucide-react";
import type { ReactElement } from "react";
import { Group, Panel } from "react-resizable-panels";

import { Divider, GRAB_AREA } from "./Divider";
import { describeError } from "./engine/client";
import type { DatasetSummary } from "./engine/contracts";
import { useDatasets } from "./engine/queries";
import { JobStrip } from "./jobs/JobStrip";
import { layoutFor, NORMAL_SIZES, saveLayout } from "./panelSizes";
import { BottomPanel } from "./workspace/BottomPanel";
import { DatasetView } from "./workspace/DatasetView";
import { Inspector } from "./workspace/Inspector";
import { PlotSheet } from "./workspace/PlotSheet";
import { Ribbon } from "./workspace/Ribbon";
import { SheetChooser } from "./workspace/SheetChooser";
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
  let across = layoutFor("middle", ["left"]);
  let right: ReactElement | null = null;
  let bottom: ReactElement | null = null;
  if (dataset !== undefined) {
    main = <DatasetView key={sheet} dataset={dataset} />;
    across = layoutFor("middle", ["left", "right"]);
    right = (
      <>
        <Divider label="Resize right bar" side="right" />
        <Panel id="right" defaultSize={NORMAL_SIZES.right} minSize="15">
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
        <Divider label="Resize bottom panel" side="bottom" />
        <Panel id="bottom" defaultSize={NORMAL_SIZES.bottom} minSize="15">
          <BottomPanel key={sheet} dataset={dataset} />
        </Panel>
      </>
    );
  }
  const down = layoutFor("top", ["bottom"]);
  let ribbon: ReactElement | null = null;
  if (ribbonOpen) {
    ribbon = <Ribbon dataset={dataset} />;
  }
  return (
    <div className="flex h-full flex-col">
      <TabRow dataset={dataset} />
      {ribbon}
      <Banners />
      <SheetChooser />
      <Group
        orientation="vertical"
        className="min-h-0 flex-1"
        defaultLayout={down}
        onLayoutChanged={saveLayout}
        resizeTargetMinimumSize={GRAB_AREA}
      >
        <Panel id="top" minSize="25">
          <Group
            orientation="horizontal"
            className="h-full"
            defaultLayout={across}
            onLayoutChanged={saveLayout}
            resizeTargetMinimumSize={GRAB_AREA}
          >
            <Panel id="left" defaultSize={NORMAL_SIZES.left} minSize="10">
              <Sidebar datasets={datasets} />
            </Panel>
            <Divider label="Resize left bar" side="left" />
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

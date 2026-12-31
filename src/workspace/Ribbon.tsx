import type { ReactElement, ReactNode } from "react";

import type { DatasetSummary } from "../engine/contracts";
import { MovePlot } from "./MovePlot";
import { useWorkspace } from "./store";
import { RIBBONS, TABS, type RibbonTool, type ToolGroup } from "./tools";

function ToolButton({ item }: { item: RibbonTool }): ReactElement {
  const { tool, chart, chooseTool, choosePlot } = useWorkspace();
  const { label, Icon } = item;
  let active: boolean;
  if ("plot" in item) {
    active = tool === "chart" && chart.kind === item.plot;
  } else {
    active = tool === item.tool;
  }
  function choose(): void {
    if ("plot" in item) {
      choosePlot(item.plot);
      return;
    }
    chooseTool(item.tool);
  }
  return (
    <button type="button" className="button" aria-pressed={active} onClick={choose}>
      <Icon size={15} />
      {label}
    </button>
  );
}

function toButton(item: RibbonTool): ReactElement {
  return <ToolButton key={item.label} item={item} />;
}

function Group({
  name,
  children,
}: {
  name: string;
  children: ReactNode;
}): ReactElement {
  return (
    <div
      role="group"
      aria-label={name}
      className="space-y-1 border-r border-line px-3 text-center last:border-r-0"
    >
      <div className="flex gap-1.5">{children}</div>
      <p className="text-xs text-muted">{name}</p>
    </div>
  );
}

function toGroup({ name, tools }: ToolGroup): ReactElement {
  return (
    <Group key={name} name={name}>
      {tools.map(toButton)}
    </Group>
  );
}

export function Ribbon({
  dataset,
}: {
  dataset: DatasetSummary | undefined;
}): ReactElement {
  const { ribbon } = useWorkspace();
  function isOpen({ value }: (typeof TABS)[number]): boolean {
    return value === ribbon;
  }
  const label = TABS.find(isOpen)?.label;
  let content = <p className="px-3 text-muted">Open data to use these tools.</p>;
  if (dataset !== undefined) {
    let place: ReactElement | null = null;
    if (ribbon === "plot") {
      place = (
        <Group name="Place">
          <MovePlot dataset={dataset} />
        </Group>
      );
    }
    content = (
      <>
        {RIBBONS[ribbon].map(toGroup)}
        {place}
      </>
    );
  }
  return (
    <div
      role="tabpanel"
      aria-label={label}
      className="flex flex-wrap items-center gap-y-2 border-b border-line bg-panel py-2"
    >
      {content}
    </div>
  );
}

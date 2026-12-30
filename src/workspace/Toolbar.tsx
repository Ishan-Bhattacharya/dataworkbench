import {
  ChartColumn,
  Filter as FilterIcon,
  PaintBucket,
  Redo2,
  Rows3,
  Type,
  Undo2,
  type LucideIcon,
} from "lucide-react";
import type { ReactElement } from "react";

import type { DatasetSummary } from "../engine/contracts";
import { useRestore } from "../engine/queries";
import { ImportButton } from "./ImportButton";
import { useWorkspace, type Panel } from "./store";

const TOOLS: { panel: Panel; label: string; Icon: LucideIcon }[] = [
  { panel: "fill", label: "Fill blanks", Icon: PaintBucket },
  { panel: "duplicates", label: "Remove duplicates", Icon: Rows3 },
  { panel: "type", label: "Change type", Icon: Type },
];

function ToolButton({ panel, label, Icon }: (typeof TOOLS)[number]): ReactElement {
  const { panel: shown, show } = useWorkspace();
  const active = shown === panel;
  function toggle(): void {
    if (active) {
      show("profile");
      return;
    }
    show(panel);
  }
  return (
    <button type="button" className="button" aria-pressed={active} onClick={toggle}>
      <Icon size={15} />
      {label}
    </button>
  );
}

function toTool(tool: (typeof TOOLS)[number]): ReactElement {
  return <ToolButton key={tool.panel} {...tool} />;
}

function DatasetTools({ dataset }: { dataset: DatasetSummary }): ReactElement {
  const { filtering, toggleFiltering, charting, toggleCharting } = useWorkspace();
  const { mutate, isPending } = useRestore({
    datasetId: dataset.dataset_id,
    version: dataset.current_version,
  });
  const cannotUndo = isPending || !dataset.can_undo;
  const cannotRedo = isPending || !dataset.can_redo;
  function undo(): void {
    mutate("undo");
  }
  function redo(): void {
    mutate("redo");
  }
  return (
    <>
      <button
        type="button"
        className="button"
        aria-pressed={filtering}
        onClick={toggleFiltering}
      >
        <FilterIcon size={15} />
        Filter
      </button>
      {TOOLS.map(toTool)}
      <button
        type="button"
        className="button"
        aria-pressed={charting}
        onClick={toggleCharting}
      >
        <ChartColumn size={15} />
        Plot
      </button>
      <button
        type="button"
        className="button"
        aria-label="Undo"
        title="Undo"
        disabled={cannotUndo}
        onClick={undo}
      >
        <Undo2 size={15} />
      </button>
      <button
        type="button"
        className="button"
        aria-label="Redo"
        title="Redo"
        disabled={cannotRedo}
        onClick={redo}
      >
        <Redo2 size={15} />
      </button>
    </>
  );
}

export function Toolbar({
  dataset,
}: {
  dataset: DatasetSummary | undefined;
}): ReactElement {
  let tools: ReactElement | null = null;
  if (dataset !== undefined) {
    tools = <DatasetTools dataset={dataset} />;
  }
  return (
    <div
      role="toolbar"
      aria-label="Dataset"
      className="flex flex-wrap items-center gap-2 border-b border-line bg-panel px-3 py-2"
    >
      <ImportButton />
      {tools}
    </div>
  );
}

import {
  ChevronDown,
  ChevronUp,
  PanelBottomClose,
  PanelBottomOpen,
  Redo2,
  Undo2,
  type LucideIcon,
} from "lucide-react";
import type { ReactElement } from "react";

import type { DatasetSummary } from "../engine/contracts";
import { useRestore } from "../engine/queries";
import { FileMenu } from "./FileMenu";
import { useWorkspace } from "./store";
import { TABS } from "./tools";

function IconButton({
  label,
  Icon,
  disabled = false,
  onClick,
}: {
  label: string;
  Icon: LucideIcon;
  disabled?: boolean;
  onClick: () => void;
}): ReactElement {
  return (
    <button
      type="button"
      className="icon-button"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
    >
      <Icon size={16} strokeWidth={1.5} />
    </button>
  );
}

function History({ dataset }: { dataset: DatasetSummary }): ReactElement {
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
      <IconButton label="Undo" Icon={Undo2} disabled={cannotUndo} onClick={undo} />
      <IconButton label="Redo" Icon={Redo2} disabled={cannotRedo} onClick={redo} />
    </>
  );
}

function RibbonButton(): ReactElement {
  const { ribbonOpen, toggleRibbon } = useWorkspace();
  if (ribbonOpen) {
    return <IconButton label="Hide ribbon" Icon={ChevronUp} onClick={toggleRibbon} />;
  }
  return <IconButton label="Show ribbon" Icon={ChevronDown} onClick={toggleRibbon} />;
}

function BottomButton(): ReactElement {
  const { kind, bottomOpen, toggleBottom } = useWorkspace();
  let label = "Show bottom panel";
  let Icon = PanelBottomOpen;
  if (kind === "plot") {
    return <IconButton label={label} Icon={Icon} disabled onClick={toggleBottom} />;
  }
  if (bottomOpen) {
    label = "Hide bottom panel";
    Icon = PanelBottomClose;
  }
  return <IconButton label={label} Icon={Icon} onClick={toggleBottom} />;
}

function Tab({ value, label }: (typeof TABS)[number]): ReactElement {
  const { ribbon, openRibbon } = useWorkspace();
  const active = value === ribbon;
  function open(): void {
    openRibbon(value);
  }
  return (
    <button
      type="button"
      role="tab"
      className="tab"
      aria-selected={active}
      onClick={open}
    >
      {label}
    </button>
  );
}

function toTab(tab: (typeof TABS)[number]): ReactElement {
  return <Tab key={tab.value} {...tab} />;
}

export function TabRow({
  dataset,
}: {
  dataset: DatasetSummary | undefined;
}): ReactElement {
  let history: ReactElement | null = null;
  let bottom: ReactElement | null = null;
  if (dataset !== undefined) {
    history = <History dataset={dataset} />;
    bottom = <BottomButton />;
  }
  return (
    <div className="flex items-center border-b border-line bg-panel px-2">
      <FileMenu dataset={dataset} />
      <div role="tablist" aria-label="Ribbon" className="flex">
        {TABS.map(toTab)}
      </div>
      <div className="ml-auto flex gap-0.5 py-1">
        {history}
        <RibbonButton />
        {bottom}
      </div>
    </div>
  );
}

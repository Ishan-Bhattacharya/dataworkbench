import { open } from "@tauri-apps/plugin-dialog";
import { useRef, useState, type ReactElement } from "react";

import { imageOf } from "../chart/exportPlot";
import type { ImageFormat } from "../chart/image";
import { useDrawnChart } from "../chart/useDrawnChart";
import type { DatasetSummary } from "../engine/contracts";
import {
  reportFailure,
  useAnyPage,
  useExport,
  useExportImage,
  useOpenFile,
} from "../engine/queries";
import { chooseFile } from "../saveFile";
import { usePalette } from "../theme";
import { Menu, type Action } from "./Menu";
import { baseName } from "./names";
import { useWorkspace } from "./store";
import { useView } from "./view";

const FORMATS = ["CSV", "TSV", "Parquet"];
const EXTENSIONS = new Map([["Excel", ["xlsx", "xlsm"]]]);
const IMAGES: ImageFormat[] = ["png", "svg"];

type Task = (format: string) => Promise<void>;

function starter(task: Task, format: string): () => void {
  return function start() {
    task(format).catch(reportFailure);
  };
}

function toUpper(extension: string): string {
  return extension.toUpperCase();
}

function useImports(): Action[] {
  const openFile = useOpenFile();
  async function pick(format: string): Promise<void> {
    const names = EXTENSIONS.get(format) ?? [format.toLowerCase()];
    const extensions = [...names, ...names.map(toUpper)];
    const path = await open({
      multiple: false,
      filters: [{ name: format, extensions }],
    });
    if (path !== null) {
      await openFile(path);
    }
  }
  function toImport(format: string): Action {
    return { label: `Import ${format}…`, run: starter(pick, format) };
  }
  return [...FORMATS, "Excel"].map(toImport);
}

function dataExports(task: Task, disabled: boolean): Action[] {
  function toExport(format: string): Action {
    const label = `Export data as ${format}…`;
    return { label, run: starter(task, format), disabled };
  }
  return FORMATS.map(toExport);
}

function plotExports(
  task: (format: ImageFormat) => Promise<void>,
  disabled: boolean,
): Action[] {
  function toExport(format: ImageFormat): Action {
    function start(): void {
      task(format).catch(reportFailure);
    }
    return { label: `Export plot as ${format.toUpperCase()}…`, run: start, disabled };
  }
  return IMAGES.map(toExport);
}

async function nothing(): Promise<void> {
  return Promise.resolve();
}

function EmptyMenu({ close }: { close: () => void }): ReactElement {
  const groups = [useImports(), dataExports(nothing, true), plotExports(nothing, true)];
  return <Menu label="File" groups={groups} close={close} />;
}

function DataMenu({
  dataset,
  close,
}: {
  dataset: DatasetSummary;
  close: () => void;
}): ReactElement {
  const { kind, result, bottomOpen } = useWorkspace();
  const [filtered, setFiltered] = useState(true);
  const palette = usePalette();
  const imports = useImports();
  const view = useView(dataset);
  const { data } = useAnyPage(view);
  let { filters } = view;
  if (!filtered) {
    filters = [];
  }
  const { mutate: writeData } = useExport({ ...view, filters });
  const { mutate: writeImage } = useExportImage(view.target);
  let columns = data?.columns ?? [];
  if (kind === "data" && (result !== "chart" || !bottomOpen)) {
    columns = [];
  }
  const { drawn, error, stale } = useDrawnChart({ view, columns });

  async function exportData(format: string): Promise<void> {
    const destination = await chooseFile(baseName(dataset.name), format.toLowerCase());
    if (destination !== null) {
      writeData(destination);
    }
  }
  async function exportPlot(format: ImageFormat): Promise<void> {
    if (drawn === undefined) {
      return;
    }
    const image = await imageOf(drawn, format, palette);
    if (image !== null) {
      writeImage(image);
    }
  }
  function flip(): void {
    setFiltered(!filtered);
  }
  const exports = dataExports(exportData, false);
  if (view.filters.length > 0) {
    exports.push({ label: "Only filtered rows", run: flip, checked: filtered });
  }
  const noPlot = drawn === undefined || error !== null || stale;
  const groups = [imports, exports, plotExports(exportPlot, noPlot)];
  return <Menu label="File" groups={groups} close={close} />;
}

export function FileMenu({
  dataset,
}: {
  dataset: DatasetSummary | undefined;
}): ReactElement {
  const { fileOpen: isOpen, showFile } = useWorkspace();
  const opener = useRef<HTMLButtonElement>(null);
  function toggle(): void {
    showFile(!isOpen);
  }
  function close(): void {
    showFile(false);
    opener.current?.focus();
  }
  let menu: ReactElement | null = null;
  if (isOpen) {
    menu = <EmptyMenu close={close} />;
  }
  if (isOpen && dataset !== undefined) {
    menu = <DataMenu dataset={dataset} close={close} />;
  }
  return (
    <div className="relative">
      <button
        ref={opener}
        type="button"
        className="tab"
        aria-haspopup="menu"
        aria-expanded={isOpen}
        onClick={toggle}
      >
        File
      </button>
      {menu}
    </div>
  );
}

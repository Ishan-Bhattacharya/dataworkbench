import { open } from "@tauri-apps/plugin-dialog";
import { Upload } from "lucide-react";
import type { ReactElement } from "react";

import { describeError } from "../engine/client";
import { useImport } from "../engine/queries";
import { useWorkspace } from "./store";

const FORMATS = [
  {
    name: "CSV, TSV or Parquet",
    extensions: ["csv", "tsv", "parquet", "CSV", "TSV", "PARQUET"],
  },
];

export function ImportButton(): ReactElement {
  const { report } = useWorkspace();
  const { mutate, isPending } = useImport();
  async function pick(): Promise<void> {
    const path = await open({ multiple: false, filters: FORMATS });
    if (path !== null) {
      mutate(path);
    }
  }
  function fail(error: unknown): void {
    report(describeError(error));
  }
  function start(): void {
    pick().catch(fail);
  }
  let label = "Import";
  if (isPending) {
    label = "Importing…";
  }
  return (
    <button
      type="button"
      className="button button-primary"
      disabled={isPending}
      onClick={start}
    >
      <Upload size={15} />
      {label}
    </button>
  );
}

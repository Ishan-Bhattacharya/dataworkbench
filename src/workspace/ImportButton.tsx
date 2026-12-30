import { open } from "@tauri-apps/plugin-dialog";
import { Upload } from "lucide-react";
import type { ReactElement } from "react";

import { reportFailure, useImport } from "../engine/queries";

const FORMATS = [
  {
    name: "CSV, TSV or Parquet",
    extensions: ["csv", "tsv", "parquet", "CSV", "TSV", "PARQUET"],
  },
];

export function ImportButton(): ReactElement {
  const { mutate } = useImport();
  async function pick(): Promise<void> {
    const path = await open({ multiple: false, filters: FORMATS });
    if (path !== null) {
      mutate(path);
    }
  }
  function start(): void {
    pick().catch(reportFailure);
  }
  return (
    <button type="button" className="button button-primary" onClick={start}>
      <Upload size={15} />
      Import
    </button>
  );
}

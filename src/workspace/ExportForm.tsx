import { useState, type FormEvent, type ReactElement } from "react";

import type { DatasetSummary } from "../engine/contracts";
import { reportFailure, useExport, type View } from "../engine/queries";
import { SelectField, type Choice } from "../fields";
import { chooseFile } from "../saveFile";

const FORMATS: Choice[] = [
  { value: "csv", label: "CSV" },
  { value: "tsv", label: "TSV" },
  { value: "parquet", label: "Parquet" },
];
const ALL = "all";
const ROWS: Choice[] = [
  { value: "matching", label: "Only filtered rows" },
  { value: ALL, label: "All rows" },
];

export function ExportForm({
  dataset,
  view,
}: {
  dataset: DatasetSummary;
  view: View;
}): ReactElement {
  const [format, setFormat] = useState("csv");
  const [rows, setRows] = useState("matching");
  let { filters } = view;
  let choice: ReactElement | null = null;
  if (filters.length > 0) {
    choice = (
      <SelectField label="Rows" value={rows} onChange={setRows} choices={ROWS} />
    );
  }
  if (rows === ALL) {
    filters = [];
  }
  const { mutate } = useExport({ ...view, filters });
  async function choose(): Promise<void> {
    const name = dataset.name.replace(/\.[^.]*$/, "");
    const destination = await chooseFile(name, format);
    if (destination !== null) {
      mutate(destination);
    }
  }
  function submit(event: FormEvent): void {
    event.preventDefault();
    choose().catch(reportFailure);
  }
  return (
    <form
      aria-label="Export data"
      className="flex items-end gap-2 border-b border-line px-3 py-2 *:max-w-52"
      onSubmit={submit}
    >
      <SelectField
        label="Format"
        value={format}
        onChange={setFormat}
        choices={FORMATS}
      />
      {choice}
      <button type="submit" className="button button-primary">
        Export file
      </button>
    </form>
  );
}

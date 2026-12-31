import type { FormEvent, ReactElement } from "react";

import type { DatasetSummary } from "../engine/contracts";
import { useDatasets, useSaveAs, type View } from "../engine/queries";
import { TextField } from "../fields";
import { baseName, freeName } from "./names";
import { useDraft } from "./useDraft";
import { MATCHING, rowChoice } from "./rowChoice";

function nameOf({ name }: DatasetSummary): string {
  return name;
}

export function SaveAsForm({
  dataset,
  view,
}: {
  dataset: DatasetSummary;
  view: View;
}): ReactElement {
  const [name, setName] = useDraft("name", "");
  const { data: datasets = [] } = useDatasets();
  const rows = useDraft("rows", MATCHING);
  const { field, chosen } = rowChoice(view.filters, rows);
  const { mutate, isPending } = useSaveAs({ ...view, filters: chosen });
  const suggested = freeName(`${baseName(dataset.name)} copy`, datasets.map(nameOf));
  function save(event: FormEvent): void {
    event.preventDefault();
    mutate(name.trim() || suggested);
  }
  return (
    <form aria-label="Save as data" className="space-y-3" onSubmit={save}>
      <TextField label="Name" value={name} onChange={setName} placeholder={suggested} />
      {field}
      <p className="text-muted">
        The copy keeps the order shown. Later changes to it do not affect {dataset.name}
        .
      </p>
      <button type="submit" className="button button-primary" disabled={isPending}>
        Save
      </button>
    </form>
  );
}

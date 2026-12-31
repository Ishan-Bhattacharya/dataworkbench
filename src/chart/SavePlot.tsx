import type { FormEvent, ReactElement } from "react";

import type { SavedChart } from "../engine/contracts";
import { useSaveChart, useSavedCharts, type Shown } from "../engine/queries";
import { TextField } from "../fields";
import { freeName } from "../workspace/names";
import type { DrawnChart } from "../workspace/sheets";
import { useDraft } from "../workspace/useDraft";
import { titleOf } from "./choices";
import { useDrawnChart } from "./useDrawnChart";

function nameOf({ name }: SavedChart): string {
  return name;
}

function SaveForm({
  drawn,
  stale,
}: {
  drawn: DrawnChart;
  stale: boolean;
}): ReactElement {
  const [name, setName] = useDraft("name", "");
  const { mutate, isPending } = useSaveChart(drawn);
  const { data: plots = [] } = useSavedCharts();
  function isSibling({ dataset_id }: SavedChart): boolean {
    return dataset_id === drawn.target.datasetId;
  }
  const taken = plots.filter(isSibling).map(nameOf);
  const title = freeName(titleOf(drawn.spec), taken);
  const disabled = isPending || stale;
  function clear(): void {
    setName("");
  }
  function save(event: FormEvent): void {
    event.preventDefault();
    mutate(name.trim() || title, { onSuccess: clear });
  }
  return (
    <form aria-label="Save plot" className="space-y-3" onSubmit={save}>
      <TextField label="Save as" value={name} onChange={setName} placeholder={title} />
      <button type="submit" className="button button-primary" disabled={disabled}>
        Save
      </button>
    </form>
  );
}

export function SavePlot(shown: Shown): ReactElement {
  const { drawn, stale } = useDrawnChart(shown);
  if (drawn === undefined) {
    return <p className="text-muted">There is no plot to save yet.</p>;
  }
  return <SaveForm drawn={drawn} stale={stale} />;
}

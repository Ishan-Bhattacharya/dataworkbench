import { Trash2 } from "lucide-react";
import { useState, type FormEvent, type ReactElement } from "react";

import type { SavedChart, Target } from "../engine/contracts";
import { useDeleteChart, useSaveChart, useSavedCharts } from "../engine/queries";
import { SelectField, TextField, type Choice } from "../fields";
import { useWorkspace, type DrawnChart } from "../workspace/store";
import { titleOf } from "./choices";

const NOT_SAVED = { value: "", label: "Not saved" };

function toChoice({ chart_id, name }: SavedChart): Choice {
  return { value: chart_id, label: name };
}

export function SavedCharts({ target }: { target: Target }): ReactElement | null {
  const { savedChart, openChart } = useWorkspace();
  const { data = [] } = useSavedCharts(target);
  const { mutate, isPending } = useDeleteChart(target);
  if (data.length === 0) {
    return null;
  }
  function open(chartId: string): void {
    function isChosen({ chart_id }: SavedChart): boolean {
      return chart_id === chartId;
    }
    const chosen = data.find(isChosen);
    if (chosen !== undefined) {
      openChart(chosen);
    }
  }
  function remove(): void {
    if (savedChart !== null) {
      mutate(savedChart);
    }
  }
  const chosenId = savedChart ?? "";
  let deletion: ReactElement | null = null;
  if (savedChart !== null) {
    deletion = (
      <button type="button" className="button" disabled={isPending} onClick={remove}>
        <Trash2 size={15} />
        Delete saved chart
      </button>
    );
  }
  return (
    <>
      <SelectField
        label="Saved charts"
        value={chosenId}
        onChange={open}
        choices={[NOT_SAVED, ...data.map(toChoice)]}
      />
      {deletion}
    </>
  );
}

export function SaveChart({ drawn }: { drawn: DrawnChart }): ReactElement {
  const [name, setName] = useState("");
  const { mutate, isPending } = useSaveChart(drawn);
  const title = titleOf(drawn.spec);
  function clear(): void {
    setName("");
  }
  function save(event: FormEvent): void {
    event.preventDefault();
    mutate(name.trim() || title, { onSuccess: clear });
  }
  return (
    <form aria-label="Save chart" className="flex items-end gap-2" onSubmit={save}>
      <div className="w-56">
        <TextField
          label="Save as"
          value={name}
          onChange={setName}
          placeholder={title}
        />
      </div>
      <button type="submit" className="button" disabled={isPending}>
        Save chart
      </button>
    </form>
  );
}

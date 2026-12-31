import { useEffect, useState, type ReactElement } from "react";

import { plural } from "../format";
import { useWorkspace } from "../workspace/store";
import { neighbour, type Selection } from "./selection";

export function SelectedRows({
  selection,
  show,
  seen,
}: {
  selection: Selection;
  show: (row: number) => void;
  seen: boolean;
}): ReactElement {
  const { setPick } = useWorkspace();
  const [current, setCurrent] = useState(0);
  const [first] = useState(selection);
  function go(from: number, step: 1 | -1): void {
    const row = neighbour(selection, from, step);
    setCurrent(row);
    show(row);
  }
  function start(): void {
    const returning = seen && selection === first;
    if (selection.count > 0 && !returning) {
      go(-1, 1);
    }
  }
  useEffect(start, [selection]);
  function previous(): void {
    go(current, -1);
  }
  function next(): void {
    go(current, 1);
  }
  function clear(): void {
    setPick(null);
  }
  let text = `${plural(selection.count, "row")} selected in the plot`;
  if (selection.hidden > 0) {
    text += `, ${selection.hidden.toLocaleString("en-US")} more hidden by the filters`;
  }
  const nothing = selection.count === 0;
  return (
    <div
      role="group"
      aria-label="Rows selected in the plot"
      className="flex items-center gap-2 border-t border-line bg-accent/20 px-3 py-1.5"
    >
      <span className="mr-auto">{text}</span>
      <button type="button" className="button" disabled={nothing} onClick={previous}>
        Previous
      </button>
      <button type="button" className="button" disabled={nothing} onClick={next}>
        Next
      </button>
      <button type="button" className="button" onClick={clear}>
        Clear selection
      </button>
    </div>
  );
}

import { useEffect, useState, type ReactElement } from "react";

import { plural } from "../format";
import { useWorkspace } from "../workspace/store";
import { neighbour, type Selection } from "./selection";

export function SelectedRows({
  selection,
  show,
}: {
  selection: Selection;
  show: (row: number) => void;
}): ReactElement {
  const { setPick } = useWorkspace();
  const [current, setCurrent] = useState(0);
  function go(from: number, step: 1 | -1): void {
    const row = neighbour(selection, from, step);
    setCurrent(row);
    show(row);
  }
  function start(): void {
    go(-1, 1);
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
  return (
    <div
      role="group"
      aria-label="Rows selected in the chart"
      className="flex items-center gap-2 border-t border-line bg-accent/20 px-3 py-1.5"
    >
      <span className="mr-auto">
        {plural(selection.count, "row")} selected in the chart
      </span>
      <button type="button" className="button" onClick={previous}>
        Previous
      </button>
      <button type="button" className="button" onClick={next}>
        Next
      </button>
      <button type="button" className="button" onClick={clear}>
        Clear selection
      </button>
    </div>
  );
}

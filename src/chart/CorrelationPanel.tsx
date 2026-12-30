import type { ReactElement } from "react";

import type { CorrelationData, Method, Pair } from "../engine/contracts";
import { useCorrelation, type Noted, type View } from "../engine/queries";
import { SelectField, type Choice } from "../fields";
import { plural } from "../format";
import { Notes, Unfinished } from "../Outcome";
import { useWorkspace } from "../workspace/store";
import {
  cellValue,
  describePair,
  lookupOf,
  METHODS,
  shade,
  type Lookup,
} from "./correlation";

const CHOICES: Choice[] = [
  { value: "pearson", label: "Pearson (straight line)" },
  { value: "spearman", label: "Spearman (rank order)" },
];

function Cell({ pair }: { pair: Pair }): ReactElement {
  const { openPair } = useWorkspace();
  const label = describePair(pair);
  const style = { backgroundColor: shade(pair.value) };
  function open(): void {
    openPair(pair.x, pair.y);
  }
  return (
    <button
      type="button"
      className="w-full rounded-xs px-2 py-1.5 text-center tabular-nums hover:outline hover:outline-muted"
      style={style}
      aria-label={label}
      title={label}
      onClick={open}
    >
      {cellValue(pair.value)}
    </button>
  );
}

function Line({
  y,
  columns,
  find,
}: {
  y: string;
  columns: string[];
  find: Lookup;
}): ReactElement {
  function toCell(x: string): ReactElement {
    const pair = find(x, y);
    let content: ReactElement | null = null;
    if (pair !== undefined) {
      content = <Cell pair={pair} />;
    }
    return (
      <td key={x} className="p-px">
        {content}
      </td>
    );
  }
  return (
    <tr>
      <th
        scope="row"
        className="sticky left-0 max-w-40 truncate bg-panel pr-2 text-right font-normal"
        title={y}
      >
        {y}
      </th>
      {columns.map(toCell)}
    </tr>
  );
}

function toHeading(name: string): ReactElement {
  return (
    <th
      key={name}
      scope="col"
      className="sticky top-0 z-10 max-w-28 min-w-16 truncate bg-panel px-1 pb-1 font-normal"
      title={name}
    >
      {name}
    </th>
  );
}

function Heatmap({ shown }: { shown: Noted<CorrelationData> }): ReactElement {
  const { data: correlation, notes } = shown;
  const { columns, method, matching_rows } = correlation;
  if (columns.length < 2) {
    return <p className="text-muted">Correlation needs at least two number columns.</p>;
  }
  const find = lookupOf(correlation);
  function toLine(y: string): ReactElement {
    return <Line key={y} y={y} columns={columns} find={find} />;
  }
  const scope = `${METHODS[method]} over ${plural(matching_rows, "row")}`;
  return (
    <div className="flex h-full flex-col gap-2">
      <div className="min-h-0 flex-1 overflow-auto">
        <table aria-label="Correlation">
          <thead>
            <tr>
              <td className="sticky top-0 left-0 z-20 bg-panel" />
              {columns.map(toHeading)}
            </tr>
          </thead>
          <tbody>{columns.map(toLine)}</tbody>
        </table>
      </div>
      <p className="text-xs text-muted select-text">
        {scope}. Each pair uses the rows filled in both columns. Blue pairs rise
        together; in orange pairs one falls as the other rises.
      </p>
      <Notes notes={notes} />
    </div>
  );
}

export function CorrelationPanel({ view }: { view: View }): ReactElement {
  const { method, chooseMethod } = useWorkspace();
  const { data, error, refetch } = useCorrelation(view.target, method, view.filters);
  function choose(next: string): void {
    chooseMethod(next as Method);
  }
  let content = <Unfinished error={error} retry={refetch} />;
  if (data !== undefined) {
    content = <Heatmap shown={data} />;
  }
  return (
    <section aria-label="Correlation" className="flex h-full bg-panel">
      <div className="w-52 shrink-0 border-r border-line p-3">
        <SelectField
          label="Method"
          value={method}
          onChange={choose}
          choices={CHOICES}
        />
      </div>
      <div className="min-w-0 flex-1 p-3">{content}</div>
    </section>
  );
}

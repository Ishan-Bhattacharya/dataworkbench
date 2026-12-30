import type { ReactElement } from "react";

import type { Success } from "../engine/client";
import type { ChangeData, Json, SampleRow } from "../engine/contracts";
import { cellText, plural } from "../format";

const SHOWN_COLUMNS = 3;

function text(value: Json | undefined): string {
  if (value === undefined || value === null) {
    return "NULL";
  }
  return cellText(value);
}

function describeRow(cells: Json[]): string {
  const shown = cells.slice(0, SHOWN_COLUMNS).map(text).join(", ");
  if (cells.length > SHOWN_COLUMNS) {
    return `${shown}, …`;
  }
  return shown;
}

function toSample({ row_id, before, after }: SampleRow): ReactElement {
  const position = (row_id + 1).toLocaleString("en-US");
  let outcome = <span className="whitespace-nowrap text-danger">removed</span>;
  if (after !== null) {
    outcome = <span className="text-warn">{describeRow(after)}</span>;
  }
  return (
    <tr key={row_id} className="border-t border-line align-top *:py-1 *:pr-2">
      <td className="text-muted tabular-nums">{position}</td>
      <td className="break-all">{describeRow(before)}</td>
      <td className="break-all">{outcome}</td>
    </tr>
  );
}

function toWarning(warning: string): ReactElement {
  return <li key={warning}>{warning}</li>;
}

export function summaryOf(data: ChangeData): string {
  const removed = data.rows_before - data.rows_after;
  if (removed > 0) {
    return `${plural(removed, "row")} will be removed, leaving ${data.rows_after.toLocaleString("en-US")}.`;
  }
  if (data.affected_rows === 0) {
    return "Nothing would change.";
  }
  return `${plural(data.affected_rows, "cell")} will change.`;
}

function Samples({ data }: { data: ChangeData }): ReactElement | null {
  if (data.sample.length === 0) {
    return null;
  }
  return (
    <table className="w-full text-left select-text">
      <thead>
        <tr className="heading *:pr-2 *:pb-1 *:font-semibold">
          <th scope="col">Row</th>
          <th scope="col">Before</th>
          <th scope="col">After</th>
        </tr>
      </thead>
      <tbody>{data.sample.map(toSample)}</tbody>
    </table>
  );
}

export function ChangePreview({
  result,
}: {
  result: Success<ChangeData>;
}): ReactElement {
  return (
    <section className="space-y-3" aria-label="Preview">
      <p className="font-semibold">{summaryOf(result.data)}</p>
      <ul className="text-warn">{result.warnings.map(toWarning)}</ul>
      <Samples data={result.data} />
    </section>
  );
}

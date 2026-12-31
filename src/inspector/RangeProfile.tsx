import type { ReactElement } from "react";

import type { RangeData } from "../engine/contracts";
import { useRange, type View } from "../engine/queries";
import { plural } from "../format";
import { Notes, Unfinished } from "../Outcome";
import type { RangePlace } from "../workspace/sheets";
import { rangeRows } from "./cellStatistics";
import { Hint } from "./Hint";
import { StatisticList } from "./StatisticList";
import { useSettled } from "./useSettled";

function rowsText(first: number, { rows }: RangeData): string {
  const start = (first + 1).toLocaleString("en-US");
  if (rows === 1) {
    return `Row ${start}`;
  }
  return `Rows ${start} to ${(first + rows).toLocaleString("en-US")}`;
}

function columnsText(columns: string[]): string {
  const [first = ""] = columns;
  if (columns.length === 1) {
    return first;
  }
  return `${first} to ${columns.at(-1) ?? ""}`;
}

function FoundRange({ view, range }: { view: View; range: RangePlace }): ReactElement {
  const { data, error, refetch } = useRange(view, range);
  if (data === undefined) {
    return <Unfinished error={error} retry={refetch} />;
  }
  const { data: found, notes } = data;
  if (found.cells === 0) {
    return <Hint />;
  }
  const columns = columnsText(range.columns);
  const extent = `${rowsText(range.row, found)} · ${plural(range.columns.length, "column")}`;
  return (
    <div className="h-full space-y-4 overflow-y-auto p-4">
      <header>
        <h2 className="truncate text-base font-semibold" title={columns}>
          {columns}
        </h2>
        <p className="text-muted">{extent}</p>
      </header>
      <StatisticList rows={rangeRows(found)} />
      <Notes notes={notes} />
    </div>
  );
}

export function RangeProfile({
  view,
  range,
}: {
  view: View;
  range: RangePlace;
}): ReactElement {
  const settled = useSettled(JSON.stringify(range));
  if (!settled) {
    return <p className="p-4 text-muted">Calculating…</p>;
  }
  return <FoundRange view={view} range={range} />;
}

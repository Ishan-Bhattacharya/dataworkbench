import type { ReactElement } from "react";

import type { CellData, ValueCount } from "../engine/contracts";
import { BLOCK_ROWS, useCell, usePageAt, type View } from "../engine/queries";
import { cellText, typeName } from "../format";
import { Notes, Unfinished } from "../Outcome";
import type { CellPlace } from "../workspace/sheets";
import { useWorkspace } from "../workspace/store";
import { cellRows } from "./cellStatistics";
import { Hint } from "./Hint";
import { RangeProfile } from "./RangeProfile";
import { StatisticList } from "./StatisticList";
import { ValueList } from "./ValueList";

function CellValue({ cell }: { cell: CellData }): ReactElement {
  if (cell.state === "blank") {
    return <p className="text-muted">Blank</p>;
  }
  if (cell.value === "") {
    return <p className="text-muted">Empty text</p>;
  }
  return (
    <p
      aria-label="Value"
      className="max-h-40 overflow-y-auto text-lg font-semibold break-words whitespace-pre-wrap select-text"
    >
      {cellText(cell.value)}
    </p>
  );
}

function quoted({ value, count }: ValueCount): ValueCount {
  return { value: JSON.stringify(value), count };
}

function SimilarValues({ cell }: { cell: CellData }): ReactElement | null {
  const similar = cell.text?.similar ?? [];
  if (similar.length === 0) {
    return null;
  }
  return (
    <ValueList title="Differ only in case or spaces" values={similar.map(quoted)} />
  );
}

function FoundCell({
  view,
  place,
  rowId,
}: {
  view: View;
  place: CellPlace;
  rowId: number;
}): ReactElement {
  const { data, error, refetch } = useCell(view, place.column, rowId);
  if (data === undefined) {
    return <Unfinished error={error} retry={refetch} />;
  }
  const { data: cell, notes } = data;
  const row = (place.row + 1).toLocaleString("en-US");
  return (
    <div className="h-full space-y-4 overflow-y-auto p-4">
      <header>
        <h2 className="truncate text-base font-semibold" title={place.column}>
          {place.column}
        </h2>
        <p className="text-muted">
          Row {row} · {typeName(cell.column.dtype)}
        </p>
      </header>
      <CellValue cell={cell} />
      <StatisticList rows={cellRows(cell)} />
      <Notes notes={notes} />
      <SimilarValues cell={cell} />
    </div>
  );
}

function PlacedCell({ view, place }: { view: View; place: CellPlace }): ReactElement {
  const { data, error, refetch } = usePageAt(view, place.row);
  if (data === undefined) {
    return <Unfinished error={error} retry={refetch} />;
  }
  const rowId = data.row_ids[place.row % BLOCK_ROWS];
  if (rowId === undefined) {
    return <Hint />;
  }
  return <FoundCell view={view} place={place} rowId={rowId} />;
}

export function CellProfile({ view }: { view: View }): ReactElement {
  const { cell } = useWorkspace();
  if (cell === null) {
    return <Hint />;
  }
  if (cell.range !== null) {
    return <RangeProfile view={view} range={cell.range} />;
  }
  return <PlacedCell view={view} place={cell} />;
}

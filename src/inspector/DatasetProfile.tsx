import type { ReactElement } from "react";

import type { ColumnSummary, SummaryData } from "../engine/contracts";
import { useSummary, type View } from "../engine/queries";
import { statistic, typeName, withShare } from "../format";
import { Unfinished } from "../Outcome";
import { useWorkspace } from "../workspace/store";
import { StatisticList } from "./StatisticList";

const FLAGS = {
  blank: "All blank",
  constant: "Single value",
  unique: "All unique",
};

function ColumnLine({
  summary,
  rows,
}: {
  summary: ColumnSummary;
  rows: number;
}): ReactElement {
  const { selectColumn } = useWorkspace();
  const { column, null_count, distinct, flag } = summary;
  function open(): void {
    selectColumn(column.name);
  }
  let badge: ReactElement | null = null;
  if (flag !== null) {
    badge = <span className="text-xs text-warn">{FLAGS[flag]}</span>;
  }
  return (
    <tr className="border-b border-line align-top">
      <th scope="row" className="max-w-0 py-1.5 text-left font-normal">
        <button
          type="button"
          className="block max-w-full truncate hover:underline"
          title={column.name}
          onClick={open}
        >
          {column.name}
        </button>
        {badge}
      </th>
      <td className="px-2 py-1.5 text-muted">{typeName(column.dtype)}</td>
      <td className="px-2 py-1.5 text-right tabular-nums">
        {withShare(null_count, rows)}
      </td>
      <td className="py-1.5 text-right tabular-nums">{statistic(distinct)}</td>
    </tr>
  );
}

function overview(summary: SummaryData): [string, string][] {
  const { matching_rows, columns, duplicate_rows, blank_cells } = summary;
  const cells = matching_rows * columns.length;
  return [
    ["Rows", statistic(matching_rows)],
    ["Columns", statistic(columns.length)],
    ["Duplicate rows", withShare(duplicate_rows, matching_rows)],
    ["Blank cells", withShare(blank_cells, cells)],
  ];
}

export function DatasetProfile({ view }: { view: View }): ReactElement {
  const { data, error, refetch } = useSummary(view.target, view.filters);
  if (data === undefined) {
    return <Unfinished error={error} retry={refetch} />;
  }
  const { matching_rows, columns } = data;
  function toLine(summary: ColumnSummary): ReactElement {
    return (
      <ColumnLine key={summary.column.name} summary={summary} rows={matching_rows} />
    );
  }
  return (
    <div className="h-full space-y-4 overflow-y-auto p-4">
      <StatisticList rows={overview(data)} />
      <table className="w-full">
        <thead className="heading">
          <tr>
            <th scope="col" className="w-2/5 text-left">
              Column
            </th>
            <th scope="col" className="px-2 text-left">
              Type
            </th>
            <th scope="col" className="px-2 text-right">
              Blank
            </th>
            <th scope="col" className="text-right">
              Unique
            </th>
          </tr>
        </thead>
        <tbody>{columns.map(toLine)}</tbody>
      </table>
    </div>
  );
}

import type { ReactElement } from "react";

function toStatistic([label, value]: [string, string]): ReactElement {
  return (
    <div key={label} className="flex justify-between gap-4 border-b border-line py-1.5">
      <dt className="text-muted">{label}</dt>
      <dd className="truncate tabular-nums select-text" title={value}>
        {value}
      </dd>
    </div>
  );
}

export function StatisticList({ rows }: { rows: [string, string][] }): ReactElement {
  return <dl>{rows.map(toStatistic)}</dl>;
}

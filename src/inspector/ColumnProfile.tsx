import { ArrowDown, ArrowUp } from "lucide-react";
import type { ReactElement } from "react";

import { describeError } from "../engine/client";
import type { Bin, ProfileData, ValueCount } from "../engine/contracts";
import { useProfile, type View } from "../engine/queries";
import { plural, statistic, typeName } from "../format";
import { useWorkspace } from "../workspace/store";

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

function withShare(count: number, total: number): string {
  const shown = count.toLocaleString("en-US");
  if (count === 0) {
    return shown;
  }
  return `${shown} (${((100 * count) / total).toFixed(1)}%)`;
}

export function statisticsOf(profile: ProfileData): [string, string][] {
  const rows: [string, string][] = [
    ["Filled", profile.count.toLocaleString("en-US")],
    ["Blank", withShare(profile.null_count, profile.matching_rows)],
  ];
  if (profile.nan_count > 0) {
    rows.push(["NaN", withShare(profile.nan_count, profile.matching_rows)]);
  }
  if (profile.distinct === null) {
    return rows;
  }
  rows.push(["Unique", profile.distinct.toLocaleString("en-US")]);
  if (profile.numeric !== null) {
    const { mean, median, std, sum } = profile.numeric;
    rows.push(
      ["Mean", statistic(mean)],
      ["Median", statistic(median)],
      ["Std. dev.", statistic(std)],
      ["Sum", statistic(sum)],
    );
  }
  rows.push(["Min", statistic(profile.minimum)], ["Max", statistic(profile.maximum)]);
  return rows;
}

function Histogram({ bins }: { bins: Bin[] }): ReactElement | null {
  const [first] = bins;
  const last = bins.at(-1);
  if (first === undefined || last === undefined) {
    return null;
  }
  let tallest = 1;
  for (const bin of bins) {
    tallest = Math.max(tallest, bin.count);
  }
  function toBar(bin: Bin): ReactElement {
    const height = { height: `${String((100 * bin.count) / tallest)}%` };
    const label = `${statistic(bin.start)} to ${statistic(bin.end)}: ${plural(bin.count, "row")}`;
    return (
      <div key={bin.start} className="flex h-full flex-1 items-end" title={label}>
        <div className="min-h-px w-full rounded-t-xs bg-accent" style={height} />
      </div>
    );
  }
  return (
    <figure className="space-y-1.5">
      <figcaption className="heading">Distribution</figcaption>
      <div className="flex h-24 gap-px border-b border-line">{bins.map(toBar)}</div>
      <div className="flex justify-between text-xs text-muted tabular-nums">
        <span>{statistic(first.start)}</span>
        <span>{statistic(last.end)}</span>
      </div>
    </figure>
  );
}

function toTopValue({ value, count }: ValueCount): ReactElement {
  const text = statistic(value);
  return (
    <li key={text} className="flex justify-between gap-4 py-1">
      <span className="truncate" title={text}>
        {text}
      </span>
      <span className="text-muted tabular-nums">{count.toLocaleString("en-US")}</span>
    </li>
  );
}

function TopValues({ values }: { values: ValueCount[] }): ReactElement | null {
  const [first] = values;
  if (first === undefined || first.count === 1) {
    return null;
  }
  return (
    <section>
      <h3 className="heading">Most common</h3>
      <ol>{values.map(toTopValue)}</ol>
    </section>
  );
}

function SortButton({
  column,
  descending,
}: {
  column: string;
  descending: boolean;
}): ReactElement {
  const { sort, setSort } = useWorkspace();
  const active = sort[0]?.column === column && sort[0].descending === descending;
  function toggle(): void {
    if (active) {
      setSort([]);
      return;
    }
    setSort([{ column, descending }]);
  }
  let icon = <ArrowUp size={14} />;
  let label = "Ascending";
  if (descending) {
    icon = <ArrowDown size={14} />;
    label = "Descending";
  }
  let style = "button flex-1 justify-center";
  if (active) {
    style += " button-primary";
  }
  return (
    <button type="button" className={style} aria-pressed={active} onClick={toggle}>
      {icon}
      {label}
    </button>
  );
}

export function ColumnProfile({
  view,
  column,
}: {
  view: View;
  column: string;
}): ReactElement {
  const { data, error } = useProfile(view.target, column, view.filters);
  if (error !== null) {
    return (
      <p role="alert" className="p-4 text-danger">
        {describeError(error)}
      </p>
    );
  }
  if (data === undefined) {
    return <p className="p-4 text-muted">Calculating…</p>;
  }
  const bins = data.numeric?.histogram ?? [];
  return (
    <div className="h-full space-y-4 overflow-y-auto p-4">
      <header>
        <h2 className="truncate text-base font-semibold" title={column}>
          {column}
        </h2>
        <p className="text-muted">{typeName(data.column.dtype)}</p>
      </header>
      <div className="flex gap-2" role="group" aria-label="Sort">
        <SortButton column={column} descending={false} />
        <SortButton column={column} descending />
      </div>
      <dl>{statisticsOf(data).map(toStatistic)}</dl>
      <Histogram bins={bins} />
      <TopValues values={data.top_values} />
    </div>
  );
}

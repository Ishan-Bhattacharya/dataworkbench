import type { ReactElement } from "react";

import type { ValueCount } from "../engine/contracts";
import { statistic } from "../format";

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

export function ValueList({
  title,
  values,
}: {
  title: string;
  values: ValueCount[];
}): ReactElement {
  return (
    <section>
      <h3 className="heading">{title}</h3>
      <ol>{values.map(toTopValue)}</ol>
    </section>
  );
}

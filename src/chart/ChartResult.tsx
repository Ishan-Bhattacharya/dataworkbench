import { lazy, Suspense, useMemo, type ReactElement } from "react";

import { describeError } from "../engine/client";
import type { Mark } from "../engine/contracts";
import type { Shown } from "../engine/queries";
import { plural } from "../format";
import { Notes } from "../Outcome";
import { usePalette } from "../theme";
import type { DrawnChart } from "../workspace/sheets";
import { useWorkspace } from "../workspace/store";
import { replacements, titleOf } from "./choices";
import { toFigure } from "./figure";
import { clicked, type Point } from "./marks";
import { isSameDrawing, useDrawnChart } from "./useDrawnChart";

async function loadPlot(): Promise<{ default: typeof import("./Plot").Plot }> {
  const { Plot } = await import("./Plot");
  return { default: Plot };
}

const Plot = lazy(loadPlot);
const LOADING = <p className="text-muted">Drawing…</p>;
const NOTHING: Mark[] = [];

function ChosenMarks({ count }: { count: number }): ReactElement {
  const { showRows, setPick } = useWorkspace();
  function clear(): void {
    setPick(null);
  }
  return (
    <div role="group" aria-label="Chosen marks" className="flex items-center gap-2">
      <span className="mr-auto">{plural(count, "mark")} chosen</span>
      <button type="button" className="button button-primary" onClick={showRows}>
        Show rows
      </button>
      <button type="button" className="button" onClick={clear}>
        Clear
      </button>
    </div>
  );
}

function Drawn({ drawn }: { drawn: DrawnChart }): ReactElement {
  const { chart, spec } = drawn;
  const { kind, chart: choices, savedChart, pick, setPick } = useWorkspace();
  const palette = usePalette();
  let marks = NOTHING;
  if (pick !== null && isSameDrawing(pick.drawn, drawn)) {
    ({ marks } = pick);
  }
  function build(): ReturnType<typeof toFigure> {
    return toFigure(chart, spec, palette, marks);
  }
  const figure = useMemo(build, [chart, spec, palette, marks]);
  function toMark({ series, point }: Point): Mark {
    return { series, point, x: chart.series[series]?.x[point] ?? null };
  }
  function choose(chosen: Mark[]): void {
    if (chosen.length === 0) {
      setPick(null);
      return;
    }
    setPick({ drawn, marks: chosen, kept: false });
  }
  function select(points: Point[]): void {
    choose(points.map(toMark));
  }
  function click(points: Point[], extend: boolean): void {
    choose(clicked(marks, points.map(toMark), extend));
  }
  let { notes } = drawn;
  if (savedChart !== null) {
    notes = [...replacements(choices, spec), ...notes];
  }
  const title = titleOf(spec);
  let picture = <p className="p-4 text-muted">There are no values to draw.</p>;
  if (chart.series.length > 0) {
    picture = (
      <Suspense fallback={LOADING}>
        <Plot figure={figure} label={title} onSelect={select} onClick={click} />
      </Suspense>
    );
  }
  let chosen: ReactElement | null = null;
  if (kind === "plot" && marks.length > 0) {
    chosen = <ChosenMarks count={marks.length} />;
  }
  return (
    <>
      <h2 className="truncate font-semibold" title={title}>
        {title}
      </h2>
      <div className="min-h-0 flex-1">{picture}</div>
      {chosen}
      <Notes notes={notes} />
    </>
  );
}

export function ChartResult(shown: Shown): ReactElement {
  const { spec, drawn, error, stale } = useDrawnChart(shown);
  if (spec === null) {
    return (
      <p className="text-muted">This dataset has no column that fits this plot.</p>
    );
  }
  if (error !== null) {
    return (
      <p role="alert" className="text-danger select-text">
        {describeError(error)}
      </p>
    );
  }
  if (drawn === undefined) {
    return <p className="text-muted">Calculating…</p>;
  }
  let style = "flex h-full flex-col gap-2";
  if (stale) {
    style += " pointer-events-none opacity-50";
  }
  return (
    <div className={style} aria-busy={stale}>
      <Drawn drawn={drawn} />
    </div>
  );
}

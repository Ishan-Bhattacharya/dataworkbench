import { lazy, Suspense, useMemo, type ReactElement } from "react";

import { describeError } from "../engine/client";
import type {
  ChartKind,
  ChartSpec,
  ColumnInfo,
  Mark,
  Measure,
  Target,
} from "../engine/contracts";
import { useChart, type View } from "../engine/queries";
import { named, SelectField, type Choice } from "../fields";
import { useWorkspace, type DrawnChart } from "../workspace/store";
import {
  MEASURES,
  optionsFor,
  replacements,
  titleOf,
  toSpec,
  usesMeasure,
} from "./choices";
import { toFigure } from "./figure";
import { ImageButtons } from "./ImageButtons";
import { clicked, type Point } from "./marks";
import { SaveChart, SavedCharts } from "./SavedCharts";

async function loadPlot(): Promise<{ default: typeof import("./Plot").Plot }> {
  const { Plot } = await import("./Plot");
  return { default: Plot };
}

const Plot = lazy(loadPlot);
const LOADING = <p className="text-muted">Drawing…</p>;
const KINDS: Choice[] = [
  { value: "bar", label: "Bar" },
  { value: "line", label: "Line" },
  { value: "scatter", label: "Scatter" },
  { value: "histogram", label: "Histogram" },
];
const NOTHING: Mark[] = [];
const NO_COLOR = { value: "", label: "Nothing" };

function toMeasure([value, label]: [string, string]): Choice {
  return { value, label };
}

const MEASURE_CHOICES = Object.entries(MEASURES).map(toMeasure);

function toChoice({ name }: ColumnInfo): Choice {
  return named(name);
}

function Choices({
  target,
  columns,
  spec,
}: {
  target: Target;
  columns: ColumnInfo[];
  spec: ChartSpec | null;
}): ReactElement {
  const { chart, choose } = useWorkspace();
  const options = optionsFor(chart.kind, columns);
  const { x = "", color = "" } = spec ?? {};
  function chooseKind(kind: string): void {
    choose({ kind: kind as ChartKind });
  }
  function chooseMeasure(measure: string): void {
    choose({ measure: measure as Measure });
  }
  function chooseX(next: string): void {
    choose({ x: next });
  }
  function chooseY(y: string): void {
    choose({ y });
  }
  function chooseColor(next: string): void {
    choose({ color: next });
  }
  let measure: ReactElement | null = null;
  if (usesMeasure(chart.kind)) {
    measure = (
      <SelectField
        label="Show"
        value={chart.measure}
        onChange={chooseMeasure}
        choices={MEASURE_CHOICES}
      />
    );
  }
  let y: ReactElement | null = null;
  if (spec?.y !== undefined) {
    y = (
      <SelectField
        label="Y axis"
        value={spec.y}
        onChange={chooseY}
        choices={options.y.map(toChoice)}
      />
    );
  }
  return (
    <form
      aria-label="Chart choices"
      className="w-52 shrink-0 space-y-3 overflow-y-auto border-r border-line p-3"
    >
      <SavedCharts target={target} />
      <SelectField
        label="Chart type"
        value={chart.kind}
        onChange={chooseKind}
        choices={KINDS}
      />
      <SelectField
        label="X axis"
        value={x}
        onChange={chooseX}
        choices={options.x.map(toChoice)}
      />
      {measure}
      {y}
      <SelectField
        label="Colour by"
        value={color}
        onChange={chooseColor}
        choices={[NO_COLOR, ...options.color.map(toChoice)]}
      />
    </form>
  );
}

function toNote(note: string): ReactElement {
  return <li key={note}>{note}</li>;
}

function Drawn({ drawn }: { drawn: DrawnChart }): ReactElement {
  const { chart, spec } = drawn;
  const { chart: choices, savedChart, pick, setPick } = useWorkspace();
  let marks = NOTHING;
  if (pick?.drawn === drawn) {
    ({ marks } = pick);
  }
  function build(): ReturnType<typeof toFigure> {
    return toFigure(chart, spec, marks);
  }
  const figure = useMemo(build, [chart, spec, marks]);
  function toMark({ series, point }: Point): Mark {
    return { series, point, x: chart.series[series]?.x[point] ?? null };
  }
  function choose(chosen: Mark[]): void {
    if (chosen.length === 0) {
      setPick(null);
      return;
    }
    setPick({ drawn, marks: chosen });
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
  return (
    <>
      <h2 className="truncate font-semibold" title={title}>
        {title}
      </h2>
      <div className="min-h-0 flex-1">{picture}</div>
      <ul className="text-xs text-muted select-text">{notes.map(toNote)}</ul>
      <div className="flex flex-wrap items-end justify-between gap-2">
        <SaveChart drawn={drawn} />
        <ImageButtons drawn={drawn} />
      </div>
    </>
  );
}

function Chart({ view, spec }: { view: View; spec: ChartSpec }): ReactElement {
  const { data, error, isPlaceholderData } = useChart(view.target, spec, view.filters);
  if (error !== null) {
    return (
      <p role="alert" className="text-danger select-text">
        {describeError(error)}
      </p>
    );
  }
  if (data === undefined) {
    return <p className="text-muted">Calculating…</p>;
  }
  let style = "flex h-full flex-col gap-2";
  if (isPlaceholderData) {
    style += " pointer-events-none opacity-50";
  }
  return (
    <div className={style} aria-busy={isPlaceholderData}>
      <Drawn drawn={data} />
    </div>
  );
}

export function ChartPanel({
  view,
  columns,
}: {
  view: View;
  columns: ColumnInfo[];
}): ReactElement {
  const { chart, column } = useWorkspace();
  const spec = toSpec(chart, columns, column);
  let content = (
    <p className="text-muted">This dataset has no column that fits this chart.</p>
  );
  if (spec !== null) {
    content = <Chart view={view} spec={spec} />;
  }
  return (
    <section aria-label="Chart" className="flex h-full bg-panel">
      <Choices target={view.target} columns={columns} spec={spec} />
      <div className="min-w-0 flex-1 p-3">{content}</div>
    </section>
  );
}

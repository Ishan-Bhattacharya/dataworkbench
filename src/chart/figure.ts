import type { Data, Layout } from "plotly.js";

import type {
  ChartData,
  ChartSeries,
  ChartSpec,
  Json,
  Mark,
} from "../engine/contracts";
import { cellText, statistic } from "../format";
import type { Palette } from "../theme";
import { valueLabel } from "./choices";

export interface Figure {
  data: Data[];
  layout: Partial<Layout>;
}

const SYMBOLS = [
  "circle",
  "square",
  "diamond",
  "cross",
  "triangle-up",
  "x",
  "star",
  "triangle-down",
];
const LABEL_LENGTH = 18;
const LABEL_START = 9;
const MARKED_POINTS = 60;
const HIDDEN_UNTIL_SELECTED = {
  selected: { marker: { opacity: 1 } },
  unselected: { marker: { opacity: 0 } },
};
const ADDITIVE = new Set(["count", "sum"]);

export function escapeHtml(text: string): string {
  return text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function short(value: Json): string {
  const text = cellText(value);
  if (text.length <= LABEL_LENGTH) {
    return escapeHtml(text);
  }
  const start = text.slice(0, LABEL_START);
  const end = text.slice(1 + LABEL_START - LABEL_LENGTH);
  return `${escapeHtml(start)}…${escapeHtml(end)}`;
}

function groupName({ group, name }: ChartSeries): string {
  if (group === "other") {
    return "All other values";
  }
  if (name === null) {
    return "Blank";
  }
  return short(name);
}

function colorOf(
  { group }: ChartSeries,
  index: number,
  { accent, muted, series }: Palette,
): string {
  if (group === "all") {
    return accent;
  }
  if (group === "other") {
    return muted;
  }
  return series[index % series.length] ?? accent;
}

function wallClock(value: Json): string {
  return cellText(value).replace(/(?:Z|[+-]\d\d:\d\d)$/, "");
}

function hoverTexts(series: ChartSeries, spec: ChartSpec): string[] {
  function toText(x: Json, index: number): string {
    let position = statistic(x);
    const end = series.x_end[index];
    if (end !== undefined) {
      position += ` to ${statistic(end)}`;
    }
    const lines = [
      `${escapeHtml(spec.x)}: ${escapeHtml(position)}`,
      `${escapeHtml(valueLabel(spec))}: ${statistic(series.y[index] ?? null)}`,
    ];
    if (spec.color !== undefined) {
      lines.push(`${escapeHtml(spec.color)}: ${groupName(series)}`);
    }
    return lines.join("<br>");
  }
  return series.x.map(toText);
}

function bins(series: ChartSeries): { x: number[]; width?: number[] } {
  const starts = series.x.map(Number);
  const ends = series.x_end.map(Number);
  function toWidth(start: number, index: number): number {
    return (ends[index] ?? start) - start;
  }
  const width = starts.map(toWidth);
  if (width[0] === 0) {
    return { x: starts };
  }
  function toMiddle(start: number, index: number): number {
    return start + (width[index] ?? 0) / 2;
  }
  return { x: starts.map(toMiddle), width };
}

function toTrace(
  series: ChartSeries,
  index: number,
  { axis }: ChartData,
  spec: ChartSpec,
  palette: Palette,
): Data {
  const color = colorOf(series, index, palette);
  const base = {
    name: groupName(series),
    y: series.y.map(Number),
    hovertext: hoverTexts(series, spec),
    hoverinfo: "text" as const,
  };
  const edge = { color: palette.panel, width: 1 };
  if (spec.kind === "histogram") {
    return { ...base, ...bins(series), type: "bar", marker: { color, line: edge } };
  }
  if (spec.kind === "bar") {
    const x = series.x.map(cellText);
    return { ...base, x, type: "bar", marker: { color, line: edge } };
  }
  let x: (string | number)[] = series.x.map(Number);
  if (axis === "time") {
    x = series.x.map(wallClock);
  }
  if (spec.kind === "scatter") {
    const symbol = SYMBOLS[index % SYMBOLS.length] ?? "circle";
    const marker = { color, symbol, size: 8, opacity: 0.8, line: edge };
    return { ...base, x, type: "scatter", mode: "markers", marker };
  }
  const line = { color, width: 2 };
  const drawn = { ...base, x, type: "scatter", mode: "lines+markers", line } as const;
  if (x.length <= MARKED_POINTS) {
    return { ...drawn, marker: { color, size: 6 } };
  }
  return { ...drawn, ...HIDDEN_UNTIL_SELECTED, marker: { color, size: 6, opacity: 0 } };
}

function horizontal({ axis, categories }: ChartData): Partial<Layout["xaxis"]> {
  if (axis === "time") {
    return { type: "date" };
  }
  if (axis === "number") {
    return { type: "linear" };
  }
  const names = categories.map(cellText);
  return {
    type: "category",
    showgrid: false,
    categoryorder: "array",
    categoryarray: names,
    tickvals: names,
    ticktext: categories.map(short),
  };
}

function pointOf({ point }: Mark): number {
  return point;
}

export function toFigure(
  chart: ChartData,
  spec: ChartSpec,
  palette: Palette,
  marks: Mark[] = [],
): Figure {
  const { panel, line, ink, muted } = palette;
  function draw(series: ChartSeries, index: number): Data {
    const trace = toTrace(series, index, chart, spec, palette);
    if (marks.length === 0) {
      return trace;
    }
    function isHere(mark: Mark): boolean {
      return mark.series === index;
    }
    return { ...trace, selectedpoints: marks.filter(isHere).map(pointOf) };
  }
  const shared = {
    automargin: true,
    gridcolor: line,
    linecolor: line,
    zerolinecolor: line,
  };
  let barmode: "relative" | "group" = "group";
  if (ADDITIVE.has(spec.measure ?? "count")) {
    barmode = "relative";
  }
  let hovermode: "x" | "closest" = "closest";
  if (spec.kind === "line") {
    hovermode = "x";
  }
  let bargap = 0.25;
  if (spec.kind === "histogram") {
    bargap = 0;
  }
  return {
    data: chart.series.map(draw),
    layout: {
      autosize: true,
      barmode,
      bargap,
      hovermode,
      clickmode: "event",
      uirevision: JSON.stringify([spec, chart.matching_rows, chart.categories]),
      selectionrevision: JSON.stringify(marks),
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { family: "ui-sans-serif, system-ui, sans-serif", size: 12, color: muted },
      hoverlabel: { bgcolor: panel, bordercolor: line, font: { color: ink } },
      modebar: { bgcolor: "transparent", color: muted, activecolor: ink },
      margin: { t: 32, r: 8, b: 40, l: 48 },
      showlegend: spec.color !== undefined,
      legend: { title: { text: escapeHtml(spec.color ?? "") } },
      xaxis: { ...shared, ...horizontal(chart), title: { text: escapeHtml(spec.x) } },
      yaxis: { ...shared, title: { text: escapeHtml(valueLabel(spec)) } },
    },
  };
}

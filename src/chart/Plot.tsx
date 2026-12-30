import Plotly, {
  type Config,
  type PlotlyHTMLElement,
  type PlotMouseEvent,
  type PlotSelectionEvent,
} from "plotly.js-basic-dist-min";
import { useEffect, useRef, type ReactElement } from "react";

import { reportFailure } from "../engine/queries";
import type { Figure } from "./figure";
import type { Point } from "./marks";

export const CONFIG: Partial<Config> = {
  displaylogo: false,
  plotlyServerURL: "",
  modeBarButtons: [
    ["select2d", "lasso2d"],
    ["zoom2d", "pan2d", "zoomIn2d", "zoomOut2d", "resetScale2d"],
  ],
};

function toPoint({
  curveNumber,
  pointIndex,
}: {
  curveNumber: number;
  pointIndex: number;
}): Point {
  return { series: curveNumber, point: pointIndex };
}

function isDrawnByUser(event: Partial<PlotSelectionEvent>): boolean {
  return event.range !== undefined || event.lassoPoints !== undefined;
}

export function Plot({
  figure,
  label,
  onSelect,
  onClick,
}: {
  figure: Figure;
  label: string;
  onSelect: (points: Point[]) => void;
  onClick: (points: Point[], extend: boolean) => void;
}): ReactElement {
  const place = useRef<HTMLDivElement>(null);
  const latest = useRef({ onSelect, onClick });

  function remember(): void {
    latest.current = { onSelect, onClick };
  }
  useEffect(remember, [onSelect, onClick]);

  function draw(): void {
    if (place.current !== null) {
      Plotly.react(place.current, figure.data, figure.layout, CONFIG).catch(
        reportFailure,
      );
    }
  }
  useEffect(draw, [figure]);

  function follow(): (() => void) | undefined {
    const element = place.current;
    if (element === null) {
      return undefined;
    }
    const shown = element as unknown as PlotlyHTMLElement;
    function resize(): void {
      Plotly.Plots.resize(shown);
    }
    function select(event?: Partial<PlotSelectionEvent>): void {
      if (event !== undefined && isDrawnByUser(event)) {
        latest.current.onSelect((event.points ?? []).map(toPoint));
      }
    }
    function deselect(): void {
      latest.current.onSelect([]);
    }
    function click({ points, event }: PlotMouseEvent): void {
      latest.current.onClick(points.map(toPoint), event.shiftKey);
    }
    shown.on("plotly_click", click);
    shown.on("plotly_selected", select);
    shown.on("plotly_deselect", deselect);
    const observer = new ResizeObserver(resize);
    observer.observe(shown);
    return function stop() {
      observer.disconnect();
      Plotly.purge(shown);
    };
  }
  useEffect(follow, []);

  return <div ref={place} role="img" aria-label={label} className="h-full w-full" />;
}

import Plotly, { type Config } from "plotly.js-basic-dist-min";
import { useEffect, useRef, type ReactElement } from "react";

import { describeError } from "../engine/client";
import { useWorkspace } from "../workspace/store";
import type { Figure } from "./figure";

export const CONFIG: Partial<Config> = {
  displaylogo: false,
  plotlyServerURL: "",
  modeBarButtons: [["zoom2d", "pan2d", "zoomIn2d", "zoomOut2d", "resetScale2d"]],
};

function fail(error: unknown): void {
  useWorkspace.getState().report(describeError(error));
}

export function Plot({
  figure,
  label,
}: {
  figure: Figure;
  label: string;
}): ReactElement {
  const place = useRef<HTMLDivElement>(null);

  function draw(): void {
    if (place.current !== null) {
      Plotly.react(place.current, figure.data, figure.layout, CONFIG).catch(fail);
    }
  }
  useEffect(draw, [figure]);

  function follow(): (() => void) | undefined {
    const element = place.current;
    if (element === null) {
      return undefined;
    }
    const shown = element;
    function resize(): void {
      Plotly.Plots.resize(shown);
    }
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

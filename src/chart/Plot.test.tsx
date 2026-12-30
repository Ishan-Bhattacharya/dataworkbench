import { cleanup, render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, expect, test, vi } from "vitest";

import { CONFIG, Plot } from "./Plot";

const handlers = new Map<string, (event?: object) => void>();

function on(name: string, handler: (event?: object) => void): void {
  handlers.set(name, handler);
}

async function react(element: HTMLElement): Promise<void> {
  element.textContent = "drawn";
  Object.assign(element, { on });
  await Promise.resolve();
}

function purge(element: HTMLElement): void {
  element.textContent = "";
}

function stubPlotly(): object {
  return { default: { react, purge, Plots: {} } };
}

vi.mock("plotly.js-basic-dist-min", stubPlotly);
afterEach(cleanup);

const FIGURE = { data: [], layout: {} };

function staysDrawn(): void {
  const select = vi.fn();
  const { unmount } = render(
    <StrictMode>
      <Plot figure={FIGURE} label="Rows" onSelect={select} onClick={select} />
    </StrictMode>,
  );
  const plot = screen.getByRole("img", { name: "Rows" });
  expect(plot.textContent).toBe("drawn");
  unmount();
  expect(plot.textContent).toBe("");
}
test("a chart is drawn on first use and cleared when closed", staysDrawn);

function staysLocal(): void {
  expect(CONFIG.plotlyServerURL).toBe("");
  expect(JSON.stringify(CONFIG.modeBarButtons)).not.toMatch(/cloud/i);
}
test("charts cannot be uploaded", staysLocal);

function passesSelection(): void {
  const first = vi.fn();
  const second = vi.fn();
  const { rerender } = render(
    <Plot figure={FIGURE} label="Rows" onSelect={first} onClick={first} />,
  );
  rerender(<Plot figure={FIGURE} label="Rows" onSelect={second} onClick={second} />);
  const chosen = [{ curveNumber: 1, pointIndex: 4 }];
  handlers.get("plotly_selected")?.({ points: chosen, range: {} });
  handlers.get("plotly_selected")?.({ points: [], lassoPoints: {} });
  handlers.get("plotly_deselect")?.();
  const points = [{ curveNumber: 0, pointIndex: 2 }];
  handlers.get("plotly_click")?.({ points, event: { shiftKey: true } });
  expect(first).not.toHaveBeenCalled();
  expect(second.mock.calls).toEqual([
    [[{ series: 1, point: 4 }]],
    [[]],
    [[]],
    [[{ series: 0, point: 2 }], true],
  ]);
}
test("chosen points reach the newest handler", passesSelection);

function ignoresRedraws(): void {
  const select = vi.fn();
  render(<Plot figure={FIGURE} label="Rows" onSelect={select} onClick={select} />);
  handlers.get("plotly_selected")?.({ points: [], selections: [] });
  handlers.get("plotly_selected")?.();
  expect(select).not.toHaveBeenCalled();
}
test("the event Plotly sends after a redraw keeps the selection", ignoresRedraws);

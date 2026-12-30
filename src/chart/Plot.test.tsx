import { cleanup, render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, expect, test, vi } from "vitest";

import { CONFIG, Plot } from "./Plot";

async function react(element: HTMLElement): Promise<void> {
  element.textContent = "drawn";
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

function staysDrawn(): void {
  const figure = { data: [], layout: {} };
  const { unmount } = render(
    <StrictMode>
      <Plot figure={figure} label="Rows" />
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

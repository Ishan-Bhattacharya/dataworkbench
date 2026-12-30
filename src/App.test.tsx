import { QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "./App";
import type { Point } from "./chart/marks";
import { FakeEngine } from "./engine/fake";
import { createQueryClient } from "./engine/queries";
import { EMPTY, useWorkspace } from "./workspace/store";

function GridStub(): string {
  return "grid";
}

function stubGrid(): object {
  return { DataGrid: GridStub };
}

vi.mock("./grid/DataGrid", stubGrid);

function PlotStub({
  label,
  onClick,
}: {
  label: string;
  onClick: (points: Point[], extend: boolean) => void;
}): ReactElement {
  function choose(): void {
    onClick([{ series: 0, point: 1 }], false);
  }
  return (
    <>
      <div role="img" aria-label={label} />
      <button onClick={choose}>East bar</button>
    </>
  );
}

function stubPlot(): object {
  return { Plot: PlotStub };
}

vi.mock("./chart/Plot", stubPlot);

let engine = new FakeEngine();

function start(): void {
  engine = new FakeEngine();
  engine.install();
  useWorkspace.setState(EMPTY);
}

function stop(): void {
  cleanup();
  engine.remove();
}

beforeEach(start);
afterEach(stop);

function show(): void {
  render(
    <QueryClientProvider client={createQueryClient()}>
      <App />
    </QueryClientProvider>,
  );
}

async function press(name: string | RegExp): Promise<void> {
  fireEvent.click(await screen.findByRole("button", { name }));
}

function type(label: string, value: string): void {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

async function openOrders(): Promise<void> {
  show();
  await press(/orders\.csv/);
  await screen.findByText("grid");
}

async function importsAndOpens(): Promise<void> {
  engine.imported = false;
  show();
  await screen.findByText("Open a dataset");
  await press("Import");
  await screen.findByText("grid");
  expect(engine.sent("dataset.import")[0]?.parameters).toEqual({
    path: "/data/orders.csv",
  });
}
test("an imported file opens by itself", importsAndOpens);

async function cancelsPicker(): Promise<void> {
  engine.picked = null;
  show();
  await press("Import");
  await screen.findByRole("button", { name: "Import" });
  expect(engine.sent("dataset.import")).toEqual([]);
}
test("closing the file picker does nothing", cancelsPicker);

async function reportsFailedImport(): Promise<void> {
  engine.failures.set("dataset.import", "The file is malformed.");
  show();
  await press("Import");
  expect((await screen.findByRole("alert")).textContent).toBe("The file is malformed.");
  await press("Dismiss");
  expect(screen.queryByRole("alert")).toBeNull();
}
test("a failed import explains itself", reportsFailedImport);

async function reportsMissingEngine(): Promise<void> {
  engine.failures.set("dataset.list", "The engine stopped while starting.");
  show();
  await screen.findByText("The engine is not running");
  screen.getByText("The engine stopped while starting.");
}
test("an engine that did not start is reported", reportsMissingEngine);

async function profilesColumn(): Promise<void> {
  await openOrders();
  screen.getByText("Select a column to see its profile.");
  useWorkspace.getState().selectColumn("price");
  const inspector = await screen.findByRole("complementary", { name: "Inspector" });
  await within(inspector).findByText("412.8571");
  within(inspector).getByText("1 (12.5%)");
  within(inspector).getByText("2890");
  within(inspector).getByTitle("120 to 460: 5 rows");
}
test("the inspector profiles the selected column", profilesColumn);

async function sortsAndClears(): Promise<void> {
  await openOrders();
  useWorkspace.getState().selectColumn("price");
  await press("Descending");
  const descending = [{ column: "price", descending: true }];
  expect(useWorkspace.getState().sort).toEqual(descending);
  await press("Descending");
  expect(useWorkspace.getState().sort).toEqual([]);
}
test("pressing the active sort again clears it", sortsAndClears);

async function filtersEverything(): Promise<void> {
  await openOrders();
  useWorkspace.getState().selectColumn("price");
  await press("Filter");
  type("Condition", "ge");
  type("Value", "200");
  await press("Add filter");
  const filters = [{ column: "price", operator: "ge", value: "200" }];
  function followed(): void {
    expect(engine.sent("dataset.read_page").at(-1)?.parameters["filters"]).toEqual(
      filters,
    );
    expect(engine.sent("dataset.profile_column").at(-1)?.parameters).toEqual({
      column: "price",
      filters,
    });
  }
  await waitFor(followed);
  await press("Remove filter: price at least 200");
  expect(useWorkspace.getState().filters).toEqual([]);
}
test("rows and profile follow the filters", filtersEverything);

async function warnsAboutFilteredRows(): Promise<void> {
  const warning = /not only the filtered rows/;
  await openOrders();
  await press("Fill blanks");
  await screen.findByRole("button", { name: "Preview" });
  expect(screen.queryByText(warning)).toBeNull();
  useWorkspace.getState().setFilters([{ column: "price", operator: "is_null" }]);
  await screen.findByText(warning);
}
test("a change made while filtering says it covers every row", warnsAboutFilteredRows);

async function changesAfterPreview(): Promise<void> {
  await openOrders();
  await press("Fill blanks");
  type("Fill with", "median");
  await press("Preview");
  await screen.findByText("1 cell will change.");
  screen.getByText("Careful.");
  screen.getByText("320");
  await press("Apply change");
  function committed(): void {
    expect(engine.version).toBe(2);
  }
  await waitFor(committed);
  const [preview, commit] = engine.sent("clean.fill_blanks");
  expect(preview?.parameters).toEqual({ column: "price", method: "median" });
  expect(commit).toEqual({ ...preview, executionMode: "commit", previewId: "p1" });
  await screen.findByText("Select a column to see its profile.");
  await press("Undo");
  function undone(): void {
    expect(engine.sent("dataset.undo")[0]?.inputVersion).toBe(2);
  }
  await waitFor(undone);
}
test("a change is applied exactly as previewed and can be undone", changesAfterPreview);

async function discardsStalePreview(): Promise<void> {
  await openOrders();
  await press("Remove duplicates");
  await press("Preview");
  await screen.findByRole("button", { name: "Apply change" });
  type("Keep", "last");
  expect(screen.queryByRole("button", { name: "Apply change" })).toBeNull();
  await press("Preview");
  await screen.findByRole("button", { name: "Apply change" });
  await press("Cancel");
  const modes = engine.sent("clean.remove_duplicates").map(modeOf);
  expect(modes).toEqual(["preview", "discard", "preview", "discard"]);
}
function modeOf({ executionMode }: { executionMode: string }): string {
  return executionMode;
}
test("editing or leaving a previewed change discards it", discardsStalePreview);

async function explainsRefusedChange(): Promise<void> {
  engine.failures.set("clean.change_type", "2 cells cannot become integer.");
  await openOrders();
  await press("Change type");
  type("New type", "integer");
  await press("Preview");
  await screen.findByText("2 cells cannot become integer.");
  expect(screen.queryByRole("button", { name: "Apply change" })).toBeNull();
}
test("a refused change cannot be applied", explainsRefusedChange);

async function plotsAndRedraws(): Promise<void> {
  await openOrders();
  await press("Plot");
  await screen.findByRole("img", { name: "Number of rows by region" });
  screen.getByText("Left out 2 of 8 rows.");
  type("Show", "sum");
  await screen.findByRole("img", { name: "Sum of price by region" });
  type("Colour by", "region");
  const filters = [{ column: "price", operator: "ge" as const, value: "200" }];
  useWorkspace.getState().setFilters(filters);
  const chart = {
    kind: "bar",
    x: "region",
    y: "price",
    measure: "sum",
    color: "region",
  };
  function redrawn(): void {
    const last = engine.sent("dataset.chart").at(-1);
    expect(last?.parameters).toEqual({ chart, filters });
  }
  await waitFor(redrawn);
  await press("Plot");
  expect(screen.queryByRole("region", { name: "Chart" })).toBeNull();
}
test("a chart redraws when choices or filters change", plotsAndRedraws);

async function explainsMissingChart(): Promise<void> {
  engine.failures.set("dataset.chart", "The values are too far apart.");
  await openOrders();
  await press("Plot");
  await screen.findByText("The values are too far apart.");
  engine.failures.clear();
  engine.chart = { ...engine.chart, series: [] };
  type("Chart type", "histogram");
  await screen.findByText("There are no values to draw.");
}
test("a chart that cannot be drawn says why", explainsMissingChart);

async function cancelsImport(): Promise<void> {
  engine.imported = false;
  engine.held.add("dataset.import");
  show();
  await press("Import");
  const strip = await screen.findByRole("region", { name: "Background work" });
  within(strip).getByText("Copying the file 42%");
  within(strip).getByText("1:05");
  await press("Cancel Job dataset.import");
  function gone(): void {
    expect(screen.queryByRole("region", { name: "Background work" })).toBeNull();
  }
  await waitFor(gone);
  expect(screen.queryByRole("alert")).toBeNull();
  screen.getByText("Open a dataset");
}
test("an import shows its progress and can be cancelled", cancelsImport);

async function leavesUserInPlace(): Promise<void> {
  engine.held.add("dataset.import");
  show();
  await press("Import");
  await screen.findByRole("region", { name: "Background work" });
  await press(/orders\.csv/);
  await press("Filter");
  const before = useWorkspace.getState();
  engine.finishAll();
  function gone(): void {
    expect(screen.queryByRole("region", { name: "Background work" })).toBeNull();
  }
  await waitFor(gone);
  expect(useWorkspace.getState()).toBe(before);
}
test("a finished import does not interrupt other work", leavesUserInPlace);

async function replacesRunningPreview(): Promise<void> {
  engine.held.add("clean.remove_duplicates");
  await openOrders();
  await press("Remove duplicates");
  await press("Preview");
  await screen.findByRole("region", { name: "Background work" });
  type("Keep", "last");
  await press("Preview");
  function replaced(): void {
    expect(engine.sent("job.cancel")).toHaveLength(1);
    expect(engine.sent("clean.remove_duplicates")).toHaveLength(2);
  }
  await waitFor(replaced);
  engine.finishAll();
  await screen.findByRole("button", { name: "Apply change" });
  expect(engine.sent("clean.remove_duplicates").at(-1)?.parameters["keep"]).toBe(
    "last",
  );
  expect(screen.queryByRole("alert")).toBeNull();
}
test("editing a form cancels only the preview it replaces", replacesRunningPreview);

async function cancelsPreviewOnLeave(): Promise<void> {
  engine.held.add("clean.remove_duplicates");
  await openOrders();
  await press("Remove duplicates");
  await press("Preview");
  await press("Cancel");
  function cancelled(): void {
    expect(engine.sent("job.cancel")).toHaveLength(1);
  }
  await waitFor(cancelled);
  expect(screen.queryByRole("alert")).toBeNull();
}
test("leaving a form cancels its running preview", cancelsPreviewOnLeave);

async function exportsShownRows(): Promise<void> {
  await openOrders();
  const filters = [{ column: "price", operator: "ge" as const, value: "200" }];
  const sort = [{ column: "price", descending: true }];
  useWorkspace.getState().setFilters(filters);
  useWorkspace.getState().setSort(sort);
  await press("Export");
  await press("Export file");
  await screen.findByText("Exported 1,234 rows to /out/orders.csv");
  const path = "/out/orders.csv";
  expect(engine.sent("dataset.export")[0]?.parameters).toEqual({
    path,
    replace: true,
    filters,
    sort,
  });
  engine.saveAs = "/out/mine";
  type("Rows", "all");
  type("Format", "parquet");
  await press("Export file");
  function followed(): void {
    expect(engine.sent("dataset.export")[1]?.parameters).toEqual({
      path: "/out/mine.parquet",
      replace: false,
      filters: [],
      sort,
    });
  }
  await waitFor(followed);
  await press("Dismiss");
}
test("an export follows the grid and never replaces a file unasked", exportsShownRows);

async function cancelsSaving(): Promise<void> {
  engine.saveAs = null;
  await openOrders();
  await press("Export");
  await press("Export file");
  await screen.findByRole("button", { name: "Export file" });
  expect(engine.sent("dataset.export")).toEqual([]);
}
test("closing the save dialog exports nothing", cancelsSaving);

async function keepsCharts(): Promise<void> {
  const filters = [{ column: "price", operator: "ge" as const, value: "200" }];
  await openOrders();
  useWorkspace.getState().setFilters(filters);
  await press("Plot");
  await screen.findByRole("img");
  type("Show", "sum");
  await screen.findByRole("img", { name: "Sum of price by region" });
  type("Save as", " Income ");
  await press("Save chart");
  await screen.findByRole("option", { name: "Income" });
  const chart = { kind: "bar", x: "region", y: "price", measure: "sum" };
  expect(engine.sent("chart.save")[0]?.parameters).toEqual({
    name: "Income",
    chart,
    filters,
  });
  await screen.findByRole("button", { name: "Delete saved chart" });
  type("Show", "count");
  expect(screen.queryByRole("button", { name: "Delete saved chart" })).toBeNull();
  useWorkspace.getState().setFilters([]);
  type("Saved charts", "c1");
  await screen.findByRole("img", { name: "Sum of price by region" });
  expect(useWorkspace.getState().filters).toEqual(filters);
  await press("Delete saved chart");
  function gone(): void {
    expect(screen.queryByLabelText("Saved charts")).toBeNull();
  }
  await waitFor(gone);
}
test("a chart can be saved, opened with its filters and deleted", keepsCharts);

async function selectsMarks(): Promise<void> {
  await openOrders();
  await press("Plot");
  await press("East bar");
  const { pick, chart } = useWorkspace.getState();
  expect(pick?.marks).toEqual([{ series: 0, point: 1, x: "East" }]);
  expect(chart.x).toBe("region");
  useWorkspace.getState().selectColumn("price");
  await screen.findByRole("img", { name: "Number of rows by region" });
  expect(useWorkspace.getState().pick).toBe(pick);
  type("Chart type", "histogram");
  expect(useWorkspace.getState().pick).toBeNull();
}
test("chosen marks last until the chart changes", selectsMarks);

async function pressTab(name: string): Promise<void> {
  fireEvent.click(await screen.findByRole("tab", { name }));
}

async function explainsMissingStatistic(): Promise<void> {
  const note = "Skewness and kurtosis are not available: every value is the same.";
  engine.notes.set("dataset.profile_column", [note]);
  await openOrders();
  useWorkspace.getState().selectColumn("price");
  await screen.findByText(note);
}
test("the profile passes on the engine's notes", explainsMissingStatistic);

async function summarisesDataset(): Promise<void> {
  const filters = [{ column: "price", operator: "is_not_null" as const }];
  await openOrders();
  useWorkspace.getState().setFilters(filters);
  await pressTab("Dataset");
  const inspector = await screen.findByRole("complementary", { name: "Inspector" });
  const inside = within(inspector);
  await inside.findByText("Duplicate rows");
  inside.getByText("2 (25.0%)");
  inside.getByText("9 (28.1%)");
  inside.getByText("All blank");
  inside.getByText("Single value");
  inside.getByText("All unique");
  expect(engine.sent("dataset.summarise").at(-1)?.parameters).toEqual({ filters });
  await press("price");
  await inside.findByText("412.8571");
  expect(useWorkspace.getState().column).toBe("price");
}
test("the dataset tab summarises every column", summarisesDataset);

async function recalculatesSummary(): Promise<void> {
  engine.held.add("dataset.summarise");
  await openOrders();
  await pressTab("Dataset");
  await press("Cancel Job dataset.summarise");
  await screen.findByText("The work was cancelled.");
  expect(screen.queryByRole("alert")).toBeNull();
  engine.held.clear();
  await press("Calculate again");
  await screen.findByText("Duplicate rows");
}
test("a cancelled summary can be calculated again", recalculatesSummary);

async function openCorrelation(): Promise<void> {
  await openOrders();
  await press("Plot");
  await pressTab("Correlation");
}

async function opensPair(): Promise<void> {
  await openCorrelation();
  await screen.findByRole("button", { name: "price and qty: 0.82, 7 rows" });
  screen.getByText(/^Pearson over 8 rows/);
  type("Method", "spearman");
  await screen.findByText(/^Spearman over 8 rows/);
  expect(engine.sent("dataset.correlate").at(-1)?.parameters).toEqual({
    method: "spearman",
    filters: [],
  });
  await press("price and qty: 0.82, 7 rows");
  await screen.findByRole("img", { name: "qty against price" });
  expect(engine.sent("dataset.chart").at(-1)?.parameters).toEqual({
    chart: { kind: "scatter", x: "price", y: "qty" },
    filters: [],
  });
}
test("a pair of the chosen method opens its scatter chart", opensPair);

async function replacesRunningCorrelation(): Promise<void> {
  engine.held.add("dataset.correlate");
  await openCorrelation();
  await screen.findByRole("region", { name: "Background work" });
  useWorkspace.getState().setFilters([{ column: "price", operator: "is_null" }]);
  function replaced(): void {
    expect(engine.sent("job.cancel")).toHaveLength(1);
    expect(engine.sent("dataset.correlate")).toHaveLength(2);
  }
  await waitFor(replaced);
  engine.finishAll();
  await screen.findByRole("button", { name: "price and qty: 0.82, 7 rows" });
  expect(screen.queryByText("The work was cancelled.")).toBeNull();
}
test("new filters replace a running correlation", replacesRunningCorrelation);

async function keepsCorrelationWhileCleaning(): Promise<void> {
  engine.held.add("dataset.correlate");
  engine.held.add("clean.remove_duplicates");
  await openCorrelation();
  await press("Remove duplicates");
  await press("Preview");
  await screen.findByRole("button", { name: "Cancel Job clean.remove_duplicates" });
  await press("Cancel");
  function cancelled(): void {
    expect(engine.sent("job.cancel")).toHaveLength(1);
  }
  await waitFor(cancelled);
  await screen.findByRole("button", { name: "Cancel Job dataset.correlate" });
}
test("leaving a form does not stop a correlation", keepsCorrelationWhileCleaning);

async function explainsMissingPairs(): Promise<void> {
  engine.correlation = { ...engine.correlation, columns: ["price"], pairs: [] };
  await openCorrelation();
  await screen.findByText("Correlation needs at least two number columns.");
}
test("a table without two number columns says so", explainsMissingPairs);

async function stopsAbandonedWork(): Promise<void> {
  engine.held.add("dataset.correlate");
  await openCorrelation();
  await screen.findByRole("region", { name: "Background work" });
  await pressTab("Chart");
  function stopped(): void {
    expect(engine.sent("job.cancel")).toHaveLength(1);
  }
  await waitFor(stopped);
  engine.held.clear();
  await pressTab("Correlation");
  await screen.findByRole("button", { name: "price and qty: 0.82, 7 rows" });
}
test("leaving the correlation stops its work", stopsAbandonedWork);

async function openTests(): Promise<void> {
  await openOrders();
  await press("Plot");
  await pressTab("Tests");
}

const GROUP_QUESTION = {
  kind: "two_groups",
  column: "price",
  group: "region",
  first: 800,
  second: 120,
  test: "welch",
};
const ANSWER = "800 averages 42 more than 120 (95% interval: 31 to 53).";

async function answersQuestion(): Promise<void> {
  engine.notes.set("dataset.run_test", ["Left out 1 of 8 rows."]);
  await openTests();
  await screen.findByText(ANSWER);
  screen.getByText("Left out 1 of 8 rows.");
  const effect = screen.getByText("0.62 (medium)");
  const chance = screen.getByText("< 0.0001");
  const order = effect.compareDocumentPosition(chance);
  expect(order).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  screen.getByText("t(28.4) = 7.5");
  expect(engine.sent("dataset.run_test")[0]?.parameters).toEqual({
    question: GROUP_QUESTION,
    filters: [],
  });
}
test("a question is answered with its effect before its p-value", answersQuestion);

async function switchesTest(): Promise<void> {
  await openTests();
  await press("Use Mann-Whitney");
  function resent(): void {
    expect(engine.sent("dataset.run_test").at(-1)?.parameters).toMatchObject({
      question: { ...GROUP_QUESTION, test: "mann_whitney" },
    });
  }
  await waitFor(resent);
}
test("the alternative test is one click away", switchesTest);

function optionsOf(label: string): (string | null)[] {
  const field = screen.getByLabelText<HTMLSelectElement>(label);
  function textOf({ textContent }: HTMLOptionElement): string | null {
    return textContent;
  }
  return Array.from(field.options).map(textOf);
}

async function offersGroups(): Promise<void> {
  await openTests();
  await screen.findByText(ANSWER);
  expect(optionsOf("First group")).toEqual(["800"]);
  expect(optionsOf("Second group")).toEqual(["120"]);
  await press("Swap groups");
  function swapped(): void {
    expect(engine.sent("dataset.run_test").at(-1)?.parameters).toMatchObject({
      question: { first: 120, second: 800 },
    });
  }
  await waitFor(swapped);
}
test("groups come from the chosen column", offersGroups);

async function explainsRefusal(): Promise<void> {
  engine.failures.set("dataset.run_test", "Group 120 has 1 row.");
  await openTests();
  expect((await screen.findByRole("alert")).textContent).toBe("Group 120 has 1 row.");
}
test("a refused test says why", explainsRefusal);

async function replacesQuestion(): Promise<void> {
  engine.held.add("dataset.run_test");
  await openTests();
  await screen.findByRole("region", { name: "Background work" });
  type("Question", "two_numbers");
  function replaced(): void {
    expect(engine.sent("job.cancel")).toHaveLength(1);
    expect(engine.sent("dataset.run_test")).toHaveLength(2);
  }
  await waitFor(replaced);
  expect(screen.queryByText(ANSWER)).toBeNull();
  engine.finishAll();
  await screen.findByText(/^price and qty rise together/);
  expect(screen.queryByText("The work was cancelled.")).toBeNull();
}
test("changing the question replaces a running test", replacesQuestion);

async function waitsForValue(): Promise<void> {
  await openTests();
  await screen.findByText(ANSWER);
  type("Question", "one_average");
  await screen.findByText("Enter the number to compare the average with.");
  type("Compare with", "4");
  type("Compare with", "400");
  expect(engine.sent("dataset.run_test")).toHaveLength(1);
  await press("Compare");
  await screen.findByText(/^price averages 42/);
  expect(engine.sent("dataset.run_test").at(-1)?.parameters).toMatchObject({
    question: { kind: "one_average", column: "price", value: 400, test: "t" },
  });
}
test("a value is compared once it is complete", waitsForValue);

async function listsPairs(): Promise<void> {
  const pair = { first: 800, second: 120, difference: 42, low: 31, high: 53 };
  engine.finding = { ...engine.finding, pairs: [{ ...pair, p_value: 0.03 }] };
  await openTests();
  type("Question", "many_groups");
  await screen.findByText("At least one group's average differs.");
  const table = screen.getByRole("table", { name: "Every two groups" });
  within(table).getByText("31 to 53");
  within(table).getByText("0.03");
}
test("many groups are also compared two by two", listsPairs);

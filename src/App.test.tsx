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
import { CELL, FakeEngine, type SentCall } from "./engine/fake";
import {
  cancelPreviews,
  createQueryClient,
  useFirstPage,
  useSelection,
  type View,
} from "./engine/queries";
import { useEdit } from "./grid/useEdit";
import { useTheme } from "./theme";
import { EMPTY, followSheets, useWorkspace } from "./workspace/store";

function GridStub({ view }: { view: View }): ReactElement {
  useFirstPage(view);
  useSelection(view, useWorkspace().pick);
  const { save } = useEdit(view);
  function editRegion(): void {
    save({ rowId: 0, column: "region", value: "West" }, [0]);
  }
  return (
    <>
      <p>grid</p>
      <button onClick={editRegion}>Edit region</button>
    </>
  );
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
  useTheme.setState({ choice: "dark" });
  localStorage.clear();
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
  await press(/^orders\.csv/);
  await screen.findByText("grid");
}

async function savePlot(name: string): Promise<void> {
  await press("Save plot");
  await screen.findByLabelText("Save as");
  type("Save as", name);
  await press("Save");
  await screen.findByRole("button", { name: `Actions for ${name.trim()}` });
}

async function chooseFor(item: string, action: string): Promise<void> {
  await press(`Actions for ${item}`);
  await choose(action);
}

function sheetNames(): (string | null)[] {
  function textOf({ textContent }: HTMLElement): string | null {
    return textContent;
  }
  const row = screen.queryByRole("tablist", { name: "Sheets" });
  if (row === null) {
    return [];
  }
  return within(row).getAllByRole("tab").map(textOf);
}

async function movePlotOut(): Promise<void> {
  await openPlot();
  await screen.findByRole("img", { name: "Number of rows by region" });
  await press("Move to own sheet");
  await screen.findByRole("tab", { name: "Bar: region", selected: true });
}

function arrangeRows(): Pick<View, "filters" | "sort"> {
  const filters = [{ column: "price", operator: "ge" as const, value: "200" }];
  const sort = [{ column: "price", descending: true }];
  useWorkspace.getState().setFilters(filters);
  useWorkspace.getState().setSort(sort);
  return { filters, sort };
}

async function pressTab(name: string): Promise<void> {
  fireEvent.click(await screen.findByRole("tab", { name }));
}

async function clean(tool: string): Promise<void> {
  await pressTab("Transform");
  await press(tool);
}

async function holdChange(): Promise<void> {
  await clean("Fill blanks");
  await press("Preview");
  await screen.findByRole("button", { name: "Apply change" });
  engine.held.add("clean.fill_blanks");
  await press("Apply change");
}

async function openPlot(): Promise<void> {
  await openOrders();
  await pressTab("Plot");
  await press("Bar");
}

async function choose(name: string): Promise<void> {
  fireEvent.click(await screen.findByRole("menuitem", { name }));
}

async function chooseFile(name: string): Promise<void> {
  await press("File");
  await choose(name);
}

async function pressImport(): Promise<void> {
  await chooseFile("Import CSV…");
}

async function importsAndOpens(): Promise<void> {
  engine.imported = false;
  show();
  await screen.findByText("Open a dataset");
  await pressImport();
  await screen.findByText("grid");
  expect(engine.sent("dataset.import")[0]?.parameters).toEqual({
    path: "/data/orders.csv",
  });
}
test("an imported file opens by itself", importsAndOpens);

async function cancelsPicker(): Promise<void> {
  engine.picked = null;
  show();
  await pressImport();
  function asked(): void {
    expect(engine.asked).toHaveLength(1);
  }
  await waitFor(asked);
  expect(engine.sent("dataset.import")).toEqual([]);
}
test("closing the file picker does nothing", cancelsPicker);

function fileMenu(): HTMLElement | null {
  return screen.queryByRole("menu", { name: "File" });
}

async function closesFileMenu(): Promise<void> {
  show();
  await press("File");
  fireEvent.keyDown(screen.getByRole("menu", { name: "File" }), { key: "Escape" });
  expect(fileMenu()).toBeNull();
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "File" }));
  await press("File");
  fireEvent.click(screen.getByTestId("outside"));
  expect(fileMenu()).toBeNull();
}
test("the File menu closes with Escape or a click outside", closesFileMenu);

async function importsOneFormat(): Promise<void> {
  engine.picked = null;
  show();
  await chooseFile("Import TSV…");
  expect(fileMenu()).toBeNull();
  function asked(): void {
    expect(engine.asked[0]).toMatchObject({
      options: { filters: [{ extensions: ["tsv", "TSV"] }] },
    });
  }
  await waitFor(asked);
}
test("each import option asks for its own format", importsOneFormat);

async function importsWorkbook(): Promise<void> {
  engine.imported = false;
  engine.picked = "/data/sales.xlsx";
  engine.notes.set("dataset.import", ["1 cell (B2) became blank."]);
  show();
  await chooseFile("Import Excel…");
  await screen.findByText("grid");
  expect(engine.asked[0]).toMatchObject({
    options: { filters: [{ extensions: ["xlsx", "xlsm", "XLSX", "XLSM"] }] },
  });
  expect(engine.sent("dataset.import")[0]?.parameters).toEqual({
    path: "/data/sales.xlsx",
  });
  const warning = "sales.xlsx: 1 cell (B2) became blank.";
  await screen.findByText(warning);
  engine.failures.set("file.list_sheets", "It has a password.");
  await chooseFile("Import Excel…");
  await screen.findByText("It has a password.");
  expect(screen.queryByText(warning)).toBeNull();
}
test("a workbook with one sheet opens by itself", importsWorkbook);

async function choosesSheets(): Promise<void> {
  engine.imported = false;
  engine.picked = "/data/sales.xlsx";
  engine.sheets = [
    { name: "Old", hidden: true },
    { name: "Q1", hidden: false },
    { name: "Q2", hidden: false },
  ];
  show();
  await chooseFile("Import Excel…");
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByLabelText<HTMLInputElement>("Q1").checked).toBe(true);
  expect(within(dialog).getByLabelText<HTMLInputElement>(/^Old/).checked).toBe(false);
  fireEvent.keyDown(dialog, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(engine.sent("dataset.import")).toEqual([]);
  await chooseFile("Import Excel…");
  fireEvent.click(await screen.findByLabelText("Q1"));
  expect(
    screen.getByRole<HTMLButtonElement>("button", { name: "Import" }).disabled,
  ).toBe(true);
  fireEvent.click(screen.getByLabelText("Q2"));
  fireEvent.click(screen.getByLabelText("Q1"));
  await press("Import");
  await screen.findByText("Imported 2 sheets. They are in the left bar.");
  function sheetOf({ parameters }: SentCall): unknown {
    return parameters["sheet"];
  }
  expect(engine.sent("dataset.import").map(sheetOf)).toEqual(["Q1", "Q2"]);
  await screen.findByText("grid");
}
test("a workbook with several sheets asks which to import", choosesSheets);

async function reportsFailedImport(): Promise<void> {
  engine.failures.set("dataset.import", "The file is malformed.");
  show();
  await pressImport();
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
  await press("Sort");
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
  await press("Column");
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
  await clean("Fill blanks");
  await screen.findByRole("button", { name: "Preview" });
  expect(screen.queryByText(warning)).toBeNull();
  useWorkspace.getState().setFilters([{ column: "price", operator: "is_null" }]);
  await screen.findByText(warning);
}
test("a change made while filtering says it covers every row", warnsAboutFilteredRows);

async function changesAfterPreview(): Promise<void> {
  await openOrders();
  await clean("Fill blanks");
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
  await clean("Remove duplicates");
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
  await clean("Change type");
  type("New type", "integer");
  await press("Preview");
  await screen.findByText("2 cells cannot become integer.");
  expect(screen.queryByRole("button", { name: "Apply change" })).toBeNull();
}
test("a refused change cannot be applied", explainsRefusedChange);

async function plotsAndRedraws(): Promise<void> {
  await openPlot();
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
}
test("a chart redraws when choices or filters change", plotsAndRedraws);

async function explainsMissingChart(): Promise<void> {
  engine.failures.set("dataset.chart", "The values are too far apart.");
  await openPlot();
  await screen.findByText("The values are too far apart.");
  engine.failures.clear();
  engine.chart = { ...engine.chart, series: [] };
  await press("Histogram");
  await screen.findByText("There are no values to draw.");
}
test("a chart that cannot be drawn says why", explainsMissingChart);

async function cancelsImport(): Promise<void> {
  engine.imported = false;
  engine.held.add("dataset.import");
  show();
  await pressImport();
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
  await pressImport();
  await screen.findByRole("region", { name: "Background work" });
  await press(/^orders\.csv/);
  await press("Filter");
  const before = useWorkspace.getState();
  engine.finishAll();
  function gone(): void {
    expect(screen.queryByRole("region", { name: "Background work" })).toBeNull();
  }
  await waitFor(gone);
  const notice = "orders.csv is ready. Open it from the left bar.";
  expect(useWorkspace.getState()).toEqual({ ...before, notice });
}
test("a finished import does not interrupt other work", leavesUserInPlace);

async function replacesRunningPreview(): Promise<void> {
  engine.held.add("clean.remove_duplicates");
  await openOrders();
  await clean("Remove duplicates");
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
  await clean("Remove duplicates");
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
  const { filters, sort } = arrangeRows();
  await chooseFile("Export data as CSV…");
  await screen.findByText("Exported 1,234 rows to /out/orders.csv");
  const path = "/out/orders.csv";
  expect(engine.sent("dataset.export")[0]?.parameters).toEqual({
    path,
    replace: true,
    filters,
    sort,
  });
  engine.saveAs = "/out/mine";
  await press("File");
  const only = screen.getByRole("menuitemcheckbox", { name: "Only filtered rows" });
  expect(only.getAttribute("aria-checked")).toBe("true");
  fireEvent.click(only);
  expect(only.getAttribute("aria-checked")).toBe("false");
  await choose("Export data as Parquet…");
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

function menuItem(name: string): HTMLButtonElement {
  return screen.getByRole<HTMLButtonElement>("menuitem", { name });
}

async function plotCanBeExported(): Promise<void> {
  function ready(): void {
    expect(menuItem("Export plot as PNG…").disabled).toBe(false);
  }
  await waitFor(ready);
}

async function offersOnlyImports(): Promise<void> {
  engine.imported = false;
  show();
  await press("File");
  expect(menuItem("Import CSV…").disabled).toBe(false);
  expect(menuItem("Export data as CSV…").disabled).toBe(true);
  expect(menuItem("Export plot as SVG…").disabled).toBe(true);
}
test("without data the File menu offers only imports", offersOnlyImports);

async function exportsPicture(): Promise<void> {
  engine.saveAs = null;
  await openOrders();
  await screen.findByRole("img");
  await press("File");
  await plotCanBeExported();
  await choose("Export plot as SVG…");
  function asked(): void {
    expect(engine.asked[0]).toMatchObject({
      options: { filters: [{ extensions: ["svg"] }] },
    });
  }
  await waitFor(asked);
}
test("the File menu exports the plot as an image", exportsPicture);

async function explainsMissingPlot(): Promise<void> {
  await openOrders();
  await press("Hide bottom panel");
  await press("File");
  expect(menuItem("Export plot as PNG…").disabled).toBe(true);
  expect(menuItem("Export data as CSV…").disabled).toBe(false);
  expect(screen.queryByText("Only filtered rows")).toBeNull();
}
test("a plot can only be exported while it is shown", explainsMissingPlot);

async function refusesStaleExport(): Promise<void> {
  await openOrders();
  await screen.findByRole("img");
  engine.held.add("dataset.chart");
  useWorkspace.getState().setFilters([{ column: "price", operator: "is_null" }]);
  await press("File");
  expect(menuItem("Export plot as PNG…").disabled).toBe(true);
  engine.finishAll();
  await plotCanBeExported();
}
test("a plot that is being recalculated cannot be exported", refusesStaleExport);

async function cancelsSaving(): Promise<void> {
  engine.saveAs = null;
  await openOrders();
  await chooseFile("Export data as CSV…");
  function asked(): void {
    expect(engine.asked).toHaveLength(1);
  }
  await waitFor(asked);
  expect(engine.sent("dataset.export")).toEqual([]);
}
test("closing the save dialog exports nothing", cancelsSaving);

async function keepsCharts(): Promise<void> {
  const filters = [{ column: "price", operator: "ge" as const, value: "200" }];
  await openOrders();
  useWorkspace.getState().setFilters(filters);
  await pressTab("Plot");
  await press("Bar");
  await screen.findByRole("img");
  type("Show", "sum");
  await screen.findByRole("img", { name: "Sum of price by region" });
  await savePlot(" Income ");
  function saved(): void {
    expect(useWorkspace.getState().savedChart).toBe("c1");
  }
  await waitFor(saved);
  await press("Bar");
  saved();
  const chart = { kind: "bar", x: "region", y: "price", measure: "sum" };
  expect(engine.sent("chart.save")[0]?.parameters).toEqual({
    name: "Income",
    chart,
    filters,
  });
  useWorkspace.getState().setFilters([]);
  await press(/^Income/);
  await screen.findByRole("tab", { name: "Income", selected: true });
  expect(useWorkspace.getState().filters).toEqual(filters);
  await screen.findByRole("img", { name: "Sum of price by region" });
  await pressTab("orders.csv");
  expect(useWorkspace.getState().filters).toEqual([]);
  await chooseFor("Income", "Delete");
  function gone(): void {
    expect(screen.queryByRole("button", { name: /^Income/ })).toBeNull();
  }
  await waitFor(gone);
  expect(engine.sent("chart.delete")[0]?.parameters).toEqual({ chart_id: "c1" });
  await screen.findByRole("tab", { name: "Bar: region" });
}
test("a saved plot opens on its own sheet and leaves the data alone", keepsCharts);

async function selectsMarks(): Promise<void> {
  await openPlot();
  await press("East bar");
  const { pick, chart } = useWorkspace.getState();
  expect(pick?.marks).toEqual([{ series: 0, point: 1, x: "East" }]);
  expect(chart.x).toBe("region");
  useWorkspace.getState().selectColumn("price");
  await screen.findByRole("img", { name: "Number of rows by region" });
  expect(useWorkspace.getState().pick).toBe(pick);
  await press("Histogram");
  expect(useWorkspace.getState().pick).toBeNull();
}
test("chosen marks last until the chart changes", selectsMarks);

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
  await press("Dataset");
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
  await press("Dataset");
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
  await press("Correlation");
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
  const tab = screen.getByRole("tab", { name: "Plot" });
  expect(tab.getAttribute("aria-selected")).toBe("true");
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
  await clean("Remove duplicates");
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

async function holdCorrelation(): Promise<void> {
  engine.held.add("dataset.correlate");
  await openCorrelation();
  await screen.findByRole("region", { name: "Background work" });
}

async function correlationStops(): Promise<void> {
  function stopped(): void {
    expect(engine.sent("job.cancel")).toHaveLength(1);
  }
  await waitFor(stopped);
  engine.held.clear();
}

async function stopsAbandonedWork(): Promise<void> {
  await holdCorrelation();
  await pressTab("Plot");
  await press("Bar");
  await correlationStops();
  await pressTab("Data");
  await press("Correlation");
  await screen.findByRole("button", { name: "price and qty: 0.82, 7 rows" });
}
test("leaving the correlation stops its work", stopsAbandonedWork);

async function openTests(): Promise<void> {
  await openOrders();
  await press("Tests");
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

async function showsPlotAtFirst(): Promise<void> {
  await openOrders();
  const bottom = await screen.findByRole("region", { name: "Bottom panel" });
  await within(bottom).findByRole("img", { name: "Number of rows by region" });
  screen.getByText("Select a column to see its profile.");
}
test("a plot is shown at the bottom by default", showsPlotAtFirst);

async function keepsResultWhileCleaning(): Promise<void> {
  await openCorrelation();
  await screen.findByRole("table", { name: "Correlation" });
  await clean("Fill blanks");
  await screen.findByRole("button", { name: "Preview" });
  screen.getByRole("table", { name: "Correlation" });
}
test("a result stays while another tool is used", keepsResultWhileCleaning);

async function keepsToolOnSelection(): Promise<void> {
  await openOrders();
  await clean("Fill blanks");
  useWorkspace.getState().selectColumn("price");
  expect(useWorkspace.getState().tool).toBe("fill");
}
test("selecting a column does not close the tool in use", keepsToolOnSelection);

async function keepsFormAcrossTabs(): Promise<void> {
  await openOrders();
  await clean("Fill blanks");
  await screen.findByLabelText("Value");
  type("Value", "7");
  await pressTab("Plot");
  await screen.findByRole("button", { name: "Histogram" });
  expect(screen.queryByRole("button", { name: "Fill blanks" })).toBeNull();
  expect(screen.getByLabelText<HTMLInputElement>("Value").value).toBe("7");
  screen.getByRole("button", { name: "Undo" });
}
test("looking at another tab keeps a half-filled form", keepsFormAcrossTabs);

async function explainsEmptyRibbon(): Promise<void> {
  engine.imported = false;
  show();
  await screen.findByText("Open data to use these tools.");
}
test("the ribbon says that it needs data", explainsEmptyRibbon);

const LAYOUT: Record<string, Record<string, string[]>> = {
  Data: {
    View: ["Filter", "Sort"],
    Describe: ["Cell", "Column", "Dataset"],
    Compare: ["Correlation", "Tests"],
    Keep: ["Save as data"],
  },
  Plot: {
    Type: ["Bar", "Line", "Scatter", "Histogram"],
    Keep: ["Save plot"],
    Place: ["Move to own sheet"],
  },
  Transform: { Clean: ["Fill blanks", "Remove duplicates", "Change type"] },
};

function buttonsOf(group: HTMLElement): (string | null)[] {
  function textOf({ textContent }: HTMLElement): string | null {
    return textContent;
  }
  return within(group).getAllByRole("button").map(textOf);
}

async function groupsTools(): Promise<void> {
  await openOrders();
  for (const [tab, groups] of Object.entries(LAYOUT)) {
    await pressTab(tab);
    const ribbon = within(screen.getByRole("tabpanel", { name: tab }));
    const found: Record<string, (string | null)[]> = {};
    for (const group of ribbon.getAllByRole("group")) {
      found[group.getAttribute("aria-label") ?? ""] = buttonsOf(group);
    }
    expect(found).toEqual(groups);
  }
}
test("every tool is in its place", groupsTools);

async function hidesBottom(): Promise<void> {
  await openOrders();
  await screen.findByRole("img", { name: "Number of rows by region" });
  const grid = screen.getByText("grid");
  await press("Hide bottom panel");
  expect(screen.queryByRole("region", { name: "Bottom panel" })).toBeNull();
  expect(screen.getByText("grid")).toBe(grid);
  await press("Show bottom panel");
  await screen.findByRole("img", { name: "Number of rows by region" });
  await press("Hide bottom panel");
  await press("Correlation");
  await screen.findByRole("table", { name: "Correlation" });
}
test("the bottom panel hides, returns and opens for a new result", hidesBottom);

async function hidesRibbon(): Promise<void> {
  await openOrders();
  const grid = screen.getByText("grid");
  await press("Hide ribbon");
  expect(screen.queryByRole("button", { name: "Filter" })).toBeNull();
  screen.getByRole("button", { name: "Undo" });
  screen.getByRole("button", { name: "Redo" });
  expect(screen.getByText("grid")).toBe(grid);
  await pressTab("Data");
  await screen.findByRole("button", { name: "Filter" });
}
test("the ribbon hides, and choosing a tab brings it back", hidesRibbon);

async function stopsHiddenWork(): Promise<void> {
  await holdCorrelation();
  await press("Hide bottom panel");
  await correlationStops();
  await press("Show bottom panel");
  await screen.findByRole("table", { name: "Correlation" });
  expect(engine.sent("dataset.correlate")).toHaveLength(2);
}
test("hiding the bottom panel stops its work until it returns", stopsHiddenWork);

async function keepsLayoutBetweenDatasets(): Promise<void> {
  await openOrders();
  await clean("Fill blanks");
  await press("Hide bottom panel");
  await press("Hide ribbon");
  useWorkspace.getState().open("d2");
  const { tool, ribbon, ribbonOpen, bottomOpen } = useWorkspace.getState();
  expect({ tool, ribbon, ribbonOpen, bottomOpen }).toEqual({
    tool: "column",
    ribbon: "transform",
    ribbonOpen: false,
    bottomOpen: false,
  });
}
test("another dataset keeps the layout of the window", keepsLayoutBetweenDatasets);

async function reopensForNewResults(): Promise<void> {
  await openOrders();
  const { getState, setState } = useWorkspace;
  function changePlot(): void {
    getState().choose({ x: "price" });
  }
  function changeMethod(): void {
    getState().chooseMethod("spearman");
  }
  function changeTest(): void {
    getState().chooseTest({ value: "3" });
  }
  for (const change of [changePlot, changeMethod, changeTest]) {
    setState({ bottomOpen: false });
    change();
    expect(getState().bottomOpen, change.name).toBe(true);
  }
}
test("a hidden bottom panel returns for every new result", reopensForNewResults);

async function opensImportAfterLookingAround(): Promise<void> {
  engine.imported = false;
  engine.held.add("dataset.import");
  show();
  await pressImport();
  await screen.findByRole("region", { name: "Background work" });
  await pressTab("Plot");
  await press("Hide ribbon");
  engine.finishAll();
  await screen.findByText("grid");
}
test(
  "looking at a tab does not stop an import from opening",
  opensImportAfterLookingAround,
);

async function keepsFormAfterRefusedFilter(): Promise<void> {
  await openOrders();
  await clean("Fill blanks");
  await screen.findByLabelText("Value");
  type("Value", "7");
  engine.failures.set("dataset.read_page", "The filter does not fit the column.");
  useWorkspace
    .getState()
    .setFilters([{ column: "price", operator: "eq", value: "abc" }]);
  function recalculated(): void {
    const { filters } = engine.sent("dataset.chart").at(-1)?.parameters ?? {};
    expect(filters).toHaveLength(1);
  }
  await waitFor(recalculated);
  expect(screen.getByLabelText<HTMLInputElement>("Value").value).toBe("7");
}
test("a refused filter keeps the form in use", keepsFormAfterRefusedFilter);

async function sortsSelectedColumn(): Promise<void> {
  await openOrders();
  await press("Sort");
  await screen.findByLabelText("Column");
  type("Column", "price");
  useWorkspace.getState().selectColumn("region");
  await press("Ascending");
  expect(useWorkspace.getState().sort).toMatchObject([{ column: "region" }]);
}
test("sorting follows the column selected last", sortsSelectedColumn);

async function remembersEachSheet(): Promise<void> {
  engine.copies.push("Copy");
  await openOrders();
  const { getState } = useWorkspace;
  const filters = [{ column: "price", operator: "is_null" as const }];
  getState().setFilters(filters);
  getState().setSort([{ column: "price", descending: true }]);
  getState().selectColumn("price");
  await press("Correlation");
  await press("Hide bottom panel");
  await press(/^Copy/);
  expect(getState()).toMatchObject({ filters: [], sort: [], column: null });
  expect(sheetNames()).toEqual(["orders.csv", "Copy"]);
  await pressTab("orders.csv");
  expect(getState()).toMatchObject({
    filters,
    sort: [{ column: "price" }],
    column: "price",
    result: "correlation",
    bottomOpen: false,
  });
  await press(/^Copy/);
  expect(sheetNames()).toEqual(["orders.csv", "Copy"]);
}
test("each data sheet remembers its own work", remembersEachSheet);

async function closesSheets(): Promise<void> {
  engine.copies.push("Copy");
  await movePlotOut();
  await press(/^Copy/);
  expect(sheetNames()).toEqual(["orders.csv", "Bar: region", "Copy"]);
  await press("Close Bar: region");
  expect(sheetNames()).toEqual(["orders.csv", "Copy"]);
  await screen.findByRole("tab", { name: "Copy", selected: true });
  await press("Close Copy");
  await screen.findByRole("tab", { name: "orders.csv", selected: true });
  await press("Close orders.csv");
  await screen.findByText("Open a dataset");
  expect(sheetNames()).toEqual([]);
  await press(/^orders\.csv/);
  await screen.findByText("grid");
}
test("closing a sheet shows its neighbour and keeps the data", closesSheets);

async function movesPlot(): Promise<void> {
  await movePlotOut();
  expect(screen.queryByText("grid")).toBeNull();
  expect(screen.queryByRole("region", { name: "Bottom panel" })).toBeNull();
  await screen.findByRole("img", { name: "Number of rows by region" });
  const filters = [{ column: "price", operator: "is_null" as const }];
  useWorkspace.getState().setFilters(filters);
  await pressTab("orders.csv");
  expect(useWorkspace.getState()).toMatchObject({ filters: [], bottomOpen: false });
  await pressTab("Bar: region");
  expect(useWorkspace.getState().filters).toEqual(filters);
  await press("Move to bottom panel");
  await screen.findByText("The plot now uses the filters of its data.");
  await screen.findByText("grid");
  await screen.findByRole("region", { name: "Bottom panel" });
  expect(sheetNames()).toEqual(["orders.csv"]);
  expect(useWorkspace.getState()).toMatchObject({ filters: [], datasetId: "d1" });
}
test("a plot moves to its own sheet and back", movesPlot);

async function movesPlotWithoutItsData(): Promise<void> {
  engine.copies.push("Copy");
  await movePlotOut();
  await press("Close orders.csv");
  await press(/^Copy/);
  await pressTab("Bar: region");
  await press("Move to bottom panel");
  expect(sheetNames()).toEqual(["Copy", "orders.csv"]);
  await pressTab("Copy");
  expect(useWorkspace.getState()).toMatchObject({ datasetId: "d2", kind: "data" });
}
test("a plot whose data is closed opens it again", movesPlotWithoutItsData);

async function showsRowsOfPlot(): Promise<void> {
  await movePlotOut();
  const own = [{ column: "qty", operator: "is_not_null" as const }];
  useWorkspace.getState().setFilters(own);
  await pressTab("orders.csv");
  const shown = [{ column: "price", operator: "ge" as const, value: "200" }];
  useWorkspace.getState().setFilters(shown);
  await pressTab("Bar: region");
  function redrawn(): void {
    expect(screen.queryByRole("img")?.closest("[aria-busy=true]")).toBeNull();
    expect(engine.sent("dataset.chart").at(-1)?.parameters).toMatchObject({
      filters: own,
    });
  }
  await screen.findByRole("img");
  await waitFor(redrawn);
  await press("East bar");
  await screen.findByText("1 mark chosen");
  await press("Show rows");
  await screen.findByText("grid");
  function asked(): void {
    expect(engine.sent("dataset.chart_rows").at(-1)?.parameters).toEqual({
      chart: { kind: "bar", x: "region", measure: "count" },
      filters: own,
      marks: [{ series: 0, point: 1, x: "East" }],
      grid_filters: shown,
      sort: [],
    });
  }
  await waitFor(asked);
  useWorkspace.getState().setFilters([]);
  expect(useWorkspace.getState().pick?.marks).toHaveLength(1);
}
test("the rows behind a plot sheet are shown in the data", showsRowsOfPlot);

async function returnsToDataForItsTools(): Promise<void> {
  await movePlotOut();
  await press("Bar");
  expect(sheetNames()).toEqual(["orders.csv", "Bar: region"]);
  expect(useWorkspace.getState().kind).toBe("plot");
  await clean("Fill blanks");
  await screen.findByText("grid");
  expect(useWorkspace.getState()).toMatchObject({ kind: "data", tool: "fill" });
}
test("a tool that needs the data opens its sheet", returnsToDataForItsTools);

async function exportsPlotSheet(): Promise<void> {
  await openPlot();
  await savePlot("Income");
  await chooseFor("Income", "Export");
  await screen.findByRole("menu", { name: "File" });
  await plotCanBeExported();
  await screen.findByRole("tab", { name: "Income", selected: true });
}
test("a saved plot is exported from the left bar", exportsPlotSheet);

async function savesPlotToItsSheet(): Promise<void> {
  await movePlotOut();
  engine.held.add("chart.save");
  await press("Save plot");
  await screen.findByLabelText("Save as");
  await press("Save");
  await pressTab("orders.csv");
  engine.finishAll();
  await screen.findByRole("tab", { name: "Number of rows by region" });
  expect(useWorkspace.getState().savedChart).toBeNull();
}
test("a plot saved while leaving its sheet names that sheet", savesPlotToItsSheet);

async function keepsToolOfOtherSheet(): Promise<void> {
  engine.copies.push("Copy");
  await openOrders();
  await holdChange();
  await press(/^Copy/);
  await press("Remove duplicates");
  engine.finishAll();
  function applied(): void {
    expect(useWorkspace.getState().parked["data d1"]?.tool).toBe("column");
  }
  await waitFor(applied);
  expect(useWorkspace.getState().tool).toBe("duplicates");
}
test("a change applied meanwhile leaves the open sheet alone", keepsToolOfOtherSheet);

async function savesCopy(): Promise<void> {
  engine.copies.push("orders copy");
  await openOrders();
  const { filters, sort } = arrangeRows();
  await chooseFor("orders.csv", "Save a copy");
  const name = await screen.findByLabelText<HTMLInputElement>("Name");
  expect(name.placeholder).toBe("orders copy 2");
  await press("Save");
  await screen.findByText("Saved 1 row as orders copy 2");
  await screen.findByRole("tab", { name: "orders copy 2", selected: true });
  expect(engine.sent("dataset.save_as")[0]?.parameters).toEqual({
    name: "orders copy 2",
    filters,
    sort,
  });
  await pressTab("orders.csv");
  type("Rows", "all");
  type("Name", " All ");
  engine.failures.set("dataset.save_as", "There is already data called All.");
  await press("Save");
  await screen.findByText("There is already data called All.");
  const [, second] = engine.sent("dataset.save_as");
  expect(second?.parameters).toEqual({ name: "All", filters: [], sort });
  expect(screen.getByLabelText<HTMLInputElement>("Name").value).toBe(" All ");
}
test("the rows shown are saved as data of their own", savesCopy);

async function cancelsCopy(): Promise<void> {
  await openOrders();
  engine.held.add("dataset.save_as");
  await press("Save as data");
  await press("Save");
  await press("Cancel Job dataset.save_as");
  await screen.findByRole("button", { name: "Save" });
  expect(screen.queryByRole("alert")).toBeNull();
  expect(sheetNames()).toEqual(["orders.csv"]);
}
test("saving a copy can be cancelled", cancelsCopy);

async function usesMenuFromKeyboard(): Promise<void> {
  await openOrders();
  const opener = screen.getByRole("button", { name: "Actions for orders.csv" });
  fireEvent.click(opener);
  const menu = await screen.findByRole("menu");
  function focused(): string | null | undefined {
    return document.activeElement?.textContent;
  }
  expect(focused()).toBe("Open");
  fireEvent.keyDown(menu, { key: "ArrowUp" });
  expect(focused()).toBe("Delete…");
  fireEvent.keyDown(menu, { key: "ArrowDown" });
  expect(focused()).toBe("Open");
  fireEvent.keyDown(menu, { key: "Escape" });
  expect(screen.queryByRole("menu")).toBeNull();
  expect(document.activeElement).toBe(opener);
  fireEvent.contextMenu(opener);
  const transform = await screen.findByRole("menuitem", { name: "Transform" });
  fireEvent.click(transform);
  await screen.findByRole("tab", { name: "Transform", selected: true });
}
test("the menu of an item works with keys and by right-click", usesMenuFromKeyboard);

async function keepsMovedColumn(): Promise<void> {
  await movePlotOut();
  await press("Histogram");
  const title = "Distribution of price";
  await screen.findByRole("img", { name: title });
  await pressTab("orders.csv");
  useWorkspace.getState().selectColumn("qty");
  await pressTab("Histogram: price");
  await screen.findByRole("img", { name: title });
  await press("Move to bottom panel");
  await screen.findByText("grid");
  await screen.findByRole("img", { name: title });
  expect(useWorkspace.getState().chart).toMatchObject({
    kind: "histogram",
    x: "price",
  });
}
test("a plot keeps its column when it moves down", keepsMovedColumn);

async function keepsPreviewDuringImport(): Promise<void> {
  await openOrders();
  await clean("Fill blanks");
  engine.held.add("dataset.import");
  await pressImport();
  await screen.findByRole("region", { name: "Background work" });
  engine.copies.push("Copy");
  await press("Preview");
  await screen.findByRole("button", { name: "Apply change" });
  engine.finishAll();
  await screen.findByText(/is ready\. Open it from the left bar\./);
  screen.getByRole("button", { name: "Apply change" });
  expect(engine.sent("clean.fill_blanks").map(modeOf)).toEqual(["preview"]);
}
test("a finished import keeps an open preview", keepsPreviewDuringImport);

async function keepsUnfinishedForms(): Promise<void> {
  engine.copies.push("Copy");
  await openOrders();
  await press("Filter");
  type("Column", "price");
  type("Condition", "ge");
  type("Value", "20");
  await press(/^Copy/);
  await press("Filter");
  expect(screen.getByLabelText<HTMLInputElement>("Value").value).toBe("");
  await press("Save as data");
  type("Name", "Second");
  await pressTab("orders.csv");
  expect(screen.getByLabelText<HTMLSelectElement>("Column").value).toBe("price");
  expect(screen.getByLabelText<HTMLSelectElement>("Condition").value).toBe("ge");
  expect(screen.getByLabelText<HTMLInputElement>("Value").value).toBe("20");
  await clean("Fill blanks");
  type("Value", "7");
  await pressTab("Copy");
  expect(screen.getByLabelText<HTMLInputElement>("Name").value).toBe("Second");
  await pressTab("orders.csv");
  expect(screen.getByLabelText<HTMLInputElement>("Value").value).toBe("7");
  await press("Cancel");
  await press("Fill blanks");
  expect(screen.getByLabelText<HTMLInputElement>("Value").value).toBe("");
}
test("a half-filled form waits on its sheet", keepsUnfinishedForms);

async function suggestsFreePlotName(): Promise<void> {
  await openPlot();
  const title = "Number of rows by region";
  await press("Save plot");
  await screen.findByLabelText("Save as");
  await press("Save");
  await chooseFor(title, "Save a copy");
  const name = await screen.findByLabelText<HTMLInputElement>("Save as");
  expect(name.placeholder).toBe(`${title} 2`);
  await press("Save");
  await screen.findByRole("button", { name: `Actions for ${title} 2` });
}
test("a copy of a plot is offered a name that is free", suggestsFreePlotName);

async function reportsUnlistedPlots(): Promise<void> {
  engine.failures.set("chart.list", "The list cannot be read.");
  show();
  const plots = await screen.findByRole("region", { name: "Plots" });
  await within(plots).findByText("The list cannot be read.");
  engine.failures.clear();
  await press("Try again");
  function listed(): void {
    expect(within(plots).queryByRole("alert")).toBeNull();
  }
  await waitFor(listed);
}
test(
  "saved plots that cannot be listed are not reported as none",
  reportsUnlistedPlots,
);

async function opensCopyAfterDismissal(): Promise<void> {
  await openOrders();
  useWorkspace.getState().announce("Something else finished.");
  engine.held.add("dataset.save_as");
  await press("Save as data");
  await press("Save");
  await press("Dismiss");
  engine.finishAll();
  await screen.findByRole("tab", { name: "orders copy", selected: true });
}
test("dismissing a message does not stop a copy from opening", opensCopyAfterDismissal);

async function keepsToolOpenedWhileApplying(): Promise<void> {
  await openOrders();
  await holdChange();
  await press("Remove duplicates");
  type("Keep", "last");
  engine.finishAll();
  function canUndo(): void {
    const undo = screen.getByRole<HTMLButtonElement>("button", { name: "Undo" });
    expect(undo.disabled).toBe(false);
  }
  await waitFor(canUndo);
  expect(useWorkspace.getState().tool).toBe("duplicates");
}
test(
  "a tool opened while a change is applied stays open",
  keepsToolOpenedWhileApplying,
);

async function startsWithEmptyBar(): Promise<void> {
  engine.imported = false;
  show();
  await screen.findByText("Open a dataset");
  const bar = screen.getByRole("navigation", { name: "Saved items" });
  expect(bar.textContent).toBe("");
}
test("the left bar is empty until something is saved", startsWithEmptyBar);

async function profilesOnPlotSheet(): Promise<void> {
  await openPlot();
  await savePlot("Income");
  await press(/^Income/);
  await screen.findByRole("tab", { name: "Income", selected: true });
  await press("Bar");
  const chart = useWorkspace.getState().chart;
  await pressTab("Data");
  await press("Column");
  const field = await screen.findByLabelText<HTMLSelectElement>("Column");
  expect(field.value).toBe("region");
  type("Column", "price");
  await screen.findByText("412.8571");
  expect(useWorkspace.getState()).toMatchObject({ chart, savedChart: "c1" });
  await pressTab("Plot");
  await press("Histogram");
  await screen.findByRole("img", { name: "Distribution of price" });
  await pressTab("Data");
  await press("Column");
  expect((await screen.findByLabelText<HTMLSelectElement>("Column")).value).toBe(
    "price",
  );
}
test("a column can be profiled on a plot sheet", profilesOnPlotSheet);

async function keepsShownRows(): Promise<void> {
  await movePlotOut();
  await press("East bar");
  await press("Show rows");
  await screen.findByText("grid");
  await pressTab("Bar: region");
  await press("Move to bottom panel");
  await screen.findByText("grid");
  expect(useWorkspace.getState().pick).toMatchObject({
    kept: true,
    marks: [{ point: 1 }],
  });
}
test("moving a plot down keeps the rows it highlighted", keepsShownRows);

async function keepsReplacedPlot(): Promise<void> {
  await movePlotOut();
  await pressTab("orders.csv");
  await press("Scatter");
  await screen.findByRole("img", { name: "price against price" });
  type("X axis", "qty");
  await pressTab("Bar: region");
  await press("Move to bottom panel");
  await screen.findByRole("img", { name: "Number of rows by region" });
  await screen.findByText(/The plot that was there now has its own sheet\./);
  expect(sheetNames()).toEqual(["orders.csv", "Scatter: qty"]);
  await pressTab("Scatter: qty");
  await press("Move to bottom panel");
  expect(sheetNames()).toEqual(["orders.csv", "Bar: region"]);
}
test("a plot moved down does not discard the one it replaces", keepsReplacedPlot);

async function choosesTheme(): Promise<void> {
  engine.imported = false;
  show();
  await pressTab("Settings");
  const dark = await screen.findByRole("button", { name: "Dark" });
  expect(dark.getAttribute("aria-pressed")).toBe("true");
  await press("Light");
  expect(dark.getAttribute("aria-pressed")).toBe("false");
  expect(useTheme.getState().choice).toBe("light");
  screen.getByRole("button", { name: "Match system" });
}
test("the theme can be changed without any data", choosesTheme);

async function keepsFormInSettings(): Promise<void> {
  await openOrders();
  await clean("Fill blanks");
  await screen.findByRole("button", { name: "Preview" });
  await pressTab("Settings");
  await press("Light");
  screen.getByRole("button", { name: "Preview" });
  await screen.findByText("grid");
}
test("changing the theme keeps the open form", keepsFormInSettings);

async function offersDividers(): Promise<void> {
  await openOrders();
  screen.getByRole("separator", { name: "Resize left bar" });
  screen.getByRole("separator", { name: "Resize right bar" });
  screen.getByRole("separator", { name: "Resize bottom panel" });
  await press("Hide bottom panel");
  expect(screen.queryByRole("separator", { name: "Resize bottom panel" })).toBeNull();
}
test("the bars and the bottom panel each have a divider to drag", offersDividers);

async function describesCells(): Promise<void> {
  await openOrders();
  const { getState } = useWorkspace;
  await press("Cell");
  await screen.findByText("Select a cell to see its statistics.");
  getState().selectCell({ column: "price", row: 0, range: null });
  expect((await screen.findByLabelText("Value")).textContent).toBe("1250");
  screen.getByText("Row 1 · Int64");
  const [call] = engine.sent("dataset.describe_cell");
  expect(call?.parameters).toEqual({ column: "price", row_id: 0, filters: [] });
  getState().selectCell({ column: "price", row: 5, range: null });
  await screen.findByText("Select a cell to see its statistics.");
}
test("the Cell tool describes the selected cell", describesCells);

async function followsTheSelection(): Promise<void> {
  await openOrders();
  const { getState } = useWorkspace;
  const cell = { column: "price", row: 0, range: null };
  getState().selectCell(cell);
  expect(getState()).toMatchObject({ tool: "cell", column: "price", cell });
  getState().selectColumn("region");
  expect(getState()).toMatchObject({ tool: "column", column: "region", cell: null });
  await press("Filter");
  getState().selectCell(cell);
  expect(getState()).toMatchObject({ tool: "filter", cell });
}
test("a cell opens its statistics unless another tool is in use", followsTheSelection);

async function listsSimilarText(): Promise<void> {
  const similar = [{ value: "east ", count: 3 }];
  const text = { length: 4, stray_spaces: false, similar, similar_values: 1 };
  engine.cell = { ...CELL, value: "East", number: null, text };
  await openOrders();
  useWorkspace.getState().selectCell({ column: "region", row: 0, range: null });
  await screen.findByText('"east "');
}
test("similar text is quoted so that its spaces show", listsSimilarText);

function parametersOf({ parameters }: SentCall): object {
  return parameters;
}

async function describesRanges(): Promise<void> {
  await openOrders();
  const { selectCell, setSort } = useWorkspace.getState();
  const sort = [{ column: "price", descending: true }];
  setSort(sort);
  const columns = ["price", "region"];
  const range = { columns, row: 1, rows: 2 };
  const place = { column: "price", row: 1, range };
  selectCell(place);
  selectCell({ ...place, range: { ...range, rows: 3 } });
  await screen.findByText("Rows 2 to 4 · 2 columns");
  screen.getByText("price to region");
  screen.getByText("1,500");
  expect(engine.sent("dataset.describe_range").map(parametersOf)).toEqual([
    { columns, offset: 1, limit: 3, filters: [], sort },
  ]);
}
test("a range is described once the selection settles", describesRanges);

function editModes(): (string | undefined)[] {
  function modeOf({ executionMode }: SentCall): string {
    return executionMode;
  }
  return engine.sent("clean.edit_cell").map(modeOf);
}

async function editRegion(): Promise<void> {
  await openOrders();
  await press("Edit region");
}

async function holdEdit(): Promise<void> {
  engine.held.add("clean.edit_cell");
  await editRegion();
  function sent(): void {
    expect(editModes()).toEqual(["preview"]);
  }
  await waitFor(sent);
}

async function savesAnEdit(): Promise<void> {
  await editRegion();
  function readNewVersion(): void {
    expect(engine.sent("dataset.read_page").at(-1)?.inputVersion).toBe(2);
  }
  await waitFor(readNewVersion);
  expect(editModes()).toEqual(["preview", "commit"]);
  const [, commit] = engine.sent("clean.edit_cell");
  expect(commit?.previewId).toBe("p1");
  expect(commit?.parameters).toEqual({
    column: "region",
    row_id: 0,
    value: "West",
  });
}
test("saves an edit without asking", savesAnEdit);

async function explainsARefusedEdit(): Promise<void> {
  engine.failures.set("clean.edit_cell", "That does not fit.");
  await editRegion();
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("That does not fit.");
  expect(editModes()).toEqual(["preview"]);
  expect(engine.version).toBe(1);
}
test("shows why an edit was refused", explainsARefusedEdit);

async function startsOneEditAtATime(): Promise<void> {
  await holdEdit();
  await press("Edit region");
  engine.finishAll();
  function committed(): void {
    expect(engine.version).toBe(2);
  }
  await waitFor(committed);
  expect(editModes()).toEqual(["preview", "commit"]);
}
test("starts one edit at a time", startsOneEditAtATime);

async function finishesAfterClosing(): Promise<void> {
  await holdEdit();
  await press("Close orders.csv");
  expect(screen.queryByText("grid")).toBeNull();
  engine.finishAll();
  function committed(): void {
    expect(editModes()).toEqual(["preview", "commit"]);
  }
  await waitFor(committed);
}
test("finishes an edit after its sheet closes", finishesAfterClosing);

async function sparesAnEdit(): Promise<void> {
  await holdEdit();
  await cancelPreviews("d1");
  expect(engine.sent("job.cancel")).toEqual([]);
}
test("cancelling cleaning previews spares an edit", sparesAnEdit);

async function renamesTo(item: string, name: string, key = "Enter"): Promise<void> {
  await chooseFor(item, "Rename");
  const label = `New name for ${item}`;
  type(label, name);
  const field = screen.getByLabelText(label);
  if (key === "Enter") {
    fireEvent.submit(field);
    return;
  }
  fireEvent.keyDown(field, { key });
}

async function renames(): Promise<void> {
  await openPlot();
  await savePlot("Income");
  await renamesTo("orders.csv", "Ignored", "Escape");
  await screen.findByRole("button", { name: "Actions for orders.csv" });
  expect(engine.sent("dataset.rename")).toEqual([]);
  await renamesTo("orders.csv", " Orders 2026 ");
  await screen.findByRole("button", { name: "Actions for Orders 2026" });
  await screen.findByRole("tab", { name: "Orders 2026" });
  await renamesTo("Income", "Revenue");
  await screen.findByRole("button", { name: "Actions for Revenue" });
  expect(engine.sent("chart.rename")[0]?.parameters).toEqual({
    chart_id: "c1",
    name: "Revenue",
  });
  engine.failures.set("dataset.rename", "There is already data called Copy.");
  await renamesTo("Orders 2026", "Copy");
  await screen.findByText("There is already data called Copy.");
  expect(screen.getByLabelText("New name for Orders 2026")).toBeTruthy();
}
test("data and plots can be renamed", renames);

async function deletesData(): Promise<void> {
  await movePlotOut();
  await pressTab("orders.csv");
  await chooseFor("orders.csv", "Delete…");
  const question = await screen.findByRole("alertdialog");
  expect(document.activeElement?.textContent).toBe("Cancel");
  fireEvent.keyDown(question, { key: "Tab", shiftKey: true });
  expect(document.activeElement?.textContent).toBe("Delete");
  fireEvent.keyDown(question, { key: "Tab" });
  expect(document.activeElement?.textContent).toBe("Cancel");
  fireEvent.keyDown(question, { key: "Escape" });
  expect(screen.queryByRole("alertdialog")).toBeNull();
  expect(engine.sent("dataset.delete")).toEqual([]);
  await chooseFor("orders.csv", "Delete…");
  await press("Delete");
  await screen.findByText("Open a dataset");
  function gone(): void {
    expect(screen.queryByRole("button", { name: /^orders/ })).toBeNull();
  }
  await waitFor(gone);
  expect(sheetNames()).toEqual([]);
  expect(engine.sent("dataset.delete")).toHaveLength(1);
}
test("deleting data asks first and closes its sheets", deletesData);

function placeFlaps(): HTMLElement[] {
  const flaps = [...document.querySelectorAll<HTMLElement>("[data-sheet]")];
  function place(flap: HTMLElement, index: number): void {
    const box = new DOMRect(index * 100, 0, 100, 20);
    function measure(): DOMRect {
      return box;
    }
    flap.getBoundingClientRect = measure;
  }
  flaps.forEach(place);
  return flaps;
}

async function reordersSheets(): Promise<void> {
  await movePlotOut();
  expect(sheetNames()).toEqual(["orders.csv", "Bar: region"]);
  const row = screen.getByRole("tablist", { name: "Sheets" });
  const [first] = placeFlaps();
  if (first === undefined) {
    throw new Error("no flap");
  }
  fireEvent.pointerDown(first, { button: 0, clientX: 50 });
  fireEvent.pointerMove(row, { clientX: 53 });
  fireEvent.pointerMove(row, { clientX: 160 });
  fireEvent.pointerUp(row);
  fireEvent.pointerMove(row, { clientX: 10 });
  expect(sheetNames()).toEqual(["Bar: region", "orders.csv"]);
  const keys = { key: "PageUp", ctrlKey: true, shiftKey: true };
  const flap = screen.getByRole("tab", { name: "orders.csv" });
  fireEvent.keyDown(flap, keys);
  fireEvent.keyDown(flap, keys);
  expect(sheetNames()).toEqual(["orders.csv", "Bar: region"]);
  expect(document.activeElement).toBe(flap);
}
test("sheets can be put in another order", reordersSheets);

function restart(): void {
  cleanup();
  useWorkspace.setState(EMPTY);
}

async function reopensSheets(): Promise<void> {
  const stopFollowing = followSheets();
  await movePlotOut();
  await pressTab("orders.csv");
  await pressTab("Data");
  await press("Save as data");
  const { filters, sort } = arrangeRows();
  restart();
  show();
  await screen.findByRole("tab", { name: "orders.csv", selected: true });
  expect(sheetNames()).toEqual(["orders.csv", "Bar: region"]);
  expect(useWorkspace.getState()).toMatchObject({ filters, sort, tool: "column" });
  engine.deleted.add("d1");
  restart();
  show();
  await screen.findByText("Open a dataset");
  localStorage.setItem("sheets", "not valid");
  engine.deleted.clear();
  restart();
  show();
  await screen.findByText("Open a dataset");
  stopFollowing();
}
test("open sheets come back after a restart", reopensSheets);

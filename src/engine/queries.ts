import {
  keepPreviousData,
  MutationCache,
  QueryClient,
  skipToken,
  useIsFetching,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
  type SkipToken,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import { pinned } from "../chart/choices";
import type { ChartImage } from "../chart/image";
import type { Destination } from "../saveFile";
import {
  sheetOf,
  type DrawnChart,
  type Pick,
  type RangePlace,
} from "../workspace/sheets";
import { fileName, isWorkbook } from "../workspace/names";
import { isSameWork, useWorkspace, type Workspace } from "../workspace/store";
import { plural } from "../format";
import { toSelection, type Selection } from "../grid/selection";
import { CancelledError, describeError, run, type Success } from "./client";
import type {
  CellData,
  ChartSpec,
  ColumnInfo,
  CorrelationData,
  DatasetSummary,
  Filter,
  JobInfo,
  Method,
  OperationId,
  PageData,
  Parameters,
  ProfileData,
  Question,
  RangeData,
  Results,
  SavedChart,
  SortKey,
  SummaryData,
  Target,
  TestData,
} from "./contracts";

export const BLOCK_ROWS = 200;
const PAGE_LIFETIME = 60_000;
const POLL_INTERVAL = 500;
export const JOB_KEY = ["job"];
export const EDIT_CELL = "clean.edit_cell";

export interface View {
  target: Target;
  filters: Filter[];
  sort: SortKey[];
}

export interface Shown {
  view: View;
  columns: ColumnInfo[];
}

interface Abortable {
  signal: AbortSignal;
}

interface PageQuery {
  queryKey: readonly unknown[];
  queryFn: () => Promise<PageData>;
  staleTime: number;
  gcTime: number;
}

export function reportFailure(error: unknown): void {
  if (error instanceof CancelledError) {
    return;
  }
  useWorkspace.getState().report(describeError(error));
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, refetchOnWindowFocus: false, networkMode: "always" },
      mutations: { networkMode: "always" },
    },
    mutationCache: new MutationCache({ onError: reportFailure }),
  });
}

function idOf({ dataset_id }: DatasetSummary): string {
  return dataset_id;
}

async function fetchDatasets(): Promise<DatasetSummary[]> {
  const { data } = await run("dataset.list", {});
  useWorkspace.getState().restore(data.datasets.map(idOf));
  return data.datasets;
}

export function useDatasets(): UseQueryResult<DatasetSummary[]> {
  return useQuery({ queryKey: ["datasets"], queryFn: fetchDatasets });
}

export function pageOptions({ target, filters, sort }: View, block: number): PageQuery {
  async function fetchPage(): Promise<PageData> {
    const window = { offset: block * BLOCK_ROWS, limit: BLOCK_ROWS };
    const { data } = await run(
      "dataset.read_page",
      { ...window, filters, sort },
      { target },
    );
    return data;
  }
  return {
    queryKey: ["page", target, filters, sort, block],
    queryFn: fetchPage,
    staleTime: Infinity,
    gcTime: PAGE_LIFETIME,
  };
}

export function useFirstPage(view: View): UseQueryResult<PageData> {
  return useQuery({ ...pageOptions(view, 0), placeholderData: keepPreviousData });
}

export function useAnyPage({ target }: View): UseQueryResult<PageData> {
  return useFirstPage({ target, filters: [], sort: [] });
}

export interface Profile {
  profile: ProfileData;
  notes: string[];
}

type Fetcher<Data> = () => Promise<Data>;

function profileFetcher(
  target: Target,
  column: string,
  filters: Filter[],
): Fetcher<Profile> {
  return async function fetchProfile() {
    const { data, warnings } = await run(
      "dataset.profile_column",
      { column, filters },
      { target },
    );
    return { profile: data, notes: warnings };
  };
}

export function useProfile(
  target: Target,
  column: string | null,
  filters: Filter[],
): UseQueryResult<Profile> {
  let queryFn: Fetcher<Profile> | SkipToken = skipToken;
  if (column !== null) {
    queryFn = profileFetcher(target, column, filters);
  }
  return useQuery({
    queryKey: ["profile", target, column, filters],
    queryFn,
    staleTime: Infinity,
  });
}

function useAnswer<Id extends OperationId>(
  operationId: Id,
  parameters: Parameters,
  target: Target,
): UseQueryResult<Noted<Results[Id]>> {
  async function fetchAnswer(): Promise<Noted<Results[Id]>> {
    const { data, warnings } = await run(operationId, parameters, { target });
    return { data, notes: warnings };
  }
  return useQuery({
    queryKey: [operationId, target, parameters],
    queryFn: fetchAnswer,
    staleTime: Infinity,
    gcTime: PAGE_LIFETIME,
  });
}

export function usePageAt(view: View, row: number): UseQueryResult<PageData> {
  return useQuery(pageOptions(view, Math.floor(row / BLOCK_ROWS)));
}

export function useCell(
  { target, filters }: View,
  column: string,
  rowId: number,
): UseQueryResult<Noted<CellData>> {
  const parameters = { column, row_id: rowId, filters };
  return useAnswer("dataset.describe_cell", parameters, target);
}

export function useRange(
  { target, filters, sort }: View,
  { columns, row: offset, rows: limit }: RangePlace,
): UseQueryResult<Noted<RangeData>> {
  const parameters = { columns, offset, limit, filters, sort };
  return useAnswer("dataset.describe_range", parameters, target);
}

const STOP_INTERVAL = 100;
let stopping: Promise<unknown> = Promise.resolve();

async function pause(): Promise<void> {
  function wait(resolve: (value: unknown) => void): void {
    setTimeout(resolve, STOP_INTERVAL);
  }
  await new Promise(wait);
}

async function stopUntilDone(
  datasetId: string,
  operationId: OperationId,
  work: Promise<unknown>,
): Promise<void> {
  const state = { done: false };
  function finish(): void {
    state.done = true;
  }
  const finished = work.then(finish, finish);
  while (!state.done) {
    await cancelJobs(datasetId, operationId);
    await Promise.race([finished, pause()]);
  }
}

async function runWhileWanted<Id extends OperationId>(
  operationId: Id,
  parameters: Parameters,
  target: Target,
  signal: AbortSignal,
): Promise<Success<Results[Id]>> {
  await stopping;
  signal.throwIfAborted();
  const work = run(operationId, parameters, { target });
  function stop(): void {
    stopping = Promise.allSettled([
      stopping,
      stopUntilDone(target.datasetId, operationId, work),
    ]);
  }
  signal.addEventListener("abort", stop);
  return work;
}

export function useSummary(
  target: Target,
  filters: Filter[],
): UseQueryResult<SummaryData> {
  async function fetchSummary({ signal }: Abortable): Promise<SummaryData> {
    const parameters = { filters };
    const { data } = await runWhileWanted(
      "dataset.summarise",
      parameters,
      target,
      signal,
    );
    return data;
  }
  return useQuery({
    queryKey: [...JOB_KEY, "summary", target, filters],
    queryFn: fetchSummary,
    staleTime: Infinity,
  });
}

export interface Noted<Data> {
  data: Data;
  notes: string[];
}

function useNoted<Id extends OperationId>(
  operationId: Id,
  parameters: Parameters,
  target: Target,
): UseQueryResult<Noted<Results[Id]>> {
  async function fetchNoted({ signal }: Abortable): Promise<Noted<Results[Id]>> {
    const found = await runWhileWanted(operationId, parameters, target, signal);
    return { data: found.data, notes: found.warnings };
  }
  return useQuery({
    queryKey: [...JOB_KEY, operationId, target, parameters],
    queryFn: fetchNoted,
    staleTime: Infinity,
  });
}

export function useCorrelation(
  target: Target,
  method: Method,
  filters: Filter[],
): UseQueryResult<Noted<CorrelationData>> {
  return useNoted("dataset.correlate", { method, filters }, target);
}

export function useTest(
  target: Target,
  question: Question,
  filters: Filter[],
): UseQueryResult<Noted<TestData>> {
  return useNoted("dataset.run_test", { question, filters }, target);
}

function chartFetcher(
  target: Target,
  spec: ChartSpec,
  filters: Filter[],
): Fetcher<DrawnChart> {
  return async function fetchChart() {
    const parameters = { chart: spec, filters };
    const { data, warnings } = await run("dataset.chart", parameters, { target });
    return { target, filters, chart: data, spec, notes: warnings };
  };
}

export function useChart(
  target: Target,
  spec: ChartSpec | null,
  filters: Filter[],
): UseQueryResult<DrawnChart> {
  let queryFn: Fetcher<DrawnChart> | SkipToken = skipToken;
  if (spec !== null) {
    queryFn = chartFetcher(target, spec, filters);
  }
  return useQuery({
    queryKey: ["chart", target, spec, filters],
    queryFn,
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    gcTime: PAGE_LIFETIME,
  });
}

export function useSelection(
  { target, filters, sort }: View,
  pick: Pick | null,
): UseQueryResult<Selection | null> {
  async function fetchRows(): Promise<Selection | null> {
    if (pick === null) {
      return null;
    }
    const { spec, filters: drawnFrom } = pick.drawn;
    const shown = { grid_filters: filters, sort };
    const parameters = { chart: spec, filters: drawnFrom, marks: pick.marks, ...shown };
    const { data } = await run("dataset.chart_rows", parameters, { target });
    return toSelection(data);
  }
  const marks = pick?.marks ?? null;
  const drawing = pick && [pick.drawn.spec, pick.drawn.filters];
  return useQuery({
    queryKey: ["chart rows", target, drawing, marks, filters, sort],
    queryFn: fetchRows,
    staleTime: Infinity,
    gcTime: PAGE_LIFETIME,
  });
}

const SAVED_CHARTS = "saved charts";

export function useSavedCharts(): UseQueryResult<SavedChart[]> {
  async function fetchCharts(): Promise<SavedChart[]> {
    const { data } = await run("chart.list", {});
    return data.charts;
  }
  return useQuery({ queryKey: [SAVED_CHARTS], queryFn: fetchCharts });
}

export function useSaveChart({
  target,
  spec,
  filters,
}: DrawnChart): UseMutationResult<void, Error, string> {
  const client = useQueryClient();
  async function save(name: string): Promise<void> {
    const before = useWorkspace.getState();
    const parameters = { name, chart: spec, filters };
    const { data } = await run("chart.save", parameters, { target });
    await client.invalidateQueries({ queryKey: [SAVED_CHARTS] });
    const id = before.sheet ?? "";
    const now = useWorkspace.getState();
    const current = sheetOf(now, id);
    if (current?.chart === before.chart && current.filters === before.filters) {
      const chart = pinned(before.chart, spec);
      now.change(id, { savedChart: data.chart_id, chart });
    }
    now.finish(id, "savePlot", "savePlot");
  }
  return useMutation({ mutationFn: save });
}

export function useRenameData(target: Target): UseMutationResult<void, Error, string> {
  const refresh = useRefreshDatasets();
  async function rename(name: string): Promise<void> {
    await run("dataset.rename", { name }, { target });
    await refresh();
  }
  return useMutation({ mutationFn: rename });
}

export function useDeleteData(target: Target): UseMutationResult<void, Error, void> {
  const client = useQueryClient();
  const refresh = useRefreshDatasets();
  async function remove(): Promise<void> {
    await run("dataset.delete", {}, { target });
    useWorkspace.getState().forgetData(target.datasetId);
    await refresh();
    await client.invalidateQueries({ queryKey: [SAVED_CHARTS] });
  }
  return useMutation({ mutationFn: remove });
}

export function useRenameChart(
  target: Target,
  chartId: string,
): UseMutationResult<void, Error, string> {
  const client = useQueryClient();
  async function rename(name: string): Promise<void> {
    await run("chart.rename", { chart_id: chartId, name }, { target });
    await client.invalidateQueries({ queryKey: [SAVED_CHARTS] });
  }
  return useMutation({ mutationFn: rename });
}

export function useDeleteChart(target: Target): UseMutationResult<void, Error, string> {
  const client = useQueryClient();
  async function remove(chartId: string): Promise<void> {
    await run("chart.delete", { chart_id: chartId }, { target });
    await client.invalidateQueries({ queryKey: [SAVED_CHARTS] });
    useWorkspace.getState().forgetChart(chartId);
  }
  return useMutation({ mutationFn: remove });
}

export function useExport({
  target,
  filters,
  sort,
}: View): UseMutationResult<void, Error, Destination> {
  async function write(destination: Destination): Promise<void> {
    const parameters = { ...destination, filters, sort };
    const { data } = await run("dataset.export", parameters, { target });
    const rows = plural(data.row_count, "row");
    useWorkspace.getState().announce(`Exported ${rows} to ${destination.path}`);
  }
  return useMutation({ mutationKey: JOB_KEY, mutationFn: write });
}

export function useExportImage(
  target: Target,
): UseMutationResult<void, Error, ChartImage> {
  async function write(image: ChartImage): Promise<void> {
    await run("chart.export_image", { ...image }, { target });
    useWorkspace.getState().announce(`Saved the plot to ${image.path}`);
  }
  return useMutation({ mutationFn: write });
}

export function useRefreshDatasets(): () => Promise<void> {
  const client = useQueryClient();
  return async function refresh() {
    await client.invalidateQueries({ queryKey: ["datasets"] });
  };
}

function openIfIdle(before: Workspace, datasetId: string | null): boolean {
  const idle = datasetId !== null && isSameWork(before, useWorkspace.getState());
  if (idle) {
    before.open(datasetId);
  }
  return idle;
}

export interface Import {
  path: string;
  sheets: (string | null)[];
}

function importNotice(done: string[], opened: boolean, warnings: string[]): string {
  const notes = [...warnings];
  const [only] = done;
  if (only !== undefined && done.length === 1 && !opened) {
    notes.unshift(`${only} is ready. Open it from the left bar.`);
  }
  if (done.length > 1) {
    notes.unshift(
      `Imported ${plural(done.length, "sheet")}. They are in the left bar.`,
    );
  }
  return notes.join(" ");
}

export function useImport(): UseMutationResult<void, Error, Import> {
  const refresh = useRefreshDatasets();
  async function load({ path, sheets }: Import): Promise<void> {
    const before = useWorkspace.getState();
    const done: string[] = [];
    const warnings: string[] = [];
    const failures: string[] = [];
    let opened = false;
    async function bringIn(sheet: string | null): Promise<void> {
      const parameters: Parameters = { path };
      if (sheet !== null) {
        parameters["sheet"] = sheet;
      }
      const found = await run("dataset.import", parameters);
      await refresh();
      const name = sheet ?? fileName(path);
      if (done.length === 0) {
        opened = openIfIdle(before, found.dataset_id);
      }
      done.push(name);
      function label(warning: string): string {
        return `${name}: ${warning}`;
      }
      warnings.push(...found.warnings.map(label));
    }
    async function attempt(sheet: string | null): Promise<boolean> {
      try {
        await bringIn(sheet);
        return true;
      } catch (error) {
        const cancelled = error instanceof CancelledError;
        if (!cancelled) {
          failures.push(describeError(error));
        }
        return !cancelled;
      }
    }
    for (const sheet of sheets) {
      if (!(await attempt(sheet))) {
        break;
      }
    }
    const notice = importNotice(done, opened, warnings);
    if (notice !== "") {
      before.announce(notice);
    }
    if (failures.length > 0) {
      throw new Error(failures.join(" "));
    }
  }
  return useMutation({ mutationKey: JOB_KEY, mutationFn: load });
}

export function useOpenFile(): (path: string) => Promise<void> {
  const { mutate } = useImport();
  return async function openFile(path) {
    const { report, announce, askSheets } = useWorkspace.getState();
    report(null);
    announce(null);
    if (!isWorkbook(path)) {
      mutate({ path, sheets: [null] });
      return;
    }
    const { data } = await run("file.list_sheets", { path });
    if (data.sheets.length > 1) {
      askSheets({ path, sheets: data.sheets });
      return;
    }
    mutate({ path, sheets: [null] });
  };
}

export function useSaveAs({
  target,
  filters,
  sort,
}: View): UseMutationResult<void, Error, string> {
  const refresh = useRefreshDatasets();
  async function save(name: string): Promise<void> {
    const before = useWorkspace.getState();
    const parameters = { name, filters, sort };
    const { data, dataset_id } = await run("dataset.save_as", parameters, { target });
    await refresh();
    openIfIdle(before, dataset_id);
    before.finish(before.sheet ?? "", "saveAs", "saveAs");
    before.announce(`Saved ${plural(data.row_count, "row")} as ${name}`);
  }
  return useMutation({ mutationKey: JOB_KEY, mutationFn: save });
}

export function useRestore(
  target: Target,
): UseMutationResult<void, Error, "undo" | "redo"> {
  const refresh = useRefreshDatasets();
  async function restore(direction: "undo" | "redo"): Promise<void> {
    await run(`dataset.${direction}`, {}, { target });
    await refresh();
  }
  return useMutation({ mutationFn: restore });
}

async function fetchJobs(): Promise<JobInfo[]> {
  const { data } = await run("job.list", {});
  return data.jobs;
}

async function cancelJob({ job_id }: JobInfo): Promise<void> {
  await run("job.cancel", { job_id });
}

export function useWorking(): boolean {
  const changing = useIsMutating({ mutationKey: JOB_KEY });
  const calculating = useIsFetching({ queryKey: JOB_KEY });
  return changing + calculating > 0;
}

export function useJobs(): UseQueryResult<JobInfo[]> {
  return useQuery({
    queryKey: ["jobs"],
    queryFn: fetchJobs,
    refetchInterval: POLL_INTERVAL,
    gcTime: 0,
  });
}

export function useCancel(): UseMutationResult<void, Error, JobInfo> {
  return useMutation({ mutationFn: cancelJob });
}

async function cancelJobs(datasetId: string, operations: string): Promise<void> {
  function concerns({ dataset_id, operation_id }: JobInfo): boolean {
    const asked = dataset_id === datasetId && operation_id.startsWith(operations);
    return asked && operation_id !== EDIT_CELL;
  }
  const jobs = await fetchJobs();
  await Promise.allSettled(jobs.filter(concerns).map(cancelJob));
}

export async function cancelPreviews(datasetId: string): Promise<void> {
  await cancelJobs(datasetId, "clean.");
}

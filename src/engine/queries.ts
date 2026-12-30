import {
  keepPreviousData,
  MutationCache,
  QueryClient,
  useIsFetching,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import type { ChartImage } from "../chart/image";
import type { Destination } from "../saveFile";
import { useWorkspace, type DrawnChart, type Pick } from "../workspace/store";
import { plural } from "../format";
import { toSelection, type Selection } from "../grid/selection";
import { CancelledError, describeError, run, type Success } from "./client";
import type {
  ChartSpec,
  CorrelationData,
  DatasetSummary,
  Filter,
  JobInfo,
  Method,
  OperationId,
  PageData,
  ProfileData,
  SavedChart,
  SortKey,
  SummaryData,
  Target,
} from "./contracts";

export const BLOCK_ROWS = 200;
const PAGE_LIFETIME = 60_000;
const POLL_INTERVAL = 500;
export const JOB_KEY = ["job"];

export interface View {
  target: Target;
  filters: Filter[];
  sort: SortKey[];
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

async function fetchDatasets(): Promise<DatasetSummary[]> {
  const { data } = await run("dataset.list", {});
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

export interface Profile {
  profile: ProfileData;
  notes: string[];
}

export function useProfile(
  target: Target,
  column: string,
  filters: Filter[],
): UseQueryResult<Profile> {
  async function fetchProfile(): Promise<Profile> {
    const { data, warnings } = await run(
      "dataset.profile_column",
      { column, filters },
      { target },
    );
    return { profile: data, notes: warnings };
  }
  return useQuery({
    queryKey: ["profile", target, column, filters],
    queryFn: fetchProfile,
    staleTime: Infinity,
  });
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

async function runWhileWanted<Data>(
  operationId: OperationId,
  { datasetId }: Target,
  signal: AbortSignal,
  start: () => Promise<Data>,
): Promise<Data> {
  await stopping;
  signal.throwIfAborted();
  const work = start();
  function stop(): void {
    stopping = Promise.allSettled([
      stopping,
      stopUntilDone(datasetId, operationId, work),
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
    function start(): Promise<Success<SummaryData>> {
      return run("dataset.summarise", { filters }, { target });
    }
    const { data } = await runWhileWanted("dataset.summarise", target, signal, start);
    return data;
  }
  return useQuery({
    queryKey: [...JOB_KEY, "summary", target, filters],
    queryFn: fetchSummary,
    staleTime: Infinity,
  });
}

export interface Correlation {
  correlation: CorrelationData;
  notes: string[];
}

export function useCorrelation(
  target: Target,
  method: Method,
  filters: Filter[],
): UseQueryResult<Correlation> {
  async function fetchCorrelation({ signal }: Abortable): Promise<Correlation> {
    function start(): Promise<Success<CorrelationData>> {
      return run("dataset.correlate", { method, filters }, { target });
    }
    const { data, warnings } = await runWhileWanted(
      "dataset.correlate",
      target,
      signal,
      start,
    );
    return { correlation: data, notes: warnings };
  }
  return useQuery({
    queryKey: [...JOB_KEY, "correlation", target, method, filters],
    queryFn: fetchCorrelation,
    staleTime: Infinity,
  });
}

export function useChart(
  target: Target,
  spec: ChartSpec,
  filters: Filter[],
): UseQueryResult<DrawnChart> {
  async function fetchChart(): Promise<DrawnChart> {
    const parameters = { chart: spec, filters };
    const { data, warnings } = await run("dataset.chart", parameters, { target });
    return { target, filters, chart: data, spec, notes: warnings };
  }
  return useQuery({
    queryKey: ["chart", target, spec, filters],
    queryFn: fetchChart,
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
    const parameters = { chart: pick.drawn.spec, marks: pick.marks, filters, sort };
    const { data } = await run("dataset.chart_rows", parameters, { target });
    return toSelection(data);
  }
  const marks = pick?.marks ?? null;
  const spec = pick?.drawn.spec ?? null;
  return useQuery({
    queryKey: ["chart rows", target, spec, marks, filters, sort],
    queryFn: fetchRows,
    staleTime: Infinity,
    gcTime: PAGE_LIFETIME,
  });
}

const SAVED_CHARTS = "saved charts";

export function useSavedCharts(target: Target): UseQueryResult<SavedChart[]> {
  async function fetchCharts(): Promise<SavedChart[]> {
    const { data } = await run("chart.list", {}, { target });
    return data.charts;
  }
  return useQuery({
    queryKey: [SAVED_CHARTS, target.datasetId],
    queryFn: fetchCharts,
  });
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
    const { chart, filters: current, nameChart } = useWorkspace.getState();
    if (chart === before.chart && current === before.filters) {
      nameChart(data.chart_id);
    }
  }
  return useMutation({ mutationFn: save });
}

export function useDeleteChart(target: Target): UseMutationResult<void, Error, string> {
  const client = useQueryClient();
  async function remove(chartId: string): Promise<void> {
    await run("chart.delete", { chart_id: chartId }, { target });
    await client.invalidateQueries({ queryKey: [SAVED_CHARTS] });
    useWorkspace.getState().nameChart(null);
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
    useWorkspace.getState().announce(`Saved the chart to ${image.path}`);
  }
  return useMutation({ mutationFn: write });
}

export function useRefreshDatasets(): () => Promise<void> {
  const client = useQueryClient();
  return async function refresh() {
    await client.invalidateQueries({ queryKey: ["datasets"] });
  };
}

export function useImport(): UseMutationResult<void, Error, string> {
  const refresh = useRefreshDatasets();
  async function load(path: string): Promise<void> {
    const before = useWorkspace.getState();
    const { dataset_id } = await run("dataset.import", { path });
    await refresh();
    const untouched = useWorkspace.getState() === before;
    if (dataset_id !== null && untouched) {
      before.open(dataset_id);
    }
  }
  return useMutation({ mutationKey: JOB_KEY, mutationFn: load });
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
  function concerns(job: JobInfo): boolean {
    return job.dataset_id === datasetId && job.operation_id.startsWith(operations);
  }
  const jobs = await fetchJobs();
  await Promise.allSettled(jobs.filter(concerns).map(cancelJob));
}

export async function cancelPreviews(datasetId: string): Promise<void> {
  await cancelJobs(datasetId, "clean.");
}

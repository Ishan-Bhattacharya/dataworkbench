import {
  keepPreviousData,
  MutationCache,
  QueryClient,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import { useWorkspace } from "../workspace/store";
import { CancelledError, describeError, run } from "./client";
import type {
  ChartData,
  ChartSpec,
  DatasetSummary,
  Filter,
  JobInfo,
  PageData,
  ProfileData,
  SortKey,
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

interface PageQuery {
  queryKey: readonly unknown[];
  queryFn: () => Promise<PageData>;
  staleTime: number;
  gcTime: number;
}

function reportFailure(error: unknown): void {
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

export function useProfile(
  target: Target,
  column: string,
  filters: Filter[],
): UseQueryResult<ProfileData> {
  async function fetchProfile(): Promise<ProfileData> {
    const { data } = await run(
      "dataset.profile_column",
      { column, filters },
      { target },
    );
    return data;
  }
  return useQuery({
    queryKey: ["profile", target, column, filters],
    queryFn: fetchProfile,
    staleTime: Infinity,
  });
}

export interface DrawnChart {
  chart: ChartData;
  spec: ChartSpec;
  notes: string[];
}

export function useChart(
  target: Target,
  spec: ChartSpec,
  filters: Filter[],
): UseQueryResult<DrawnChart> {
  async function fetchChart(): Promise<DrawnChart> {
    const parameters = { chart: spec, filters };
    const { data, warnings } = await run("dataset.chart", parameters, { target });
    return { chart: data, spec, notes: warnings };
  }
  return useQuery({
    queryKey: ["chart", target, spec, filters],
    queryFn: fetchChart,
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    gcTime: PAGE_LIFETIME,
  });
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
  return useIsMutating({ mutationKey: JOB_KEY }) > 0;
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

export async function cancelPreviews(datasetId: string): Promise<void> {
  function concerns(job: JobInfo): boolean {
    return job.dataset_id === datasetId;
  }
  const jobs = await fetchJobs();
  await Promise.allSettled(jobs.filter(concerns).map(cancelJob));
}

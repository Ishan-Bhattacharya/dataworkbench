import {
  keepPreviousData,
  MutationCache,
  QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import { useWorkspace } from "../workspace/store";
import { describeError, run } from "./client";
import type {
  DatasetSummary,
  Filter,
  PageData,
  ProfileData,
  SortKey,
  Target,
} from "./contracts";

export const BLOCK_ROWS = 200;
const PAGE_LIFETIME = 60_000;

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

export function useRefreshDatasets(): () => Promise<void> {
  const client = useQueryClient();
  return async function refresh() {
    await client.invalidateQueries({ queryKey: ["datasets"] });
  };
}

export function useImport(): UseMutationResult<void, Error, string> {
  const refresh = useRefreshDatasets();
  const { open } = useWorkspace();
  async function load(path: string): Promise<void> {
    const { dataset_id } = await run("dataset.import", { path });
    await refresh();
    if (dataset_id !== null) {
      open(dataset_id);
    }
  }
  return useMutation({ mutationFn: load });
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

import { invoke } from "@tauri-apps/api/core";

import type {
  OperationId,
  OperationResult,
  Parameters,
  Results,
  Target,
} from "./contracts";

interface Options {
  target?: Target;
  mode?: "execute" | "preview" | "commit" | "discard";
  previewId?: string;
}

export type Success<Data> = OperationResult<Data> & { data: Data };

export class CancelledError extends Error {}

export async function run<Id extends OperationId>(
  operationId: Id,
  parameters: Parameters,
  { target, mode = "execute", previewId }: Options = {},
): Promise<Success<Results[Id]>> {
  const call = {
    operationId,
    parameters,
    datasetId: target?.datasetId ?? null,
    inputVersion: target?.version ?? null,
    executionMode: mode,
    previewId: previewId ?? null,
  };
  const result = await invoke<OperationResult<Results[Id]>>("submit", { call });
  if (result.error?.code === "cancelled") {
    throw new CancelledError(result.error.message);
  }
  if (result.data === null) {
    throw new Error(result.error?.message ?? "The operation failed.");
  }
  return { ...result, data: result.data };
}

export function describeError(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error);
}

import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { CancelledError, run, type Success } from "../engine/client";
import type { ChangeData, CleaningId, Parameters, Target } from "../engine/contracts";
import { cancelPreviews, JOB_KEY, useRefreshDatasets } from "../engine/queries";
import { useWorkspace } from "../workspace/store";

interface Previewed {
  parameters: Parameters;
  previewId: string;
}

export interface ChangeControls {
  preview: (parameters: Parameters) => void;
  commit: () => void;
  discard: () => void;
  result: Success<ChangeData> | undefined;
  busy: boolean;
}

function ignore(): void {
  return undefined;
}

export function useChange(operationId: CleaningId, target: Target): ChangeControls {
  const refresh = useRefreshDatasets();
  const open = useRef<Previewed | null>(null);
  const attempt = useRef(0);
  const computing = useRef(false);
  const stopping = useRef(Promise.resolve());

  async function request(parameters: Parameters): Promise<Success<ChangeData>> {
    const current = attempt.current;
    await stopping.current;
    if (current !== attempt.current) {
      throw new CancelledError();
    }
    const result = await run(operationId, parameters, { target, mode: "preview" });
    if (result.preview_id === null) {
      return result;
    }
    const previewed = { parameters, previewId: result.preview_id };
    if (current !== attempt.current) {
      forget(previewed);
      throw new CancelledError();
    }
    open.current = previewed;
    return result;
  }
  async function compute(parameters: Parameters): Promise<Success<ChangeData>> {
    const current = attempt.current;
    computing.current = true;
    try {
      return await request(parameters);
    } finally {
      if (current === attempt.current) {
        computing.current = false;
      }
    }
  }
  async function apply(): Promise<void> {
    if (open.current === null) {
      return;
    }
    const { parameters, previewId } = open.current;
    const { sheet, tool, finish } = useWorkspace.getState();
    open.current = null;
    await run(operationId, parameters, { target, mode: "commit", previewId });
    await refresh();
    finish(sheet ?? "", tool, "column");
  }
  function forget({ parameters, previewId }: Previewed): void {
    const options = { target, mode: "discard", previewId } as const;
    run(operationId, parameters, options).catch(ignore);
  }
  function drop(): void {
    attempt.current += 1;
    if (computing.current) {
      computing.current = false;
      stopping.current = cancelPreviews(target.datasetId).catch(ignore);
    }
    if (open.current !== null) {
      forget(open.current);
      open.current = null;
    }
  }

  const previewing = useMutation({ mutationKey: JOB_KEY, mutationFn: compute });
  const committing = useMutation({ mutationFn: apply, onError: previewing.reset });

  function dropOnLeave(): () => void {
    return drop;
  }
  useEffect(dropOnLeave, []);

  return {
    preview: previewing.mutate,
    commit: committing.mutate,
    discard() {
      drop();
      previewing.reset();
    },
    result: previewing.data,
    busy: previewing.isPending || committing.isPending,
  };
}

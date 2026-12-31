import {
  useMutation,
  useMutationState,
  useQueryClient,
  type Mutation,
} from "@tanstack/react-query";

import { run } from "../engine/client";
import {
  EDIT_CELL,
  JOB_KEY,
  pageOptions,
  useRefreshDatasets,
  type View,
} from "../engine/queries";
import type { CellEdit } from "./edit";

interface Saving {
  edit: CellEdit;
  view: View;
  blocks: number[];
}

export interface Editing {
  save: (edit: CellEdit, blocks: number[]) => void;
  pending: CellEdit | null;
}

function ignore(): void {
  return undefined;
}

function editOf({ state }: Mutation): CellEdit {
  return (state.variables as Saving).edit;
}

export function useEdit(view: View): Editing {
  const client = useQueryClient();
  const refresh = useRefreshDatasets();
  const mutationKey = [...JOB_KEY, "edit", view.target.datasetId];

  async function write({ edit, view: shown, blocks }: Saving): Promise<void> {
    const { target } = shown;
    const parameters = { column: edit.column, row_id: edit.rowId, value: edit.value };
    const preview = { target, mode: "preview" } as const;
    const { preview_id } = await run(EDIT_CELL, parameters, preview);
    const commit = { target, mode: "commit", previewId: preview_id ?? "" } as const;
    const { output_version } = await run(EDIT_CELL, parameters, commit);
    const version = output_version ?? target.version;
    const next = { ...shown, target: { ...target, version } };
    async function load(block: number): Promise<void> {
      await client.query(pageOptions(next, block)).catch(ignore);
    }
    await Promise.all(blocks.map(load));
    await refresh();
  }

  const { mutate } = useMutation({ mutationKey, mutationFn: write });
  const filters = { mutationKey, status: "pending" } as const;
  const [pending = null] = useMutationState({ filters, select: editOf });
  return {
    pending,
    save(edit, blocks) {
      if (client.isMutating({ mutationKey }) === 0) {
        mutate({ edit, view, blocks });
      }
    },
  };
}

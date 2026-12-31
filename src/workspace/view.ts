import type { DatasetSummary } from "../engine/contracts";
import type { View } from "../engine/queries";
import { useWorkspace } from "./store";

export function useView(dataset: DatasetSummary): View {
  const { filters, sort } = useWorkspace();
  return {
    target: { datasetId: dataset.dataset_id, version: dataset.current_version },
    filters,
    sort,
  };
}

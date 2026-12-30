import { clearMocks, mockIPC, mockWindows } from "@tauri-apps/api/mocks";

import type { ChangeData, OperationId, Parameters, ProfileData } from "./contracts";

export interface SentCall {
  operationId: OperationId;
  parameters: Parameters;
  datasetId: string | null;
  inputVersion: number | null;
  executionMode: string;
  previewId: string | null;
}

export const PROFILE: ProfileData = {
  column: { name: "price", dtype: "Int64" },
  matching_rows: 8,
  count: 7,
  null_count: 1,
  nan_count: 0,
  distinct: 6,
  minimum: 120,
  maximum: 800,
  top_values: [
    { value: 800, count: 2 },
    { value: 120, count: 1 },
  ],
  numeric: {
    mean: 412.85714285714283,
    median: 320,
    std: 286.1,
    sum: "2890",
    histogram: [
      { start: 120, end: 460, count: 5 },
      { start: 460, end: 800, count: 2 },
    ],
  },
};

const CHANGE: ChangeData = {
  rows_before: 8,
  rows_after: 8,
  affected_rows: 1,
  columns: [PROFILE.column],
  sample_columns: ["price"],
  sample: [{ row_id: 2, before: [null], after: [320] }],
};

export class FakeEngine {
  readonly calls: SentCall[] = [];
  readonly failures = new Map<string, string>();
  picked: string | null = "/data/orders.csv";
  version = 1;
  imported = true;

  install(): void {
    mockWindows("main");
    const receive = this.receive.bind(this);
    mockIPC(receive);
  }

  remove(): void {
    clearMocks();
  }

  sent(operationId: OperationId): SentCall[] {
    function matches(call: SentCall): boolean {
      return call.operationId === operationId;
    }
    return this.calls.filter(matches);
  }

  private receive(command: string, payload: unknown): unknown {
    if (command === "plugin:dialog|open") {
      return this.picked;
    }
    const { call } = payload as { call: SentCall };
    this.calls.push(call);
    const problem = this.failures.get(call.operationId);
    const base = { dataset_id: "d1", preview_id: null, warnings: [] };
    if (problem !== undefined) {
      return { ...base, data: null, error: { code: "x", message: problem } };
    }
    const extra = this.follow(call);
    return { ...base, ...extra, data: this.answer(call), error: null };
  }

  private follow(call: SentCall): object {
    if (call.executionMode === "preview") {
      return { preview_id: "p1", warnings: ["Careful."] };
    }
    if (call.executionMode === "commit" || call.operationId === "dataset.redo") {
      this.version += 1;
    }
    if (call.operationId === "dataset.undo") {
      this.version -= 1;
    }
    if (call.operationId === "dataset.import") {
      this.imported = true;
    }
    return {};
  }

  private answer({ operationId }: SentCall): object {
    if (operationId === "dataset.list") {
      return { datasets: this.datasets() };
    }
    if (operationId === "dataset.read_page") {
      const columns = [PROFILE.column, { name: "region", dtype: "String" }];
      const rows = [[250, "East"]];
      return { total_rows: 8, matching_rows: 1, columns, row_ids: [0], rows };
    }
    if (operationId === "dataset.profile_column") {
      return PROFILE;
    }
    return CHANGE;
  }

  private datasets(): object[] {
    if (!this.imported) {
      return [];
    }
    return [
      {
        dataset_id: "d1",
        name: "orders.csv",
        current_version: this.version,
        row_count: 8,
        can_undo: this.version > 1,
        can_redo: this.version === 1,
      },
    ];
  }
}

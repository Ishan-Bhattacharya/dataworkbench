import { clearMocks, mockIPC, mockWindows } from "@tauri-apps/api/mocks";

import type {
  CellData,
  ChangeData,
  ChartData,
  CorrelationData,
  Finding,
  JobInfo,
  OperationId,
  Parameters,
  DatasetSummary,
  ProfileData,
  RangeData,
  SavedChart,
  SheetInfo,
  SummaryData,
} from "./contracts";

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
    p5: 129,
    q1: 200,
    q3: 625,
    p95: 800,
    iqr: 425,
    skewness: 0.3,
    kurtosis: -1.6,
    zeros: 0,
    negatives: 0,
    outliers: 1,
    histogram: [
      { start: 120, end: 460, count: 5 },
      { start: 460, end: 800, count: 2 },
    ],
  },
  text: null,
  span_seconds: null,
  true_count: null,
};

export const CELL: CellData = {
  column: PROFILE.column,
  state: "value",
  value: 1250,
  matching_rows: 8,
  count: 7,
  equal: 1,
  below: 6,
  above: 0,
  percentile: 92.857,
  number: {
    from_mean: 837.1,
    from_median: 930,
    deviations: 2.93,
    low: -437.5,
    high: 1062.5,
    outlier: "high",
  },
  moment: null,
  text: null,
  blank_in_row: null,
  columns_in_row: null,
};

export const RANGE: RangeData = {
  rows: 3,
  cells: 6,
  filled: 5,
  blank: 1,
  nan: 0,
  numbers: { count: 3, sum: 1500, mean: 500, minimum: 250, maximum: 800 },
  dates: null,
};

const SUMMARY: SummaryData = {
  matching_rows: 8,
  duplicate_rows: 2,
  blank_cells: 9,
  columns: [
    { column: PROFILE.column, null_count: 1, distinct: 6, flag: null },
    {
      column: { name: "note", dtype: "String" },
      null_count: 8,
      distinct: 0,
      flag: "blank",
    },
    {
      column: { name: "shop", dtype: "String" },
      null_count: 0,
      distinct: 1,
      flag: "constant",
    },
    {
      column: { name: "id", dtype: "Int64" },
      null_count: 0,
      distinct: 8,
      flag: "unique",
    },
  ],
};

const CORRELATION: CorrelationData = {
  method: "pearson",
  matching_rows: 8,
  columns: ["price", "qty"],
  pairs: [{ x: "price", y: "qty", rows: 7, value: 0.8249, reason: null }],
};

export const FINDING: Finding = {
  statistic_name: "t",
  statistic: 7.5,
  df: [28.4],
  p_value: 0.00002,
  estimate: {
    kind: "difference",
    value: 42,
    low: 31,
    high: 53,
    distance: null,
    method: null,
  },
  effect: { kind: "cohen_d", value: 0.62, size: "medium" },
  groups: [
    { name: 800, rows: 5, mean: 142, median: 140, std: 12 },
    { name: 120, rows: 2, mean: 100, median: 100, std: 9 },
  ],
  pairs: [],
  checks: [
    { kind: "shape", passed: false, detail: "800 is lopsided." },
    { kind: "independence", passed: null, detail: "The data cannot show this." },
  ],
};

export const CHART: ChartData = {
  axis: "category",
  matching_rows: 8,
  plotted_rows: 6,
  categories: ["South", "East"],
  series: [
    { group: "all", name: null, x: ["South", "East"], y: [1600, 570], x_end: [] },
  ],
};

const CHANGE: ChangeData = {
  rows_before: 8,
  rows_after: 8,
  affected_rows: 1,
  columns: [PROFILE.column],
  sample_columns: ["price"],
  sample: [{ row_id: 2, before: [null], after: [320] }],
};

type Finish = (result: object) => void;

export class FakeEngine {
  readonly calls: SentCall[] = [];
  readonly failures = new Map<string, string>();
  picked: string | null = "/data/orders.csv";
  saveAs: string | null = "/out/orders.csv";
  saved: SavedChart[] = [];
  readonly copies: string[] = [];
  readonly names = new Map<string, string>();
  readonly deleted = new Set<string>();
  version = 1;
  chart = CHART;
  cell = CELL;
  correlation = CORRELATION;
  finding = FINDING;
  readonly notes = new Map<OperationId, string[]>();
  imported = true;
  sheets: SheetInfo[] = [{ name: "Q1", hidden: false }];
  readonly asked: unknown[] = [];
  readonly held = new Set<OperationId>();
  private readonly working = new Map<string, { job: JobInfo; finish: Finish }>();

  install(): void {
    mockWindows("main");
    const receive = this.receive.bind(this);
    mockIPC(receive);
  }

  remove(): void {
    this.finishAll();
    clearMocks();
  }

  sent(operationId: OperationId): SentCall[] {
    function matches(call: SentCall): boolean {
      return call.operationId === operationId;
    }
    return this.calls.filter(matches);
  }

  finishAll(): void {
    this.held.clear();
    for (const { job, finish } of this.working.values()) {
      finish(this.respond(this.callOf(job)));
    }
    this.working.clear();
  }

  private callOf({ job_id }: JobInfo): SentCall {
    const call = this.calls[Number(job_id)];
    if (call === undefined) {
      throw new Error("unknown job");
    }
    return call;
  }

  private hold(call: SentCall): Promise<object> {
    const job_id = this.calls.indexOf(call).toString();
    const job: JobInfo = {
      job_id,
      operation_id: call.operationId,
      dataset_id: call.datasetId,
      title: `Job ${call.operationId}`,
      step: "Copying the file",
      fraction: 0.426,
      seconds: 65,
    };
    const { working } = this;
    function wait(finish: Finish): void {
      working.set(job_id, { job, finish });
    }
    return new Promise(wait);
  }

  private cancel(id: string): void {
    const error = { code: "cancelled", message: "The work was cancelled." };
    this.working.get(id)?.finish({ data: null, error });
    this.working.delete(id);
  }

  private receive(command: string, payload: unknown): unknown {
    if (command === "plugin:dialog|open") {
      this.asked.push(payload);
      return this.picked;
    }
    if (command === "plugin:dialog|save") {
      this.asked.push(payload);
      return this.saveAs;
    }
    const { call } = payload as { call: SentCall };
    this.calls.push(call);
    if (this.held.has(call.operationId) && call.executionMode !== "discard") {
      return this.hold(call);
    }
    if (call.operationId === "job.cancel") {
      this.cancel(String(call.parameters["job_id"]));
    }
    return this.respond(call);
  }

  private respond(call: SentCall): object {
    const problem = this.failures.get(call.operationId);
    const base = { dataset_id: "d1", preview_id: null, warnings: [] };
    if (problem !== undefined) {
      return { ...base, data: null, error: { code: "x", message: problem } };
    }
    const warnings = this.notes.get(call.operationId) ?? [];
    const extra = this.follow(call);
    return { ...base, warnings, ...extra, data: this.answer(call), error: null };
  }

  private follow(call: SentCall): object {
    function isKept({ chart_id }: SavedChart): boolean {
      return chart_id !== call.parameters["chart_id"];
    }
    if (call.operationId === "dataset.chart") {
      return { warnings: ["Left out 2 of 8 rows."] };
    }
    if (call.executionMode === "preview") {
      return { preview_id: "p1", warnings: ["Careful."] };
    }
    if (call.executionMode === "commit") {
      this.version += 1;
      return { output_version: this.version };
    }
    if (call.operationId === "dataset.redo") {
      this.version += 1;
    }
    if (call.operationId === "dataset.undo") {
      this.version -= 1;
    }
    if (call.operationId === "dataset.import") {
      this.imported = true;
    }
    if (call.operationId === "chart.save") {
      const { name, ...parameters } = call.parameters;
      const chart_id = `c${(this.saved.length + 1).toString()}`;
      const { datasetId: dataset_id } = call;
      this.saved.push({ chart_id, dataset_id, name, parameters } as SavedChart);
    }
    if (call.operationId === "dataset.save_as") {
      this.copies.push(String(call.parameters["name"]));
      return { dataset_id: `d${(this.copies.length + 1).toString()}` };
    }
    if (call.operationId === "dataset.rename") {
      this.names.set(call.datasetId ?? "", String(call.parameters["name"]));
    }
    if (call.operationId === "dataset.delete") {
      this.deleted.add(call.datasetId ?? "");
    }
    if (call.operationId === "chart.rename") {
      const name = String(call.parameters["name"]);
      this.saved = this.saved.map(rename);
      function rename(saved: SavedChart): SavedChart {
        if (isKept(saved)) {
          return saved;
        }
        return { ...saved, name };
      }
    }
    if (call.operationId === "chart.delete") {
      this.saved = this.saved.filter(isKept);
    }
    return {};
  }

  private answer(call: SentCall): object {
    const { operationId } = call;
    const simple: Partial<Record<OperationId, object>> = {
      "dataset.export": { row_count: 1234 },
      "file.list_sheets": { sheets: this.sheets },
      "chart.list": { charts: [...this.saved] },
      "chart.save": { chart_id: this.saved.at(-1)?.chart_id },
      "dataset.save_as": { row_count: 1 },
      "dataset.chart_rows": {
        matching_rows: 8,
        selected_rows: 2,
        hidden_rows: 1,
        mask: "Aw==",
      },
      "dataset.describe_cell": this.cell,
      "dataset.describe_range": RANGE,
      "dataset.summarise": SUMMARY,
      "dataset.run_test": {
        question: call.parameters["question"],
        matching_rows: 8,
        used_rows: 7,
        finding: this.finding,
      },
      "dataset.correlate": { ...this.correlation, method: call.parameters["method"] },
    };
    if (operationId === "dataset.list") {
      return { datasets: this.datasets() };
    }
    if (operationId === "job.list") {
      const jobs = [];
      for (const { job } of this.working.values()) {
        jobs.push(job);
      }
      return { jobs };
    }
    if (operationId === "dataset.read_page") {
      const columns = [
        PROFILE.column,
        { name: "region", dtype: "String" },
        { name: "qty", dtype: "Int64" },
      ];
      const rows = [[250, "East", 2]];
      return { total_rows: 8, matching_rows: 1, columns, row_ids: [0], rows };
    }
    if (operationId === "dataset.profile_column") {
      return PROFILE;
    }
    if (operationId === "dataset.chart") {
      return this.chart;
    }
    return simple[operationId] ?? CHANGE;
  }

  private datasets(): object[] {
    const { names, deleted } = this;
    function exists({ dataset_id }: DatasetSummary): boolean {
      return !deleted.has(dataset_id);
    }
    function named(dataset: DatasetSummary): DatasetSummary {
      return { ...dataset, name: names.get(dataset.dataset_id) ?? dataset.name };
    }
    return this.allDatasets().filter(exists).map(named);
  }

  private allDatasets(): DatasetSummary[] {
    if (!this.imported) {
      return [];
    }
    function toCopy(name: string, index: number): DatasetSummary {
      return {
        dataset_id: `d${(index + 2).toString()}`,
        name,
        current_version: 1,
        row_count: 1,
        can_undo: false,
        can_redo: false,
      };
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
      ...this.copies.map(toCopy),
    ];
  }
}

export type Json = string | number | boolean | null | Json[] | { [key: string]: Json };

export interface ColumnInfo {
  name: string;
  dtype: string;
}

export interface DatasetSummary {
  dataset_id: string;
  name: string;
  current_version: number;
  row_count: number;
  can_undo: boolean;
  can_redo: boolean;
}

export interface PageData {
  total_rows: number;
  matching_rows: number;
  columns: ColumnInfo[];
  row_ids: number[];
  rows: Json[][];
}

export interface Bin {
  start: number;
  end: number;
  count: number;
}

export interface ValueCount {
  value: Json;
  count: number;
}

export interface NumericSummary {
  mean: Json;
  median: Json;
  std: Json;
  sum: Json;
  p5: Json;
  q1: Json;
  q3: Json;
  p95: Json;
  iqr: number | null;
  skewness: number | null;
  kurtosis: number | null;
  zeros: number;
  negatives: number;
  outliers: number | null;
  histogram: Bin[];
}

export interface TextSummary {
  shortest: number | null;
  longest: number | null;
  mean_length: number | null;
  empty: number;
}

export interface ProfileData {
  column: ColumnInfo;
  matching_rows: number;
  count: number;
  null_count: number;
  nan_count: number;
  distinct: number | null;
  minimum: Json;
  maximum: Json;
  top_values: ValueCount[];
  numeric: NumericSummary | null;
  text: TextSummary | null;
  span_seconds: number | null;
  true_count: number | null;
}

export interface NumberPlace {
  from_mean: number | null;
  from_median: number | null;
  deviations: number | null;
  low: number | null;
  high: number | null;
  outlier: "low" | "high" | "no" | null;
}

export interface MomentPlace {
  weekday: number;
  from_median_seconds: number;
  previous: Json;
  previous_seconds: number | null;
  next: Json;
  next_seconds: number | null;
}

export interface TextDetails {
  length: number;
  stray_spaces: boolean;
  similar: ValueCount[];
  similar_values: number;
}

export interface CellData {
  column: ColumnInfo;
  state: "value" | "blank" | "nan";
  value: Json;
  matching_rows: number;
  count: number;
  equal: number | null;
  below: number | null;
  above: number | null;
  percentile: number | null;
  number: NumberPlace | null;
  moment: MomentPlace | null;
  text: TextDetails | null;
  blank_in_row: number | null;
  columns_in_row: number | null;
}

export interface RangeData {
  rows: number;
  cells: number;
  filled: number;
  blank: number;
  nan: number;
  numbers: {
    count: number;
    sum: Json;
    mean: number | null;
    minimum: Json;
    maximum: Json;
  } | null;
  dates: { count: number; earliest: Json; latest: Json } | null;
}

export interface ColumnSummary {
  column: ColumnInfo;
  null_count: number;
  distinct: number | null;
  flag: "blank" | "constant" | "unique" | null;
}

export interface SummaryData {
  matching_rows: number;
  duplicate_rows: number;
  blank_cells: number;
  columns: ColumnSummary[];
}

export type Method = "pearson" | "spearman";

export interface Pair {
  x: string;
  y: string;
  rows: number;
  value: number | null;
  reason: "too_few" | "constant" | "infinite" | null;
}

export interface CorrelationData {
  method: Method;
  matching_rows: number;
  columns: string[];
  pairs: Pair[];
}

export type SingleTest = "t" | "wilcoxon";
export type TwoTest = "welch" | "student" | "mann_whitney";
export type ManyTest = "welch_anova" | "kruskal";
export type CategoryTest = "chi_square" | "fisher";
export type NumberTest = "pearson" | "spearman";
export type TestName = SingleTest | TwoTest | ManyTest | CategoryTest | NumberTest;

export type Question =
  | { kind: "one_average"; column: string; value: number; test: SingleTest }
  | {
      kind: "two_groups";
      column: string;
      group: string;
      first: Json;
      second: Json;
      test: TwoTest;
    }
  | { kind: "many_groups"; column: string; group: string; test: ManyTest }
  | { kind: "paired"; first: string; second: string; test: SingleTest }
  | { kind: "two_categories"; first: string; second: string; test: CategoryTest }
  | { kind: "two_numbers"; x: string; y: string; test: NumberTest };

export interface Estimate {
  kind: "mean" | "difference" | "correlation" | "odds_ratio";
  value: Json;
  low: Json;
  high: Json;
  distance: Json;
  method: string | null;
}

export type EffectKind =
  "cohen_d" | "rank_biserial" | "omega_squared" | "epsilon_squared" | "cramer_v" | "r";

export interface Effect {
  kind: EffectKind;
  value: number;
  size: "negligible" | "small" | "medium" | "large";
}

export interface TestGroup {
  name: Json;
  rows: number;
  mean: number | null;
  median: number | null;
  std: number | null;
}

export interface GroupPair {
  first: Json;
  second: Json;
  difference: number | null;
  low: number | null;
  high: number | null;
  p_value: number;
}

export interface Check {
  kind: "shape" | "spread" | "expected_counts" | "independence";
  passed: boolean | null;
  detail: string;
}

export interface Finding {
  statistic_name: string | null;
  statistic: number | null;
  df: number[];
  p_value: number;
  estimate: Estimate | null;
  effect: Effect;
  groups: TestGroup[];
  pairs: GroupPair[];
  checks: Check[];
}

export interface TestData {
  question: Question;
  matching_rows: number;
  used_rows: number;
  finding: Finding;
}

export type ChartKind = "bar" | "line" | "scatter" | "histogram";
export type Measure = "count" | "sum" | "mean" | "median" | "min" | "max";

export interface ChartSpec {
  kind: ChartKind;
  x: string;
  y?: string;
  measure?: Measure;
  color?: string;
}

export interface ChartSeries {
  group: "all" | "value" | "other";
  name: Json;
  x: Json[];
  y: Json[];
  x_end: Json[];
}

export interface ChartData {
  axis: "category" | "number" | "time";
  matching_rows: number;
  plotted_rows: number;
  categories: Json[];
  series: ChartSeries[];
}

export interface Mark {
  series: number;
  point: number;
  x: Json;
}

export interface ChartRowsData {
  matching_rows: number;
  selected_rows: number;
  hidden_rows: number;
  mask: string;
}

export interface SavedChart {
  chart_id: string;
  dataset_id: string;
  name: string;
  parameters: { chart: ChartSpec; filters: Filter[] };
}

export interface SampleRow {
  row_id: number;
  before: Json[];
  after: Json[] | null;
}

export interface ChangeData {
  rows_before: number;
  rows_after: number;
  affected_rows: number;
  columns: ColumnInfo[];
  sample_columns: string[];
  sample: SampleRow[];
}

export interface JobInfo {
  job_id: string;
  operation_id: string;
  dataset_id: string | null;
  title: string;
  step: string;
  fraction: number | null;
  seconds: number;
}

export interface SheetInfo {
  name: string;
  hidden: boolean;
}

export interface Results {
  "file.list_sheets": { sheets: SheetInfo[] };
  "dataset.import": { row_count: number; columns: ColumnInfo[] };
  "dataset.list": { datasets: DatasetSummary[] };
  "dataset.read_page": PageData;
  "dataset.profile_column": ProfileData;
  "dataset.describe_cell": CellData;
  "dataset.describe_range": RangeData;
  "dataset.summarise": SummaryData;
  "dataset.correlate": CorrelationData;
  "dataset.run_test": TestData;
  "dataset.chart": ChartData;
  "dataset.chart_rows": ChartRowsData;
  "dataset.save_as": { row_count: number };
  "dataset.export": { row_count: number };
  "dataset.rename": Record<string, never>;
  "dataset.delete": Record<string, never>;
  "chart.save": { chart_id: string };
  "chart.list": { charts: SavedChart[] };
  "chart.rename": Record<string, never>;
  "chart.delete": Record<string, never>;
  "chart.export_image": Record<string, never>;
  "dataset.undo": { current_version: number };
  "dataset.redo": { current_version: number };
  "clean.fill_blanks": ChangeData;
  "clean.remove_duplicates": ChangeData;
  "clean.change_type": ChangeData;
  "clean.edit_cell": ChangeData;
  "job.list": { jobs: JobInfo[] };
  "job.cancel": Record<string, never>;
}

export type OperationId = keyof Results;
export type CleaningId = Extract<OperationId, `clean.${string}`>;

export interface OperationResult<Data> {
  dataset_id: string | null;
  preview_id: string | null;
  output_version: number | null;
  warnings: string[];
  data: Data | null;
  error: { code: string; message: string } | null;
}

export type Parameters = Record<string, unknown>;

export interface Target {
  datasetId: string;
  version: number;
}

export type Operator =
  | "eq"
  | "ne"
  | "gt"
  | "ge"
  | "lt"
  | "le"
  | "contains"
  | "starts_with"
  | "ends_with"
  | "is_null"
  | "is_not_null";

export interface Filter {
  column: string;
  operator: Operator;
  value?: string | boolean;
}

export interface SortKey {
  column: string;
  descending: boolean;
}

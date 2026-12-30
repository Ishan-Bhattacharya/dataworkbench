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
  histogram: Bin[];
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

export interface Results {
  "dataset.import": { row_count: number; columns: ColumnInfo[] };
  "dataset.list": { datasets: DatasetSummary[] };
  "dataset.read_page": PageData;
  "dataset.profile_column": ProfileData;
  "dataset.undo": { current_version: number };
  "dataset.redo": { current_version: number };
  "clean.fill_blanks": ChangeData;
  "clean.remove_duplicates": ChangeData;
  "clean.change_type": ChangeData;
}

export type OperationId = keyof Results;
export type CleaningId = Extract<OperationId, `clean.${string}`>;

export interface OperationResult<Data> {
  dataset_id: string | null;
  preview_id: string | null;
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

import type { ReactElement } from "react";

import type { Filter } from "../engine/contracts";
import { SelectField, type Choice } from "../fields";

export const MATCHING = "matching";
const ALL = "all";
const ROWS: Choice[] = [
  { value: MATCHING, label: "Only filtered rows" },
  { value: ALL, label: "All rows" },
];

export interface RowChoice {
  field: ReactElement | null;
  chosen: Filter[];
}

export function rowChoice(
  filters: Filter[],
  [rows, setRows]: [string, (rows: string) => void],
): RowChoice {
  if (filters.length === 0) {
    return { field: null, chosen: filters };
  }
  const field = (
    <SelectField label="Rows" value={rows} onChange={setRows} choices={ROWS} />
  );
  if (rows === ALL) {
    return { field, chosen: [] };
  }
  return { field, chosen: filters };
}

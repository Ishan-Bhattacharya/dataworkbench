import type { GridCell, GridSelection, Item } from "@glideapps/glide-data-grid";

import type { ColumnInfo, Json, PageData } from "../engine/contracts";
import { BLOCK_ROWS } from "../engine/queries";
import { cellText, kindOf } from "../format";

export interface CellEdit {
  rowId: number;
  column: string;
  value: string | null;
}

function shownText(value: Json): string {
  if (value === null) {
    return "";
  }
  return cellText(value);
}

export interface Origin {
  rowId: number;
  column: string;
  dtype: string;
  before: Json;
}

type PlacedCell = GridCell & { origin?: Origin | null };

export function originAt(
  loaded: Map<number, PageData>,
  columns: ColumnInfo[],
  [at, row]: Item,
): Origin | null {
  const page = loaded.get(Math.floor(row / BLOCK_ROWS));
  const index = row % BLOCK_ROWS;
  const rowId = page?.row_ids[index];
  const before = page?.rows[index]?.[at];
  const column = columns[at];
  if (rowId === undefined || before === undefined || column === undefined) {
    return null;
  }
  return { rowId, column: column.name, dtype: column.dtype, before };
}

export function editFor(origin: Origin, text: string): CellEdit | null {
  const { rowId, column, dtype, before } = origin;
  if (kindOf(dtype) === "other" || text === shownText(before)) {
    return null;
  }
  return { rowId, column, value: text || null };
}

export function placed(
  cell: GridCell,
  origin: Origin | null,
  saving: boolean,
): GridCell {
  let next: PlacedCell = { ...cell, origin };
  if (saving) {
    next = { ...next, allowOverlay: false };
  }
  return next;
}

export function originOf(cell: PlacedCell): Origin | null {
  return cell.origin ?? null;
}

export function cellAt(
  loaded: Map<number, PageData>,
  columns: ColumnInfo[],
  [at, row]: Item,
  pending: CellEdit | null,
): Json | undefined {
  const page = loaded.get(Math.floor(row / BLOCK_ROWS));
  const index = row % BLOCK_ROWS;
  const saving = pending !== null && page?.row_ids[index] === pending.rowId;
  if (saving && columns[at]?.name === pending.column) {
    return pending.value;
  }
  return page?.rows[index]?.[at];
}

export function clearedItem({ current, columns, rows }: GridSelection): Item | null {
  if (current === undefined || columns.length > 0 || rows.length > 0) {
    return null;
  }
  const { width, height } = current.range;
  if (width * height !== 1) {
    return null;
  }
  return current.cell;
}

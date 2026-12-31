import {
  CompactSelection,
  type GridSelection,
  type Rectangle,
} from "@glideapps/glide-data-grid";

import type { ChartRowsData, ColumnInfo } from "../engine/contracts";
import type { CellPlace, RangePlace } from "../workspace/sheets";

const BYTE = 8;

export const NOTHING: GridSelection = {
  columns: CompactSelection.empty(),
  rows: CompactSelection.empty(),
};

function nameOf({ name }: ColumnInfo): string {
  return name;
}

export function rangeOf(area: Rectangle, columns: ColumnInfo[]): RangePlace | null {
  const { x, y, width, height } = area;
  if (width * height <= 1) {
    return null;
  }
  const names = columns.slice(x, x + width).map(nameOf);
  return { columns: names, row: y, rows: height };
}

function areaOf(range: RangePlace, columns: ColumnInfo[], rows: number): Rectangle {
  const x = columns.map(nameOf).indexOf(range.columns[0] ?? "");
  const height = Math.min(range.rows, rows - range.row);
  return { x, y: range.row, width: range.columns.length, height };
}

export function gridSelection(
  place: CellPlace | null,
  columns: ColumnInfo[],
  rows: number,
): GridSelection | null {
  const x = columns.map(nameOf).indexOf(place?.column ?? "");
  if (place === null || x === -1 || place.row >= rows) {
    return null;
  }
  const { row: y } = place;
  let range = { x, y, width: 1, height: 1 };
  if (place.range !== null) {
    range = areaOf(place.range, columns, rows);
  }
  return { ...NOTHING, current: { cell: [x, y], range, rangeStack: [] } };
}

export interface Selection {
  rows: number;
  count: number;
  hidden: number;
  mask: Uint8Array;
}

export function toSelection(data: ChartRowsData): Selection {
  function toCode(character: string): number {
    return character.charCodeAt(0);
  }
  return {
    rows: data.matching_rows,
    count: data.selected_rows,
    hidden: data.hidden_rows,
    mask: Uint8Array.from(atob(data.mask), toCode),
  };
}

export function isSelected({ mask }: Selection, row: number): boolean {
  const byte = mask[Math.floor(row / BYTE)] ?? 0;
  return ((byte >> (row % BYTE)) & 1) === 1;
}

export function neighbour(selection: Selection, from: number, step: 1 | -1): number {
  const { rows } = selection;
  for (let moved = 1; moved <= rows; moved += 1) {
    const row = (from + step * moved + rows * 2) % rows;
    if (isSelected(selection, row)) {
      return row;
    }
  }
  return from;
}

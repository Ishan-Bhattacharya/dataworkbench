import type { ChartRowsData } from "../engine/contracts";

const BYTE = 8;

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

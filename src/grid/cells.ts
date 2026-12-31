import {
  GridCellKind,
  GridColumnIcon,
  type GridCell,
  type GridColumn,
  type Theme,
} from "@glideapps/glide-data-grid";

import { BLOCK_ROWS } from "../engine/queries";
import type { ColumnInfo, Json, SortKey } from "../engine/contracts";
import { cellText, kindOf, type Kind } from "../format";

const DEFAULT_WIDTH = 150;
const ICONS: Record<Kind, GridColumnIcon> = {
  number: GridColumnIcon.HeaderNumber,
  text: GridColumnIcon.HeaderString,
  boolean: GridColumnIcon.HeaderBoolean,
  time: GridColumnIcon.HeaderDate,
  other: GridColumnIcon.HeaderCode,
};

export function toCell(
  value: Json | undefined,
  dtype: string,
  blank: Partial<Theme>,
): GridCell {
  if (value === undefined) {
    return { kind: GridCellKind.Loading, allowOverlay: false };
  }
  const kind = kindOf(dtype);
  if (value === null) {
    return {
      kind: GridCellKind.Text,
      data: "",
      displayData: "NULL",
      allowOverlay: kind !== "other",
      themeOverride: blank,
    };
  }
  const text = cellText(value);
  const shown = {
    kind: GridCellKind.Text,
    data: text,
    displayData: text,
    allowOverlay: true,
  } as const;
  let cell: GridCell = shown;
  if (kind === "other") {
    cell = { ...shown, readonly: true };
  }
  if (kind === "number") {
    return { ...cell, contentAlign: "right" };
  }
  return cell;
}

function sortMark(name: string, sort: SortKey[]): string {
  const [key] = sort;
  if (key?.column !== name) {
    return "";
  }
  if (key.descending) {
    return " ↓";
  }
  return " ↑";
}

export function toColumns(
  columns: ColumnInfo[],
  sort: SortKey[],
  widths: Map<string, number>,
): GridColumn[] {
  function toColumn({ name, dtype }: ColumnInfo): GridColumn {
    return {
      id: name,
      title: `${name}${sortMark(name, sort)}`,
      icon: ICONS[kindOf(dtype)],
      width: widths.get(name) ?? DEFAULT_WIDTH,
    };
  }
  return columns.map(toColumn);
}

export function blocksFor(firstRow: number, rowCount: number): number[] {
  const first = Math.floor(Math.max(0, firstRow) / BLOCK_ROWS);
  const last = Math.floor(Math.max(0, firstRow + rowCount) / BLOCK_ROWS);
  const blocks: number[] = [];
  for (let block = first; block <= last; block += 1) {
    blocks.push(block);
  }
  return blocks;
}

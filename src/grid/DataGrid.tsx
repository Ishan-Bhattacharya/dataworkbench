import {
  CompactSelection,
  DataEditor,
  type GridCell,
  type GridColumn,
  type GridSelection,
  type Item,
  type Rectangle,
  type Theme,
} from "@glideapps/glide-data-grid";
import { useQueries } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactElement } from "react";

import { describeError } from "../engine/client";
import type { Json, PageData } from "../engine/contracts";
import {
  BLOCK_ROWS,
  pageOptions,
  useFirstPage,
  useSelection,
  type View,
} from "../engine/queries";
import { plural } from "../format";
import { sheetOf } from "../workspace/sheets";
import { useWorkspace } from "../workspace/store";
import { blocksFor, toCell, toColumns } from "./cells";
import { nextScroll, ROW_HEIGHT } from "./scroll";
import { isSelected } from "./selection";
import { SelectedRows } from "./SelectedRows";

const SETTLE_MS = 50;
const NOTHING: GridSelection = {
  columns: CompactSelection.empty(),
  rows: CompactSelection.empty(),
};
const THEME: Partial<Theme> = {
  accentColor: "#6d66f2",
  accentLight: "#6d66f226",
  textDark: "#e8eaf1",
  textMedium: "#98a1b5",
  textLight: "#6b7488",
  textHeader: "#c9cede",
  textHeaderSelected: "#ffffff",
  bgIconHeader: "#98a1b5",
  fgIconHeader: "#151a26",
  bgCell: "#151a26",
  bgCellMedium: "#1a2030",
  bgHeader: "#1e2433",
  bgHeaderHasFocus: "#272e40",
  bgHeaderHovered: "#272e40",
  borderColor: "#2a3143",
  horizontalBorderColor: "#232a3a",
  fontFamily: "Inter, system-ui, sans-serif",
};

const HIGHLIGHT: Partial<Theme> = { bgCell: "#37346b", bgCellMedium: "#37346b" };

function pickedColumn(selection: GridSelection): number | undefined {
  return selection.columns.first() ?? selection.current?.cell[0];
}

export function DataGrid({ view }: { view: View }): ReactElement {
  const { selectColumn, pick, sheet, grid } = useWorkspace();
  let current = pick;
  if (pick?.drawn.target.version !== view.target.version) {
    current = null;
  }
  const { data: chosen = null } = useSelection(view, current);
  const frame = useRef<HTMLDivElement>(null);
  const visible = useRef({ y: 0, height: 0, scrollTop: 0 });
  const sought = useRef<number | null>(null);
  const first = useFirstPage(view);
  const [blocks, setBlocks] = useState([0]);
  const [widths, setWidths] = useState(grid.widths);
  const place = useRef(grid);
  const unrestored = useRef(true);
  const [selection, setSelection] = useState(NOTHING);
  const timer = useRef<number>(undefined);

  function toQuery(block: number): ReturnType<typeof pageOptions> {
    return pageOptions(view, block);
  }
  const pages = useQueries({ queries: blocks.map(toQuery) });
  const loaded = new Map<number, PageData>();
  for (const [index, page] of pages.entries()) {
    const block = blocks[index];
    if (block !== undefined && page.data !== undefined) {
      loaded.set(block, page.data);
    }
  }

  function cancelTimer(): void {
    window.clearTimeout(timer.current);
  }
  function leave(): void {
    const now = useWorkspace.getState();
    cancelTimer();
    const shown = sheetOf(now, sheet ?? "")?.pick ?? null;
    now.change(sheet ?? "", { grid: { ...place.current, pick: shown } });
  }
  function cleanUp(): () => void {
    return leave;
  }
  useEffect(cleanUp, []);

  if (first.error !== null) {
    return (
      <p role="alert" className="p-4 text-danger">
        {describeError(first.error)}
      </p>
    );
  }
  if (first.data === undefined) {
    return <p className="p-4 text-muted">Loading rows…</p>;
  }
  const { columns, matching_rows: matching, total_rows: total } = first.data;

  function valueAt([column, row]: Item): Json | undefined {
    const page = loaded.get(Math.floor(row / BLOCK_ROWS));
    return page?.rows[row % BLOCK_ROWS]?.[column];
  }
  function getCell(item: Item): GridCell {
    return toCell(valueAt(item), columns[item[0]]?.dtype ?? "");
  }
  function highlight(row: number): Partial<Theme> | undefined {
    if (chosen !== null && isSelected(chosen, row)) {
      return HIGHLIGHT;
    }
    return undefined;
  }
  function seek(): void {
    const scroller = frame.current?.querySelector(".dvn-scroller");
    if (sought.current === null || !scroller) {
      return;
    }
    const next = nextScroll(sought.current, matching, visible.current, scroller);
    if (next === null) {
      sought.current = null;
      return;
    }
    scroller.scrollTop = next;
  }
  function show(row: number): void {
    sought.current = row;
    seek();
  }
  function restore(scroller: Element): void {
    if (unrestored.current && sought.current === null) {
      scroller.scrollTop = grid.top;
      scroller.scrollLeft = grid.left;
    }
    unrestored.current = false;
  }
  const seen = grid.pick === pick;
  let selected: ReactElement | null = null;
  if (chosen !== null) {
    selected = <SelectedRows selection={chosen} show={show} seen={seen} />;
  }
  function scrolled(range: Rectangle): void {
    function load(): void {
      setBlocks(blocksFor(range.y, range.height));
    }
    const { y, height } = range;
    const scroller = frame.current?.querySelector(".dvn-scroller");
    if (scroller) {
      restore(scroller);
      const { scrollTop, scrollLeft } = scroller;
      visible.current = { y, height, scrollTop };
      place.current = { ...place.current, top: scrollTop, left: scrollLeft };
    }
    seek();
    cancelTimer();
    timer.current = window.setTimeout(load, SETTLE_MS);
  }
  function resized(column: GridColumn, size: number): void {
    const next = new Map(widths).set(column.id ?? column.title, size);
    setWidths(next);
    place.current = { ...place.current, widths: next };
  }
  function select(next: GridSelection): void {
    setSelection(next);
    const picked = columns[pickedColumn(next) ?? -1];
    if (picked !== undefined) {
      selectColumn(picked.name);
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div ref={frame} className="min-h-0 flex-1">
        <DataEditor
          rowHeight={ROW_HEIGHT}
          width="100%"
          height="100%"
          theme={THEME}
          columns={toColumns(columns, view.sort, widths)}
          rows={matching}
          getCellContent={getCell}
          getRowThemeOverride={highlight}
          rowMarkers="number"
          rowSelect="none"
          columnSelect="single"
          rangeSelect="cell"
          gridSelection={selection}
          onGridSelectionChange={select}
          onVisibleRegionChanged={scrolled}
          onColumnResize={resized}
          smoothScrollX
          smoothScrollY
        />
      </div>
      {selected}
      <p className="border-t border-line px-3 py-1.5 text-muted" role="status">
        {matching.toLocaleString("en-US")} of {plural(total, "row")} ·{" "}
        {plural(columns.length, "column")} · version {view.target.version}
      </p>
    </div>
  );
}

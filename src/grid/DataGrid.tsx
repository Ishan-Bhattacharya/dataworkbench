import {
  DataEditor,
  GridCellKind,
  type GridCell,
  type EditableGridCell,
  type GridColumn,
  type GridSelection,
  type Item,
  type Rectangle,
  type Theme,
} from "@glideapps/glide-data-grid";
import { useQueries } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactElement } from "react";

import { describeError } from "../engine/client";
import type { PageData } from "../engine/contracts";
import { pageOptions, useFirstPage, useSelection, type View } from "../engine/queries";
import { plural } from "../format";
import { usePalette } from "../theme";
import { sheetOf } from "../workspace/sheets";
import { useWorkspace } from "../workspace/store";
import { blocksFor, toCell, toColumns } from "./cells";
import {
  cellAt,
  clearedItem,
  editFor,
  originAt,
  originOf,
  placed,
  type Origin,
} from "./edit";
import { toGridTheme } from "./gridTheme";
import { nextScroll, ROW_HEIGHT } from "./scroll";
import { gridSelection, isSelected, NOTHING, rangeOf } from "./selection";
import { SelectedRows } from "./SelectedRows";
import { useEdit } from "./useEdit";

const KEYBINDINGS = { paste: false };
const SETTLE_MS = 50;

export function DataGrid({ view }: { view: View }): ReactElement {
  const { base, blank, highlight: highlighted } = toGridTheme(usePalette());
  const { selectColumn, selectCell, cell, pick, sheet, grid } = useWorkspace();
  let current = pick;
  if (pick?.drawn.target.version !== view.target.version) {
    current = null;
  }
  const { data: chosen = null } = useSelection(view, current);
  const frame = useRef<HTMLDivElement>(null);
  const visible = useRef({ y: 0, height: 0, scrollTop: 0 });
  const sought = useRef<number | null>(null);
  const first = useFirstPage(view);
  const { save, pending } = useEdit(view);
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

  function getCell(item: Item): GridCell {
    const value = cellAt(loaded, columns, item, pending);
    const shownCell = toCell(value, columns[item[0]]?.dtype ?? "", blank);
    const origin = originAt(loaded, columns, item);
    return placed(shownCell, origin, pending !== null);
  }
  function write(origin: Origin | null, text: string): void {
    if (origin === null) {
      return;
    }
    const edit = editFor(origin, text);
    if (edit !== null) {
      save(edit, blocks);
    }
  }
  function edited(_item: Item, typed: EditableGridCell): void {
    if (typed.kind === GridCellKind.Text) {
      write(originOf(typed), typed.data);
    }
  }
  function cleared(chosenCells: GridSelection): boolean {
    const item = clearedItem(chosenCells);
    if (item !== null) {
      write(originAt(loaded, columns, item), "");
    }
    return false;
  }
  function highlight(row: number): Partial<Theme> | undefined {
    if (chosen !== null && isSelected(chosen, row)) {
      return highlighted;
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
  const shown = gridSelection(cell, columns, matching) ?? selection;
  function select(next: GridSelection): void {
    setSelection(next);
    const header = columns[next.columns.first() ?? -1];
    if (header !== undefined) {
      selectColumn(header.name);
      return;
    }
    const { current: place } = next;
    const [at = -1, row = 0] = place?.cell ?? [];
    const column = columns[at]?.name;
    if (place === undefined || column === undefined) {
      selectCell(null);
      return;
    }
    selectCell({ column, row, range: rangeOf(place.range, columns) });
  }

  return (
    <div className="flex h-full flex-col">
      <div ref={frame} className="min-h-0 flex-1">
        <DataEditor
          rowHeight={ROW_HEIGHT}
          width="100%"
          height="100%"
          theme={base}
          columns={toColumns(columns, view.sort, widths)}
          rows={matching}
          getCellContent={getCell}
          getRowThemeOverride={highlight}
          rowMarkers="number"
          rowSelect="none"
          columnSelect="single"
          rangeSelect="rect"
          gridSelection={shown}
          onGridSelectionChange={select}
          onCellEdited={edited}
          onDelete={cleared}
          keybindings={KEYBINDINGS}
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

import { expect, test } from "vitest";

import { nextScroll, ROW_HEIGHT, type VisibleRows } from "./scroll";

const TALLEST = 33_554_432;
const CLIENT = 280;

class FakeGrid {
  scrollTop = 0;
  readonly clientHeight = CLIENT;
  readonly scrollHeight: number;
  private offset = 0;
  private readonly full: number;

  constructor(readonly rows: number) {
    this.full = rows * ROW_HEIGHT + 36;
    this.scrollHeight = Math.min(this.full, TALLEST);
  }

  get visible(): VisibleRows {
    const y = Math.floor((this.scrollTop + this.offset) / ROW_HEIGHT);
    return { y, height: 8, scrollTop: this.scrollTop };
  }

  scroll(next: number): void {
    const furthest = this.scrollHeight - CLIENT;
    const isFar = Math.abs(next - this.scrollTop) > 2000;
    this.scrollTop = next;
    if (isFar || next === 0 || next === furthest) {
      this.offset = ((this.full - CLIENT) * next) / furthest - next;
    }
  }

  seek(row: number): number {
    for (let step = 0; step < 100; step += 1) {
      const next = nextScroll(row, this.rows, this.visible, this);
      if (next === null) {
        return step;
      }
      this.scroll(next);
    }
    throw new Error(`Row ${String(row)} was never reached`);
  }
}

function reachesRows(rows: number): void {
  const grid = new FakeGrid(rows);
  const targets = [0, 5, 70, 22_970, 23_030, 23_100, 80_610, rows - 1, rows - 90, 1];
  for (const row of targets) {
    grid.seek(row);
    const { y, height } = grid.visible;
    expect(row).toBeGreaterThanOrEqual(y);
    expect(row).toBeLessThanOrEqual(y + height);
  }
}
test.each([100_000, 1_000_000, 10_000_000])(
  "every row of %i can be brought into view",
  reachesRows,
);

function staysPut(): void {
  const grid = new FakeGrid(1000);
  expect(grid.seek(4)).toBe(0);
  expect(grid.seek(-1)).toBe(0);
}
test("a visible row does not move the grid", staysPut);

function survivesLateReports(): void {
  const grid = new FakeGrid(1_000_000);
  const late = grid.visible;
  grid.seek(80_000);
  const next = nextScroll(3, grid.rows, late, grid);
  expect(next).toBe(0);
  grid.scroll(0);
  expect(nextScroll(3, grid.rows, late, grid)).toBeNull();
}
test("a late report of the visible rows is not trusted", survivesLateReports);

export const ROW_HEIGHT = 34;
const EXACT_SCROLL = 2000;
const MARGIN_ROWS = 2;

export interface VisibleRows {
  y: number;
  height: number;
  scrollTop: number;
}

export interface Scroller {
  scrollTop: number;
  scrollHeight: number;
  clientHeight: number;
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(Math.max(value, low), high);
}

export function nextScroll(
  row: number,
  rows: number,
  reported: VisibleRows,
  { scrollTop, scrollHeight, clientHeight }: Scroller,
): number | null {
  const furthest = scrollHeight - clientHeight;
  const fullHeight = Math.max(rows * ROW_HEIGHT, scrollHeight) - clientHeight;
  const moved = scrollTop - reported.scrollTop;
  const { height } = reported;
  let y = reported.y + moved / ROW_HEIGHT;
  if (Math.abs(moved) > EXACT_SCROLL) {
    y = (scrollTop * fullHeight) / furthest / ROW_HEIGHT;
  }
  const end = y + height - MARGIN_ROWS;
  if (row < 0 || (row >= y + MARGIN_ROWS && row < end)) {
    return null;
  }
  const wanted = (row - height / 2) * ROW_HEIGHT;
  const jump = clamp((wanted * furthest) / fullHeight, 0, furthest);
  const distance = wanted - y * ROW_HEIGHT;
  const step = scrollTop + clamp(distance, -EXACT_SCROLL, EXACT_SCROLL);
  let next = clamp(step, 0, furthest);
  if (Math.abs(jump - scrollTop) > EXACT_SCROLL) {
    next = jump;
  }
  next = Math.round(next);
  if (next === Math.round(scrollTop)) {
    return null;
  }
  return next;
}

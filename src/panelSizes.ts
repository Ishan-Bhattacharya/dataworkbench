import type { Layout, LayoutChangedMeta } from "react-resizable-panels";

type Side = "left" | "right" | "bottom";

const KEY = "panels";
export const NORMAL_SIZES: Record<Side, string> = {
  left: "16",
  right: "22",
  bottom: "35",
};

function readSaved(): Map<string, unknown> {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return new Map(Object.entries(saved ?? {}));
  } catch {
    return new Map();
  }
}

function sizeOf(side: Side, saved: Map<string, unknown>): number {
  const size = saved.get(side);
  if (typeof size === "number" && size > 0 && size < 100) {
    return size;
  }
  return Number(NORMAL_SIZES[side]);
}

function arrange(main: string, sides: Side[], saved: Map<string, unknown>): Layout {
  const layout: Layout = {};
  let rest = 100;
  for (const side of sides) {
    const size = sizeOf(side, saved);
    layout[side] = size;
    rest -= size;
  }
  layout[main] = rest;
  return layout;
}

export function layoutFor(main: string, sides: Side[]): Layout {
  const layout = arrange(main, sides, readSaved());
  if ((layout[main] ?? 0) > 0) {
    return layout;
  }
  return arrange(main, sides, new Map());
}

export function saveLayout(
  layout: Layout,
  { isUserInteraction }: LayoutChangedMeta,
): void {
  if (!isUserInteraction) {
    return;
  }
  const sizes = readSaved();
  for (const side of Object.keys(NORMAL_SIZES)) {
    sizes.set(side, layout[side] ?? sizes.get(side));
  }
  localStorage.setItem(KEY, JSON.stringify(Object.fromEntries(sizes)));
}

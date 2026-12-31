import { beforeEach, expect, test } from "vitest";

import { layoutFor, saveLayout } from "./panelSizes";

const DRAGGED = { isUserInteraction: true, requestedLayout: {} };

function start(): void {
  localStorage.clear();
}
beforeEach(start);

function startsWithDefaults(): void {
  expect(layoutFor("top", ["bottom"])).toEqual({ top: 65, bottom: 35 });
  expect(layoutFor("middle", ["left", "right"])).toEqual({
    left: 16,
    middle: 62,
    right: 22,
  });
}
test("panels start at their normal sizes", startsWithDefaults);

function keepsEachPanel(): void {
  saveLayout({ left: 20, middle: 50, right: 30 }, DRAGGED);
  saveLayout({ top: 40, bottom: 60 }, DRAGGED);
  saveLayout({ left: 25, middle: 75 }, DRAGGED);
  expect(layoutFor("top", ["bottom"])).toEqual({ top: 40, bottom: 60 });
  expect(layoutFor("middle", ["left"])).toEqual({ left: 25, middle: 75 });
  expect(layoutFor("middle", ["left", "right"])).toEqual({
    left: 25,
    middle: 45,
    right: 30,
  });
}
test("each panel keeps its size whichever others are open", keepsEachPanel);

function savesOnlyDrags(): void {
  saveLayout({ top: 40, bottom: 60 }, { ...DRAGGED, isUserInteraction: false });
  expect(layoutFor("top", ["bottom"])).toEqual({ top: 65, bottom: 35 });
}
test("only sizes set by the user are saved", savesOnlyDrags);

function survivesDamage(): void {
  const damaged = ["{", "null", "7", '{"left":"wide","right":-4,"bottom":400}'];
  for (const saved of damaged) {
    localStorage.setItem("panels", saved);
    expect(layoutFor("top", ["bottom"])).toEqual({ top: 65, bottom: 35 });
    expect(layoutFor("middle", ["left", "right"])).toMatchObject({ middle: 62 });
  }
  localStorage.setItem("panels", '{"left":80,"right":80}');
  expect(layoutFor("middle", ["left", "right"])).toMatchObject({ middle: 62 });
}
test("damaged saved sizes fall back to the normal ones", survivesDamage);

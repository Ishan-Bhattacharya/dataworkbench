import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { followTheme, PALETTES, readChoice, useTheme, type Palette } from "./theme";

type Rgb = [number, number, number];

const system = Object.assign(new EventTarget(), { matches: true });

function openSystem(): typeof system {
  return system;
}

function start(): void {
  localStorage.clear();
  system.matches = true;
  vi.stubGlobal("matchMedia", openSystem);
  useTheme.setState({ choice: "dark" });
  followTheme();
}
beforeEach(start);

function stop(): void {
  vi.unstubAllGlobals();
}
afterEach(stop);

function shown(): { panel: string; scheme: string } {
  const { style } = document.documentElement;
  return { panel: style.getPropertyValue("--panel"), scheme: style.colorScheme };
}

function appliesChoice(): void {
  expect(shown()).toEqual({ panel: PALETTES.dark.panel, scheme: "dark" });
  useTheme.getState().choose("light");
  expect(shown()).toEqual({ panel: PALETTES.light.panel, scheme: "light" });
}
test("choosing a theme recolours the page and native controls", appliesChoice);

function remembersChoice(): void {
  expect(readChoice()).toBe("dark");
  useTheme.getState().choose("system");
  expect(readChoice()).toBe("system");
  localStorage.setItem("theme", "purple");
  expect(readChoice()).toBe("dark");
}
test("the choice is remembered and an unknown one means dark", remembersChoice);

function followsSystem(): void {
  function turn(matches: boolean): void {
    system.matches = matches;
    system.dispatchEvent(Object.assign(new Event("change"), { matches }));
  }
  turn(false);
  expect(shown().scheme).toBe("dark");
  useTheme.getState().choose("system");
  expect(shown().scheme).toBe("light");
  turn(true);
  expect(shown().scheme).toBe("dark");
}
test("match system follows the computer while the app is open", followsSystem);

function channels(color: string): Rgb {
  const value = Number.parseInt(color.slice(1), 16);
  return [Math.floor(value / 65536), Math.floor(value / 256) % 256, value % 256];
}

function linear(channel: number): number {
  const part = channel / 255;
  if (part <= 0.04045) {
    return part / 12.92;
  }
  return ((part + 0.055) / 1.055) ** 2.4;
}

function light([red, green, blue]: Rgb): number {
  return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue);
}

function mix(top: string, below: string, share: number): Rgb {
  const [red, green, blue] = channels(top);
  const [r, g, b] = channels(below);
  const rest = 1 - share;
  return [red * share + r * rest, green * share + g * rest, blue * share + b * rest];
}

function contrast(text: string, behind: Rgb): number {
  const pair = [light(channels(text)), light(behind)];
  return (Math.max(...pair) + 0.05) / (Math.min(...pair) + 0.05);
}

function weakest(palette: Palette): number {
  const { canvas, panel, raised, hovered, ink, muted, faint } = palette;
  const { accent, warn, danger, blank, highlight } = palette;
  const found: number[] = [];
  for (const below of [canvas, panel, raised]) {
    for (const text of [ink, muted, warn, danger]) {
      found.push(contrast(text, channels(below)));
    }
  }
  found.push(
    contrast("#ffffff", channels(accent)),
    contrast(faint, channels(panel)),
    contrast(warn, channels(blank)),
    contrast(ink, channels(highlight)),
    contrast(ink, channels(hovered)),
    contrast(muted, mix(accent, panel, 0.3)),
    contrast(ink, mix(accent, raised, 0.4)),
    contrast(ink, mix(danger, panel, 0.15)),
    contrast(ink, mix("#338ced", panel, 0.6)),
    contrast(ink, mix("#e76624", panel, 0.6)),
  );
  return Math.min(...found);
}

function isReadable(): void {
  expect(weakest(PALETTES.dark)).toBeGreaterThanOrEqual(4.5);
  expect(weakest(PALETTES.light)).toBeGreaterThanOrEqual(4.5);
}
test("text is readable in both themes", isReadable);

function drawsVisibleMarks(): void {
  for (const { series, accent, muted, panel } of Object.values(PALETTES)) {
    for (const color of [...series, accent, muted]) {
      expect(contrast(color, channels(panel))).toBeGreaterThanOrEqual(3);
    }
  }
}
test("plot colours stand out from the background", drawsVisibleMarks);

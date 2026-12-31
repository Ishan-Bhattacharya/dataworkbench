import { create } from "zustand";

export interface Palette {
  canvas: string;
  panel: string;
  raised: string;
  hovered: string;
  line: string;
  ink: string;
  muted: string;
  faint: string;
  accent: string;
  warn: string;
  danger: string;
  blank: string;
  highlight: string;
  series: string[];
}

type ThemeName = "dark" | "light";
export type ThemeChoice = ThemeName | "system";

interface ThemeState {
  choice: ThemeChoice;
  systemIsDark: boolean;
  choose: (choice: ThemeChoice) => void;
}

const KEY = "theme";
const STYLED = [
  "canvas",
  "panel",
  "raised",
  "line",
  "ink",
  "muted",
  "accent",
  "warn",
  "danger",
] as const;

export const PALETTES: Record<ThemeName, Palette> = {
  dark: {
    canvas: "#0f131c",
    panel: "#151a26",
    raised: "#1e2433",
    hovered: "#272e40",
    line: "#2a3143",
    ink: "#e8eaf1",
    muted: "#98a1b5",
    faint: "#838da3",
    accent: "#6a62ee",
    warn: "#e8c468",
    danger: "#f28b8b",
    blank: "#2c2717",
    highlight: "#37346b",
    series: [
      "#338ced",
      "#e76624",
      "#00a888",
      "#d28e05",
      "#e24d8b",
      "#0aac23",
      "#9887ef",
      "#eb6263",
    ],
  },
  light: {
    canvas: "#f3f5f9",
    panel: "#ffffff",
    raised: "#edf0f6",
    hovered: "#e0e5ef",
    line: "#d3d9e5",
    ink: "#1b2130",
    muted: "#4b5366",
    faint: "#69728a",
    accent: "#5a52e0",
    warn: "#855700",
    danger: "#b3262e",
    blank: "#fdf3d7",
    highlight: "#dcd9fb",
    series: [
      "#1f74d1",
      "#d4550f",
      "#008f73",
      "#a86f00",
      "#cf3a78",
      "#07881b",
      "#7a66e0",
      "#d94a4b",
    ],
  },
};

export function readChoice(): ThemeChoice {
  const saved = localStorage.getItem(KEY);
  if (saved === "light" || saved === "system") {
    return saved;
  }
  return "dark";
}

function nameOf({ choice, systemIsDark }: ThemeState): ThemeName {
  if (choice !== "system") {
    return choice;
  }
  if (systemIsDark) {
    return "dark";
  }
  return "light";
}

function build(set: (change: Partial<ThemeState>) => void): ThemeState {
  return {
    choice: readChoice(),
    systemIsDark: true,
    choose(choice) {
      localStorage.setItem(KEY, choice);
      set({ choice });
    },
  };
}

export const useTheme = create<ThemeState>()(build);

function paletteOf(state: ThemeState): Palette {
  return PALETTES[nameOf(state)];
}

export function usePalette(): Palette {
  return useTheme(paletteOf);
}

function paint(state: ThemeState): void {
  const { style } = document.documentElement;
  const palette = paletteOf(state);
  style.colorScheme = nameOf(state);
  for (const name of STYLED) {
    style.setProperty(`--${name}`, palette[name]);
  }
}

export function followTheme(): void {
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  function follow({ matches }: { matches: boolean }): void {
    useTheme.setState({ systemIsDark: matches });
  }
  useTheme.subscribe(paint);
  system.addEventListener("change", follow);
  follow(system);
}

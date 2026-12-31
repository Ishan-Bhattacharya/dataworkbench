import type { Json } from "./engine/contracts";

export type Kind = "number" | "text" | "boolean" | "time" | "other";

const PREFIXES: [string, Kind][] = [
  ["Int", "number"],
  ["UInt", "number"],
  ["Float", "number"],
  ["Decimal", "number"],
  ["String", "text"],
  ["Categorical", "text"],
  ["Enum", "text"],
  ["Boolean", "boolean"],
  ["Date", "time"],
  ["Time", "time"],
];

export function kindOf(dtype: string): Kind {
  function matches([prefix]: [string, Kind]): boolean {
    return dtype.startsWith(prefix);
  }
  return PREFIXES.find(matches)?.[1] ?? "other";
}

export function typeName(dtype: string): string {
  return dtype.replace(/\(.*/s, "");
}

export function cellText(value: Json): string {
  if (typeof value === "string") {
    return value;
  }
  return JSON.stringify(value);
}

function decimal(value: number): string {
  const size = Math.abs(value);
  if (size > Number.MAX_SAFE_INTEGER) {
    return String(value);
  }
  if (size >= 1 || value === 0) {
    return value.toLocaleString("en-US", { maximumFractionDigits: 4 });
  }
  return value.toLocaleString("en-US", { maximumSignificantDigits: 4 });
}

export function statistic(value: Json): string {
  if (value === null) {
    return "–";
  }
  if (typeof value === "number") {
    return decimal(value);
  }
  return cellText(value);
}

export function plural(count: number, noun: string): string {
  const shown = count.toLocaleString("en-US");
  if (count === 1) {
    return `${shown} ${noun}`;
  }
  return `${shown} ${noun}s`;
}

export function formatDuration(seconds: number): string {
  const whole = Math.floor(seconds);
  const rest = twoDigits(whole % 60);
  return `${Math.floor(whole / 60).toString()}:${rest}`;
}

const DAY_SECONDS = 86400;

function twoDigits(value: number): string {
  return value.toString().padStart(2, "0");
}

function clock(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60).toString();
  return `${hours}:${twoDigits(minutes % 60)}:${twoDigits(seconds % 60)}`;
}

export function formatSpan(seconds: number): string {
  if (seconds > 0 && seconds < 1) {
    return `${statistic(seconds)} s`;
  }
  const whole = Math.floor(seconds);
  const days = Math.floor(whole / DAY_SECONDS);
  const rest = whole % DAY_SECONDS;
  if (days === 0) {
    return clock(rest);
  }
  if (rest === 0) {
    return plural(days, "day");
  }
  return `${plural(days, "day")} ${clock(rest)}`;
}

const SMALLEST_SHARE = 0.1;

export function withShare(count: number, total: number): string {
  const shown = count.toLocaleString("en-US");
  if (count === 0) {
    return shown;
  }
  const share = (100 * count) / total;
  if (share < SMALLEST_SHARE) {
    return `${shown} (< ${SMALLEST_SHARE.toString()}%)`;
  }
  return `${shown} (${share.toFixed(1)}%)`;
}

const SMALLEST_CHANCE = 0.0001;

export function pValue(value: number): string {
  if (value < SMALLEST_CHANCE) {
    return `< ${SMALLEST_CHANCE.toString()}`;
  }
  return value.toLocaleString("en-US", { maximumFractionDigits: 4 });
}

export function range(low: Json, high: Json): string {
  return `${statistic(low)} to ${statistic(high)}`;
}

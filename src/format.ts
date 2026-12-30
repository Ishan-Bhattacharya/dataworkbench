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
  const rest = (whole % 60).toString().padStart(2, "0");
  return `${Math.floor(whole / 60).toString()}:${rest}`;
}

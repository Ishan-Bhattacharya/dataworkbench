import { expect, test } from "vitest";

import { baseName, fileName, freeName } from "./names";

function dropsKnownEndings(): void {
  expect(baseName("orders.csv")).toBe("orders");
  expect(baseName("Orders.2026.PARQUET")).toBe("Orders.2026");
  expect(baseName("Sales 2.5 percent")).toBe("Sales 2.5 percent");
}
test("only the ending of a data file is dropped", dropsKnownEndings);

function numbersTakenNames(): void {
  expect(freeName("Copy", [])).toBe("Copy");
  expect(freeName("Copy", ["Copy", "Copy 2"])).toBe("Copy 3");
}
test("a taken name gets the next number", numbersTakenNames);

function readsFileNames(): void {
  expect(fileName("/data/orders.csv")).toBe("orders.csv");
  expect(fileName("C:\\data\\orders.csv")).toBe("orders.csv");
}
test("a file is named without its folder", readsFileNames);

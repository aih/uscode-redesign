import { describe, expect, it } from "vitest";

import { isPinnedReaderRequest, pinnedBudget } from "../src/lib/pinned";

const pinned = (path: string) => isPinnedReaderRequest(new URL(path, "http://reader.test"));

describe("isPinnedReaderRequest", () => {
  it("counts a provision at a named release point or date", () => {
    expect(pinned("/app/us/usc/t16/s45f?release=119-99")).toBe(true);
    expect(pinned("/app/us/usc/t42/s300k/a?release=114-30")).toBe(true);
    expect(pinned("/app/us/usc/t16?date=2020-01-01")).toBe(true);
    expect(pinned("/app/us/usc?release=119-99")).toBe(true);
  });

  it("counts every redline and a windowed history", () => {
    expect(pinned("/app/diff/us/usc/t16/s45f?from=119-99&to=119-102not101")).toBe(true);
    expect(pinned("/app/diff/us/usc/t16/s45f")).toBe(true);
    expect(pinned("/app/versions/us/usc/t16/s45f?from=2020-01-01&to=2026-01-01")).toBe(true);
  });

  it("leaves out pages that follow the newest release point", () => {
    expect(pinned("/app/us/usc/t16/s45f")).toBe(false);
    expect(pinned("/app/us/usc")).toBe(false);
    expect(pinned("/app/versions/us/usc/t16/s45f")).toBe(false);
    expect(pinned("/app/")).toBe(false);
    expect(pinned("/app/releases")).toBe(false);
    expect(pinned("/app/search?q=release")).toBe(false);
    expect(pinned("/app/preview/us/usc/t16/s45f?release=119-99")).toBe(false);
  });
});

describe("pinnedBudget", () => {
  it("reads burst/per-second", () => {
    expect(pinnedBudget("120/2")).toEqual({ capacity: 120, refillPerSecond: 2 });
    expect(pinnedBudget(" 60 / 0.5 ")).toEqual({ capacity: 60, refillPerSecond: 0.5 });
  });

  it("is off when unset, empty or malformed", () => {
    expect(pinnedBudget(undefined)).toBeNull();
    expect(pinnedBudget("")).toBeNull();
    expect(pinnedBudget("120")).toBeNull();
    expect(pinnedBudget("0/2")).toBeNull();
    expect(pinnedBudget("120/0")).toBeNull();
    expect(pinnedBudget("lots/fast")).toBeNull();
  });
});

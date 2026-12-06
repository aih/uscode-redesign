import { describe, expect, it, vi } from "vitest";

import {
  NewestReleases,
  isPinnedReaderRequest,
  linkRelease,
  pinnedBudget,
  releasePin,
} from "../src/lib/pinned";
import type { Release } from "../src/lib/types";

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

describe("linkRelease (ADR-0109)", () => {
  it("is the release point that answered when the address named one", () => {
    expect(linkRelease({ release: "119-99" }, "119-99")).toBe("119-99");
    // Asked for a release point that is not stored: the one served is carried.
    expect(linkRelease({ release: "119-100" }, "119-99")).toBe("119-99");
  });

  it("is the release point a date resolved to", () => {
    expect(linkRelease({ date: "2026-07-12" }, "119-102not101")).toBe("119-102not101");
  });

  it("is none on a page that named neither", () => {
    expect(linkRelease({}, "119-102not101")).toBeNull();
    expect(linkRelease({ release: null, date: null }, "119-102not101")).toBeNull();
    expect(linkRelease({ release: "", date: "" }, "119-102not101")).toBeNull();
  });

  it("is none when nothing answered", () => {
    expect(linkRelease({ release: "119-99" }, null)).toBeNull();
    expect(linkRelease({ release: "119-99" }, "")).toBeNull();
  });
});

const pin = (path: string) => releasePin(new URL(path, "http://reader.test"));

describe("releasePin", () => {
  it("reads the title and the release point of a page under one title", () => {
    expect(pin("/app/us/usc/t16/s45f?release=119-102not101")).toEqual({
      title: "16",
      release: "119-102not101",
    });
    expect(pin("/app/us/usc/t5a/pl/92/463/s1?release=119-99")).toEqual({
      title: "5a",
      release: "119-99",
    });
    expect(pin("/app/us/usc/t42?release=119-99")).toEqual({ title: "42", release: "119-99" });
  });

  it("is null for a date, for two release points and for an unpinned address", () => {
    expect(pin("/app/us/usc/t16/s45f?date=2026-07-12")).toBeNull();
    expect(pin("/app/us/usc/t16/s45f?release=119-99&date=2026-07-12")).toBeNull();
    expect(pin("/app/us/usc/t16/s45f?release=119-99&release=119-102not101")).toBeNull();
    expect(pin("/app/us/usc/t16/s45f")).toBeNull();
  });

  it("is null outside a title's pages", () => {
    expect(pin("/app/us/usc?release=119-99")).toBeNull();
    expect(pin("/app/diff/us/usc/t16/s45f?release=119-99")).toBeNull();
    expect(pin("/app/versions/us/usc/t16/s45f?release=119-99")).toBeNull();
    // Not a title this site could hold: no lookup is made for it.
    expect(pin("/app/us/usc/t123456/s1?release=119-99")).toBeNull();
    expect(pin("/app/us/usc/t0/s1?release=119-99")).toBeNull();
    expect(pin("/app/us/usc/t16x9/s1?release=119-99")).toBeNull();
  });
});

function release(label: string): Release {
  return {
    label,
    currency_date: "2026-07-12",
    congress: 119,
    law_num: 102,
    excluded_laws: [],
    update_num: null,
    seq: 382,
    is_partial: false,
    caveat: null,
    titles_affected: ["16"],
    ingested_titles: ["16"],
  };
}

const at = (path: string) => new URL(path, "http://reader.test");

describe("NewestReleases (ADR-0109)", () => {
  const lists: Record<string, Release[]> = {
    "16": [release("119-102not101"), release("119-99")],
    "20": [release("119-99")],
    "99": [],
  };
  const lookup = () => vi.fn(async (title: string) => lists[title] ?? []);

  it("recognises a pin to the newest release point of the title", async () => {
    const newest = new NewestReleases(lookup());

    expect(await newest.isNewestPin(at("/app/us/usc/t16/s45f?release=119-102not101"))).toBe(true);
    expect(await newest.isNewestPin(at("/app/us/usc/t16/s45f/c/5?release=119-102not101"))).toBe(true);
    expect(await newest.isNewestPin(at("/app/us/usc/t16?release=119-102not101"))).toBe(true);
    // Each title has its own newest release point.
    expect(await newest.isNewestPin(at("/app/us/usc/t20/s1681?release=119-99"))).toBe(true);
    expect(await newest.isNewestPin(at("/app/us/usc/t20/s1681?release=119-102not101"))).toBe(false);
  });

  it("leaves an older release point, a date and a redline pinned", async () => {
    const fetcher = lookup();
    const newest = new NewestReleases(fetcher);

    expect(await newest.isNewestPin(at("/app/us/usc/t16/s45f?release=119-99"))).toBe(false);
    expect(await newest.isNewestPin(at("/app/us/usc/t99/s1?release=119-99"))).toBe(false);
    fetcher.mockClear();
    expect(await newest.isNewestPin(at("/app/us/usc/t16/s45f?date=2026-07-12"))).toBe(false);
    expect(
      await newest.isNewestPin(at("/app/diff/us/usc/t16/s45f?from=119-99&to=119-102not101")),
    ).toBe(false);
    expect(
      await newest.isNewestPin(at("/app/versions/us/usc/t16/s45f?from=2020-01-01")),
    ).toBe(false);
    // None of those three is a candidate, so none of them asked for a list.
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("treats a failed lookup as unknown and waits before asking again", async () => {
    let now = 1_000_000;
    let fail = true;
    const fetcher = vi.fn(async (title: string) => {
      if (fail) throw new Error("api down");
      return lists[title] ?? [];
    });
    const newest = new NewestReleases(fetcher, () => now, 500, 30_000);
    const url = at("/app/us/usc/t16/s45f?release=119-102not101");

    expect(await newest.isNewestPin(url)).toBe(false);
    expect(await newest.isNewestPin(url)).toBe(false);
    expect(fetcher).toHaveBeenCalledTimes(1);

    // Another title is not held back by this one's failure.
    await newest.isNewestPin(at("/app/us/usc/t20/s1681?release=119-99"));
    expect(fetcher).toHaveBeenCalledTimes(2);

    fail = false;
    now += 30_000;
    expect(await newest.isNewestPin(url)).toBe(true);
    expect(fetcher).toHaveBeenCalledTimes(3);
  });

  it("does not wait longer than its bound for an answer", async () => {
    vi.useFakeTimers();
    try {
      let answer: (releases: Release[]) => void = () => {};
      let calls = 0;
      const fetcher = vi.fn((title: string) => {
        calls += 1;
        // The first request hangs; later ones answer at once.
        if (calls > 1) return Promise.resolve(lists[title] ?? []);
        return new Promise<Release[]>((resolve) => {
          answer = resolve;
        });
      });
      const newest = new NewestReleases(fetcher, Date.now, 500, 30_000);
      const url = at("/app/us/usc/t16/s45f?release=119-102not101");

      const first = newest.isNewestPin(url);
      await vi.advanceTimersByTimeAsync(500);
      expect(await first).toBe(false);

      // Unknown for the time being: the next request does not ask or wait.
      expect(await newest.isNewestPin(url)).toBe(false);
      expect(fetcher).toHaveBeenCalledTimes(1);

      // The late answer arrives, and the title is asked about again.
      answer(lists["16"]);
      await vi.advanceTimersByTimeAsync(0);
      expect(await newest.isNewestPin(url)).toBe(true);
      expect(fetcher).toHaveBeenCalledTimes(2);
    } finally {
      vi.useRealTimers();
    }
  });
});

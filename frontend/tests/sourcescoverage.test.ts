/**
 * What `/app/sources` does with the API's coverage answer (ADR-0140): the
 * `?show=` vocabulary, a title's standing, the share as printed, a row's
 * citation and the pages' addresses.
 */
import { describe, expect, it } from "vitest";
import {
  formatCoverage,
  parseShow,
  parseTitle,
  rowCitation,
  standing,
  stateLabel,
  stateOf,
  summarize,
  titleLabel,
} from "../src/lib/sourcescoverage";
import type { LayerTitleCounts } from "../src/lib/types";
import { sourcesHref, sourcesViewHref } from "../src/lib/url";

function title(num: string, sections: number, current: number, lapsed = 0): LayerTitleCounts {
  return {
    title: num,
    name: `TITLE ${num}`,
    is_positive_law: false,
    release: "119-154",
    href: `/api/v1/layers/sources/coverage/${num}`,
    sections,
    current,
    lapsed,
    none: sections - current - lapsed,
  };
}

describe("?show=", () => {
  it("reads the three values and lists every section for anything else", () => {
    expect(parseShow("with")).toBe("with");
    expect(parseShow("without")).toBe("without");
    expect(parseShow("all")).toBe("all");
    expect(parseShow("lapsed")).toBe("all");
    expect(parseShow("")).toBe("all");
    expect(parseShow(null)).toBe("all");
  });

  it("maps to the API's ?state=", () => {
    expect(stateOf("with")).toBe("current");
    expect(stateOf("without")).toBe("without");
    expect(stateOf("all")).toBeNull();
  });
});

describe("a title in the address", () => {
  it("is a number of at most three digits with one letter after it", () => {
    expect(parseTitle("16")).toBe("16");
    expect(parseTitle("18A")).toBe("18a");
    expect(parseTitle(" 5 ")).toBe("5");
  });

  it("is nothing else", () => {
    for (const value of ["", "xyz", "t16", "16/s1", "1234", "5ab", "..", null, undefined]) {
      expect(parseTitle(value)).toBeNull();
    }
  });

  it("names an appendix title", () => {
    expect(titleLabel("16")).toBe("Title 16");
    expect(titleLabel("5a")).toBe("Title 5, Appendix");
  });
});

describe("a title's standing", () => {
  it("is all, some or none", () => {
    expect(standing(title("54", 366, 366))).toBe("all");
    expect(standing(title("16", 4461, 4459))).toBe("some");
    expect(standing(title("10", 3000, 0))).toBe("none");
  });

  it("is counted over the titles", () => {
    const coverage = { titles: [title("54", 366, 366), title("16", 4461, 4459), title("10", 3000, 0)] };
    expect(summarize(coverage)).toEqual({ titles: 3, all: 1, some: 1, none: 1 });
    expect(summarize({ titles: [] })).toEqual({ titles: 0, all: 0, some: 0, none: 0 });
  });
});

describe("the share as printed", () => {
  it("is 100% only for every section and 0% only for none", () => {
    expect(formatCoverage({ current: 366, sections: 366 })).toBe("100%");
    expect(formatCoverage({ current: 0, sections: 3000 })).toBe("0%");
    expect(formatCoverage({ current: 4459, sections: 4461 })).toBe("99.9%");
    expect(formatCoverage({ current: 59999, sections: 60000 })).toBe("99.9%");
    expect(formatCoverage({ current: 1, sections: 60000 })).toBe("0.1%");
  });

  it("has one decimal place between them", () => {
    expect(formatCoverage({ current: 3744, sections: 4452 })).toBe("84.1%");
    expect(formatCoverage({ current: 1, sections: 2 })).toBe("50.0%");
  });

  it("is a dash for a title with no section in force", () => {
    expect(formatCoverage({ current: 0, sections: 0 })).toBe("—");
  });
});

describe("a row's citation", () => {
  it("is the Code's for a section of a numbered title", () => {
    expect(rowCitation({ identifier: "/us/usc/t16/s1241", num: "§ 1241." })).toBe(
      "16 U.S.C. § 1241",
    );
    expect(rowCitation({ identifier: "/us/usc/t16/s45a–1", num: "§ 45a–1." })).toBe(
      "16 U.S.C. § 45a–1",
    );
  });

  it("names the law for a section of an appendix title", () => {
    expect(rowCitation({ identifier: "/us/usc/t18a/pl/96/456/s1", num: "§ 1." })).toBe(
      "Pub. L. 96–456, § 1 (18 U.S.C. App.)",
    );
    expect(
      rowCitation({ identifier: "/us/usc/t50a/act/1917-05-18/ch15/s212", num: "§ 212." }),
    ).toBe("Act of May 18, 1917, ch. 15, § 212 (50 U.S.C. App.)");
  });

  it("falls back to the section's own number under any other appendix path", () => {
    expect(rowCitation({ identifier: "/us/usc/t5a/reorgPlan/1950/s3", num: "§ 3." })).toBe(
      "§ 3. (5 U.S.C. App.)",
    );
    expect(rowCitation({ identifier: "/us/usc/t5a/reorgPlan/1950/s3", num: null })).toBe(
      "§ 3 (5 U.S.C. App.)",
    );
  });
});

describe("the Sources column", () => {
  const earlier = (release: string) => ({
    set: "t16-01",
    release,
    content_hash: "a".repeat(64),
    version: "b".repeat(16),
    href: "/api/v1/layers/sources/version/x",
  });

  it("says yes, none, or the release point the sources were prepared for", () => {
    expect(stateLabel({ state: "current", earlier: [] })).toBe("Yes");
    expect(stateLabel({ state: "none", earlier: [] })).toBe("None");
    expect(stateLabel({ state: "lapsed", earlier: [earlier("119-121"), earlier("119-154")] })).toBe(
      "For the text of 119-154",
    );
  });

  it("says so without a release point when the set names none", () => {
    expect(stateLabel({ state: "lapsed", earlier: [earlier("")] })).toBe("For an earlier text");
    expect(stateLabel({ state: "lapsed", earlier: [] })).toBe("For an earlier text");
  });
});

describe("the pages' addresses", () => {
  it("are /app/sources and /app/sources/{title}", () => {
    expect(sourcesHref()).toBe("/app/sources");
    expect(sourcesHref("16")).toBe("/app/sources/16");
    expect(sourcesHref("18a")).toBe("/app/sources/18a");
  });

  it("leave the default view and the first page out", () => {
    expect(sourcesHref("16", { show: "all", offset: 0 })).toBe("/app/sources/16");
    expect(sourcesHref("16", { show: "without" })).toBe("/app/sources/16?show=without");
    expect(sourcesHref("16", { show: "with", offset: 400 })).toBe(
      "/app/sources/16?show=with&offset=400",
    );
  });

  it("open a section with its sources shown", () => {
    expect(sourcesViewHref("/us/usc/t16/s1241")).toBe("/app/us/usc/t16/s1241?view=sources");
    expect(sourcesViewHref("/us/usc/t16/s45a–1")).toBe(
      "/app/us/usc/t16/s45a%E2%80%931?view=sources",
    );
  });
});

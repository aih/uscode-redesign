import { describe, expect, it } from "vitest";

import { POSITIVE_LAW_LEGEND, anyPositiveLaw } from "../src/lib/positivelaw";

describe("positive-law mark", () => {
  it("prints uscode.house.gov's legend after the asterisk", () => {
    expect(`* ${POSITIVE_LAW_LEGEND}`).toBe(
      "* This title has been enacted as positive law. However, any Appendix to this title has not been enacted as part of the title.",
    );
  });

  it("shows the legend only when a title in the list is marked", () => {
    expect(anyPositiveLaw([])).toBe(false);
    expect(anyPositiveLaw([{ is_positive_law: false }])).toBe(false);
    expect(anyPositiveLaw([{ is_positive_law: false }, { is_positive_law: true }])).toBe(true);
  });
});

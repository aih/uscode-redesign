/**
 * Which layer controls a section page offers (`lib/layers.ts`, ADR-0103).
 */

import { describe, expect, it } from "vitest";

import { layerOffers, stagedSet, type ReaderLayer } from "../src/lib/layers";

const HASH = "c89cfff4912f8a90c039c46e62bef549aaaa8f937c13ffef1c03f1e828b2e8a9";
const PUBLISHED = `/api/v1/layers/sources/version/${HASH}?v=9064d28cc725fee3`;

const sources: ReaderLayer = {
  name: "sources",
  label: "Sources",
  loading: "Loading sources…",
  failed: "Sources could not be loaded.",
  busy: "Too many requests.",
  guide: "/app/guide/11-sources-of-the-text",
  enabled: true,
};

const section = {
  content_hash: HASH,
  layers: [{ name: "sources", version: "9064d28cc725fee3", href: PUBLISHED }],
};

describe("the controls a section page offers", () => {
  it("offers a published layer at the address the section answer gives", () => {
    expect(layerOffers(section, { newest: true }, [sources])).toEqual([{ layer: sources, href: PUBLISHED }]);
  });

  it("offers none for a release point that is not the newest", () => {
    expect(layerOffers(section, { newest: false }, [sources])).toEqual([]);
  });

  it("offers none for a section with no layer, or one the reader has no view for", () => {
    expect(layerOffers({ content_hash: HASH, layers: [] }, { newest: true }, [sources])).toEqual([]);
    expect(layerOffers({ content_hash: HASH }, { newest: true }, [sources])).toEqual([]);
    const other = { content_hash: HASH, layers: [{ name: "definitions", version: "1", href: "/x" }] };
    expect(layerOffers(other, { newest: true }, [sources])).toEqual([]);
  });

  it("offers none when the view is switched off", () => {
    expect(layerOffers(section, { newest: true }, [{ ...sources, enabled: false }])).toEqual([]);
  });

  it("asks without the version on a page cached without limit", () => {
    expect(layerOffers(section, { newest: true, pinned: true }, [sources])[0].href).toBe(
      `/api/v1/layers/sources/version/${HASH}`,
    );
  });

  it("asks a staged set for the layer, published or not", () => {
    const href = `/api/v1/layers/sources/version/${HASH}?set=t20-ch38`;
    expect(layerOffers(section, { newest: true, set: "t20-ch38" }, [sources])[0].href).toBe(href);
    expect(layerOffers({ content_hash: HASH }, { newest: true, set: "t20-ch38" }, [sources])[0].href).toBe(href);
  });

  it("has the Sources view among the layers the reader knows", () => {
    expect(layerOffers(section, { newest: true }).map((offer) => offer.layer.name)).toEqual(["sources"]);
  });
});

describe("?set= on a page's address", () => {
  it("is a set's id or nothing", () => {
    expect(stagedSet(new URL("https://x/app/us/usc/t20/s1681?set=t20-ch38"))).toBe("t20-ch38");
    expect(stagedSet(new URL("https://x/app/us/usc/t20/s1681?set=demo-hand&view=sources"))).toBe("demo-hand");
    expect(stagedSet(new URL("https://x/app/us/usc/t20/s1681"))).toBeNull();
    expect(stagedSet(new URL("https://x/app/us/usc/t20/s1681?set=../x"))).toBeNull();
    expect(stagedSet(new URL("https://x/app/us/usc/t20/s1681?set=A%20B"))).toBeNull();
  });
});

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

import { DOMParser } from "@xmldom/xmldom";
import { describe, expect, it } from "vitest";
import { fingerprintXml } from "verify-law-doc";

import type { FingerprintMatch } from "../src/lib/types";
import { verifyHref } from "../src/lib/url";
import { fingerprintPaste, looksLikeXml, matchLine, parseFingerprint } from "../src/lib/verify";

/**
 * Fingerprints of section text (ADR-0127).
 *
 * `docs/verification/fingerprints.json` is the Python implementation's answer
 * for every section of the committed fixtures (`scripts/fingerprints.py`, held
 * current by `tests/test_fingerprints.py`). The first block holds the
 * JavaScript implementation, which `/app/verify` runs in the browser, equal to
 * it.
 */

interface Row {
  identifier: string;
  fingerprint: string;
}
interface Artifact {
  files: { path: string; sections: number; fingerprints: Row[] }[];
}
interface SamplesArtifact {
  files: { path: string; sections: number; sha256: string }[];
}

type Node = {
  nodeType: number;
  localName?: string | null;
  childNodes: ArrayLike<Node>;
  getAttribute(name: string): string | null;
};

const parser = DOMParser as unknown as Parameters<typeof fingerprintPaste>[1];

function sections(path: string): Node[] {
  const xml = readFileSync(new URL(`../../${path}`, import.meta.url), "utf8");
  const doc = new DOMParser().parseFromString(xml, "application/xml") as unknown as {
    documentElement: Node;
  };
  const found: Node[] = [];
  const walk = (el: Node) => {
    if (el.localName === "section" && el.getAttribute("identifier")) {
      found.push(el);
      return;
    }
    for (let i = 0; i < el.childNodes.length; i++) {
      const child = el.childNodes[i];
      if (child.nodeType === 1) walk(child);
    }
  };
  walk(doc.documentElement);
  return found;
}

async function rows(path: string): Promise<Row[]> {
  const out: Row[] = [];
  for (const section of sections(path)) {
    out.push({
      identifier: section.getAttribute("identifier") ?? "",
      fingerprint: await fingerprintXml(section as never),
    });
  }
  return out;
}

const artifact = JSON.parse(
  readFileSync(new URL("../../docs/verification/fingerprints.json", import.meta.url), "utf8"),
) as Artifact;

describe("the browser's fingerprints are the loader's", () => {
  for (const file of artifact.files) {
    it(`${file.path}: ${file.sections} sections`, async () => {
      expect(await rows(file.path)).toEqual(file.fingerprints);
    });
  }
});

describe.runIf(process.env.FINGERPRINT_SAMPLES)("the whole samples", () => {
  const samples = JSON.parse(
    readFileSync(
      new URL("../../docs/verification/fingerprints-samples.json", import.meta.url),
      "utf8",
    ),
  ) as SamplesArtifact;
  for (const file of samples.files) {
    it(`${file.path}: ${file.sections} sections`, async () => {
      const whole = createHash("sha256");
      for (const row of await rows(file.path)) {
        whole.update(`${row.identifier}\t${row.fingerprint}\n`, "utf8");
      }
      expect(whole.digest("hex")).toBe(file.sha256);
    }, 120_000);
  }
});

describe("parseFingerprint", () => {
  const hex = "ab".repeat(32);
  it("takes the prefixed form and the bare digits, in either case", () => {
    expect(parseFingerprint(`sha256:${hex}`)).toBe(`sha256:${hex}`);
    expect(parseFingerprint(hex.toUpperCase())).toBe(`sha256:${hex}`);
    expect(parseFingerprint(`  sha256:${hex}\n`)).toBe(`sha256:${hex}`);
  });
  it("refuses anything else", () => {
    expect(parseFingerprint("sha256:abc")).toBeNull();
    expect(parseFingerprint(`md5:${hex}`)).toBeNull();
    expect(parseFingerprint(null)).toBeNull();
  });
});

describe("fingerprintPaste", () => {
  const xml =
    '<section xmlns="http://xml.house.gov/schemas/uslm/1.0" identifier="/us/usc/t0/s1">' +
    "<num>§ 1.</num><heading>Name</heading><content>The “Secretary” shall act.</content>" +
    "<sourceCredit>(Pub. L. 1–1.)</sourceCredit></section>";

  it("reads a paste that starts with a tag as XML", async () => {
    expect(looksLikeXml(`\n  ${xml}`)).toBe(true);
    const computed = await fingerprintPaste(xml, parser);
    expect(computed.read).toBe("xml");
    expect(computed.fingerprint).toBe(await fingerprintXml(xml, "usc-text-v1", { DOMParser: parser }));
  });

  it("gives a copy of the text the fingerprint of the XML", async () => {
    const fromXml = await fingerprintPaste(xml, parser);
    const fromText = await fingerprintPaste('§ 1.\nName\n\n  The "Secretary" shall act.\n', parser);
    expect(fromText.read).toBe("text");
    expect(fromText.fingerprint).toBe(fromXml.fingerprint);
  });

  it("refuses XML that does not parse", async () => {
    await expect(fingerprintPaste("<section><num>", parser)).rejects.toThrow();
  });
});

describe("matchLine", () => {
  const release = (label: string) => ({
    label,
    currency_date: "2026-07-12",
    congress: 119,
    law_num: 102,
    excluded_laws: [],
    update_num: null,
    seq: 1,
  });
  const match = {
    identifier: "/us/usc/t16/s45f",
    title_num: "16",
    num: "§ 45f.",
    heading: "Violations of park regulations",
    status: null,
    first_release: release("119-99"),
    last_release: release("119-102not101"),
    release_count: 2,
    url: "/api/v1/us/usc/t16/s45f?release=119-102not101",
  } as unknown as FingerprintMatch;

  it("names the section, links its last release point and gives the range", () => {
    expect(matchLine(match)).toEqual({
      citation: "16 U.S.C. § 45f. Violations of park regulations",
      href: "/app/us/usc/t16/s45f?release=119-102not101",
      releases: "from 119-99 to 119-102not101 (2 release points)",
    });
  });

  it("gives one release point as one", () => {
    const one = { ...match, first_release: match.last_release, release_count: 1 };
    expect(matchLine(one).releases).toBe("at 119-102not101");
  });
});

describe("verifyHref", () => {
  it("is the bare page, or the page comparing with a section", () => {
    expect(verifyHref()).toBe("/app/verify");
    expect(verifyHref("/us/usc/t16/s45f")).toBe("/app/verify?section=%2Fus%2Fusc%2Ft16%2Fs45f");
    expect(verifyHref("/us/usc/t16/s45f", "119-99")).toBe(
      "/app/verify?section=%2Fus%2Fusc%2Ft16%2Fs45f&release=119-99",
    );
  });
});

/**
 * The `/app/verify` form (ADR-0127): computes the fingerprint of the paste in
 * the browser, compares it with the section the page names, and asks
 * `GET /api/v1/fingerprints/{fingerprint}` which sections have that text.
 * The paste never leaves the browser; the lookup sends the fingerprint alone.
 */

import { fingerprintPaste, matchLine } from "../lib/verify";
import type { FingerprintLookup } from "../lib/types";

function element<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text?: string,
  className?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function alert(kind: "success" | "warning" | "error" | "info", heading: string, body: string) {
  const box = element("div", undefined, `usa-alert usa-alert--${kind} usa-alert--slim verify__verdict`);
  const inner = element("div", undefined, "usa-alert__body");
  const text = element("p", undefined, "usa-alert__text");
  text.append(element("strong", heading), ` ${body}`);
  inner.append(text);
  box.append(inner);
  return box;
}

async function lookup(fingerprint: string): Promise<HTMLElement> {
  const section = element("div", undefined, "verify__matches");
  section.append(element("h3", "Sections with this text", "verify__subhead"));
  let answer: FingerprintLookup;
  try {
    const response = await fetch(`/api/v1/fingerprints/${fingerprint}`, {
      headers: { accept: "application/json" },
    });
    if (response.status === 429) {
      section.append(element("p", "Too many lookups. Try again in a minute."));
      return section;
    }
    if (!response.ok) throw new Error(String(response.status));
    answer = (await response.json()) as FingerprintLookup;
  } catch {
    section.append(element("p", "The lookup is unavailable."));
    return section;
  }
  if (answer.matches.length === 0) {
    section.append(element("p", "No section this site holds has this text at any release point."));
    return section;
  }
  const list = element("ul", undefined, "verify__list");
  for (const match of answer.matches) {
    const line = matchLine(match);
    const item = element("li");
    const link = element("a", line.citation);
    link.href = line.href;
    item.append(link, ` ${line.releases}`);
    list.append(item);
  }
  section.append(list);
  if (answer.truncated) {
    section.append(element("p", `The first ${answer.matches.length} are listed.`));
  }
  return section;
}

function bind(form: HTMLFormElement): void {
  const output = document.querySelector<HTMLElement>("[data-verify-result]");
  const field = form.querySelector<HTMLTextAreaElement>("textarea");
  if (!output || !field) return;
  const expected = form.dataset.expected || null;
  const label = form.dataset.label || "";

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    output.replaceChildren();
    if (field.value.trim() === "") {
      output.append(alert("error", "Nothing to check.", "Paste the text or XML of a section."));
      field.focus();
      return;
    }
    let computed;
    try {
      computed = await fingerprintPaste(field.value);
    } catch {
      output.append(alert("error", "The XML does not parse.", "Paste the whole element, or paste the text instead."));
      return;
    }
    const facts = element("dl", undefined, "verify__facts");
    facts.append(
      element("dt", "Read as"),
      element("dd", computed.read === "xml" ? "USLM XML" : "Plain text"),
      element("dt", "Fingerprint"),
    );
    const value = element("dd");
    value.append(element("code", computed.fingerprint, "cite"));
    value.dataset.verifyFingerprint = "";
    facts.append(value);
    output.append(facts);

    if (expected) {
      output.append(
        computed.fingerprint === expected
          ? alert("success", "Match.", `The paste has the text of ${label}.`)
          : alert("warning", "No match.", `The paste differs from the text of ${label}.`),
      );
    }
    output.append(await lookup(computed.fingerprint));
  });
}

for (const form of document.querySelectorAll<HTMLFormElement>("form[data-verify]")) bind(form);

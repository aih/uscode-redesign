/**
 * The `sources` view in the browser (ADR-0103, ADR-0126): the marks over the
 * section's text, what is marked in the control's panel, the card over a
 * passage, and after the text the list of sources and the table of sources by
 * provision.
 *
 * It is loaded when a reader first opens the control or the list, and not
 * before. It draws the list and the table when it starts; the marks are drawn
 * when the control is open. It changes the section's text in one way, through
 * `engine.ts`: marks around its text nodes, taken off again when the control
 * is closed. Everything else it draws sits outside the text.
 */

import { applyMarks, matches, pageText, type Applied, type PageText } from "./engine";
import type { Layer } from "./format";
import {
  DEFAULT_OPTIONS,
  byProvision,
  card as cardOf,
  kindWord,
  markRanges,
  model,
  refOf,
  sampleClass,
  stepRun,
  type SourceEntry,
  type SourcesModel,
  type ViewOptions,
} from "./sources";

export interface Mount {
  /** The section's text. */
  article: HTMLElement;
  /** The control's panel, where the options of what is marked are drawn. */
  panel: HTMLElement;
  /** The control's polite live region. */
  status: HTMLElement;
  /** After the text, where the list of sources and the table go. */
  list: HTMLElement | null;
  /** The list's polite live region. */
  listStatus: HTMLElement | null;
  /** The page that says how the sources are found. */
  guide: string | null;
  /** Open the control, for a step through passages from the list. */
  open(): void;
}

export interface Controller {
  /** Mark the text. False when the layer was built over another text. */
  show(): boolean;
  hide(): void;
}

export const MISMATCH = "Sources are not available for this version of the text.";

/** The id of the section's notes on the page (`lib/uslm.ts`, `anchors`). */
const NOTES = "#section-notes";
const TABLE_ID = "sources-by-provision";
/** The id of the list's disclosure (`LayerList.astro`). */
const LIST_ID = "sources-list";
const HOVER_IN = 250;
const HOVER_OUT = 300;
const NOTE_LENGTH = 280;
/** Where the reader's choice to print keys in the text is kept. */
const KEYS = "usc-layer-keys";

function kept(name: string): boolean {
  try {
    return window.localStorage.getItem(name) === "1";
  } catch {
    return false;
  }
}

function keep(name: string, on: boolean): void {
  try {
    if (on) window.localStorage.setItem(name, "1");
    else window.localStorage.removeItem(name);
  } catch {
    // Storage is refused: the choice lasts for this page.
  }
}

type Child = Node | string | null | false | undefined;

function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attributes: Record<string, string | null | false | undefined> = {},
  ...children: Child[]
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === null || value === false || value === undefined) continue;
    element.setAttribute(name, value);
  }
  for (const child of children) {
    if (child === null || child === false || child === undefined) continue;
    element.append(child);
  }
  return element;
}

/** Put these children in place of an element's own. */
function fill(parent: Element, ...children: Child[]): void {
  parent.replaceChildren(...children.filter((child): child is Node | string => !!child));
}

function clip(text: string, length: number): string {
  return text.length <= length ? text : `${text.slice(0, length - 1).trimEnd()}…`;
}

const join = (parts: (string | null)[], between: string): string =>
  parts.filter((part): part is string => !!part).join(between);

/** Whether the page displays an element. */
function displays(element: Element | null | undefined): element is Element {
  if (!element) return false;
  // Safari before 17.4 has no checkVisibility. An element with words in it
  // and no box is not displayed.
  return typeof element.checkVisibility === "function"
    ? element.checkVisibility()
    : element.getClientRects().length > 0;
}

/**
 * The spans whose words the page does not display: each text node a span has
 * words in sits in an element that is not displayed. The stylesheet does this
 * to the section's own number and heading, which the page's `<h1>` prints.
 */
function undisplayed(article: HTMLElement, layer: Layer): Set<number> {
  const hidden = new Set<number>();
  const text = pageText(article);
  if (text.text.length !== layer.text_length) return hidden;
  let node = 0;
  let at = 0;
  layer.spans.forEach((span, index) => {
    const end = at + span.t.length;
    let words = false;
    let seen = false;
    for (let i = node; i < text.nodes.length && text.starts[i] < end && !seen; i += 1) {
      const from = text.starts[i];
      const piece = text.nodes[i].data.slice(Math.max(at - from, 0), end - from);
      if (piece.trim() === "") continue;
      words = true;
      seen = displays((text.nodes[i] as unknown as Text).parentElement);
    }
    if (words && !seen) hidden.add(index);
    while (node < text.nodes.length && text.starts[node] + text.nodes[node].data.length <= end) node += 1;
    at = end;
  });
  return hidden;
}

export function start(mount: Mount, layer: Layer): Controller {
  const hidden = undisplayed(mount.article, layer);
  const view: SourcesModel = model(layer, (index) => !hidden.has(index));
  const options: ViewOptions = { ...DEFAULT_OPTIONS };
  let keys = kept(KEYS);
  let page: PageText | null = null;
  let applied: Applied<HTMLElement> | null = null;
  /** The marks of each span, by its position in the layer. */
  let marksOf = new Map<number, HTMLElement[]>();
  let shown = false;

  // ------------------------------------------------------------- the marks

  function mark(): void {
    applied?.remove();
    if (!page) return;
    const ranges = markRanges(view, options);
    applied = applyMarks<HTMLElement>(page, ranges);
    marksOf = new Map();
    ranges.forEach((range, at) => {
      const elements = applied!.elements[at];
      if (elements.length > 0) marksOf.set(Number(range.attributes["data-i"]), elements);
    });
    // The key goes on the first mark of each passage that the page displays;
    // the stylesheet prints it when keys are switched on. A span marked for a
    // noted error says so.
    for (const run of view.runs) {
      const first = run.spans.flatMap((index) => marksOf.get(index) ?? []).find(displays);
      if (first) first.dataset.key = view.byId.get(run.source)?.key ?? "?";
    }
    for (const [index, elements] of marksOf) {
      if (!layer.spans[index].sic) continue;
      const held = elements[0].dataset.key;
      elements[0].dataset.key = held ? `${held} sic` : "sic";
    }
    mount.article.classList.toggle("lyr-keys", keys);
  }

  function marked(index: number): boolean {
    return marksOf.has(index);
  }

  // -------------------------------------------------------------- the card

  const cardElement = h("div", {
    class: "lyrcard",
    role: "dialog",
    "aria-label": "Source of this passage",
    tabindex: "-1",
    hidden: "",
  });
  let cardIndex: number | null = null;
  let pinned = false;
  let latched: Element | null = null;
  let opener: HTMLElement | null = null;
  let showTimer = 0;
  let hideTimer = 0;

  function runMarks(index: number): HTMLElement[] {
    const run = view.runs[view.runOf[index]];
    return run ? run.spans.flatMap((member) => marksOf.get(member) ?? []) : [];
  }

  function closeCard(restore = false): void {
    window.clearTimeout(showTimer);
    window.clearTimeout(hideTimer);
    if (cardIndex !== null) for (const element of runMarks(cardIndex)) element.classList.remove("lyr--at");
    const hadFocus = cardElement.contains(document.activeElement);
    cardElement.hidden = true;
    cardIndex = null;
    pinned = false;
    if (restore && hadFocus) opener?.focus({ preventScroll: true });
  }

  function fillCard(index: number): void {
    const facts = cardOf(view, index);
    const entry = view.byId.get(facts.source);
    const close = h("button", { type: "button", class: "lyrcard__close", "aria-label": "Close" }, "×");
    close.addEventListener("click", () => closeCard(true));
    const act = join([facts.title, facts.date, facts.stat], ", ");
    const step = (direction: 1 | -1, label: string, text: string): HTMLButtonElement => {
      const button = h("button", { type: "button", class: "lyrcard__go", "aria-label": label }, text);
      button.addEventListener("click", () => go(stepRun(view, facts.source, index, direction), true));
      return button;
    };
    fill(
      cardElement,
      h(
        "div",
        { class: "lyrcard__head" },
        entry ? h("mark", { class: `${sampleClass(entry)} lyrcard__key`, "aria-hidden": "true" }, facts.key) : null,
        h(
          "strong",
          { class: "lyrcard__label" },
          facts.href
            ? h("a", { href: facts.href, target: "_blank", rel: "noopener", class: "usa-link usa-link--external" }, facts.label)
            : facts.label,
        ),
        close,
      ),
      act ? h("p", { class: "lyrcard__act" }, act) : null,
      facts.kind ? h("p", { class: "lyrcard__kind" }, facts.kind) : null,
      facts.original
        ? h("p", { class: "lyrcard__orig" }, "In place of ", h("q", {}, facts.original), ".")
        : null,
      facts.ref
        ? h(
            "div",
            { class: "lyrcard__ref" },
            h(
              "p",
              { class: "lyrcard__refhead" },
              facts.ref.onPage ? h("a", { href: NOTES }, facts.ref.heading) : facts.ref.heading,
              facts.ref.onPage ? ", in the section’s notes:" : ":",
            ),
            h("blockquote", { class: "lyrcard__quote" }, facts.ref.text),
          )
        : h("p", { class: "lyrcard__basis" }, facts.basis),
      facts.error
        ? h(
            "div",
            { class: "lyrcard__ref lyrcard__ref--error" },
            h("p", { class: "lyrcard__refhead" }, "The Code records an error in the statute at these words:"),
            h("blockquote", { class: "lyrcard__quote" }, facts.error.text),
          )
        : null,
      facts.of > 1
        ? h(
            "div",
            { class: "lyrcard__step" },
            step(-1, `Previous passage from ${facts.label}`, "‹ Previous"),
            h("span", { class: "lyrcard__count" }, `${facts.position} of ${facts.of}`),
            step(1, `Next passage from ${facts.label}`, "Next ›"),
          )
        : null,
    );
    cardElement.setAttribute("aria-label", `Source of this passage: ${facts.label}`);
  }

  /**
   * Put the card beside a passage, at document coordinates. Under the line the
   * pointer is on, or over it when there is no room under and there is room
   * over, clear of what the page pins to its top: the scroll margin the page
   * gives its own anchors is the height of that. `under` is for a passage the
   * page is still scrolling to the middle of the window, where the window's
   * present edges say nothing.
   */
  function placeCard(anchor: HTMLElement, x: number | null, y: number | null, under: boolean): void {
    cardElement.style.removeProperty("top");
    cardElement.style.removeProperty("left");
    // Below 40em the stylesheet pins the card to the foot of the window.
    if (window.matchMedia("(max-width: 39.99em)").matches) return;
    const rects = Array.from(anchor.getClientRects());
    let rect = rects[0] ?? anchor.getBoundingClientRect();
    if (y !== null) {
      rect = rects.find((candidate) => y >= candidate.top - 1 && y <= candidate.bottom + 1) ?? rect;
    }
    const width = cardElement.offsetWidth;
    const height = cardElement.offsetHeight;
    const viewport = document.documentElement.clientWidth;
    const at = x ?? rect.left;
    const left = Math.max(8, Math.min(at - 16, viewport - width - 8));
    const below = rect.bottom + 8;
    const above = rect.top - height - 8;
    const pinned = parseFloat(getComputedStyle(anchor.closest("[id]") ?? anchor).scrollMarginTop) || 0;
    const top = !under && below + height > window.innerHeight && above > pinned ? above : below;
    cardElement.style.left = `${left + window.scrollX}px`;
    cardElement.style.top = `${top + window.scrollY}px`;
  }

  function openCard(
    index: number,
    how: { anchor?: HTMLElement; pin?: boolean; focus?: boolean; x?: number; y?: number; under?: boolean } = {},
  ): void {
    const anchor = how.anchor ?? marksOf.get(index)?.[0];
    if (!anchor) return;
    window.clearTimeout(showTimer);
    window.clearTimeout(hideTimer);
    if (cardIndex !== null) for (const element of runMarks(cardIndex)) element.classList.remove("lyr--at");
    cardIndex = index;
    pinned = how.pin ?? false;
    fillCard(index);
    for (const element of runMarks(index)) element.classList.add("lyr--at");
    if (!cardElement.isConnected) document.body.append(cardElement);
    cardElement.hidden = false;
    placeCard(anchor, how.x ?? null, how.y ?? null, how.under ?? false);
    if (how.focus) cardElement.focus({ preventScroll: true });
  }

  /** Bring a passage into view and open its card. */
  function go(index: number | null, focus: boolean): void {
    if (index === null || !reveal()) return;
    if (!marked(index)) {
      // The passage's source is not marked as things stand: show it alone.
      options.only = layer.spans[index].s ?? "open";
      mark();
      syncLegend();
    }
    // The first of the passage's marks that the page displays.
    const anchor = runMarks(index).find(displays) ?? marksOf.get(index)?.[0];
    if (!anchor) return;
    if (document.activeElement instanceof HTMLElement && !cardElement.contains(document.activeElement)) {
      opener = document.activeElement;
    }
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    anchor.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
    openCard(index, { anchor, pin: true, focus, under: true });
  }

  function markAt(target: EventTarget | null): HTMLElement | null {
    if (!(target instanceof Element)) return null;
    const element = target.closest("mark.lyr[data-i]");
    return element instanceof HTMLElement && mount.article.contains(element) ? element : null;
  }

  function onOver(event: PointerEvent): void {
    if (event.pointerType === "touch") return;
    const element = markAt(event.target);
    // A citation inside a marked passage keeps its own preview (ADR-0024).
    if (!element || element === latched || (event.target as Element).closest("a")) return;
    window.clearTimeout(hideTimer);
    if (pinned) return;
    const index = Number(element.dataset.i);
    if (cardIndex === index && !cardElement.hidden) return;
    window.clearTimeout(showTimer);
    const { clientX, clientY } = event;
    showTimer = window.setTimeout(() => openCard(index, { anchor: element, x: clientX, y: clientY }), HOVER_IN);
  }

  function onOut(event: PointerEvent): void {
    const element = markAt(event.target);
    if (!element) return;
    if (element === latched) latched = null;
    window.clearTimeout(showTimer);
    if (!pinned && !cardElement.hidden) hideTimer = window.setTimeout(() => closeCard(), HOVER_OUT);
  }

  function onClick(event: MouseEvent): void {
    const element = markAt(event.target);
    if (!element || (event.target as Element).closest("a, button")) return;
    if (window.getSelection()?.toString()) return;
    const index = Number(element.dataset.i);
    if (pinned && cardIndex === index) {
      closeCard();
      return;
    }
    openCard(index, { anchor: element, pin: true, x: event.clientX, y: event.clientY });
  }

  function onDocumentClick(event: MouseEvent): void {
    if (!pinned || cardElement.hidden) return;
    // The path, since a control of the card is gone from it once it is pressed.
    const path = event.composedPath();
    if (path.includes(cardElement) || path.includes(mount.panel) || markAt(event.target)) return;
    if (mount.list && path.includes(mount.list)) return;
    closeCard();
  }

  function onKey(event: KeyboardEvent): void {
    if (event.key !== "Escape" || cardElement.hidden) return;
    // A dismissed card stays away until the pointer leaves the passage.
    latched = cardIndex !== null ? (marksOf.get(cardIndex)?.[0] ?? null) : null;
    closeCard(true);
    event.stopPropagation();
  }

  cardElement.addEventListener("pointerenter", () => window.clearTimeout(hideTimer));
  cardElement.addEventListener("pointerleave", () => {
    if (!pinned) hideTimer = window.setTimeout(() => closeCard(), HOVER_OUT);
  });

  // ------------------------------------------------------------ the legend

  const names = new Map<string, HTMLButtonElement>();
  const summaries = new Map<string, HTMLElement>();
  const boxes: Partial<Record<"base" | "editorial" | "keys", HTMLInputElement>> = {};

  function summaryOf(entry: SourceEntry): string | null {
    if (entry.role === "base" && !options.base && options.only !== entry.id) {
      return `${entry.summary} Its words are not marked.`;
    }
    return entry.summary;
  }

  /** Said in the list's live region, where the reader acted. */
  function say(text: string): void {
    (mount.listStatus ?? mount.status).textContent = text;
  }

  function syncLegend(): void {
    for (const [id, button] of names) button.setAttribute("aria-pressed", String(options.only === id));
    for (const [id, element] of summaries) {
      const entry = view.byId.get(id);
      if (entry) element.textContent = summaryOf(entry) ?? "";
    }
    if (boxes.base) boxes.base.checked = options.base;
    if (boxes.editorial) boxes.editorial.checked = options.editorial;
    if (boxes.keys) boxes.keys.checked = keys;
    for (const box of [boxes.base, boxes.editorial]) if (box) box.disabled = options.only !== null;
  }

  function passages(count: number): string {
    return `${count} passage${count === 1 ? "" : "s"}`;
  }

  function legendItem(entry: SourceEntry): HTMLLIElement {
    const sample = h("mark", { class: `${sampleClass(entry)} srcs__sample`, "aria-hidden": "true" }, entry.key);
    let name: HTMLElement;
    if (entry.runs.length > 0) {
      const button = h(
        "button",
        { type: "button", class: "srcs__name", "aria-pressed": "false", title: "Mark this source alone" },
        entry.label,
      );
      button.addEventListener("click", () => {
        if (!reveal()) return;
        closeCard();
        options.only = options.only === entry.id ? null : entry.id;
        mark();
        syncLegend();
        say(
          options.only
            ? `Marking ${entry.label} alone: ${passages(entry.runs.length)}.`
            : "Marking every source.",
        );
      });
      names.set(entry.id, button);
      name = button;
    } else {
      name = h("span", { class: "srcs__name srcs__name--plain" }, entry.label);
    }
    const meta = join([entry.title, entry.date, entry.stat], " · ");
    const summary = h("p", { class: "srcs__summary" }, summaryOf(entry) ?? "");
    summaries.set(entry.id, summary);
    // A passage's note is on its card. A source with no passage has no card,
    // so what the notes say of it is said here.
    const notes = (entry.runs.length > 0 ? [] : entry.notes)
      .slice(0, 2)
      .map((key) => refOf(layer, key))
      .filter((ref) => ref !== null)
      .map((ref) =>
        h(
          "blockquote",
          { class: "srcs__note" },
          h(
            "span",
            { class: "srcs__notehead" },
            ref.onPage ? h("a", { href: NOTES }, ref.heading) : ref.heading,
            ref.onPage ? ", in the section’s notes:" : ":",
          ),
          clip(ref.text, NOTE_LENGTH),
        ),
      );
    const step = (direction: 1 | -1, label: string, text: string): HTMLButtonElement => {
      const button = h("button", { type: "button", class: "srcs__go", "aria-label": label }, text);
      button.addEventListener("click", () => {
        const from = cardIndex !== null && (layer.spans[cardIndex].s ?? "open") === entry.id ? cardIndex : null;
        opener = button;
        go(stepRun(view, entry.id, from, direction), true);
      });
      return button;
    };
    return h(
      "li",
      { class: "srcs__item", "data-source": entry.id },
      sample,
      h(
        "div",
        { class: "srcs__body" },
        h(
          "p",
          { class: "srcs__head" },
          name,
          entry.href
            ? h(
                "a",
                { href: entry.href, target: "_blank", rel: "noopener", class: "usa-link usa-link--external srcs__act" },
                "The Act",
              )
            : null,
        ),
        meta ? h("p", { class: "srcs__meta" }, meta) : null,
        summary,
        ...notes,
      ),
      entry.runs.length > 0
        ? h(
            "div",
            { class: "srcs__nav" },
            step(-1, `Previous passage from ${entry.label}`, "‹"),
            h("span", { class: "srcs__count" }, passages(entry.runs.length)),
            step(1, `Next passage from ${entry.label}`, "›"),
          )
        : null,
    );
  }

  function option(name: "base" | "editorial" | "keys", label: string, checked: boolean): HTMLLabelElement {
    const box = h("input", { type: "checkbox", class: "srcs__box" });
    box.checked = checked;
    box.addEventListener("change", () => {
      closeCard();
      if (name === "keys") {
        keys = box.checked;
        keep(KEYS, keys);
      } else options[name] = box.checked;
      mark();
      syncLegend();
    });
    boxes[name] = box;
    return h("label", { class: "srcs__option" }, box, " ", label);
  }

  /** The control's panel: what is marked, what the marks mean, and the way to the list. */
  function marking(): HTMLElement {
    const base = view.entries.find((entry) => entry.role === "base");
    const editors = view.entries.some((entry) => entry.role === "editors" || entry.under);
    const toList = mount.list
      ? h("a", { href: `#${LIST_ID}`, class: "srcs__listlink" }, "List of sources")
      : null;
    toList?.addEventListener("click", () => {
      const held = document.getElementById(LIST_ID);
      if (held instanceof HTMLDetailsElement) held.open = true;
    });
    return h(
      "div",
      { class: "srcs" },
      h(
        "fieldset",
        { class: "srcs__options" },
        h("legend", { class: "usa-sr-only" }, "What is marked"),
        base ? option("base", `Mark the words of ${base.label}`, options.base) : null,
        editors ? option("editorial", "Mark the editors’ words", options.editorial) : null,
        option("keys", "Print each source’s key in the text", keys),
      ),
      h(
        "details",
        { class: "srcs__about" },
        h("summary", { class: "srcs__aboutsummary" }, "About these marks"),
        h(
          "p",
          {},
          "Each passage is attributed to the Act whose words it now is, as the section’s source credit and the Code’s notes record. Where an Act restated a provision in full, that Act is the source of all of the provision’s words, including words the earlier text also had.",
        ),
        h(
          "p",
          {},
          "The Code’s editors supply the section number, headings an Act did not write, and references in the Code’s form. A change the editors made to carry out a law that did not amend the text has that law’s colour and a dotted line.",
        ),
        mount.guide ? h("p", {}, h("a", { href: mount.guide }, "How the sources are found")) : null,
      ),
      toList ? h("p", { class: "srcs__more" }, toList) : null,
    );
  }

  // ------------------------------------------------------------- the table

  function table(): HTMLElement {
    const rows = byProvision(view).map((row) =>
      h(
        "tr",
        {},
        h("th", { scope: "row" }, h("a", { href: `#${row.id}` }, row.label)),
        h(
          "td",
          {},
          h(
            "ul",
            { class: "srcs-table__list" },
            ...row.sources.map((item) => {
              const refs = item.refs.map((key) => refOf(layer, key)).filter((ref) => ref !== null);
              return h(
                "li",
                {},
                h("span", { class: "srcs-table__key" }, item.key),
                ` ${item.label}, ${kindWord(item.kind)}`,
                ...refs.flatMap((ref) => ["; ", ref.onPage ? h("a", { href: NOTES }, ref.heading) : ref.heading]),
              );
            }),
          ),
        ),
      ),
    );
    return h(
      "details",
      { class: "srcs-table", id: TABLE_ID },
      h("summary", { class: "srcs-table__summary" }, "Sources by provision"),
      h(
        "div",
        { class: "srcs-table__scroll", tabindex: "0", role: "region", "aria-label": "Sources by provision" },
        h(
          "table",
          { class: "usa-table usa-table--borderless srcs-table__table" },
          h("caption", { class: "usa-sr-only" }, `The sources of each provision of ${layer.citation}`),
          h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Provision"), h("th", { scope: "col" }, "Sources"))),
          h("tbody", {}, ...rows),
        ),
      ),
    );
  }

  // ----------------------------------------------------------- on and off

  /** The text the layer was built over is the text on the page. */
  const fits = matches(pageText(mount.article), layer);

  if (fits) {
    mount.panel.replaceChildren(marking());
    mount.list?.replaceChildren(h("ul", { class: "srcs srcs__list" }, ...view.entries.map(legendItem)), table());
    syncLegend();
  } else {
    for (const where of [mount.panel, mount.list]) where?.replaceChildren(h("p", { class: "srcs__none" }, MISMATCH));
  }

  /** Mark the text, opening the control, for an action in the list. */
  function reveal(): boolean {
    if (shown) return true;
    mount.open();
    return show();
  }

  function show(): boolean {
    if (shown) return true;
    if (!fits) {
      mount.status.textContent = MISMATCH;
      return false;
    }
    page = pageText(mount.article);
    mark();
    syncLegend();
    mount.article.addEventListener("pointerover", onOver);
    mount.article.addEventListener("pointerout", onOut);
    mount.article.addEventListener("click", onClick);
    document.addEventListener("click", onDocumentClick);
    document.addEventListener("keydown", onKey, true);
    shown = true;
    const count = view.entries.filter((entry) => entry.runs.length > 0).length;
    mount.status.textContent = `Sources shown: ${count} source${count === 1 ? "" : "s"} of ${layer.citation}.`;
    return true;
  }

  return {
    show,
    hide(): void {
      if (!shown) return;
      closeCard();
      cardElement.remove();
      applied?.remove();
      applied = null;
      marksOf = new Map();
      page = null;
      mount.article.classList.remove("lyr-keys");
      mount.article.removeEventListener("pointerover", onOver);
      mount.article.removeEventListener("pointerout", onOut);
      mount.article.removeEventListener("click", onClick);
      document.removeEventListener("click", onDocumentClick);
      document.removeEventListener("keydown", onKey, true);
      shown = false;
      mount.status.textContent = "Sources hidden.";
    },
  };
}

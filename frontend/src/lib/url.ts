/**
 * Every reader href goes through here — CLAUDE.md architecture rule 5: "`/app`
 * is spelled out once." `API` is the identifier-mirroring machine prefix
 * (`/api/v1/us/usc/…`, ADR-0009); `APP` is the reader's own prefix (ADR-0010).
 */

export const APP = "/app";
/** `identifier` already carries `/us/usc/…` (it *is* the USLM `@identifier`),
 * so the machine-surface prefix is just `/api/v1` — `apiHref("/us/usc/t16/s45f")`
 * becomes `/api/v1/us/usc/t16/s45f`, matching `api/routes.py`'s route exactly. */
export const API = "/api/v1";

export interface ApiParams {
  release?: string | null;
  date?: string | null;
  format?: string | null;
}

function query(params: ApiParams): string {
  const pairs = Object.entries(params).filter(
    (entry): entry is [string, string] => entry[1] != null && entry[1] !== "",
  );
  if (pairs.length === 0) return "";
  return `?${new URLSearchParams(pairs).toString()}`;
}

/**
 * Percent-encode an identifier for use in a URL, leaving `/` as `/`.
 *
 * Not cosmetic. **OLRC writes section numbers with an EN DASH** —
 * `/us/usc/t16/s45a–1`, U+2013 — and 5,697 of the corpus's 65,938 sections
 * contain one. A raw en dash in a `Location:` header is a crash, not a wobble:
 * a header value is a ByteString, and Node throws
 * `Cannot convert argument to a ByteString because the character at index 20
 * has a value of 8211`. Both places this app redirects — the citation box and
 * the `?id=` guid lookup — 500 on those sections without this.
 *
 * `encodeURI` rather than `encodeURIComponent` because the identifier's slashes
 * are path structure, not data.
 */
function encodePath(identifier: string): string {
  return encodeURI(identifier);
}

/** A page under `/app` — always HTML, no negotiation. */
export function appHref(identifier: string, release?: string | null): string {
  return `${APP}${encodePath(identifier)}${query({ release })}`;
}

/** `/api/v1/us/usc/…` — the machine surface. */
export function apiHref(identifier: string, params: ApiParams = {}): string {
  return `${API}${encodePath(identifier)}${query(params)}`;
}

/** The bare citation URL (ADR-0009/0010): what a citation *is*, unprefixed by
 * either surface, and the form worth pasting or printing. */
export function citationHref(identifier: string, release?: string | null): string {
  return `${encodePath(identifier)}${query({ release })}`;
}

/**
 * `/app/versions/…` — the change timeline for a section (Day 4).
 *
 * `view` is `all` for every recorded version and omitted for the default view
 * of statutory changes (ADR-0075), so the address of the default is the address
 * this route has always had.
 */
export function versionsHref(
  identifier: string,
  view?: string | null,
  window?: { from: string; to?: string | null } | null,
): string {
  const params = new URLSearchParams();
  if (view === "all") params.set("view", "all");
  // A date window (ADR-0084): `from` alone runs to today, the way the API
  // reads it, so an empty `to` is left out rather than written empty.
  if (window?.from) {
    params.set("from", window.from);
    if (window.to) params.set("to", window.to);
  }
  const query = params.toString();
  return `${versionsAction(identifier)}${query ? `?${query}` : ""}`;
}

/** The path half of `versionsHref`, for the date-window GET form whose own
 *  fields supply the query string (rule 5: a form action is an href). */
export function versionsAction(identifier: string): string {
  return `${APP}/versions${encodePath(identifier)}`;
}

/**
 * `/app/diff/…?from=&to=` — a redline between two release points (Day 4).
 *
 * `provision` names a sub-section path — `/c/5` — of the section being
 * compared. It rides as a query parameter rather than a fragment because the
 * server has to act on it: the redline is built page-side, and a fragment never
 * leaves the browser. The page anchors and marks that provision inside the
 * whole section's redline, which is ADR-0001's rule about never losing context
 * applied to a comparison.
 */
export function diffHref(
  identifier: string,
  from: string,
  to: string,
  provision?: string | null,
): string {
  const params = new URLSearchParams({ from, to });
  if (provision) params.set("at", provision);
  return `${diffAction(identifier)}?${params.toString()}`;
}

/** The path half of `diffHref`, for a GET form whose own fields supply the
 *  query string. Rule 5 is about every reader href being built here, and a
 *  form action is one. */
export function diffAction(identifier: string): string {
  return `${APP}/diff${encodePath(identifier)}`;
}

/** `/api/v1/sections/…/diff?from=&to=` — the *source-level* redline: the same
 * two release points, diffed as verbatim XML (ADR-0016). The reader's own diff
 * page shows the reading text instead (ADR-0026) and links here for the bytes,
 * which is the one place the two views are named side by side. */
export function apiDiffHref(identifier: string, from: string, to: string): string {
  return `${API}/sections${encodePath(identifier)}/diff?${new URLSearchParams({ from, to }).toString()}`;
}

/** `/app/preview/…` — the hover preview of a cited provision (ADR-0024).
 *
 * An Astro *endpoint*, not a page: it returns the rendered fragment so no USLM
 * renderer reaches the browser. `uslm.ts` stamps this URL on every internal
 * reference as `data-preview`, and `CitePreview`'s inline script — which can
 * import nothing — fetches it verbatim. It goes through `encodePath` for the
 * same reason everything else here does: 5,697 sections have a number
 * containing U+2013. */
export function previewHref(identifier: string, release?: string | null): string {
  return `${APP}/preview${encodePath(identifier)}${query({ release })}`;
}

/** `/app/provisions` — the reader's one watchlist page (Day 5). */
export function provisionsHref(): string {
  return `${APP}/provisions`;
}

/**
 * Validate a `?next=` destination before navigating to it.
 *
 * `loginHref`/`signupHref` put a return destination in the query string and the
 * auth forms navigate to it after a successful `fetch`. Taken at face value —
 * which is what both pages used to do — that is two live holes at the exact
 * moment someone is typing a password:
 *
 *   - `?next=https://evil.example/` is an **open redirect** off the trusted
 *     origin, straight from the login form to a copy of it.
 *   - `?next=javascript:…` is script execution in this page's **own origin**,
 *     because `window.location.assign` honours that scheme.
 *
 * So the rule is an allowlist, not a denylist: the value must be a path on this
 * origin under `/app/`. Anything else — any scheme, any authority, any path
 * outside the reader — falls back to the watchlist page. A denylist here would
 * be a losing game (`java\nscript:`, `//evil`, `/\evil`, `%6a%61…`); "starts
 * with /app/ and contains no scheme or authority" is checkable.
 */
export function safeNext(value: string | null | undefined): string {
  const fallback = provisionsHref();
  if (!value) return fallback;

  // Strip the control characters browsers ignore when parsing a URL: without
  // this, `java\tscript:alert(1)` reads as a path here and as a scheme there.
  const candidate = value.replace(/[\x00-\x1f\x7f\s]/gu, "");
  if (!candidate) return fallback;

  // A leading `//` (or `/\`) is protocol-relative — an authority, not a path.
  if (/^[/\\]{2}/u.test(candidate)) return fallback;
  // Any scheme at all. A colon before the first `/` means the string is naming
  // something other than a path on this origin.
  const firstSlash = candidate.indexOf("/");
  const firstColon = candidate.indexOf(":");
  if (firstColon !== -1 && (firstSlash === -1 || firstColon < firstSlash)) {
    return fallback;
  }
  // And after all that it still has to be a page in this reader.
  if (!candidate.startsWith(`${APP}/`)) return fallback;
  return candidate;
}

/** `/app/goto?q=…` — where the site's one search box posts. A plain GET target,
 * so the box needs no JavaScript and the result is a URL worth pasting.
 *
 * It is named for what it does most of the time rather than for everything it
 * does: `/app/goto` is a router now, and a query it cannot read as a citation
 * ends up at `searchHref` instead. */
export function gotoHref(query?: string | null): string {
  return query ? `${APP}/goto?q=${encodeURIComponent(query)}` : `${APP}/goto`;
}

/** `/app/search?q=…` — keyword results.
 *
 * `cites` marks a query that arrived as `cites <citation>`: a request for the
 * provisions that *cite* one, which this site cannot answer yet and answers as
 * a keyword search over the subject, saying so on the page. The flag is what
 * lets it say so. See `docs/citation-index-plan.md`.
 *
 * `release` and `date` are the two ways to ask for a moment in time, and they
 * are the same two a citation URL takes. `date` was missing here, which is why
 * paging a dated search silently fell back to the text in force at page two —
 * the pager rebuilds its own href, and could only rebuild what this accepts. */
export function searchHref(
  query: string,
  opts: {
    cites?: boolean;
    release?: string | null;
    date?: string | null;
    sort?: string | null;
    offset?: number | null;
  } = {},
): string {
  const params = new URLSearchParams({ q: query });
  if (opts.release) params.set("release", opts.release);
  if (opts.date) params.set("date", opts.date);
  if (opts.cites) params.set("cites", "1");
  // `relevance` is the default, so leaving it out keeps the plain search URL
  // plain — and keeps two URLs from naming the same search.
  if (opts.sort && opts.sort !== "relevance") params.set("sort", opts.sort);
  if (opts.offset) params.set("offset", String(opts.offset));
  return `${APP}/search?${params.toString()}`;
}

/** `/app/login`, carrying where to return to after signing in. */
/** `/app/search/syntax` — the operators the search box accepts (ADR-0031). */
export function syntaxHref(): string {
  return `${APP}/search/syntax`;
}

/** `/app/data/version-changes` — how this site classifies a version change and
 *  what the corpus contains (ADR-0076). The default order is the Code's own, so
 *  it is left out of the URL and every sorted view is citable by address. */
export function versionDataHref(sort?: string | null): string {
  const path = `${APP}/data/version-changes`;
  return sort && sort !== "title" ? `${path}?sort=${encodeURIComponent(sort)}` : path;
}

/** `/app/sources` — the titles and sections that have sources, and how the
 *  sources are found (ADR-0140). With a title, that title's sections: `show` is
 *  `with` or `without`, and every section in force is the default, left out of
 *  the address. */
export function sourcesHref(
  title?: string | null,
  opts: { show?: string | null; offset?: number | null } = {},
): string {
  if (!title) return `${APP}/sources`;
  const params = new URLSearchParams();
  if (opts.show && opts.show !== "all") params.set("show", opts.show);
  if (opts.offset) params.set("offset", String(opts.offset));
  const built = params.toString();
  return `${APP}/sources/${encodeURIComponent(title)}${built ? `?${built}` : ""}`;
}

/** A section's page with the Sources view open on arrival (ADR-0103). */
export function sourcesViewHref(identifier: string): string {
  return `${appHref(identifier)}?view=sources`;
}

/** `/app/settings` — the signed-in reader's preferences. */
export function settingsHref(): string {
  return `${APP}/settings`;
}

export function loginHref(next?: string | null): string {
  return next ? `${APP}/login?next=${encodeURIComponent(next)}` : `${APP}/login`;
}

/** `/app/signup`, same `next` convention as `loginHref`. */
export function signupHref(next?: string | null): string {
  return next ? `${APP}/signup?next=${encodeURIComponent(next)}` : `${APP}/signup`;
}

/** `45f.` → `45f`: the page supplies its own punctuation (`doc-title__num`
 * already appends "."), so a source num that carries a trailing period would
 * otherwise double it. */
export function trimNum(num: string | null | undefined): string {
  if (!num) return "";
  return num.trim().replace(/\.$/u, "");
}

/**
 * The identifiers to try, nearest first, when one resolves to nothing.
 *
 * `/us/usc/t16/s45f/c/5` → `/us/usc/t16/s45f`, `/us/usc/t16`. Stops at the
 * title: `/us/usc` is the front page and is not an identifier the API answers,
 * and anything above it belongs to a different code.
 *
 * Every segment is a candidate rather than only the title, because the trail a
 * reader wants back is the nearest thing that exists — a mistyped subsection of
 * a real section should offer the section, not the whole title. The list is
 * short by construction (a section identifier has at most a handful of
 * segments), which is what makes trying them one at a time affordable on a page
 * nobody reaches on purpose.
 */
export function ancestorIdentifiers(identifier: string): string[] {
  const parts = identifier.replace(/\/+$/u, "").split("/").filter(Boolean);
  // ["us", "usc", "t16", …] — anything shorter has no title in it.
  if (parts.length < 4 || parts[0] !== "us" || parts[1] !== "usc") return [];
  const out: string[] = [];
  for (let end = parts.length - 1; end >= 3; end -= 1) {
    out.push(`/${parts.slice(0, end).join("/")}`);
  }
  return out;
}

/** `05` → `5`, `05a` → `5a`. OLRC's `titlesAffected` carries the *file-naming*
 * form of a title number — zero-padded, because that is how the zips are named
 * — and no URL in this reader uses it: the identifier scheme is `/us/usc/t5a`
 * (CLAUDE.md gotcha 16). */
export function unpadTitle(num: string): string {
  return num.replace(/^0+(?=\d)/u, "");
}

/** Sort key for a title number, the TypeScript half of
 * `storage.postgres.title_sort_key`: `5a` sorts after `5` and before `6`, and
 * `10` after `9`. A title number is a string and must never be compared as one
 * — sorted as text, the Code reads `1, 10, 11, 11a, 12, … 2, 20`, which is what
 * the front page listed for eight sessions (ADR-0025). */
export function titleSortKey(num: string): [number, string] {
  const match = /^(\d+)(.*)$/u.exec(unpadTitle(num));
  return match ? [Number(match[1]), match[2]] : [Number.MAX_SAFE_INTEGER, num];
}

export function compareTitles(a: string, b: string): number {
  const [an, as] = titleSortKey(a);
  const [bn, bs] = titleSortKey(b);
  return an - bn || as.localeCompare(bs);
}

/* ------------------------------------------------- classification tables
 *
 * OLRC's classification tables (ADR-0067) under `/app/classification`. The
 * source publishes one file per congress per session; the reader's URL says
 * which one, and the filters, sort and page ride in the query string.
 */

/** The session segment of a classification URL.
 *
 * The database stores `0` for the 104th congress, whose tables are one
 * whole-congress file rather than one per session. `0` is not a session anyone
 * would type, so the URL writes `all` and the two are mapped in both
 * directions here. */
export type ClassificationSession = "1" | "2" | "all";

/** `0` → `all`. */
export function sessionSegment(session: number): ClassificationSession {
  return session === 1 ? "1" : session === 2 ? "2" : "all";
}

/** `all` → `0`; anything that is not a session at all → `null`, which is what
 *  makes a mistyped URL a 404 rather than a query for session `NaN`. */
export function sessionNumber(segment: string): number | null {
  if (segment === "all") return 0;
  if (segment === "1") return 1;
  if (segment === "2") return 2;
  return null;
}

/**
 * A section number as the tables spell it, from whatever a person typed.
 *
 * `classification_entries.section_norm` is lowercased with a plain hyphen
 * (spec §2), while the corpus's `usc_identifier` carries an EN DASH — the same
 * two spellings gotcha 17 is about. Typed input is matched against the former,
 * so it is normalized to the hyphen here and never to U+2013.
 */
export function normalizeSectionKey(value: string): string {
  return value.trim().toLowerCase().replace(/[‑–—]/gu, "-");
}

/**
 * `?offset=` as the API will accept it, from whatever a URL carried.
 *
 * The counterpart of the `offset` `classificationHref` writes. The route
 * declares it `int` and `ge=0`, so a float is a 422 and an error page where the
 * table should be — `Number("1.5")` is `1.5`, which reaches the API intact and
 * fails there rather than here. Anything unreadable, negative or fractional
 * becomes the first page, which is the same rule `?sort=` follows: a mistyped
 * URL still shows the table.
 */
export function readOffset(raw: string | null | undefined): number {
  const parsed = Number(raw ?? "");
  if (!Number.isFinite(parsed) || parsed <= 0) return 0;
  return Math.floor(parsed);
}

/**
 * Which row a page starts at, from `?offset=` or from `?page=`.
 *
 * `?offset=` is what every link on a paged view writes, and it stays the
 * canonical form: it is the API's own parameter and it survives a page size
 * changing. `?page=` exists for the pager's jump box, where a person types the
 * page they want and nobody should have to multiply. `?offset=` wins when both
 * are present, because it is the one a link wrote.
 *
 * A page number is 1-based and anything unreadable is the first page — the same
 * rule `readOffset` and `?sort=` follow, so a mistyped URL still shows the
 * table.
 */
export function pageOffset(
  params: URLSearchParams,
  limit: number,
): number {
  const offset = params.get("offset");
  if (offset != null && offset !== "") return readOffset(offset);
  const page = Number(params.get("page") ?? "");
  if (!Number.isFinite(page) || page <= 1) return 0;
  return (Math.floor(page) - 1) * limit;
}

export interface ClassificationFilters {
  /** What was typed in the lookup box. Not a filter — the page it lands on
   *  answers it — but it rides in the same query string, so a table chosen
   *  while a query is half-typed arrives with the query still in hand. */
  q?: string | null;
  /** `118-33` — one public law. */
  pl?: string | null;
  /** `101` — a prefix of the law's own section designator. */
  plSection?: string | null;
  title?: string | null;
  section?: string | null;
  sort?: string | null;
  /** The order this view is in when the URL says nothing — `pl` on a session
   *  page (the document as OLRC published it), `pl-desc` on a by-code view (a
   *  history, newest first). The default is omitted from the URL, so one view
   *  has one address. */
  sortDefault?: string;
  offset?: number | null;
}

/**
 * Every order a table of classification rows can be read in (ADR-0071), and the
 * same four `storage.CLASSIFICATION_SORTS` declares.
 *
 * A sort is a key and a direction: `pl` is public law order — the source's own
 * row order inside one document — and `code` is the Code's own, title then
 * section. `-desc` reverses either. The direction lives in the value rather
 * than in a second parameter so that one view is still one URL.
 */
export const CLASSIFICATION_SORTS = ["pl", "pl-desc", "code", "code-desc"] as const;

export type ClassificationSort = (typeof CLASSIFICATION_SORTS)[number];

/** The two keys, each of which a reader can turn round. */
export const CLASSIFICATION_SORT_KEYS = ["pl", "code"] as const;

export type ClassificationSortKey = (typeof CLASSIFICATION_SORT_KEYS)[number];

/** `code-desc` → `code`. */
export function sortKey(sort: string): ClassificationSortKey {
  return sort.startsWith("code") ? "code" : "pl";
}

/** Is this the reversed direction of its key? */
export function sortDescending(sort: string): boolean {
  return sort.endsWith("-desc");
}

/**
 * What clicking a column heading, or the order already in force, leads to.
 *
 * Clicking the key that is already on reverses it; clicking the other key
 * starts it in its own ascending direction rather than carrying the current
 * direction across. Public law order and Code order descend into different
 * things, and a reader choosing "U.S. Code" is asking for the Code's order, not
 * for the reverse of it.
 */
export function nextSort(current: string, key: ClassificationSortKey): ClassificationSort {
  if (sortKey(current) !== key) return key;
  return (sortDescending(current) ? key : `${key}-desc`) as ClassificationSort;
}

/** A `?sort=` from a URL, or the view's default when it names no order this
 *  reader can be shown. */
export function readSort(raw: string | null | undefined, fallback: string): string {
  return (CLASSIFICATION_SORTS as readonly string[]).includes(raw ?? "")
    ? (raw as string)
    : fallback;
}

/**
 * `/app/classification`, `/app/classification/118/2`, and either with filters.
 *
 * Defaults are omitted rather than written out, so one view has one URL: the
 * source's order and the first page spell themselves by their absence. A
 * congress without a session (or the other way round) names no file, so both
 * are required together or the base page is returned.
 */
export function classificationHref(
  congress?: number | string | null,
  session?: string | null,
  opts: ClassificationFilters = {},
): string {
  const base =
    congress != null && congress !== "" && session
      ? `${APP}/classification/${congress}/${session}`
      : `${APP}/classification`;
  const params = new URLSearchParams();
  if (opts.q) params.set("q", opts.q);
  if (opts.pl) params.set("pl", opts.pl);
  if (opts.plSection) params.set("pl_section", opts.plSection);
  if (opts.title) params.set("title", opts.title);
  if (opts.section) params.set("section", normalizeSectionKey(opts.section));
  if (opts.sort && opts.sort !== (opts.sortDefault ?? "pl")) params.set("sort", opts.sort);
  if (opts.offset) params.set("offset", String(opts.offset));
  const query = params.toString();
  return query ? `${base}?${query}` : base;
}

/** `/app/classification/ecct` — the Editorial Classification Change Table. */
export function classificationEcctHref(): string {
  return `${APP}/classification/ecct`;
}

/** One table as the lookup scopes to it: `118-2`, `104-all`.
 *
 * The value of the scope `<select>` and of the session page's `?scope=`, so a
 * no-script submission round-trips it. A dash rather than a slash because the
 * value rides in a query string, where a slash would be percent-encoded. */
export function classificationScopeValue(
  congress: number | string,
  session: string,
): string {
  return `${congress}-${session}`;
}

/** The scope value back into its parts. Anything that names no table — an
 *  empty select, a hand-edited value — scopes nothing rather than erroring. */
export function parseClassificationScope(
  value: string | null | undefined,
): { congress: number; session: ClassificationSession } | null {
  const match = /^(\d+)-(1|2|all)$/u.exec(value ?? "");
  if (!match) return null;
  return { congress: Number(match[1]), session: match[2] as ClassificationSession };
}

/** `/api/v1/classifications/suggest?q=…` — what the lookup's listbox fetches.
 *
 * Built here rather than in the island for architecture rule 5's reason and one
 * more: an `is:inline` script imports nothing, so a URL written inside it is a
 * second copy of this one. The page renders `classificationSuggestHref("")` into
 * a data attribute and the island appends the encoded query to it — which is
 * why `q=` is always the last parameter, with the scope's two ahead of it. */
export function classificationSuggestHref(
  query: string,
  scope?: { congress: number | string; session: string } | null,
): string {
  const prefix = scope
    ? `${API}/classifications/suggest?congress=${scope.congress}&session=${scope.session}&q=`
    : `${API}/classifications/suggest?q=`;
  return prefix + encodeURIComponent(query);
}

/**
 * Where one lookup suggestion leads.
 *
 * The API returns a ready-made `href` and the same answer in structured pieces.
 * This builds from the pieces, because a reader URL is this module's to write
 * (architecture rule 5) — and because the identifier in a `section-notes`
 * suggestion is the corpus's EN DASH, which `appHref` percent-encodes and a
 * pasted string would not.
 *
 * The six kinds the API defines today, and an unknown one falls back to the
 * path it was given: a suggestion this reader does not recognise should still
 * go somewhere rather than nowhere.
 *
 * `title-in-table` and `title-classifications` carry a title and no section,
 * which is the whole of what makes them a different destination from the two
 * section kinds beside them.
 */
export function classificationSuggestionHref(suggestion: {
  kind: string;
  href: string;
  congress?: number | null;
  session_label?: string | null;
  pl?: string | null;
  pl_section?: string | null;
  title_num?: string | null;
  section?: string | null;
  identifier?: string | null;
  fragment?: string | null;
}): string {
  if (suggestion.kind === "pl" && suggestion.congress != null && suggestion.session_label) {
    return classificationHref(suggestion.congress, suggestion.session_label, {
      pl: suggestion.pl,
      plSection: suggestion.pl_section,
    });
  }
  if (suggestion.kind === "section-notes" && suggestion.identifier) {
    return `${appHref(suggestion.identifier)}${suggestion.fragment ?? ""}`;
  }
  if (
    suggestion.kind === "section-in-table" &&
    suggestion.congress != null &&
    suggestion.session_label &&
    suggestion.title_num
  ) {
    return classificationHref(suggestion.congress, suggestion.session_label, {
      title: suggestion.title_num,
      section: suggestion.section,
    });
  }
  if (suggestion.kind === "section-classifications" && suggestion.title_num) {
    return classificationHref(null, null, {
      title: suggestion.title_num,
      section: suggestion.section,
    });
  }
  if (
    suggestion.kind === "title-in-table" &&
    suggestion.congress != null &&
    suggestion.session_label &&
    suggestion.title_num
  ) {
    return classificationHref(suggestion.congress, suggestion.session_label, {
      title: suggestion.title_num,
    });
  }
  if (suggestion.kind === "title-classifications" && suggestion.title_num) {
    return classificationHref(null, null, { title: suggestion.title_num });
  }
  return `${APP}${suggestion.href}`;
}

/**
 * Where a suggestion filters one table, or `null` when it names something else.
 *
 * Three of the six kinds land inside a session table: a public law lands in the
 * table covering it, and `section-in-table` and `title-in-table` land in the
 * table the lookup was scoped to. The other three — the section's notes in the
 * reader, and the two corpus-wide by-code views — are not a filter on any one
 * table and answer `null` here.
 *
 * The session page uses this to apply what was typed instead of listing it: a
 * query submitted from the box on a table becomes that table with the filter
 * on. `sort` is carried through so applying a filter does not reorder the rows
 * the reader is already reading.
 */
export function classificationTableFilterHref(
  suggestion: {
    kind: string;
    congress?: number | null;
    session_label?: string | null;
    pl?: string | null;
    pl_section?: string | null;
    title_num?: string | null;
    section?: string | null;
    identifier?: string | null;
    fragment?: string | null;
  },
  sort?: string | null,
): string | null {
  const { congress, session_label: session } = suggestion;
  if (congress == null || !session) return null;
  if (suggestion.kind === "pl") {
    return classificationHref(congress, session, {
      pl: suggestion.pl,
      plSection: suggestion.pl_section,
      sort,
    });
  }
  if (suggestion.kind === "section-in-table" && suggestion.title_num) {
    return classificationHref(congress, session, {
      title: suggestion.title_num,
      section: suggestion.section,
      sort,
    });
  }
  if (suggestion.kind === "title-in-table" && suggestion.title_num) {
    return classificationHref(congress, session, { title: suggestion.title_num, sort });
  }
  return null;
}

/** govinfo's page for a public law. Predictable from (congress, number), which
 *  congress.gov's is not — its URLs are keyed by the bill, and the tables do
 *  not carry one. */
export function govinfoPlawHref(congress: number | string, num: number | string): string {
  return `https://www.govinfo.gov/app/details/PLAW-${congress}publ${num}`;
}

/** The first Statutes at Large volume OLRC serves page images for, at
 *  `/images/stat/{volume}/{page}.png`, which is what its relaunched tables link
 *  each Stat. page to. Measured 2026-10-13: 139 and 140 answer, 109 to 138 do
 *  not, and govinfo's link service answers 121 and 138 and not 139 or 140
 *  (ADR-0093). */
export const OLRC_STAT_IMAGES_FROM = 139;

/** One Stat. page: OLRC's page image for the volumes it has them for, govinfo's
 *  link service for the rest. Only ever built from an integer page:
 *  `110 Stat. 3009-587` is a single page whose label neither takes. */
export function statuteHref(volume: number | string, page: number | string): string {
  return Number(volume) >= OLRC_STAT_IMAGES_FROM
    ? `https://uscode.house.gov/images/stat/${volume}/${page}.png`
    : `https://www.govinfo.gov/link/statute/${volume}/${page}`;
}

/** `/c/5` → `(c)(5)`. USLM's short-form vocabulary is empty below section
 * (`docs/prior-art.md` §1), so a provision path is bare designators with no
 * level name attached — "(c)(5)" is the honest reading, not "paragraph (c)(5)",
 * because a bare designator's level (subsection? subparagraph?) is not
 * recoverable from the string alone. */
export function provisionLabel(remainder: string): string {
  return remainder
    .split("/")
    .filter((segment) => segment.length > 0)
    .map((segment) => `(${segment})`)
    .join("");
}

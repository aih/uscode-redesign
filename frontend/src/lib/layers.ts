/**
 * The layers this reader can show over a section's text (ADR-0103).
 *
 * A section answer lists the layers published for its text (`Section.layers`,
 * ADR-0102). A page offers a control for one when the reader has a view for
 * it, the feature is switched on, and the page shows the newest release point,
 * which is the only text a layer is built over (ADR-0101).
 */

import { SOURCES_ENABLED } from "./features";
import type { Section } from "./types";
import { sourcesHref } from "./url";

export interface ReaderLayer {
  /** The layer's name in the API. */
  name: string;
  /** The control's label. */
  label: string;
  loading: string;
  /** Said when the layer or the view's code did not arrive. */
  failed: string;
  /** Said when the API answered 429. */
  busy: string;
  /** Where the view's method is written, under `/app`. */
  guide: string;
  enabled: boolean;
}

export const READER_LAYERS: ReaderLayer[] = [
  {
    name: "sources",
    label: "Sources",
    loading: "Loading sources…",
    failed: "Sources could not be loaded.",
    busy: "Too many requests just now, so the sources were not loaded. Wait a moment and try again.",
    guide: `${sourcesHref()}#method`,
    enabled: SOURCES_ENABLED,
  },
];

export interface LayerOffer {
  layer: ReaderLayer;
  /** Where the browser fetches the layer file. */
  href: string;
}

/** A set's id, as `storage/layers.py` accepts one. */
const SET_ID = /^[a-z0-9][a-z0-9._-]{0,63}$/u;

/** `?set=` as given on a page's URL, or null when it is not a set's id. */
export function stagedSet(url: URL): string | null {
  const value = url.searchParams.get("set");
  return value && SET_ID.test(value) ? value : null;
}

export interface PageFacts {
  /** The page shows the newest release point its title has. */
  newest: boolean;
  /** The page may be cached without limit (`cacheControl` in `lib/cache.ts`). */
  pinned?: boolean;
  /** A staged set named on the page's URL (ADR-0102). */
  set?: string | null;
}

/**
 * The controls a section page shows.
 *
 * A published layer is asked for at the address the section answer gives,
 * which names the layer's version and is cached without limit. A page that is
 * itself cached without limit asks without the version, so a layer built again
 * for the same text reaches it. With a staged set, the control is offered for
 * every layer the reader has a view for, and the file is asked for from that
 * set.
 */
export function layerOffers(
  section: Pick<Section, "content_hash" | "layers">,
  page: PageFacts,
  known: ReaderLayer[] = READER_LAYERS,
): LayerOffer[] {
  if (!page.newest || !section.content_hash) return [];
  const offers: LayerOffer[] = [];
  for (const layer of known) {
    if (!layer.enabled) continue;
    const address = `/api/v1/layers/${layer.name}/version/${section.content_hash}`;
    if (page.set) {
      offers.push({ layer, href: `${address}?set=${encodeURIComponent(page.set)}` });
      continue;
    }
    const published = section.layers?.find((ref) => ref.name === layer.name);
    if (published) offers.push({ layer, href: page.pinned ? address : published.href });
  }
  return offers;
}

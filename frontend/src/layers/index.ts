/**
 * The overlay's entry (ADR-0103): what the page loads when a reader opens a
 * layer's control.
 *
 * `LayerControl.astro`'s inline script fetches a layer file and this module at
 * once, then asks `window.uscLayers` for the view by the layer's name. A new
 * kind of layer adds a line to `VIEWS`.
 */

import type { Layer } from "./format";
import { start, type Controller, type Mount } from "./view";

const VIEWS: Record<string, (mount: Mount, layer: Layer) => Controller> = {
  sources: start,
};

export interface Layers {
  /** The view over a layer file, or null for a file this code does not read. */
  start(name: string, mount: Mount, layer: unknown): Controller | null;
}

declare global {
  interface Window {
    uscLayers?: Layers;
  }
}

function readable(name: string, layer: unknown): layer is Layer {
  const file = layer as Partial<Layer> | null;
  return (
    !!file &&
    file.format === "usc-layer/1" &&
    file.layer === name &&
    Array.isArray(file.spans) &&
    Array.isArray(file.sources) &&
    Array.isArray(file.blocks) &&
    typeof file.text_sha256 === "string"
  );
}

window.uscLayers = {
  start(name, mount, layer) {
    if (!Object.hasOwn(VIEWS, name) || !readable(name, layer)) return null;
    return VIEWS[name](mount, layer);
  },
};
document.dispatchEvent(new CustomEvent("usc:layers-code"));

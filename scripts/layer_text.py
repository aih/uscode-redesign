"""The layers of sets in a store with the XML the Code site serves for their
sections: the input of the reader's check of a layer's text.

    uv run python scripts/layer_text.py SET [SET…] [--store provenance/store]
        [--offline] [--out data/layers/layer-text.jsonl]

For each member of each set's manifest it reads the section from the Code
site through the collector's fetcher and its cache (`LAYERS_WORK_DIR`,
`--offline` for the cache alone), compares the layer's `content_hash` with the
section's, and writes one line of JSON: the identifier, the layer's
`text_length` and `text_sha256`, the SHA-256 of its spans' text, and the XML.
It exits 1 when a hash differs.

The reader's side builds its own text stream over each XML:

    cd frontend && LAYER_TEXT=../data/layers/layer-text.jsonl npx vitest run tests/layertext.test.ts
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from provenance.collect import CODE_API  # noqa: E402
from provenance.http import Fetcher, quote  # noqa: E402

DATA = Path(os.environ.get("LAYERS_WORK_DIR") or ROOT / "data" / "layers")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("sets", nargs="+")
    parser.add_argument("--store", default=str(ROOT / "provenance" / "store"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--out", default=str(DATA / "layer-text.jsonl"))
    args = parser.parse_args()

    store = Path(args.store)
    fetcher = Fetcher(DATA / "cache", offline=args.offline)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    written = differ = 0
    with out.open("w", encoding="utf-8") as lines:
        for set_id in args.sets:
            manifest = json.loads(gzip.decompress((store / "sets" / set_id / "manifest.json.gz").read_bytes()))
            for member in manifest["members"]:
                layer = json.loads(gzip.decompress((store / member["key"]).read_bytes()))
                section = fetcher.get(quote(CODE_API, member["identifier"])).body
                if section["content_hash"] != layer["content_hash"]:
                    differ += 1
                    print(f"{set_id} {member['citation']}: the site serves {section['content_hash'][:16]}", file=sys.stderr)
                text = "".join(span["t"] for span in layer["spans"])
                record = {
                    "set": set_id,
                    "identifier": member["identifier"],
                    "text_length": layer["text_length"],
                    "text_sha256": layer["text_sha256"],
                    "spans_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    "xml": section["xml"],
                }
                lines.write(json.dumps(record, ensure_ascii=False) + "\n")
                written += 1
    print(f"{written} layers in {out}; {differ} with another content hash than the site serves")
    return 1 if differ else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Derive the comms block into every fixture. No models, no audio, no network.

`backend/advisor.py` is a pure function of a scored clip, so recomputing it is free and it
does not belong inside the expensive scoring run. Keeping it here means the comms rules can
be changed and re-applied in a second instead of re-running SER over the whole corpus.

The bundling half of this job already exists: `frontend/scripts/sync-fixtures.mjs` runs on
`predev` and `prebuild`, so `frontend/public/fixtures/` is rebuilt from `data/fixtures/` on
every dev start and every deploy. This script writes `data/fixtures/`; that one copies it.

    python scripts/15_publish_fixtures.py
"""

from __future__ import annotations

import collections
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from backend import advisor  # noqa: E402

FIXTURES_DIR = REPO / "data" / "fixtures"
MOCK = REPO / "data" / "mock_response.json"


def advise_into(payload: dict) -> dict:
    """Attach the comms block. Clip payloads only — a session fixture has no fusion."""
    if "fusion" in payload:
        payload["advisory"] = advisor.advise(payload)
    return payload


def main() -> None:
    sources = sorted(FIXTURES_DIR.glob("*.json"))
    if not sources:
        raise SystemExit("no fixtures — run `make score` or `make sweep` first")

    windows: collections.Counter = collections.Counter()
    overrides: collections.Counter = collections.Counter()
    clip_ids: dict[str, list[str]] = {}

    for path in sources:
        payload = json.loads(path.read_text())
        # Only touch the files this script has something to say about. It globs every
        # fixture, but only a clip payload gets an advisory — and a blind rewrite reformats
        # the rest, which mattered once the corpus grew 61 circuit traces: those are written
        # compact and came back 1,100 lines each, burying the advisory diff under whitespace.
        if "fusion" not in payload:
            continue
        advise_into(payload)
        path.write_text(json.dumps(payload, indent=2) + "\n")
        block = payload.get("advisory")
        if block:
            windows[block["radio_window"]] += 1
            overrides.update(block["overrides"])
            clip_ids.setdefault(payload["identity"]["clip_id"], []).append(path.name)

    if MOCK.exists():
        MOCK.write_text(json.dumps(advise_into(json.loads(MOCK.read_text())), indent=2) + "\n")

    print(f"advised {sum(windows.values())} clip(s): "
          + ", ".join(f"{n} {w}" for w, n in sorted(windows.items())))
    if overrides:
        print("  overrides: " + ", ".join(f"{n} {o}" for o, n in sorted(overrides.items())))

    # A clip_id that appears in two files is a duplicate fixture. `FixtureStore` keys on
    # clip_id so the API silently dedupes, but the OFFLINE path does not: `api.js` fetches
    # every file the bundle index lists, so the same call would appear twice in the alert
    # tower during exactly the demo the bundle exists to protect. Warn loudly rather than
    # deleting files this script does not own.
    duplicates = {cid: names for cid, names in clip_ids.items() if len(names) > 1}
    if duplicates:
        print(f"\nWARNING: {len(duplicates)} clip_id(s) appear in more than one fixture file.")
        print("The API dedupes on clip_id; the bundled offline path does NOT, so these")
        print("would show up twice in the interface. Remove the extra copies:")
        for cid, names in list(duplicates.items())[:3]:
            print(f"  {cid}\n    " + "\n    ".join(names))
        if len(duplicates) > 3:
            print(f"  ... and {len(duplicates) - 3} more")


if __name__ == "__main__":
    main()

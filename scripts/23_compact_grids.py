"""Re-encode already-fetched grid fixtures into the compact delta format.

The fixtures written before scripts/19 gained delta encoding store absolute positions in
tenths of a metre, which is ~135 MB across a season. That is not merely untidy: the data is
committed AND copied into the static build, and the doubled weight took the Vercel function
bundle to 425 MB against a 225 MB limit, so the deploy failed outright.

Re-encoding is a pure transform of what is already on disk — no OpenF1 requests, no
re-fetch. Files that are already compact are left alone, so this is safe to re-run.

    python scripts/23_compact_grids.py
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from importlib import import_module  # noqa: E402

_grid = import_module("19_fetch_grid_positions")

REPO = pathlib.Path(__file__).resolve().parent.parent
GRIDS_DIR = REPO / "data" / "grids"


def main() -> None:
    paths = sorted(GRIDS_DIR.glob("grid__*.json"))
    if not paths:
        raise SystemExit(f"no grid fixtures in {GRIDS_DIR.relative_to(REPO)}")

    before = after = 0
    converted = skipped = 0

    for path in paths:
        size = path.stat().st_size
        before += size
        payload = json.loads(path.read_text())

        if payload.get("encoding") == _grid.ENCODING:
            after += size
            skipped += 1
            continue

        payload["encoding"] = _grid.ENCODING
        payload["scale"] = _grid.POS_SCALE
        for driver in payload["drivers"]:
            driver["x"] = _grid.encode_track(driver["x"])
            driver["y"] = _grid.encode_track(driver["y"])

        path.write_text(json.dumps(payload, separators=(",", ":")))
        after += path.stat().st_size
        converted += 1
        print(f"  {path.name}  {size / 1e6:.1f} -> {path.stat().st_size / 1e6:.1f} MB")

    print(f"\nconverted {converted}, already compact {skipped}")
    print(f"{before / 1e6:.0f} MB -> {after / 1e6:.0f} MB "
          f"({100 * (1 - after / before):.0f}% smaller)")


if __name__ == "__main__":
    main()

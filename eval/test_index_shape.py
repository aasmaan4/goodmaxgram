"""The /clips listing and catalog.json must be the same shape. Plain asserts, no framework.

api.js reads ONE of these depending on whether a backend is configured, and swaps one for
the other without telling anything downstream — the live index "plays the part catalog.json
plays offline". Everything corpus-wide (the driver picker, the garage, race mode, the
methodology counts) then reads `identity` / `fusion` / `context` off whichever arrived.

That contract lived only in a comment, and it broke: `index()` returned flat rows while
catalog.json was clip-shaped, so `sessionKeyOf(c.identity)` threw on the first row and
every visitor with a backend configured got the error shell. The offline path was fine,
which is exactly why it went unnoticed — the demo path is the one that gets looked at.

Shape, not content: this asserts the field paths agree, not that the two sources hold the
same clips. They are built from the same fixtures, so the counts are checked too, but a
CI run without a built frontend skips the comparison rather than failing on it.

    python eval/test_index_shape.py
"""

from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from backend.fixtures import FixtureStore  # noqa: E402

CATALOG = REPO / "frontend" / "public" / "fixtures" / "catalog.json"

PASSED, FAILED = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASSED if condition else FAILED).append(name)
    mark = "ok  " if condition else "FAIL"
    print(f"  {mark} {name}" + (f"  — {detail}" if detail and not condition else ""))


def shape(row: dict) -> dict:
    """Field paths only: top-level keys, and the keys of each nested block."""
    return {k: sorted(v) if isinstance(v, dict) else type(v).__name__ for k, v in row.items()}


print("the /clips index is clip-shaped")

rows = FixtureStore().load().index()
check("the index is not empty", bool(rows))

first = rows[0]
check("a row has identity/fusion/context", set(first) == {"identity", "fusion", "context"},
      str(sorted(first)))

# The three the client cannot work without: `sessionKeyOf` builds its grouping key from
# race_id + driver_id, and every tower and scatter sorts on arousal. Guarded on the blocks
# existing, so a flat row reports as one clear failure instead of a KeyError traceback that
# hides the rest of the run.
identity = first.get("identity") or {}
fusion = first.get("fusion") or {}
check("identity carries race_id", "race_id" in identity)
check("identity carries driver_id", "driver_id" in identity)
check("fusion carries arousal", "arousal" in fusion)

check("every row has the same shape", all(shape(r) == shape(first) for r in rows))
check("no row is missing its identity",
      all((r.get("identity") or {}).get("clip_id") for r in rows))


print("\nthe index and catalog.json agree")

if not CATALOG.exists():
    print(f"  SKIP  {CATALOG.relative_to(REPO)} not built "
          f"(run `npm --prefix frontend run build`)")
else:
    catalog = json.loads(CATALOG.read_text())
    check("catalog.json is not empty", bool(catalog))
    if catalog:
        check("the two agree on shape", shape(catalog[0]) == shape(first),
              f"catalog={sorted(shape(catalog[0]))} index={sorted(shape(first))}")
        check("the two agree on count", len(catalog) == len(rows),
              f"catalog={len(catalog)} index={len(rows)}")
        check("the two agree on clip_ids",
              {r["identity"]["clip_id"] for r in catalog}
              == {(r.get("identity") or {}).get("clip_id") for r in rows})


# --- summary --------------------------------------------------------------------

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    for name in FAILED:
        print(f"  FAILED: {name}")
    sys.exit(1)

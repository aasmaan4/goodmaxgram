"""Fetch whole-grid positions for every race that has scored clips, busiest race first.

Race Mode needs continuous position for all 20 cars, which is ~200 rate-limited OpenF1
requests per race — minutes each, hours for a season. That is fine unattended, but the
ORDER matters: a race nobody has scored a clip for is a race nobody will open in Race
Mode, so this works down from the races carrying the most radio.

Grids are fetched lazily by the client (one race at a time), so having many on disk costs
the browser nothing — only the race on screen is ever downloaded.

    python scripts/22_fetch_all_grids.py
    python scripts/22_fetch_all_grids.py --limit 10
"""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
FIXTURES = REPO / "data" / "fixtures"
PY = sys.executable


def races_by_weight() -> list[tuple[str, int]]:
    """Races that have scored clips, most clips first."""
    counts: collections.Counter = collections.Counter()
    for path in FIXTURES.glob("clip__*.json"):
        try:
            race = json.loads(path.read_text())["identity"]["race_id"]
        except Exception:  # noqa: BLE001 — a half-written fixture is not fatal here
            continue
        counts[race] += 1
    return counts.most_common()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="stop after N races")
    ap.add_argument("--shard", help="'i/n' — interleaved slice, so n copies can run at once")
    args = ap.parse_args()

    todo = [(r, n) for r, n in races_by_weight()
            if not (FIXTURES / f"grid__{r}.json").exists()]
    if args.shard:
        i, n = (int(part) for part in args.shard.split("/"))
        todo = [t for k, t in enumerate(todo) if k % n == i - 1]
    if args.limit:
        todo = todo[: args.limit]

    print(f"{len(todo)} race(s) without a grid fixture\n", flush=True)
    ok = failed = 0
    started = time.time()

    for i, (race, clips) in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {race}  ({clips} scored clips)", flush=True)
        proc = subprocess.run(
            [PY, str(REPO / "scripts" / "19_fetch_grid_positions.py"), "--race", race],
            cwd=REPO, capture_output=True, text=True,
        )
        if proc.returncode == 0:
            ok += 1
            tail = [l for l in proc.stdout.strip().splitlines() if l.strip()]
            print(f"      {tail[-1] if tail else 'done'}", flush=True)
        else:
            failed += 1
            tail = [l for l in (proc.stderr or "").strip().splitlines() if l.strip()]
            print(f"      FAILED — {tail[-1] if tail else proc.returncode}", flush=True)

    print(f"\n{ok} grid(s) fetched, {failed} failed, in {(time.time() - started) / 60:.0f} min")


if __name__ == "__main__":
    main()

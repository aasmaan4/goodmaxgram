"""Trace a circuit for a race from ONE driver's lap. The cheap half of scripts/19+20.

19_fetch_grid_positions.py pulls the whole grid for a whole session — ~200 rate-limited
requests — because Race Mode needs every car at every instant. The dashboard's "where on
track" panel needs nothing of the sort: it needs the shape of the circuit, and one car
going round once draws that exactly. So this fetches a few minutes of a single driver and
stops, which is one or two requests instead of two hundred.

That difference is what makes a circuit for EVERY race affordable, and a real circuit is
what the map needs: without one the panel falls back to the per-clip position cloud, whose
running order has to be guessed and which renders as disconnected fragments.

    python scripts/21_fetch_circuit.py --race 2024_Qatar_Grand_Prix
    python scripts/21_fetch_circuit.py --all
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from importlib import import_module  # noqa: E402

_grid = import_module("19_fetch_grid_positions")

REPO = pathlib.Path(__file__).resolve().parent.parent
CONTEXT_DIR = REPO / "data" / "context"
FIXTURES_DIR = REPO / "data" / "fixtures"

WINDOW_MIN = 6           # minutes of one driver's running — comfortably several laps
START_FRACTION = 0.45    # mid-race: past the opening laps, before the late-race pit phase
RETURN_UNITS = 400       # 40 m, in OpenF1's tenths of a metre
MIN_LAP_S, MAX_LAP_S = 45, 200
MAX_POINTS = 600


def trace_lap(samples: list[tuple[float, int, int]]) -> list[list[int]] | None:
    """One lap out of time-ordered (seconds, x, y): from a point back round to it."""
    for start in range(0, max(1, len(samples) // 3)):
        t0, x0, y0 = samples[start]
        for i in range(start + 1, len(samples)):
            ti, xi, yi = samples[i]
            if ti - t0 < MIN_LAP_S:
                continue
            if ti - t0 > MAX_LAP_S:
                break
            if math.dist((x0, y0), (xi, yi)) < RETURN_UNITS:
                lap = samples[start:i + 1]
                step = max(1, len(lap) // MAX_POINTS)
                return [[x, y] for _, x, y in lap[::step]]
    return None


def build(race_id: str) -> bool:
    target = FIXTURES_DIR / f"circuit__{race_id}.json"
    laps_files = sorted(CONTEXT_DIR.glob(f"lap_context__{race_id}__*.json"))
    if not laps_files:
        print(f"  {race_id}: no lap_context, skipped")
        return False

    meta = _grid.session_meta(race_id)
    session_key, start, end = meta["session_key"], meta["start"], meta["end"]
    driver_number = json.loads(laps_files[0].read_text())["meta"]["driver_number"]

    begin = start + (end - start) * START_FRACTION
    stop = min(begin + dt.timedelta(minutes=WINDOW_MIN), end)
    rows = _grid.get(
        "location",
        session_key=session_key, driver_number=driver_number,
        **{
            "date>": begin.strftime("%Y-%m-%dT%H:%M:%S"),
            "date<": stop.strftime("%Y-%m-%dT%H:%M:%S"),
        },
    )

    samples: list[tuple[float, int, int]] = []
    for row in rows:
        x, y = row.get("x"), row.get("y")
        if x is None or y is None or not row.get("date") or (x == 0 and y == 0):
            continue
        when = dt.datetime.fromisoformat(row["date"].replace("Z", "+00:00"))
        samples.append(((when - begin).total_seconds(), round(x), round(y)))
    samples.sort(key=lambda s: s[0])

    outline = trace_lap(samples) if len(samples) > 20 else None
    if not outline:
        print(f"  {race_id}: no clean lap in {len(samples)} samples, skipped")
        return False

    target.write_text(json.dumps({
        "race_id": race_id,
        "grand_prix": meta["grand_prix"],
        "outline": outline,
        "traced_from": {"driver_number": driver_number, "samples": len(samples)},
        "source": "OpenF1 location, one continuous lap in time order",
    }, separators=(",", ":")))
    print(f"  {race_id}: {len(outline)} points")
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race")
    ap.add_argument("--all", action="store_true", help="every race that has scored fixtures")
    ap.add_argument("--force", action="store_true", help="rebuild circuits that already exist")
    args = ap.parse_args()

    if args.all:
        races = sorted({p.name.split("__")[1] for p in CONTEXT_DIR.glob("lap_context__*.json")})
    elif args.race:
        races = [args.race]
    else:
        raise SystemExit("pass --race or --all")

    done = failed = 0
    for race_id in races:
        if not args.force and (FIXTURES_DIR / f"circuit__{race_id}.json").exists():
            continue
        try:
            done += build(race_id)
        except Exception as exc:  # noqa: BLE001 — one bad race must not stop the rest
            print(f"  {race_id}: {str(exc)[:90]}")
            failed += 1
    print(f"\ntraced {done} circuit(s), {failed} failed, out of {len(races)} race(s)")


if __name__ == "__main__":
    main()

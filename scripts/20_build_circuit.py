"""Trace a clean circuit outline from one real lap of continuous position data.

This replaces a genuinely bad approximation. `04_ingest_context.py` pools the 12-second
position windows around each radio call and stores the result as a deduplicated set sorted
lexicographically by (x, y) — a point CLOUD with no path through it. TrackMap.jsx then had
to guess the running order with a nearest-neighbour walk, which cuts corners wherever two
straights pass close together and leaves stray spurs where a window sits off the racing
line. It looked like a circuit only from a distance.

Continuous grid data (19_fetch_grid_positions.py) removes the guesswork: the samples are
already in time order, so ONE LAP of one car is the circuit, traced exactly as it was
driven. No ordering heuristic, no interpolation, no stored circuit graphic.

Picking the lap: the car with the best coverage, a contiguous run of samples with no gaps,
started after the opening laps (a first lap carries the grid, the formation lap and turn-1
chaos), and cut where the car comes back to within RETURN_UNITS of where the run began.

    python scripts/20_build_circuit.py --race 2024_Hungarian_Grand_Prix
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO / "data" / "fixtures"

# OpenF1 position units are tenths of a metre.
RETURN_UNITS = 400        # 40 m — close enough to call it the same point on track
MIN_LAP_S = 45            # no real F1 lap is shorter; guards against an early false match
MAX_LAP_S = 200           # beyond this the run is a safety car or an out-lap, not a lap
SKIP_FRACTION = 0.25      # start looking a quarter into the session, past the opening laps
MAX_POINTS = 600          # decimated output; more than this is invisible at map scale


def contiguous_runs(xs: list, ys: list) -> list[tuple[int, int]]:
    """[start, end) index ranges where the car has an unbroken series of real samples."""
    runs, start = [], None
    for i, x in enumerate(xs):
        if x is not None and ys[i] is not None:
            if start is None:
                start = i
        elif start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(xs)))
    return runs


def find_lap(xs: list, ys: list, hz: int, begin: int) -> tuple[int, int] | None:
    """One lap inside a contiguous run: from `begin` back round to `begin`."""
    min_slots, max_slots = MIN_LAP_S * hz, MAX_LAP_S * hz
    x0, y0 = xs[begin], ys[begin]
    for i in range(begin + min_slots, min(begin + max_slots, len(xs))):
        if xs[i] is None:
            return None
        if math.dist((x0, y0), (xs[i], ys[i])) < RETURN_UNITS:
            return begin, i
    return None


def trace(fixture: dict) -> tuple[list[list[int]], dict]:
    hz = fixture["hz"]
    ranked = sorted(
        fixture["drivers"],
        key=lambda d: sum(1 for v in d["x"] if v is not None),
        reverse=True,
    )
    for driver in ranked:
        xs, ys = driver["x"], driver["y"]
        floor = int(len(xs) * SKIP_FRACTION)
        for start, end in contiguous_runs(xs, ys):
            if end - start < MIN_LAP_S * hz:
                continue
            begin = max(start, floor)
            if begin >= end - MIN_LAP_S * hz:
                continue
            found = find_lap(xs, ys, hz, begin)
            if not found:
                continue
            a, b = found
            points = [[xs[i], ys[i]] for i in range(a, b + 1)]
            step = max(1, len(points) // MAX_POINTS)
            # `driver_number` is the key 21_fetch_circuit.py writes and the one the
            # schema check requires: two producers of the same fixture kind describing
            # their provenance differently is how a validator ends up unable to check
            # either. The acronym and lap time stay — they are what the console line reads.
            return points[::step], {
                "driver_number": driver["driver_number"],
                "driver": driver["acronym"],
                "lap_seconds": round((b - a) / hz, 1),
                "samples": len(points),
            }
    raise SystemExit("no clean lap found — is the grid fixture populated?")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    args = ap.parse_args()

    grid_path = FIXTURES_DIR / f"grid__{args.race}.json"
    if not grid_path.exists():
        raise SystemExit(f"missing {grid_path.name} — run scripts/19_fetch_grid_positions.py first")

    fixture = json.loads(grid_path.read_text())
    outline, meta = trace(fixture)

    payload = {
        "race_id": args.race,
        "grand_prix": fixture.get("grand_prix"),
        "outline": outline,
        "traced_from": meta,
        "source": "OpenF1 location, one continuous lap in time order",
    }
    target = FIXTURES_DIR / f"circuit__{args.race}.json"
    target.write_text(json.dumps(payload, separators=(",", ":")))

    print(f"traced {meta['driver']}'s lap: {meta['lap_seconds']}s, "
          f"{meta['samples']} samples -> {len(outline)} points")
    print(f"wrote {target.relative_to(REPO)}")


if __name__ == "__main__":
    main()

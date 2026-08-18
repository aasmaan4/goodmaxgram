"""Continuous car positions for the WHOLE GRID of one session — the data Race Mode needs.

Every other position in this repo is a snapshot: `04_ingest_context.py` pulls a 12-second
window around each radio call, which is enough to say WHERE a call happened and to trace
the circuit, and nothing more. A race view that moves needs the opposite shape — every car,
the whole session, continuously — so it gets its own script and its own fixture rather than
inflating the per-clip context that ten other things already read.

WHAT IS REAL HERE AND WHAT IS NOT. OpenF1 `location` samples at roughly 4 Hz. This
resamples onto a fixed 2 Hz grid and stores one x/y per slot, or null where the API had
nothing near that instant. The frontend interpolates between two real samples only when
they are close together, and hides the car otherwise (see GAP_HIDE_S). Nothing is
extrapolated and no path is invented: a car in the pit lane, retired, or simply not being
tracked reads as absent, which is true, instead of as a smooth line through a place it
never drove.

Time is implicit — `start_utc` plus the slot index over `hz` — so the fixture carries two
integer arrays per driver and no timestamps.

Responses are NOT written to data/context/raw/: a full session of location for 20 drivers
is ~60 MB of JSON against a cache that is already large. Only the compact per-driver
result is cached, under data/context/grid/.

    python scripts/19_fetch_grid_positions.py --race 2024_Hungarian_Grand_Prix
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

REPO = pathlib.Path(__file__).resolve().parent.parent
CONTEXT_DIR = REPO / "data" / "context"
GRID_CACHE = CONTEXT_DIR / "grid"
FIXTURES_DIR = REPO / "data" / "fixtures"

OPENF1 = "https://api.openf1.org/v1"
REQUEST_SPACING_S = 1.2
# One request per driver, not ten. The windowing loop below was written on the assumption
# that a whole session of `location` would be too large to ask for in one go; measured, it
# is not — a full 82-minute session came back as 19,028 rows in 5 seconds. Ten windows per
# driver meant ~200 rate-limited requests per race and put a full-season fetch at four
# hours; one per driver puts it near twenty minutes. The loop stays so a session longer
# than this still splits rather than silently truncating.
WINDOW_MIN = 240         # minutes of session per request
HZ = 2                   # output grid; OpenF1 samples at ~4 Hz
SNAP_S = 0.75            # a sample this close to a slot may fill it
GAP_HIDE_S = 5.0         # beyond this the frontend hides the car rather than guessing


def get(endpoint: str, **params) -> list[dict]:
    """One OpenF1 call, backing off on 429 rather than failing.

    This script is by far the heaviest OpenF1 consumer in the repo — a session is ~200
    requests — and it runs alongside the corpus sweep's workers, so it WILL be rate
    limited rather than might be. Retrying is the difference between a slow fetch and a
    grid with drivers silently missing from it.
    """
    qs = urllib.parse.urlencode(sorted(params.items()))
    url = f"{OPENF1}/{endpoint}?{qs}"
    for attempt in range(7):
        time.sleep(REQUEST_SPACING_S)
        try:
            with urllib.request.urlopen(url, timeout=90) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return []
            if exc.code == 429:
                backoff = REQUEST_SPACING_S * 2 ** (attempt + 1)
                print(f"        429, backing off {backoff:.0f}s", flush=True)
                time.sleep(backoff)
                continue
            raise
    raise SystemExit(f"{endpoint}: still rate-limited after 7 attempts")


def session_meta(race_id: str) -> dict:
    """Session key and window, read off whatever lap_context this race already has.

    Deliberately not a fresh OpenF1 lookup: the sessions this repo has scored already
    resolved a session_key, and re-deriving it here could disagree with the fixtures the
    map is drawn against.
    """
    laps_files = sorted(CONTEXT_DIR.glob(f"lap_context__{race_id}__*.json"))
    if not laps_files:
        raise SystemExit(
            f"no lap_context for {race_id} — run scripts/04_ingest_context.py for one of "
            f"its drivers first"
        )

    starts, ends = [], []
    meta = None
    for path in laps_files:
        payload = json.loads(path.read_text())
        meta = meta or payload["meta"]
        for lap in payload["laps"]:
            if not lap.get("date_start"):
                continue
            began = dt.datetime.fromisoformat(lap["date_start"])
            starts.append(began)
            ends.append(began + dt.timedelta(seconds=float(lap.get("lap_duration") or 0)))
    if not starts:
        raise SystemExit(f"no lap timings for {race_id}")
    return {
        "session_key": meta["session_key"],
        "grand_prix": meta.get("meeting_name") or race_id.replace("_", " "),
        "start": min(starts),
        "end": max(ends),
    }


def fetch_driver(session_key: int, driver_number: int, start: dt.datetime,
                 end: dt.datetime) -> tuple[list, list]:
    """One driver's whole session, resampled onto the fixed grid."""
    slots = int((end - start).total_seconds() * HZ) + 1
    xs: list[int | None] = [None] * slots
    ys: list[int | None] = [None] * slots
    # How far the sample that filled each slot sat from it, so a closer one wins.
    best: list[float] = [SNAP_S] * slots

    cursor = start
    while cursor < end:
        stop = min(cursor + dt.timedelta(minutes=WINDOW_MIN), end)
        rows = get(
            "location",
            session_key=session_key, driver_number=driver_number,
            **{
                "date>": cursor.strftime("%Y-%m-%dT%H:%M:%S"),
                "date<": stop.strftime("%Y-%m-%dT%H:%M:%S"),
            },
        )
        for row in rows:
            x, y = row.get("x"), row.get("y")
            if x is None or y is None or not row.get("date"):
                continue
            # OpenF1 pads with (0,0) when the car is not being tracked — that is absence,
            # not a position on the start line. Same guard 04_ingest_context.py uses.
            if x == 0 and y == 0:
                continue
            when = dt.datetime.fromisoformat(row["date"].replace("Z", "+00:00"))
            offset = (when - start).total_seconds()
            slot = round(offset * HZ)
            if not 0 <= slot < slots:
                continue
            error = abs(offset - slot / HZ)
            if error < best[slot]:
                best[slot], xs[slot], ys[slot] = error, round(x), round(y)
        cursor = stop
    return xs, ys


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    ap.add_argument("--refresh", action="store_true", help="ignore the per-driver cache")
    args = ap.parse_args()

    GRID_CACHE.mkdir(parents=True, exist_ok=True)
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)

    meta = session_meta(args.race)
    session_key, start, end = meta["session_key"], meta["start"], meta["end"]
    slots = int((end - start).total_seconds() * HZ) + 1
    print(f"{args.race}  session_key={session_key}")
    print(f"  window {start:%H:%M:%S} .. {end:%H:%M:%S}  ({slots} slots at {HZ} Hz)")

    drivers = get("drivers", session_key=session_key)
    if not drivers:
        raise SystemExit("OpenF1 returned no drivers for this session")
    print(f"  {len(drivers)} drivers on the timing sheet\n")

    out = []
    for i, driver in enumerate(drivers, 1):
        number = driver.get("driver_number")
        if number is None:
            continue
        acronym = driver.get("name_acronym") or str(number)
        cache = GRID_CACHE / f"{args.race}__{number}.json"

        if cache.exists() and not args.refresh:
            payload = json.loads(cache.read_text())
            print(f"  [{i}/{len(drivers)}] {acronym:<4} cached")
        else:
            print(f"  [{i}/{len(drivers)}] {acronym:<4} fetching ...", flush=True)
            xs, ys = fetch_driver(session_key, number, start, end)
            payload = {"x": xs, "y": ys}
            cache.write_text(json.dumps(payload))

        seen = sum(1 for v in payload["x"] if v is not None)
        print(f"        {seen}/{slots} slots located ({100 * seen / slots:.0f}%)")
        out.append({
            "driver_number": number,
            "acronym": acronym,
            "driver_full_name": driver.get("full_name"),
            "team_name": driver.get("team_name"),
            "x": payload["x"],
            "y": payload["y"],
        })

    fixture = {
        "race_id": args.race,
        "grand_prix": meta["grand_prix"],
        "session_key": session_key,
        "start_utc": start.isoformat(),
        "end_utc": end.isoformat(),
        "hz": HZ,
        "slots": slots,
        "gap_hide_s": GAP_HIDE_S,
        "drivers": out,
        "source": "OpenF1 api.openf1.org/v1 location (unofficial, not F1-affiliated)",
    }
    target = FIXTURES_DIR / f"grid__{args.race}.json"
    target.write_text(json.dumps(fixture, separators=(",", ":")))
    size_mb = target.stat().st_size / 1e6
    print(f"\nwrote {target.relative_to(REPO)}  ({len(out)} drivers, {size_mb:.1f} MB)")


if __name__ == "__main__":
    main()

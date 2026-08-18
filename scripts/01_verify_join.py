"""Part 0 / D2c — verify the dataset <-> OpenF1 join before building anything on it.

This is the gate for PLAN.md issue A1 ("clip->lap alignment fabricated"). If this script
passes, our lap alignment is real and the correlation engine has an honest foundation.
If it fails, we find out now instead of at hour 20.

Three checks:
  1. Do dataset `message_timestamp` values agree with OpenF1 `team_radio.date`
     for the same session? (independent corroboration of our clock)
  2. Does joining clips to `laps.date_start` produce sane lap numbers?
  3. Are clips clustered in the race (real radio behaviour) or spread uniformly
     (which would suggest the timestamps are synthetic)?

    python scripts/01_verify_join.py
    python scripts/01_verify_join.py --race 2023_Monaco_Grand_Prix --driver CARSAI01
"""

from __future__ import annotations

import argparse
import bisect
import collections
import datetime as dt
import json
import pathlib
import re
import time
import urllib.parse
import urllib.request

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
CLIP_INDEX = REPO / "data" / "context" / "clip_index.parquet"
CACHE_DIR = REPO / "data" / "context" / "raw"

OPENF1 = "https://api.openf1.org/v1"
# Free tier: 3 req/s, 30 req/min. Stay well clear — see PLAN.md C9.
REQUEST_SPACING_S = 1.2

DEFAULT_RACE = "2024_Hungarian_Grand_Prix"
DEFAULT_DRIVER = "LANNOR01"

# How close two timestamps must be to count as the same radio message.
MATCH_TOLERANCE_S = 90


def openf1(endpoint: str, optional: bool = False, **params) -> list[dict]:
    """GET an OpenF1 endpoint, caching the response to disk on first fetch.

    Everything is cached because OpenF1 is rate-limited, unofficial, and must never
    be called during the demo (PLAN.md C12).

    C29. `optional=True` treats a 404 as "no rows" rather than an error, because OpenF1
    answers a filter that matches nothing with a 404 instead of an empty array. That is a
    real difference: a driver with no pit entries is a fact about the race, not a failure,
    and the ingest already handles the empty case everywhere it matters. Before this, one
    404 on `pit` aborted the entire weekend — it cost 3 of 7 weekends in the first corpus
    sweep, including both halves of the two-driver baseline proof at 2023 Monaco.

    The empty result is cached like any other, so a re-run does not re-hit a rate-limited
    API to be told "nothing" again. If OpenF1 later backfills a session, `make clean-cache`
    is the way to pick it up.

    Endpoints the pipeline genuinely cannot proceed without — `laps` above all — must stay
    non-optional, so a real outage still fails loudly instead of silently producing a
    fixture with no context in it.
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    qs = urllib.parse.urlencode(sorted(params.items()))
    slug = f"{endpoint}__{qs}".replace("/", "_").replace("&", "__").replace("=", "-")
    cached = CACHE_DIR / f"{slug}.json"

    if cached.exists():
        return json.loads(cached.read_text())

    url = f"{OPENF1}/{endpoint}?{qs}"
    time.sleep(REQUEST_SPACING_S)

    # 429 is retried with exponential backoff rather than raised. REQUEST_SPACING_S keeps a
    # SINGLE process under the documented limit, but the corpus sweep now runs several
    # workers at once (13_sweep.py --shard) and their combined rate is over it. Without
    # this, the first 429 killed a stage, the sweep recorded that weekend as failed and
    # moved on — so a rate limit silently became a missing race rather than a slower one.
    payload = None
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                payload = json.loads(resp.read())
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and optional:
                print(f"    {endpoint}: 404, treating as no rows (optional)")
                cached.write_text("[]")
                return []
            if exc.code == 429:
                backoff = REQUEST_SPACING_S * 2 ** (attempt + 1)
                print(f"    {endpoint}: 429, backing off {backoff:.0f}s")
                time.sleep(backoff)
                continue
            raise
    if payload is None:
        raise SystemExit(f"{endpoint}: still rate-limited after 6 attempts")

    cached.write_text(json.dumps(payload))
    print(f"    fetched {endpoint} ({len(payload)} rows) -> cached")
    return payload


_ISO = re.compile(
    r"^(?P<base>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})"
    r"(?:\.(?P<frac>\d+))?"
    r"(?P<tz>Z|[+-]\d{2}:?\d{2})?$"
)


def parse_utc(value: str) -> dt.datetime:
    """Parse an ISO 8601 timestamp to an aware UTC datetime.

    Both sources are UTC but the formats differ, and neither is what
    `fromisoformat` accepts on every Python version:
      dataset: 2024-07-21T12:22:48.4404459Z   (Z suffix, 7 fractional digits)
      OpenF1:  2023-09-15T09:39:02.584000+00:00

    Assumes UTC when no offset is present, which holds for both sources. Never
    returns a naive datetime — see the timezone rule in docs/schema.md.
    """
    m = _ISO.match(value.strip())
    if not m:
        raise ValueError(f"unparseable timestamp: {value!r}")

    # Python's %f and fromisoformat both cap at 6 digits; the dataset has 7.
    frac = (m.group("frac") or "0")[:6].ljust(6, "0")
    tz = m.group("tz") or "Z"
    tz = "+00:00" if tz == "Z" else tz
    if ":" not in tz:
        tz = f"{tz[:3]}:{tz[3:]}"

    parsed = dt.datetime.fromisoformat(f"{m.group('base')}.{frac}{tz}")
    return parsed.astimezone(dt.timezone.utc)


def load_clips(race_id: str, driver_id: str) -> list[dict]:
    con = duckdb.connect()
    con.execute("SET enable_progress_bar = false;")
    rows = con.execute(
        f"""SELECT id, driver_id, racing_number, message_timestamp, transcription
            FROM '{CLIP_INDEX}'
            WHERE race_id = ? AND driver_id = ?
            ORDER BY message_timestamp""",
        [race_id, driver_id],
    ).fetchall()
    return [
        {
            "id": r[0],
            "driver_id": r[1],
            "driver_number": int(r[2]),
            "ts": parse_utc(r[3]),
            "transcription": r[4] or "",
        }
        for r in rows
    ]


def resolve_session(race_id: str, clips: list[dict]) -> dict:
    """Map a dataset race_id to an OpenF1 Race session.

    Matching on *name* does not work: the dataset says '2024_Hungarian_Grand_Prix'
    while OpenF1 `sessions` exposes country_name='Hungary', location='Budapest',
    circuit_short_name='Hungaroring' — and no meeting name at all.

    So we match on the clock instead, which is the same thing we join on anyway:
    pick the Race session whose start is nearest the median clip timestamp. This is
    name-agnostic and works for every race including the ones that cross midnight UTC.
    """
    year = int(race_id[:4])
    sessions = [s for s in openf1("sessions", year=year, session_name="Race") if s.get("date_start")]
    if not sessions:
        raise SystemExit(f"OpenF1 returned no Race sessions for {year}")

    median_ts = sorted(c["ts"] for c in clips)[len(clips) // 2]
    best = min(sessions, key=lambda s: abs((parse_utc(s["date_start"]) - median_ts).total_seconds()))
    drift_h = abs((parse_utc(best["date_start"]) - median_ts).total_seconds()) / 3600

    if drift_h > 12:
        raise SystemExit(
            f"nearest Race session is {drift_h:.1f}h from the clips — refusing to guess. "
            f"Check the race_id and the season."
        )
    print(f"        matched on clock, {drift_h:.2f}h from median clip time")
    return best


def check_timestamp_agreement(clips: list[dict], session_key: int, driver_number: int) -> None:
    print("\n[1] dataset message_timestamp vs OpenF1 team_radio.date")
    radio = openf1("team_radio", session_key=session_key, driver_number=driver_number)
    if not radio:
        print("    OpenF1 returned no team_radio for this driver/session — cannot corroborate")
        return

    openf1_times = sorted(parse_utc(r["date"]) for r in radio)
    print(f"    dataset clips: {len(clips)}   OpenF1 radio entries: {len(openf1_times)}")

    deltas = []
    for clip in clips:
        i = bisect.bisect_left(openf1_times, clip["ts"])
        candidates = openf1_times[max(0, i - 1) : i + 2]
        if not candidates:
            continue
        best = min(candidates, key=lambda t: abs((t - clip["ts"]).total_seconds()))
        deltas.append((clip["ts"] - best).total_seconds())

    matched = [d for d in deltas if abs(d) <= MATCH_TOLERANCE_S]
    print(f"    matched within {MATCH_TOLERANCE_S}s: {len(matched)}/{len(clips)}")
    if matched:
        ordered = sorted(matched)
        median = ordered[len(ordered) // 2]
        print(f"    median offset: {median:+.1f}s   range: {ordered[0]:+.1f}s .. {ordered[-1]:+.1f}s")
        print("    -> a small consistent offset is fine (clip start vs broadcast capture).")
        print("       A ~hours offset would mean a timezone bug; investigate before proceeding.")
    if len(matched) < len(clips) * 0.5:
        print("    WARNING: under half matched. The two sources may disagree — investigate.")


def check_lap_join(clips: list[dict], session_key: int, driver_number: int) -> list[dict]:
    print("\n[2] joining clips to laps.date_start")
    laps = [
        lap
        for lap in openf1("laps", session_key=session_key, driver_number=driver_number)
        if lap.get("date_start")
    ]
    if not laps:
        print("    no laps returned — cannot join")
        return []

    laps.sort(key=lambda x: x["date_start"])
    starts = [parse_utc(lap["date_start"]) for lap in laps]
    numbers = [lap["lap_number"] for lap in laps]
    print(f"    laps with a start time: {len(laps)}  (lap {numbers[0]} .. {numbers[-1]})")
    print(f"    session window: {starts[0]:%H:%M:%S} .. {starts[-1]:%H:%M:%S} UTC")

    assigned = []
    for clip in clips:
        i = bisect.bisect_right(starts, clip["ts"]) - 1
        if i < 0:
            clip["lap_number"] = None
            clip["lap_confidence"] = "low"
            clip["note"] = "before first timed lap (grid/formation)"
        elif i >= len(starts) - 1 and clip["ts"] > starts[-1] + dt.timedelta(minutes=5):
            clip["lap_number"] = None
            clip["lap_confidence"] = "low"
            clip["note"] = "after last timed lap (post-race)"
        else:
            clip["lap_number"] = numbers[i]
            edge = abs((clip["ts"] - starts[i]).total_seconds())
            clip["lap_confidence"] = "medium" if edge < 2 else "high"
            clip["note"] = ""
        assigned.append(clip)

    in_race = [c for c in assigned if c["lap_number"] is not None]
    print(f"    assigned to a lap: {len(in_race)}/{len(clips)}")
    print(f"    outside the timed session: {len(clips) - len(in_race)} (grid + post-race)")
    if in_race:
        laps_hit = sorted({c['lap_number'] for c in in_race})
        print(f"    distinct laps with radio: {len(laps_hit)}  -> n for correlation")
        print(f"    lap span: {laps_hit[0]} .. {laps_hit[-1]}")
    return assigned


def check_clustering(clips: list[dict], session_key: int, driver_number: int) -> None:
    print("\n[3] are clips clustered like real radio, or suspiciously uniform?")
    in_race = [c for c in clips if c.get("lap_number") is not None]
    if len(in_race) < 4:
        print("    too few in-race clips to judge")
        return

    counts = collections.Counter(c["lap_number"] for c in in_race)
    gaps = [
        (b["ts"] - a["ts"]).total_seconds()
        for a, b in zip(in_race, in_race[1:])
    ]
    gaps.sort()
    median_gap = gaps[len(gaps) // 2]
    print(f"    median gap between messages: {median_gap:.0f}s")
    print(f"    shortest {gaps[0]:.0f}s   longest {gaps[-1]:.0f}s")
    ratio = gaps[-1] / max(median_gap, 1e-6)
    print(f"    longest/median ratio: {ratio:.1f}x")
    print("    -> bursty (ratio well above 1) is what real radio looks like.")
    print("       Near-uniform spacing would suggest synthetic timestamps.")

    busiest = counts.most_common(3)
    print(f"    busiest laps: {busiest}")

    rc = openf1("race_control", session_key=session_key)
    flagged = {m.get("lap_number") for m in rc if m.get("lap_number")}
    overlap = sorted(set(counts) & flagged)
    print(f"    laps with both radio and a race-control message: {overlap[:12]}")
    print("    -> overlap is a good sign: radio spikes around real incidents.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default=DEFAULT_RACE)
    ap.add_argument("--driver", default=DEFAULT_DRIVER)
    args = ap.parse_args()

    if not CLIP_INDEX.exists():
        raise SystemExit("run scripts/00_survey_dataset.py first")

    print(f"race:   {args.race}")
    print(f"driver: {args.driver}")

    clips = load_clips(args.race, args.driver)
    if not clips:
        raise SystemExit("no clips for that race/driver combination")
    driver_number = clips[0]["driver_number"]
    print(f"clips:  {len(clips)}   driver_number: {driver_number}")

    session = resolve_session(args.race, clips)
    session_key = session["session_key"]
    print(
        f"OpenF1: session_key={session_key} meeting_key={session['meeting_key']} "
        f"{session.get('location')} gmt_offset={session.get('gmt_offset')}"
    )

    check_timestamp_agreement(clips, session_key, driver_number)
    assigned = check_lap_join(clips, session_key, driver_number)
    check_clustering(assigned, session_key, driver_number)

    print("\n--- sample of the joined result ---")
    for clip in [c for c in assigned if c["lap_number"] is not None][:8]:
        text = clip["transcription"][:64].replace("\n", " ")
        print(f"  lap {clip['lap_number']:>2} [{clip['lap_confidence']:>6}] {text}")

    print("\nD2c verdict: review the three checks above, then record the outcome")
    print("in the decision log at the bottom of PLAN.md.")


if __name__ == "__main__":
    main()

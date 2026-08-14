"""Part 2 / issue #5 — ingest the full OpenF1 context for a session and build the
per-lap and per-clip context tables the fusion and correlation layers consume.

Pulls: laps, stints, pit, weather, intervals, position, race_control, drivers,
sessions, meetings, team_radio, and car_data.

Outputs (committed, small):
    data/context/lap_context.json    one row per lap, everything joined
    data/context/clip_context.json   one row per clip, with its lap's context attached

car_data is fetched in time windows and aggregated to per-lap statistics on the way
through. The raw ~3.7 MB of 3.75 Hz telemetry is never written to git — see PLAN.md C10.

Rate limits are respected (3 req/s, 30 req/min) and every response is cached to disk,
so a second run costs nothing and the demo never touches the network.

    python scripts/04_ingest_context.py
    python scripts/04_ingest_context.py --race 2023_Monaco_Grand_Prix --driver CARSAI01
"""

from __future__ import annotations

import argparse
import bisect
import datetime as dt
import importlib.util
import json
import pathlib
import statistics

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = REPO / "data" / "context"

# car_data window size. 10 minutes at 3.75 Hz is ~2250 rows / ~375 KB per request —
# comfortably sized, and a race needs only ~11 requests.
CAR_DATA_WINDOW = dt.timedelta(minutes=10)


def _load_helpers():
    spec = importlib.util.spec_from_file_location("vj", REPO / "scripts" / "01_verify_join.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vj = _load_helpers()


# --- small helpers -------------------------------------------------------------


def nearest_by_time(records: list[tuple[dt.datetime, dict]], when: dt.datetime) -> dict | None:
    """Nearest record to `when`. Used for endpoints that are timestamped rather than
    lap-numbered (weather, intervals, position)."""
    if not records:
        return None
    times = [t for t, _ in records]
    i = bisect.bisect_left(times, when)
    candidates = records[max(0, i - 1) : i + 2]
    return min(candidates, key=lambda r: abs((r[0] - when).total_seconds()))[1]


def timed(rows: list[dict], key: str = "date") -> list[tuple[dt.datetime, dict]]:
    out = [(vj.parse_utc(r[key]), r) for r in rows if r.get(key)]
    out.sort(key=lambda r: r[0])
    return out


def safe_std(values: list[float]) -> float | None:
    clean = [v for v in values if isinstance(v, (int, float))]
    return round(statistics.pstdev(clean), 4) if len(clean) > 1 else None


def safe_mean(values: list[float]) -> float | None:
    clean = [v for v in values if isinstance(v, (int, float))]
    return round(statistics.fmean(clean), 4) if clean else None


# --- car telemetry aggregation -------------------------------------------------


def fetch_car_data_aggregates(
    session_key: int, driver_number: int, lap_starts: list[dt.datetime], lap_numbers: list[int]
) -> dict[int, dict]:
    """Fetch car_data in windows and reduce it to per-lap driver-input statistics.

    These are the independent physical channel we cross-check voice arousal against
    (PLAN.md 5B) — the audio models never see any of this.
    """
    if not lap_starts:
        return {}

    window_start = lap_starts[0]
    session_end = lap_starts[-1] + dt.timedelta(minutes=5)
    buckets: dict[int, dict[str, list]] = {
        n: {"brake": [], "throttle": [], "speed": [], "rpm": [], "gear": [], "drs": []}
        for n in lap_numbers
    }

    windows = 0
    while window_start < session_end:
        window_end = min(window_start + CAR_DATA_WINDOW, session_end)
        rows = vj.openf1(
            "car_data",
            session_key=session_key,
            driver_number=driver_number,
            **{
                "date>": window_start.strftime("%Y-%m-%dT%H:%M:%S"),
                "date<": window_end.strftime("%Y-%m-%dT%H:%M:%S"),
            },
        )
        windows += 1
        for row in rows:
            if not row.get("date"):
                continue
            when = vj.parse_utc(row["date"])
            i = bisect.bisect_right(lap_starts, when) - 1
            if i < 0:
                continue
            bucket = buckets[lap_numbers[i]]
            bucket["brake"].append(row.get("brake"))
            bucket["throttle"].append(row.get("throttle"))
            bucket["speed"].append(row.get("speed"))
            bucket["rpm"].append(row.get("rpm"))
            bucket["gear"].append(row.get("n_gear"))
            bucket["drs"].append(row.get("drs"))
        window_start = window_end

    print(f"    car_data: {windows} windows fetched")

    aggregates: dict[int, dict] = {}
    for lap_number, bucket in buckets.items():
        brake = [b for b in bucket["brake"] if isinstance(b, (int, float))]
        throttle = [t for t in bucket["throttle"] if isinstance(t, (int, float))]

        # Count discrete brake applications (off -> on transitions). A driver braking
        # more often than usual on the same lap layout is a smoothness signal.
        applications = 0
        previous_on = False
        for value in brake:
            on = value > 5
            if on and not previous_on:
                applications += 1
            previous_on = on

        # Throttle direction changes — modulation rather than commitment.
        reversals = 0
        direction = 0
        for a, b in zip(throttle, throttle[1:]):
            delta = b - a
            if abs(delta) < 2:
                continue
            new_direction = 1 if delta > 0 else -1
            if direction and new_direction != direction:
                reversals += 1
            direction = new_direction

        # DRS, per OpenF1's documented encoding: 0 and 1 are off, 8 is "detected, eligible
        # once in the activation zone", and 10/12/14 are on. 2, 3 and 9 are undocumented and
        # are counted as neither rather than guessed at.
        #
        # This is a BATTLE proxy from the car, not from the microphone. DRS only arms when
        # the driver is within a second of the car ahead at the detection point, so it says
        # "there was someone to chase" using a channel the audio pipeline never sees — the
        # same independence argument that makes brake_variance worth having.
        drs = [d for d in bucket["drs"] if isinstance(d, (int, float))]
        drs_open = sum(1 for d in drs if d in (10, 12, 14))
        drs_eligible = sum(1 for d in drs if d == 8)

        aggregates[lap_number] = {
            "samples": len(brake),
            "drs_open_fraction": round(drs_open / len(drs), 4) if drs else None,
            "drs_eligible": bool(drs_eligible) if drs else None,
            "brake_variance": safe_std(brake),
            "throttle_variance": safe_std(throttle),
            "brake_applications": applications if brake else None,
            "throttle_reversals": reversals if throttle else None,
            "throttle_mean": safe_mean(throttle),
            "speed_max": max(bucket["speed"]) if bucket["speed"] else None,
            "speed_mean": safe_mean(bucket["speed"]),
        }
    return aggregates


# --- main ingest ---------------------------------------------------------------


def build(race_id: str, driver_id: str) -> None:
    clips = vj.load_clips(race_id, driver_id)
    if not clips:
        raise SystemExit(f"no clips for {race_id} / {driver_id}")
    driver_number = clips[0]["driver_number"]

    session = vj.resolve_session(race_id, clips)
    session_key = session["session_key"]
    meeting_key = session["meeting_key"]
    print(f"session_key={session_key} meeting_key={meeting_key} driver={driver_id} (#{driver_number})")

    print("  fetching context endpoints...")
    laps_raw = vj.openf1("laps", session_key=session_key, driver_number=driver_number)
    stints = vj.openf1("stints", optional=True, session_key=session_key, driver_number=driver_number)
    pits = vj.openf1("pit", optional=True, session_key=session_key, driver_number=driver_number)
    weather = vj.openf1("weather", optional=True, session_key=session_key)
    intervals = vj.openf1("intervals", optional=True, session_key=session_key, driver_number=driver_number)
    positions = vj.openf1("position", optional=True, session_key=session_key, driver_number=driver_number)
    race_control = vj.openf1("race_control", optional=True, session_key=session_key)
    drivers = vj.openf1("drivers", optional=True, session_key=session_key, driver_number=driver_number)
    meetings = vj.openf1("meetings", optional=True, meeting_key=meeting_key)
    # Session-wide, then filtered to this driver — one request instead of two, and the
    # rows are small. An overtake is a POSITION CHANGE ON TRACK, which is a different
    # event from the interval gap we already carry: `gap_ahead` says someone is close,
    # this says something actually happened.
    overtakes = vj.openf1("overtakes", optional=True, session_key=session_key)

    laps = [l for l in laps_raw if l.get("date_start")]
    laps.sort(key=lambda x: x["date_start"])
    lap_starts = [vj.parse_utc(l["date_start"]) for l in laps]
    lap_numbers = [l["lap_number"] for l in laps]

    weather_t = timed(weather)
    intervals_t = timed(intervals)
    positions_t = timed(positions)

    pit_by_lap = {p["lap_number"]: p for p in pits if p.get("lap_number")}
    rc_by_lap: dict[int, list] = {}
    for message in race_control:
        if message.get("lap_number"):
            rc_by_lap.setdefault(message["lap_number"], []).append(message)

    # Non-green status is what we must exclude from lap_delta (PLAN.md 5A / bug B7).
    NON_GREEN = {"RED", "SAFETY CAR", "VIRTUAL SAFETY CAR"}
    disrupted: set[int] = set()
    for message in race_control:
        lap = message.get("lap_number")
        if not lap:
            continue
        text = f"{message.get('flag') or ''} {message.get('category') or ''} {message.get('message') or ''}".upper()
        if any(token in text for token in NON_GREEN) or message.get("flag") == "RED":
            disrupted.add(lap)

    def stint_for(lap_number: int) -> dict | None:
        for stint in stints:
            start, end = stint.get("lap_start"), stint.get("lap_end")
            if start and end and start <= lap_number <= end:
                return stint
        return None

    print("  fetching car telemetry in windows...")
    car = fetch_car_data_aggregates(session_key, driver_number, lap_starts, lap_numbers)

    # --- overtakes involving this driver -------------------------------------
    #
    # Independent of the microphone in the same way brake variance is: it comes from
    # timing, not from audio, so "the radio fired 8s after he was passed" is corroboration
    # rather than a restatement of the voice signal.
    mine = [
        o for o in overtakes
        if driver_number in (o.get("overtaking_driver_number"), o.get("overtaken_driver_number"))
    ]
    overtakes_t = timed(mine)
    print(f"  overtakes involving #{driver_number}: {len(mine)}")

    def overtake_near(when: dt.datetime, window_s: float = 45.0) -> dict | None:
        """Closest on-track position change within `window_s` of a radio call.

        Signed: negative means the overtake happened BEFORE the radio, which is the
        interesting direction — it makes the pass a candidate cause of the call rather
        than a consequence of it.
        """
        best = None
        for at, row in overtakes_t:
            delta = (when - at).total_seconds()
            if abs(delta) <= window_s and (best is None or abs(delta) < abs(best[0])):
                best = (delta, row)
        if best is None:
            return None
        delta, row = best
        made = row.get("overtaking_driver_number") == driver_number
        return {
            "seconds_after_radio": round(-delta, 1),
            "direction": "made" if made else "lost",
            "other_driver_number": (
                row.get("overtaken_driver_number") if made else row.get("overtaking_driver_number")
            ),
            "position": row.get("position"),
        }

    # --- track position at the moment of each radio call ----------------------
    #
    # A short window per clip rather than the whole session: location runs at ~4 Hz, so a
    # race is ~20k rows and ~3 MB of cache per driver, and the repo commits its cache.
    # Twelve seconds around each call is a few KB, and pooling those windows also draws
    # the circuit outline — so the map costs no extra requests beyond the positions.
    def location_window(when: dt.datetime) -> list[dict]:
        return vj.openf1(
            "location", optional=True,
            session_key=session_key, driver_number=driver_number,
            **{
                "date>": (when - dt.timedelta(seconds=6)).strftime("%Y-%m-%dT%H:%M:%S"),
                "date<": (when + dt.timedelta(seconds=6)).strftime("%Y-%m-%dT%H:%M:%S"),
            },
        )

    def nearest_xy(rows: list[dict], when: dt.datetime) -> dict | None:
        best = None
        for row in rows:
            if row.get("x") is None or not row.get("date"):
                continue
            # OpenF1 pads the track with (0,0) rows when the car is not being tracked.
            if row["x"] == 0 and row["y"] == 0:
                continue
            delta = abs((vj.parse_utc(row["date"]) - when).total_seconds())
            if best is None or delta < best[0]:
                best = (delta, row)
        return {"x": best[1]["x"], "y": best[1]["y"]} if best else None

    # --- per-lap rows ---------------------------------------------------------
    lap_rows = []
    for lap in laps:
        n = lap["lap_number"]
        when = vj.parse_utc(lap["date_start"])
        stint = stint_for(n)
        weather_now = nearest_by_time(weather_t, when) or {}
        interval_now = nearest_by_time(intervals_t, when) or {}
        position_now = nearest_by_time(positions_t, when) or {}
        gap_ahead = interval_now.get("interval")

        lap_rows.append(
            {
                "lap_number": n,
                "date_start": lap["date_start"],
                "lap_duration": lap.get("lap_duration"),
                "sector_durations": [
                    lap.get("duration_sector_1"),
                    lap.get("duration_sector_2"),
                    lap.get("duration_sector_3"),
                ],
                # Speed traps, straight from the laps payload and previously unused. i1/i2
                # are the two intermediate points, st is the speed trap proper. Against a
                # driver's own distribution these read as tow and traffic: a lap that is
                # unusually slow at the trap on the same tyre is a lap spent behind someone.
                "i1_speed": lap.get("i1_speed"),
                "i2_speed": lap.get("i2_speed"),
                "st_speed": lap.get("st_speed"),
                "is_pit_out_lap": bool(lap.get("is_pit_out_lap")),
                "pit_duration": (pit_by_lap.get(n) or {}).get("pit_duration"),
                "compound": (stint or {}).get("compound"),
                "stint_number": (stint or {}).get("stint_number"),
                "tyre_age": (
                    (stint["tyre_age_at_start"] + (n - stint["lap_start"]))
                    if stint and stint.get("tyre_age_at_start") is not None and stint.get("lap_start")
                    else None
                ),
                "active_flag": "DISRUPTED" if n in disrupted else "GREEN",
                "is_green": n not in disrupted,
                "race_control_count": len(rc_by_lap.get(n, [])),
                "track_temp": weather_now.get("track_temperature"),
                "air_temp": weather_now.get("air_temperature"),
                "rainfall": bool(weather_now["rainfall"]) if weather_now.get("rainfall") is not None else None,
                "humidity": weather_now.get("humidity"),
                "position": position_now.get("position"),
                "gap_ahead": gap_ahead if isinstance(gap_ahead, (int, float)) else None,
                "gap_to_leader": (
                    interval_now.get("gap_to_leader")
                    if isinstance(interval_now.get("gap_to_leader"), (int, float))
                    else None
                ),
                "under_pressure": (
                    gap_ahead < 1.0 if isinstance(gap_ahead, (int, float)) else None
                ),
                **(car.get(n) or {}),
            }
        )

    # lap_delta: residual against a rolling median of *clean* laps only. The proper
    # tyre-age regression lives in the correlation engine (issue #8); this is the
    # baseline residual everything else builds on.
    clean = [
        r for r in lap_rows
        if r["lap_duration"] and r["is_green"] and not r["is_pit_out_lap"] and not r["pit_duration"]
    ]
    clean_by_lap = {r["lap_number"]: r["lap_duration"] for r in clean}
    for row in lap_rows:
        if row["lap_number"] not in clean_by_lap:
            row["lap_delta"] = None
            row["excluded_reason"] = (
                "pit" if row["pit_duration"] else
                "out_lap" if row["is_pit_out_lap"] else
                "non_green" if not row["is_green"] else
                "no_lap_time"
            )
            continue
        window = [
            clean_by_lap[k]
            for k in range(row["lap_number"] - 2, row["lap_number"] + 3)
            if k in clean_by_lap
        ]
        row["lap_delta"] = round(row["lap_duration"] - statistics.median(window), 3) if window else None
        row["excluded_reason"] = None

    lap_by_number = {r["lap_number"]: r for r in lap_rows}

    # --- race control near each clip -----------------------------------------
    #
    # Already cached, previously only counted per lap (race_control_count), which loses the
    # thing that matters: a lap is 84 seconds and a radio call is a moment inside it. Pairing
    # a clip with the message nearest in TIME answers "why now" instead of "why this lap".
    #
    # This is external corroboration, not a model output. When a driver's arousal spikes 8
    # seconds after race control logged an incident, the incident is evidence from a source
    # that has never heard the audio. When there is nothing nearby, the field is null and the
    # UI must say nothing rather than reach for the lap-level count.
    RC_PROXIMITY_S = 30.0
    rc_timed = sorted(
        ((vj.parse_utc(m["date"]), m) for m in race_control if m.get("date")),
        key=lambda pair: pair[0],
    )

    def race_control_near(when):
        best, best_gap = None, None
        for stamp, message in rc_timed:
            gap = (stamp - when).total_seconds()
            if abs(gap) > RC_PROXIMITY_S:
                continue
            if best_gap is None or abs(gap) < abs(best_gap):
                best, best_gap = message, gap
        if best is None:
            return None
        return {
            # Signed on purpose: negative means race control logged it BEFORE the driver
            # spoke, which is the ordering that makes the message a plausible trigger.
            # Positive means the driver spoke first, which is a different story entirely.
            "offset_s": round(best_gap, 1),
            "category": best.get("category"),
            "flag": best.get("flag"),
            "scope": best.get("scope"),
            "sector": best.get("sector"),
            "message": best.get("message"),
        }

    # --- per-clip rows -------------------------------------------------------
    print(f"  fetching track position for {len(clips)} clips...")
    outline: list[list[float]] = []
    clip_rows = []
    for clip in clips:
        i = bisect.bisect_right(lap_starts, clip["ts"]) - 1
        in_session = 0 <= i < len(lap_starts)
        lap_number = lap_numbers[i] if in_session else None
        edge = abs((clip["ts"] - lap_starts[i]).total_seconds()) if in_session else None
        text = clip["transcription"] or ""

        # Only for clips inside the timed session: a grid or post-race call has no
        # meaningful position on the racing line.
        track_position = None
        if in_session:
            rows = location_window(clip["ts"])
            track_position = nearest_xy(rows, clip["ts"])
            outline.extend(
                [r["x"], r["y"]] for r in rows
                if r.get("x") is not None and not (r["x"] == 0 and r["y"] == 0)
            )

        clip_rows.append(
            {
                "clip_id": clip["id"],
                "driver_id": clip["driver_id"],
                "driver_number": driver_number,
                "message_timestamp_utc": clip["ts"].isoformat(),
                "lap_number": lap_number,
                "lap_assignment_confidence": (
                    "high" if in_session and edge and edge >= 2 else "medium" if in_session else "low"
                ),
                "transcription": text,
                "transcription_chars": len(text),
                # C14: multi-speaker compilations corrupt SER and the personal baseline.
                "is_compilation": len(text) > 400,
                "race_control_nearby": race_control_near(clip["ts"]),
                "overtake_nearby": overtake_near(clip["ts"]),
                "track_position": track_position,
                "context": lap_by_number.get(lap_number) if lap_number else None,
            }
        )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    meta = {
        "race_id": race_id,
        "driver_id": driver_id,
        "driver_number": driver_number,
        "session_key": session_key,
        "meeting_key": meeting_key,
        "gmt_offset": session.get("gmt_offset"),
        "location": session.get("location"),
        "meeting_name": (meetings[0].get("meeting_name") if meetings else None),
        "driver_full_name": (drivers[0].get("full_name") if drivers else None),
        "driver_acronym": (drivers[0].get("name_acronym") if drivers else None),
        "team_name": (drivers[0].get("team_name") if drivers else None),
        "headshot_url": (drivers[0].get("headshot_url") if drivers else None),
        "source": "OpenF1 api.openf1.org/v1 (unofficial, not F1-affiliated)",
        # Circuit outline, pooled from the same position windows the clips already needed
        # — so the map costs no requests of its own. Rounded to whole units (the data is
        # in tenths of a metre) and deduplicated, which takes ~10k points to ~1.5k without
        # any visible change at map scale.
        "track_outline": sorted({(round(x), round(y)) for x, y in outline}),
    }

    lap_path = OUT_DIR / f"lap_context__{race_id}__{driver_id}.json"
    clip_path = OUT_DIR / f"clip_context__{race_id}__{driver_id}.json"
    lap_path.write_text(json.dumps({"meta": meta, "laps": lap_rows}, indent=2) + "\n")
    clip_path.write_text(json.dumps({"meta": meta, "clips": clip_rows}, indent=2) + "\n")

    # --- report --------------------------------------------------------------
    usable = [r for r in lap_rows if r["lap_delta"] is not None]
    with_car = [r for r in lap_rows if r.get("brake_variance") is not None]
    compilations = [c for c in clip_rows if c["is_compilation"]]
    assigned = [c for c in clip_rows if c["lap_number"]]

    print(f"\n  wrote {lap_path.name}  ({len(lap_rows)} laps)")
    print(f"  wrote {clip_path.name}  ({len(clip_rows)} clips)")
    print(f"\n  laps with a usable lap_delta: {len(usable)}/{len(lap_rows)}")
    print(f"  laps excluded: {len(lap_rows) - len(usable)} "
          f"({', '.join(sorted({r['excluded_reason'] for r in lap_rows if r['excluded_reason']}))})")
    print(f"  laps with car telemetry: {len(with_car)}")
    print(f"  clips assigned to a lap: {len(assigned)}/{len(clip_rows)}")
    print(f"  compilation clips to exclude (C14): {len(compilations)}")
    print(f"  driver: {meta['driver_full_name']} ({meta['driver_acronym']}) — {meta['team_name']}")
    stint_summary = {(r["stint_number"], r["compound"]) for r in lap_rows if r["compound"]}
    print(f"  stints: {sorted(s for s in stint_summary if s[0])}")
    if with_car:
        print(f"  brake_variance range: {min(r['brake_variance'] for r in with_car):.2f} .. "
              f"{max(r['brake_variance'] for r in with_car):.2f}")
    print(f"\n  n for correlation = laps carrying radio AND a usable delta: "
          f"{len({c['lap_number'] for c in assigned} & {r['lap_number'] for r in usable})}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    ap.add_argument("--driver", default="LANNOR01")
    args = ap.parse_args()
    build(args.race, args.driver)


if __name__ == "__main__":
    main()

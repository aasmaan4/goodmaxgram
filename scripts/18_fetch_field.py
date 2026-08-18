"""Part A / Race Simulation — full-field car positions and grid-wide radio traffic.

Every other script in this repo works on ONE driver. This one works on the whole grid,
because the Race Simulation shows a race rather than a driver.

What it produces, per race:

    data/field/field__<race_id>.json   manifest: drivers, window, quantisation
    data/field/field__<race_id>.bin    Int16Array, frame-major, 2 Hz
    data/field/radio__<race_id>.json   every radio call in the session, all drivers

Why a binary. A race is ~90 minutes. At 2 Hz that is ~10,800 frames; times 20 drivers times
two coordinates times two bytes is ~860 KB, about 350 KB over gzip. The same data as JSON is
roughly 9 MB. The frontend loads this lazily, only when Race Simulation is opened, so the
dashboard's first paint is unaffected.

Why 2 Hz and not the native ~3.7 Hz. The map is ~900 px wide for a ~4 km circuit, so one
pixel is several metres. A car at 200 km/h covers 28 m in 0.5 s — a handful of pixels.
Interpolating between 2 Hz samples is visually indistinguishable from the raw rate and costs
half the bytes.

Why gaps are left null rather than interpolated. A gap means the car is in the garage, in the
pit lane, or retired. Drawing a smooth line through that gap would be inventing telemetry,
which PRODUCT.md names as the project's anti-reference. A hidden car is honest; a guessed one
is not.

    python scripts/18_fetch_field.py --race 2024_Hungarian_Grand_Prix
    python scripts/18_fetch_field.py --all
    python scripts/18_fetch_field.py --all --outline-only   # no network, see add_outline()
"""

from __future__ import annotations

import argparse
import array
import bisect
import datetime as dt
import importlib.util
import json
import math
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent
CONTEXT_DIR = REPO / "data" / "context"
FIXTURES_DIR = REPO / "data" / "fixtures"
OUT_DIR = REPO / "data" / "field"

# Output sample rate, in Hz. See the module docstring for why 2.
HZ = 2

# Fetch window per request. Matches CAR_DATA_WINDOW in scripts/04_ingest_context.py —
# ~10 minutes of ~3.7 Hz location is ~2,200 rows, a comfortable response size.
FETCH_WINDOW = dt.timedelta(minutes=10)

# Longest gap between two real samples that we are willing to interpolate across, in
# seconds. Beyond this the car is hidden. 5 s at racing speed is ~275 m — far enough that
# a straight line between the two samples could cut across a corner or a grandstand.
MAX_GAP_S = 5.0

# Reserved value meaning "no position at this frame". Every stored coordinate is
# origin-shifted so it is >= 0, which leaves the whole negative range free for sentinels.
NULL = -32768

# Largest magnitude we allow after quantisation. int16 tops out at 32767; the margin
# leaves room for rounding at the extremes.
INT16_SAFE = 32000

# Grid cell for the derived circuit outline, in metres. See derive_outline().
#
# 5 m because the map is ~900 px wide for a ~4 km circuit, so one pixel is about 5 m: at
# this spacing the dots touch and read as a continuous ribbon, and going finer buys
# nothing a viewer can see while making the SVG path string several times longer.
OUTLINE_CELL_M = 5.0


def _load_helpers():
    """scripts/01_verify_join.py holds openf1() and parse_utc(). Its filename starts with a
    digit, so it cannot be imported normally."""
    spec = importlib.util.spec_from_file_location("vj", REPO / "scripts" / "01_verify_join.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Helpers:
    """Load 01_verify_join lazily, on first attribute access.

    Importing it pulls in duckdb and the rest of the ingest stack. Everything that needs
    that also needs the network, and --outline-only needs neither: it reads bytes that are
    already packed and already committed. Deferring the import is what lets the outline be
    recomputed on a checkout that has never run `make setup`.
    """

    _module = None

    def __getattr__(self, name):
        if _Helpers._module is None:
            module = _load_helpers()

            # This script gets its OWN response cache, and that is not a detail.
            #
            # data/context/raw/ is committed on purpose: the other pulls are ~80 KB per
            # session, and committing them means nobody re-hits a rate-limited unofficial
            # API (docs/TEAM.md 5.4). The location windows here are a different size class
            # — ten minutes of ~3.7 Hz position for one driver is ~324 KB, and a race is
            # ~220 of them, so a single weekend would add ~70 MB to git history to produce
            # an 840 KB artefact that IS committed.
            #
            # Same reasoning the repo already applies to car_data, which is gitignored for
            # exactly this reason. Splitting the directory rather than the filename pattern
            # keeps the small per-clip location windows in scripts/04 committed and
            # untouched.
            module.CACHE_DIR = REPO / "data" / "context" / "field_raw"
            _Helpers._module = module
        return getattr(_Helpers._module, name)


vj = _Helpers()


# --- discovery ---------------------------------------------------------------


def races_in_corpus() -> list[str]:
    """Every race that has at least one scored session fixture."""
    seen = set()
    for path in FIXTURES_DIR.glob("session__*.json"):
        # session__2024_Hungarian_Grand_Prix__LANNOR01.json -> 2024_Hungarian_Grand_Prix
        stem = path.stem[len("session__"):]
        seen.add(stem.rsplit("__", 1)[0])
    return sorted(seen)


def session_key_for(race_id: str) -> int:
    """Read the session key out of an existing context file rather than re-resolving it."""
    matches = sorted(CONTEXT_DIR.glob(f"lap_context__{race_id}__*.json"))
    if not matches:
        raise SystemExit(
            f"no lap_context for {race_id}. Run: python scripts/04_ingest_context.py "
            f"--race {race_id} --driver <DRIVER_ID>"
        )
    meta = json.loads(matches[0].read_text())["meta"]
    return int(meta["session_key"])


def analysed_driver_numbers(race_id: str) -> set[int]:
    """Drivers in this race that have a scored session fixture — the ones we can read."""
    numbers = set()
    for path in FIXTURES_DIR.glob(f"session__{race_id}__*.json"):
        payload = json.loads(path.read_text())
        number = payload.get("identity", {}).get("driver_number")
        if number is not None:
            numbers.add(int(number))
    return numbers


# --- fetching ----------------------------------------------------------------


def fetch_locations(
    session_key: int, driver_number: int, start: dt.datetime, end: dt.datetime
) -> list[tuple[float, float, float]]:
    """All location samples for one driver, as (epoch_seconds, x, y), sorted.

    Windowed because a whole race in one request is megabytes and OpenF1 is an unofficial
    free tier. Every response is cached to data/context/raw/ by vj.openf1, so a re-run is
    free.
    """
    samples: list[tuple[float, float, float]] = []
    window_start = start
    while window_start < end:
        window_end = min(window_start + FETCH_WINDOW, end)
        rows = vj.openf1(
            "location",
            optional=True,
            session_key=session_key,
            driver_number=driver_number,
            **{
                "date>": window_start.strftime("%Y-%m-%dT%H:%M:%S"),
                "date<": window_end.strftime("%Y-%m-%dT%H:%M:%S"),
            },
        )
        for row in rows:
            if not row.get("date") or row.get("x") is None or row.get("y") is None:
                continue
            # OpenF1 pads untracked cars with (0, 0). Same rule as
            # scripts/04_ingest_context.py nearest_xy().
            if row["x"] == 0 and row["y"] == 0:
                continue
            samples.append(
                (vj.parse_utc(row["date"]).timestamp(), float(row["x"]), float(row["y"]))
            )
        window_start = window_end

    samples.sort(key=lambda s: s[0])
    return samples


# --- resampling --------------------------------------------------------------


def resample(
    samples: list[tuple[float, float, float]], t0: float, frames: int
) -> list[tuple[float, float] | None]:
    """Put irregular samples onto a fixed HZ grid. None where the gap is too long.

    Linear interpolation between the two bracketing real samples. Before the first sample
    and after the last, the result is None — the car was not on track, and extrapolating
    a position for a car that has retired is exactly the invention this project forbids.
    """
    if not samples:
        return [None] * frames

    times = [s[0] for s in samples]
    out: list[tuple[float, float] | None] = []

    for f in range(frames):
        t = t0 + f / HZ
        i = bisect.bisect_left(times, t)

        if i == 0:
            # Exactly on, or before, the first sample.
            on_first = math.isclose(times[0], t, abs_tol=1e-6)
            out.append((samples[0][1], samples[0][2]) if on_first else None)
            continue
        if i >= len(times):
            out.append(None)
            continue

        t_before, x_before, y_before = samples[i - 1]
        t_after, x_after, y_after = samples[i]
        gap = t_after - t_before
        if gap > MAX_GAP_S or gap <= 0:
            out.append(None)
            continue

        mix = (t - t_before) / gap
        out.append(
            (x_before + (x_after - x_before) * mix, y_before + (y_after - y_before) * mix)
        )

    return out


# --- packing -----------------------------------------------------------------


def choose_quantisation(
    tracks: dict[int, list[tuple[float, float] | None]]
) -> tuple[list[int], int]:
    """Pick an origin and a scale so every coordinate fits int16 with margin.

    Scale is in native units (tenths of a metre) per stored unit. A scale of 2 means 0.2 m
    of resolution, which is two orders of magnitude finer than one pixel on the map.
    """
    xs = [p[0] for t in tracks.values() for p in t if p is not None]
    ys = [p[1] for t in tracks.values() for p in t if p is not None]
    if not xs:
        raise SystemExit("no usable position samples for this race")

    origin = [math.floor(min(xs)), math.floor(min(ys))]
    extent = max(max(xs) - origin[0], max(ys) - origin[1])
    scale = max(2, math.ceil(extent / INT16_SAFE))
    return origin, scale


def pack(
    tracks: dict[int, list[tuple[float, float] | None]],
    driver_numbers: list[int],
    frames: int,
    origin: list[int],
    scale: int,
) -> array.array:
    """Frame-major Int16 buffer: [f0d0x, f0d0y, f0d1x, f0d1y, ..., f1d0x, ...].

    Frame-major, not driver-major, because the reader always wants ONE instant across ALL
    drivers. That makes a frame a contiguous slice, which is one cache line rather than
    twenty scattered reads.
    """
    buf = array.array("h")
    for f in range(frames):
        for number in driver_numbers:
            point = tracks[number][f]
            if point is None:
                buf.append(NULL)
                buf.append(NULL)
                continue
            qx = round((point[0] - origin[0]) / scale)
            qy = round((point[1] - origin[1]) / scale)
            if not (0 <= qx <= INT16_SAFE and 0 <= qy <= INT16_SAFE):
                raise SystemExit(
                    f"quantised coordinate {qx},{qy} out of range — raise INT16_SAFE margin"
                )
            buf.append(qx)
            buf.append(qy)
    return buf


def derive_outline(buf: array.array, driver_count: int,
                   origin: list[int], scale: int) -> list[list[int]]:
    """The circuit, traced from every car's position across the whole race.

    The outline in the session fixtures is pooled from the +/-6 s windows around each
    radio call, so a race with few clips draws a sparse, dotted circuit — Monaco is
    visibly thinner than Hungary, and both are missing whatever sector nobody happened to
    talk in. That is an artefact of which clips we scored, not of the track.

    This buffer already holds every car's position for the entire race, which is the same
    circuit sampled ~250,000 times instead of ~800. Deduplicating it onto a fixed grid
    turns that into a complete, evenly dense outline at zero extra network cost — the data
    was already fetched and already committed.

    Grid-snapping rather than picking one driver's lap is deliberate: twenty cars over a
    full race cover the whole width of the road, including the pit lane, so the result is
    the area actually driven rather than one racing line. Every point is still a real
    measured position — this only chooses which of the duplicates to keep.

    Returned in world units (tenths of a metre), the same units and [x, y] shape as
    `track_outline` in the session fixtures, so the frontend projection is unchanged.
    """
    cell = OUTLINE_CELL_M * 10 / scale  # metres -> native units -> stored units
    seen: set[tuple[int, int]] = set()
    for i in range(0, len(buf), 2):
        qx = buf[i]
        if qx == NULL:
            continue
        seen.add((int(qx // cell), int(buf[i + 1] // cell)))

    # Sorted so a re-run produces a byte-identical manifest rather than a reordered diff.
    return [
        [round(cx * cell) * scale + origin[0], round(cy * cell) * scale + origin[1]]
        for cx, cy in sorted(seen)
    ]


# --- self-check --------------------------------------------------------------


def self_check(manifest: dict, buf: array.array, race_id: str) -> None:
    """Assertions that fail loudly at build time rather than quietly on screen.

    The important one is the last: it proves the new full-field data and the per-clip
    track positions the map has always used describe the same car in the same place. A
    resampling offset of one window would look completely plausible on screen — a car
    somewhere on the circuit, just the wrong somewhere — and nothing else would catch it.
    """
    drivers = manifest["drivers"]
    frames = manifest["frames"]

    assert len(buf) == frames * len(drivers) * 2, (
        f"buffer is {len(buf)} shorts, expected {frames * len(drivers) * 2}"
    )
    assert all(v == NULL or 0 <= v <= INT16_SAFE for v in buf), "value outside int16 safe range"

    live = sum(1 for v in buf[0::2] if v != NULL)
    assert live > frames, "almost every frame is null — the fetch window is probably wrong"

    index = {d["driver_number"]: i for i, d in enumerate(drivers)}
    stride = len(drivers) * 2
    checked = 0
    worst = 0.0

    for path in sorted(CONTEXT_DIR.glob(f"clip_context__{race_id}__*.json")):
        payload = json.loads(path.read_text())
        number = payload["meta"]["driver_number"]
        if number not in index:
            continue
        for clip in payload["clips"]:
            if not clip.get("track_position"):
                continue
            t = vj.parse_utc(clip["message_timestamp_utc"]).timestamp()
            f = round((t - manifest["t0_epoch"] / 1000) * HZ)
            if not (0 <= f < frames):
                continue
            at = f * stride + index[number] * 2
            if buf[at] == NULL:
                continue
            x = buf[at] * manifest["scale"] + manifest["origin"][0]
            y = buf[at + 1] * manifest["scale"] + manifest["origin"][1]
            want = clip["track_position"]
            # 500 units = 50 m. Generous, because the clip position was picked as the
            # NEAREST sample within +/-6 s while this is an interpolation onto a 0.5 s
            # grid — but tight enough that a window-sized offset cannot slip through.
            distance = math.dist((x, y), (want["x"], want["y"]))
            worst = max(worst, distance)
            assert distance < 500, (
                f"field position disagrees with clip {clip['clip_id']} by {distance:.0f} "
                f"units (~{distance / 10:.0f} m) — resampling is misaligned"
            )
            checked += 1

    print(
        f"  self-check: OK ({checked} clip positions cross-verified, "
        f"worst disagreement {worst / 10:.1f} m)"
    )


# --- build -------------------------------------------------------------------


def build(race_id: str) -> None:
    print(f"\n=== {race_id} ===")
    session_key = session_key_for(race_id)
    analysed = analysed_driver_numbers(race_id)
    print(f"  session_key={session_key}  analysed drivers: {sorted(analysed) or 'none'}")

    drivers_raw = vj.openf1("drivers", optional=True, session_key=session_key)
    if not drivers_raw:
        raise SystemExit(f"OpenF1 returned no drivers for session {session_key}")

    # One row per driver. OpenF1 can repeat a driver in the response; keep the first
    # occurrence of each number.
    grid: dict[int, dict] = {}
    for row in drivers_raw:
        number = row.get("driver_number")
        if number is None or number in grid:
            continue
        grid[number] = row
    driver_numbers = sorted(grid)
    print(f"  {len(driver_numbers)} drivers on the grid")

    # The session window. Taken from the laps of any analysed driver, widened by five
    # minutes each side so the formation lap and the slow-down lap are both inside it.
    lap_files = sorted(CONTEXT_DIR.glob(f"lap_context__{race_id}__*.json"))
    lap_rows = json.loads(lap_files[0].read_text())["laps"]
    lap_times = [vj.parse_utc(l["date_start"]) for l in lap_rows if l.get("date_start")]
    if not lap_times:
        raise SystemExit(f"no lap start times for {race_id} — cannot bound the session")
    start = min(lap_times) - dt.timedelta(minutes=5)
    end = max(lap_times) + dt.timedelta(minutes=5)
    t0 = start.timestamp()
    frames = int((end - start).total_seconds() * HZ)
    print(f"  window {start:%H:%M:%S} -> {end:%H:%M:%S} UTC  ({frames} frames at {HZ} Hz)")

    tracks: dict[int, list[tuple[float, float] | None]] = {}
    for i, number in enumerate(driver_numbers, 1):
        samples = fetch_locations(session_key, number, start, end)
        tracks[number] = resample(samples, t0, frames)
        live = sum(1 for p in tracks[number] if p is not None)
        print(
            f"  [{i:2}/{len(driver_numbers)}] #{number:<3} "
            f"{len(samples):>6} samples -> {live}/{frames} frames on track"
        )

    origin, scale = choose_quantisation(tracks)
    buf = pack(tracks, driver_numbers, frames, origin, scale)

    manifest = {
        "race_id": race_id,
        "session_key": session_key,
        "t0_utc": start.isoformat(),
        "t0_epoch": t0 * 1000,  # milliseconds, so the frontend can use it directly
        "hz": HZ,
        "frames": frames,
        "origin": origin,
        "scale": scale,
        "null_sentinel": NULL,
        "max_gap_s": MAX_GAP_S,
        "drivers": [
            {
                "driver_number": n,
                "acronym": grid[n].get("name_acronym") or str(n),
                "full_name": grid[n].get("full_name"),
                "team_name": grid[n].get("team_name"),
                "analysed": n in analysed,
            }
            for n in driver_numbers
        ],
        # The circuit, traced from this buffer rather than pooled from the clip windows.
        # Kept last because it is ~1,500 entries and everything above it is readable.
        "outline": derive_outline(buf, len(driver_numbers), origin, scale),
        "source": (
            f"OpenF1 api.openf1.org/v1 location, resampled to {HZ} Hz, "
            f"gaps over {MAX_GAP_S}s left null rather than interpolated"
        ),
    }

    self_check(manifest, buf, race_id)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"field__{race_id}.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (OUT_DIR / f"field__{race_id}.bin").write_bytes(buf.tobytes())

    # --- grid-wide radio -----------------------------------------------------
    #
    # One request, no driver filter: every radio call in the session. This is the spine of
    # the radio POV — it says WHO was on the radio and WHEN, across the whole field. We do
    # not download audio for drivers we have not analysed; they are markers, not clips.
    #
    # `driver_has_fixture` is DRIVER-level, not call-level, and the name says so on purpose.
    # Four drivers at Hungary have a session fixture, which makes 69 of the 144 calls
    # theirs — but only 32 of those are actually scored. Calling this field `analysed`
    # would read as "this call has a reading", and the Race Simulation would then colour
    # 37 calls it cannot read. Whether a specific call is scored is decided by the merge in
    # RaceSim.jsx, which matches against the real clip list; this flag is only a hint for
    # tooling, and nothing in the UI may colour a pulse from it.
    radio_raw = vj.openf1("team_radio", optional=True, session_key=session_key)
    calls = sorted(
        (
            {
                "driver_number": r["driver_number"],
                "date": r["date"],
                "driver_has_fixture": r["driver_number"] in analysed,
            }
            for r in radio_raw
            if r.get("date") and r.get("driver_number") is not None
        ),
        key=lambda c: c["date"],
    )
    (OUT_DIR / f"radio__{race_id}.json").write_text(
        json.dumps({"race_id": race_id, "session_key": session_key, "calls": calls}, indent=2)
        + "\n"
    )

    size_kb = len(buf) * 2 / 1024
    print(
        f"  wrote field__{race_id}.bin  ({size_kb:.0f} KB, "
        f"{frames} frames x {len(driver_numbers)} drivers)"
    )
    print(
        f"  wrote radio__{race_id}.json ({len(calls)} calls, "
        f"{sum(1 for c in calls if c['driver_has_fixture'])} from drivers with a fixture)"
    )


def add_outline(race_id: str) -> None:
    """Recompute the outline for a race that is already packed. No network.

    The positions are already on disk and already committed, so adding the outline to an
    existing manifest does not need the ~220 rate-limited location requests a full build
    costs. This is the path to run after changing OUTLINE_CELL_M, and the reason the
    change is cheap enough to be worth making at all.
    """
    manifest_path = OUT_DIR / f"field__{race_id}.json"
    buffer_path = OUT_DIR / f"field__{race_id}.bin"
    if not manifest_path.exists() or not buffer_path.exists():
        raise SystemExit(f"{race_id} is not packed yet — run with --race {race_id} first")

    manifest = json.loads(manifest_path.read_text())
    buf = array.array("h")
    buf.frombytes(buffer_path.read_bytes())

    expected = manifest["frames"] * len(manifest["drivers"]) * 2
    if len(buf) != expected:
        raise SystemExit(
            f"{race_id}: buffer is {len(buf)} shorts, manifest implies {expected} — "
            f"the two are out of step, re-pack with --race {race_id}"
        )

    manifest["outline"] = derive_outline(
        buf, len(manifest["drivers"]), manifest["origin"], manifest["scale"]
    )
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"  {race_id}: outline = {len(manifest['outline'])} points "
          f"at {OUTLINE_CELL_M:g} m, from {len(buf) // 2} packed positions")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", help="one race id, e.g. 2024_Hungarian_Grand_Prix")
    ap.add_argument("--all", action="store_true", help="every race with a session fixture")
    ap.add_argument(
        "--outline-only", action="store_true",
        help="recompute the circuit outline from the packed .bin files already on disk "
             "and rewrite the manifests. No network, no refetch.",
    )
    args = ap.parse_args()

    races = races_in_corpus() if args.all else [args.race] if args.race else []
    if not races:
        raise SystemExit("pass --race <race_id> or --all")
    for race_id in races:
        if args.outline_only:
            add_outline(race_id)
        else:
            build(race_id)


if __name__ == "__main__":
    main()

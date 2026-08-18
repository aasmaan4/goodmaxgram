"""Run the whole pipeline across several driver-weekends. Phase D, and the answer to n=8.

The standing limitation everywhere in this repo is that one session yields 8
driver-attributable clips, which is exactly the project's own minimum for a stable
baseline and, leave-one-out, one below it. That is not a bug in the pipeline — drivers
send tens of radio messages per race, not hundreds — so the only real fix is more
sessions.

docs/part0-findings.md already ranked the densest driver-weekends in the 2023+ range, and
that table is the target list below. Nothing here is new science; it is the existing
per-race chain run repeatedly, with the failures made survivable:

    04_ingest_context  ->  06_fetch_audio  ->  09_segment_speakers  ->  12_score_clips

WHY IT IS A SCRIPT AND NOT A SHELL LOOP
Three reasons, all learned the hard way in this repo:

  * OpenF1 is rate-limited (3 req/s, 30 req/min) and unofficial. Every response is
    already cached to disk by the `openf1()` helper, so a re-run is nearly free — but a
    first run over several weekends is not, and a loop that dies halfway leaves no record
    of how far it got. This one reports per-stage and keeps going.
  * A weekend that fails at any stage must NOT stop the others. A missing OpenF1 session,
    a driver with too little speech, a clip set that is all compilations — each is a
    normal outcome, not an error, and the sweep records it and moves on.
  * The run is long enough to leave unattended, so it needs a summary at the end that
    says what actually landed rather than a scrollback full of model loading.

WHAT THIS DOES NOT DO. It does not pool baselines across races. Each weekend is scored
against its own session, exactly as before, so every number stays comparable to what is
already committed. Pooling is a real change to the meaning of `baseline_n` and belongs in
its own commit with its own tests.

    python scripts/13_sweep.py --list
    python scripts/13_sweep.py --only 2023_Monaco_Grand_Prix
    python scripts/13_sweep.py --skip-audio      # if clips are already fetched
    python scripts/13_sweep.py --all             # every race/driver combo in the dataset,
                                                   # not just the curated TARGETS below
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
PY = sys.executable
CLIP_INDEX = REPO / "data" / "context" / "clip_index.parquet"

# The top driver-weekends by clip count, from docs/part0-findings.md section 3.
# 2024 Hungarian / LANNOR01 is the primary demo target and is listed first so a full run
# reproduces it rather than treating it as a special case.
TARGETS = [
    ("2024_Hungarian_Grand_Prix", "LANNOR01"),   # 32 clips — the demo session
    ("2023_Monaco_Grand_Prix", "CARSAI01"),      # 28 — verified 28/28 at +0.0s
    ("2023_Monaco_Grand_Prix", "GEORUS01"),      # 23 — the other half of the two-driver proof
    ("2023_United_States_Grand_Prix", "LANNOR01"),  # 23 — same driver, different event
    ("2024_Australian_Grand_Prix", "LANNOR01"),  # 22 — same driver again
    ("2023_Miami_Grand_Prix", "MAXVER01"),       # 22
    ("2023_Mexico_City_Grand_Prix", "OSCPIA01"), # 22

    # The demo weekend's other talkers. Same session, same laps, same weather, same
    # circuit — which is what makes a cross-driver comparison mean something. Every other
    # pair in this list differs by event as well as by driver, so a difference between
    # them could always be the race rather than the person. These five cannot.
    ("2024_Hungarian_Grand_Prix", "LEWHAM01"),   # 14
    ("2024_Hungarian_Grand_Prix", "MAXVER01"),   # 13
    ("2024_Hungarian_Grand_Prix", "GEORUS01"),   # 12
    ("2024_Hungarian_Grand_Prix", "OSCPIA01"),   # 10
]

def all_targets(min_clips: int) -> list[tuple[str, str]]:
    """Every (race_id, driver_id) pair in the full dataset with at least min_clips clips —
    the same >=5 threshold docs/improving-the-model.md uses as "worth processing"."""
    if not CLIP_INDEX.exists():
        raise SystemExit(f"missing {CLIP_INDEX.relative_to(REPO)} — run scripts/00_survey_dataset.py first")
    con = duckdb.connect()
    rows = con.execute(
        f"""SELECT race_id, driver_id
            FROM '{CLIP_INDEX}'
            GROUP BY race_id, driver_id
            HAVING count(*) >= {min_clips}
            ORDER BY count(*) DESC"""
    ).fetchall()
    return [(r, d) for r, d in rows]


STAGES = [
    ("ingest", "04_ingest_context.py", []),
    ("audio", "06_fetch_audio.py", []),
    ("segment", "09_segment_speakers.py", []),
    ("score", "12_score_clips.py", []),
]

# Runs ONCE after every weekend, not per weekend: 15_publish_fixtures.py has no --race
# flag and rewrites the whole fixture directory in a second. Without it the Comms panel —
# the only thing in the product that tells an engineer what to SAY — never renders, because
# `advisory` is derived there and nowhere else. The corpus sweep shipped 963 clips without
# one before this was noticed.
FINALISE = "15_publish_fixtures.py"


def run_stage(script: str, race: str, driver: str, extra: list[str], timeout: int) -> tuple[bool, str]:
    """One stage for one weekend. Never raises — a failure is data, not a crash."""
    cmd = [PY, str(REPO / "scripts" / script), "--race", race, "--driver", driver, *extra]
    try:
        proc = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout}s"
    if proc.returncode != 0:
        # The last non-empty stderr line is almost always the SystemExit message these
        # scripts raise deliberately ("no rows for ...", "missing segments__ ...").
        tail = [l for l in (proc.stderr or "").strip().splitlines() if l.strip()]
        return False, (tail[-1] if tail else f"exit {proc.returncode}")
    return True, ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="substring match on race_id or driver_id")
    ap.add_argument("--skip-audio", action="store_true", help="clips already fetched")
    ap.add_argument("--no-ser", action="store_true", help="skip the SER model load when scoring")
    ap.add_argument("--list", action="store_true", help="print the target list and exit")
    ap.add_argument("--timeout", type=int, default=1800, help="per-stage timeout in seconds")
    ap.add_argument("--all", action="store_true", help="every race/driver combo in the dataset, not just TARGETS")
    ap.add_argument("--min-clips", type=int, default=5, help="with --all, minimum clips for a combo to be worth processing")
    ap.add_argument("--skip-done", action="store_true", help="skip weekends that already have a session fixture")
    ap.add_argument("--shard", help="'i/n' — process only the i-th of n interleaved slices, so n copies "
                                    "can run at once. Slices interleave rather than split the list in "
                                    "blocks: targets are ordered by clip count, so a block split would "
                                    "hand one worker every big weekend and another every small one.")
    args = ap.parse_args()

    targets = all_targets(args.min_clips) if args.all else TARGETS
    if args.only:
        needle = args.only.lower()
        targets = [t for t in targets if needle in t[0].lower() or needle in t[1].lower()]
    if args.skip_done:
        fixtures = REPO / "data" / "fixtures"
        targets = [t for t in targets if not (fixtures / f"session__{t[0]}__{t[1]}.json").exists()]
    if args.shard:
        i, n = (int(part) for part in args.shard.split("/"))
        targets = [t for k, t in enumerate(targets) if k % n == i - 1]
    if args.list or not targets:
        for race, driver in targets:
            print(f"  {race:<34} {driver}")
        if not targets:
            print(f"\nnothing matched --only {args.only!r}")
        return

    print(f"sweeping {len(targets)} driver-weekend(s)\n")
    print("OpenF1 is rate-limited and cached to disk — a re-run is nearly free, a cold")
    print("run is not. car_data is the heavy endpoint. Leave it running.\n")

    started = time.time()
    results = []

    for i, (race, driver) in enumerate(targets, 1):
        print(f"[{i}/{len(targets)}] {race} / {driver}")
        record = {"race": race, "driver": driver, "failed_at": None, "reason": "", "seconds": 0.0}
        began = time.time()

        for name, script, extra in STAGES:
            if name == "audio" and args.skip_audio:
                continue
            flags = list(extra)
            if name == "score" and args.no_ser:
                flags.append("--no-ser")

            stage_started = time.time()
            ok, reason = run_stage(script, race, driver, flags, args.timeout)
            elapsed = time.time() - stage_started

            if not ok:
                print(f"      {name:<8} FAILED after {elapsed:.0f}s — {reason}")
                record["failed_at"], record["reason"] = name, reason
                break
            print(f"      {name:<8} ok  {elapsed:.0f}s")

        record["seconds"] = time.time() - began
        results.append(record)
        print()

    # --- summary -----------------------------------------------------------------
    done = [r for r in results if r["failed_at"] is None]
    print("=" * 68)
    print(f"swept {len(results)} weekend(s) in {(time.time() - started) / 60:.1f} min — "
          f"{len(done)} complete, {len(results) - len(done)} incomplete")
    print("=" * 68)
    for r in results:
        mark = "ok  " if r["failed_at"] is None else "FAIL"
        note = "" if r["failed_at"] is None else f"  ({r['failed_at']}: {r['reason']})"
        print(f"  {mark} {r['race']:<34} {r['driver']}  {r['seconds']:.0f}s{note}")

    # Derive the comms block into everything that landed. Cheap, and skipping it ships
    # clips the Comms panel cannot render.
    if done:
        proc = subprocess.run([PY, str(REPO / "scripts" / FINALISE)],
                              cwd=REPO, capture_output=True, text=True)
        print(f"\n{(proc.stdout or proc.stderr).strip().splitlines()[-1] if (proc.stdout or proc.stderr).strip() else 'advisory pass produced no output'}")

    fixtures = sorted((REPO / "data" / "fixtures").glob("clip__*.json"))
    sessions = sorted((REPO / "data" / "fixtures").glob("session__*.json"))
    print(f"\ndata/fixtures now holds {len(fixtures)} clip fixtures across "
          f"{len(sessions)} session(s).")
    print("Next: python scripts/03_validate_schema.py data/fixtures/*.json")
    print("      node frontend/scripts/sync-fixtures.mjs")

    # A sweep where nothing completed is a failure worth a non-zero exit; a partial sweep
    # is a normal outcome on this data and must not break a CI job that runs it.
    if not done:
        sys.exit(1)


if __name__ == "__main__":
    main()

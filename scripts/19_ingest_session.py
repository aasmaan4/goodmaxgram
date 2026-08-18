"""C1 / Any-Session Mode — run the whole pipeline for one driver-weekend.

The first real question anyone asks is "does this work on anything other than the clips you
picked?", and until there is a button that answers it, the only available answer is a
promise. This is the glue behind that button: give it a race and a driver the tool has
never seen and it produces a fixture set that satisfies docs/schema.md, at which point the
existing frontend picks the session up with ZERO changes. That is the whole argument for
having made the fixture format the contract.

WHY THIS IS GLUE AND NOT A PIPELINE. Every step below already exists, is already tested,
and already has its own CLI. Re-implementing any of it here would create a second code path
that can drift from `make score`; running them as subprocesses cannot. What this file adds
is ordering, failure reporting that names the step, and a progress line the API can tail.

WHY 07 IS NOT A STEP. The plan for this feature lists `07_extract_features` between 06 and
09, but 07 is a LIBRARY in the production path: `09_segment_speakers` imports it and stores
what it computes inside `segments__*.json` (docs/flow.md, row 07). Running it standalone
writes `features__*__prosody.json`, which only the `08_speaker_channel` diagnostic reads.
Including it would cost a full Praat pass per clip to produce a file nothing downstream
opens, so the chain here is 04 -> 06 -> 09 -> 12 -> 15.

WHAT THIS COSTS. 04 is rate-limited OpenF1 (cached after the first run), 06 is a parquet
download of a few MB, and 12 loads the SER model. Minutes, not seconds, and the reason the
API runs it as a background job rather than inside a request.

    python scripts/19_ingest_session.py --race 2023_Monaco_Grand_Prix --driver CARSAI01
    python scripts/19_ingest_session.py --race ... --driver ... --no-ser
    make ingest RACE=2023_Monaco_Grand_Prix DRIVER=CARSAI01
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
FIXTURES_DIR = REPO / "data" / "fixtures"

# The child steps print driver names and transcripts, which are not ASCII, and a Windows
# console is cp1252 by default. Without this the orchestrator dies relaying a line that the
# step itself printed perfectly well — a wrapper that fails where the thing it wraps
# succeeds. Relaying is this script's whole job, so it is reconfigured rather than guarded
# at each write.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # already wrapped, or not a real stream
        pass


def steps_for(race: str, driver: str, no_ser: bool) -> list[tuple[str, list[str], str]]:
    """(label, argv, what a failure here means) for each stage, in order."""
    return [
        (
            "04_ingest_context",
            ["04_ingest_context.py", "--race", race, "--driver", driver],
            "OpenF1 context: laps, stints, radio timing. A failure here usually means the "
            "race or driver id is not one the dataset knows.",
        ),
        (
            "06_fetch_audio",
            ["06_fetch_audio.py", "--race", race, "--driver", driver],
            "Clip audio out of the HF parquet. A failure here is normally network, or a "
            "driver-weekend with no radio in the dataset.",
        ),
        (
            "09_segment_speakers",
            ["09_segment_speakers.py", "--race", race, "--driver", driver],
            "Driver/engineer separation and prosody. A failure here is the pipeline "
            "proper, not the inputs.",
        ),
        (
            "12_score_clips",
            ["12_score_clips.py", "--race", race, "--driver", driver]
            + (["--no-ser"] if no_ser else []),
            "Fusion and scoring. Loads the SER model unless --no-ser.",
        ),
        (
            "15_publish_fixtures",
            ["15_publish_fixtures.py"],
            "Publishing to data/fixtures/. Republishes every session, not just this one.",
        ),
    ]


def run(label: str, argv: list[str], index: int, total: int) -> tuple[bool, str]:
    """One step. Returns (ok, tail) and streams the child's output as it arrives.

    The `[step i/n]` line is the contract with backend/app.py, which tails this log to
    report progress — keep the shape if you change the wording.
    """
    print(f"\n[step {index}/{total}] {label}", flush=True)
    started = time.time()

    process = subprocess.Popen(
        [sys.executable, str(SCRIPTS / argv[0]), *argv[1:]],
        cwd=str(REPO),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )

    tail: list[str] = []
    for line in process.stdout:  # type: ignore[union-attr]
        sys.stdout.write(f"  | {line}")
        sys.stdout.flush()
        tail.append(line.rstrip())
        # Only the end matters for the error report, and an unbounded list is a slow leak
        # on a step that prints per clip.
        if len(tail) > 40:
            tail.pop(0)

    code = process.wait()
    elapsed = time.time() - started
    if code == 0:
        print(f"[step {index}/{total}] {label} OK ({elapsed:.0f}s)", flush=True)
        return True, ""
    print(f"[step {index}/{total}] {label} FAILED (exit {code}, {elapsed:.0f}s)", flush=True)
    return False, "\n".join(tail)


def published_for(race: str, driver: str) -> list[str]:
    """The fixtures that now exist for this driver-weekend."""
    return sorted(p.name for p in FIXTURES_DIR.glob(f"*__{race}*{driver}*.json"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", required=True, help="e.g. 2023_Monaco_Grand_Prix")
    ap.add_argument("--driver", required=True, help="e.g. CARSAI01")
    ap.add_argument("--no-ser", action="store_true",
                    help="skip the SER model load in 12_score_clips; SER features are null")
    args = ap.parse_args()

    plan = steps_for(args.race, args.driver, args.no_ser)
    print(f"ingesting {args.race} / {args.driver} — {len(plan)} steps")

    started = time.time()
    for index, (label, argv, meaning) in enumerate(plan, 1):
        ok, tail = run(label, argv, index, len(plan))
        if not ok:
            print(f"\nSTOPPED at {label}.\n{meaning}\n")
            if tail:
                print("last output from that step:")
                print("\n".join(f"  {line}" for line in tail.splitlines()))
            # Non-zero so `make ingest` and the API job both see the failure rather than
            # reporting a session that was never written.
            raise SystemExit(1)

    written = published_for(args.race, args.driver)
    print(f"\ndone in {time.time() - started:.0f}s — {len(written)} fixture(s) for this session")
    for name in written:
        print(f"  {name}")
    print("\nThe frontend needs no change: rerun frontend/scripts/sync-fixtures.mjs (or just")
    print("restart the dev server) and the session appears in the picker.")


if __name__ == "__main__":
    main()

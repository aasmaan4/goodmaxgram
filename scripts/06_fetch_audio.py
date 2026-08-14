"""Fetch clip audio for a driver-session, straight out of the HF parquet.

Why not the datasets-server API: it is convenient but flaky — it returned HTTP 500/502
for this dataset mid-session while the parquet kept working fine. Since the audio bytes
live inside the parquet as STRUCT(bytes BLOB, path VARCHAR), DuckDB can pull exactly the
rows we want over HTTP range requests and we skip the API entirely.

Audio is gitignored: large, and licence-sensitive. Each teammate runs this once.
Dataset is CC BY 4.0 — attribution required (Michele Ciletti / Cohere Labs / F1 broadcasts).

    python scripts/06_fetch_audio.py
    python scripts/06_fetch_audio.py --race 2023_Monaco_Grand_Prix --driver CARSAI01
"""

from __future__ import annotations

import argparse
import pathlib
import sys

from importlib import import_module

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
CLIPS_DIR = REPO / "data" / "clips"

# Pinned to the same commit the survey uses, imported rather than repeated. Two copies of
# a revision string is one copy that goes stale, and the audio fetched here has to be the
# audio the clip index describes — a different revision would silently pair a clip_id with
# a different recording.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
PARQUET_BASE = import_module("00_survey_dataset").PARQUET_BASE
N_SHARDS = 5


def shard_urls() -> list[str]:
    return [f"{PARQUET_BASE}{i:04d}.parquet" for i in range(N_SHARDS)]


def fetch(race_id: str, driver_id: str) -> None:
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute("SET enable_progress_bar = false;")

    print(f"reading audio for {race_id} / {driver_id} from remote parquet...")
    rows = con.execute(
        f"""SELECT id, audio.bytes AS blob, octet_length(audio.bytes) AS nbytes
            FROM read_parquet({shard_urls()})
            WHERE race_id = ? AND driver_id = ?
            ORDER BY message_timestamp""",
        [race_id, driver_id],
    ).fetchall()

    if not rows:
        raise SystemExit(f"no rows for {race_id} / {driver_id}")

    written = skipped = 0
    total_bytes = 0
    for clip_id, blob, nbytes in rows:
        target = CLIPS_DIR / f"{clip_id}.mp3"
        total_bytes += nbytes or 0
        if target.exists() and target.stat().st_size == nbytes:
            skipped += 1
            continue
        target.write_bytes(blob)
        written += 1

    print(f"wrote {written}, already had {skipped}  ({total_bytes / 1e6:.1f} MB total)")
    print(f"-> {CLIPS_DIR.relative_to(REPO)}")
    print("\nAudio is gitignored. Attribution: MikCil/f1-team-radio (CC BY 4.0),")
    print("Michele Ciletti / Cohere Labs / Formula 1 broadcasts.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    ap.add_argument("--driver", default="LANNOR01")
    args = ap.parse_args()
    fetch(args.race, args.driver)


if __name__ == "__main__":
    main()

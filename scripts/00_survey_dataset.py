"""Part 0 / D2c — survey the radio dataset and cache its metadata locally.

Reads the remote parquet on the HF Hub with DuckDB, selecting *only* metadata columns.
Parquet is columnar, so the 2.5 GB of embedded audio is never fetched — we pull a few
hundred KB of column chunks instead.

Output: data/context/clip_index.parquet  (every 2023+ clip, no audio)

Run once. Everything downstream reads the local file.

    python scripts/00_survey_dataset.py
"""

from __future__ import annotations

import pathlib

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = REPO / "data" / "context"
OUT = OUT_DIR / "clip_index.parquet"

# The HF "convert to parquet" branch, served over HTTP range requests.
#
# PINNED TO A COMMIT, not to the branch name. `refs/convert/parquet` is a MOVING ref: the
# Hub regenerates it whenever the dataset changes, so "we surveyed the dataset" without a
# revision means "we surveyed whatever was there that afternoon". Every count, every clip
# id and every timestamp in this repo traces back to this file, so a silent upstream edit
# would make the corpus unreproducible without anything failing.
#
# Resolve a current value with:
#   curl -s https://huggingface.co/api/datasets/MikCil/f1-team-radio/revision/refs%2Fconvert%2Fparquet
# and change it deliberately, in a commit that also re-runs `make sweep`.
DATASET_REVISION = "59bc9d41338e17a83c9b8de2d3d9b34eaa6fa9f6"

# The source revision the parquet branch was built from. Recorded for attribution and for
# anyone reconciling this corpus against the dataset card.
DATASET_SOURCE_REVISION = "a0b99e1a325d92d63b574541a24902a660a352ea"

PARQUET_BASE = (
    "https://huggingface.co/datasets/MikCil/f1-team-radio"
    f"/resolve/{DATASET_REVISION}/default/train/"
)
N_SHARDS = 5

# OpenF1 only covers 2023 onwards, so anything earlier is unusable for the
# correlation half of the project. See PLAN.md C11.
MIN_SEASON = "2023"

METADATA_COLUMNS = [
    "id",
    "driver_id",
    "racing_number",
    "grand_prix",
    "race_id",
    "session_date",
    "message_timestamp",
    "transcription",
]


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute("SET enable_progress_bar = false;")
    return con


def shard_urls() -> list[str]:
    return [f"{PARQUET_BASE}{i:04d}.parquet" for i in range(N_SHARDS)]


def build_index(con: duckdb.DuckDBPyConnection) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cols = ", ".join(METADATA_COLUMNS)
    con.execute(
        f"""
        COPY (
            SELECT {cols},
                   length(transcription) AS transcription_chars
            FROM read_parquet({shard_urls()})
            WHERE race_id >= '{MIN_SEASON}'
        ) TO '{OUT}' (FORMAT parquet)
        """
    )


def report(con: duckdb.DuckDBPyConnection) -> None:
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731

    (total,) = q(f"SELECT count(*) FROM '{OUT}'")[0],
    total = total[0] if isinstance(total, tuple) else total
    print(f"\nclips cached (season >= {MIN_SEASON}): {total}\n")

    print("=== densest race weekends (clips, drivers) ===")
    for race, n, drivers in q(
        f"""SELECT race_id, count(*) n, count(DISTINCT driver_id) d
            FROM '{OUT}' GROUP BY race_id ORDER BY n DESC LIMIT 10"""
    ):
        print(f"  {race:<38} {n:>4} clips  {drivers:>2} drivers")

    print("\n=== densest driver-weekend pairs — CANDIDATES FOR THE DEMO ===")
    print("  (this is the n that limits the correlation engine)")
    for race, drv, n, chars in q(
        f"""SELECT race_id, driver_id, count(*) n, median(transcription_chars) c
            FROM '{OUT}' GROUP BY race_id, driver_id ORDER BY n DESC LIMIT 15"""
    ):
        print(f"  {race:<34} {drv:<10} {n:>3} clips   median {int(chars):>4} chars")

    print("\n=== transcript length distribution ===")
    print("  long transcripts are multi-message compilations, not single radio calls")
    for label, val in zip(
        ("min", "p25", "median", "p75", "p95", "max"),
        q(
            f"""SELECT min(transcription_chars),
                       quantile_cont(transcription_chars, 0.25),
                       median(transcription_chars),
                       quantile_cont(transcription_chars, 0.75),
                       quantile_cont(transcription_chars, 0.95),
                       max(transcription_chars)
                FROM '{OUT}'"""
        )[0],
    ):
        print(f"  {label:>6}: {int(val):>6} chars")

    (compilations,) = q(
        f"SELECT count(*) FROM '{OUT}' WHERE transcription_chars > 400"
    )[0]
    pct = 100 * compilations / total if total else 0
    print(f"\n  clips over 400 chars (likely compilations): {compilations} ({pct:.1f}%)")
    print("  -> these need splitting or excluding; see PLAN.md issue C14")


if __name__ == "__main__":
    con = connect()
    if not OUT.exists():
        print(f"fetching metadata columns from HF parquet (audio not downloaded)...")
        build_index(con)
        print(f"wrote {OUT.relative_to(REPO)}")
    else:
        print(f"using cached {OUT.relative_to(REPO)} (delete it to refetch)")
    report(con)

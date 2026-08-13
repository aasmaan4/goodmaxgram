"""Transcode the scored driver clips into small web assets. Resolves D4 / issue #3.

D4 was "serve the demo audio, or waveform peaks only?" and it stayed open because the
source mp3s are licence-sensitive and the repo rule is "no raw audio in git". Both halves
of that are addressed here rather than waived:

  LICENCE. The dataset is CC BY 4.0, which permits redistribution WITH attribution. The
  attribution is already in the UI footer and the README — dataset by Michele Ciletti,
  transcriptions by Cohere Labs, source audio from Formula 1 broadcasts — and it must stay
  there for as long as these files are served. This is the one condition; meeting it is not
  optional.

  SIZE. These are not the raw clips. Only the 8 clips that actually carry driver speech are
  built, downmixed to mono at 16 kHz and 32 kbps — the rate the pipeline itself resamples to,
  so nothing audible to the model is discarded. 1.4 MB of source becomes roughly 200 KB, which
  is smaller than the waveform-peak arrays already committed in the fixtures.

Why serve audio at all: PRODUCT.md lists "let me hear it myself" as job #4, and it was the
one job the product could not do. It is also the only way to show that the speaker separation
is real — a listener hears the engineer, sees the engineer band light up, and the claim stops
being something the README asserts.

    python scripts/14_build_audio_assets.py

Requires ffmpeg on PATH. Writes frontend/public/audio/ and an index the client reads.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
CLIPS_DIR = REPO / "data" / "clips"
FIXTURES_DIR = REPO / "data" / "fixtures"
OUT_DIR = REPO / "frontend" / "public" / "audio"

# 16 kHz mono at 32 kbps. TARGET_SR in 07_extract_features.py is 16 kHz, so this preserves
# every band the SER model and Praat actually see. Speech at this rate is clearly
# intelligible, which is all the demo needs.
SAMPLE_RATE = 16_000
BITRATE = "32k"


def scored_clip_ids() -> list[str]:
    """Only clips with a committed fixture — i.e. the ones with driver speech.

    Deliberately not "every mp3 in data/clips": 24 of the 32 carry no scorable driver
    speech, so shipping them would quadruple the payload to serve audio the product never
    points at.
    """
    return sorted(
        path.name[len("clip__"):-len(".json")]
        for path in FIXTURES_DIR.glob("clip__*.json")
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="rebuild even if the file exists")
    args = ap.parse_args()

    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg not found on PATH — install it, or skip: the app degrades "
                         "to peaks-only and says so.")

    clip_ids = scored_clip_ids()
    if not clip_ids:
        raise SystemExit("no clip fixtures — run `make score` first")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    built, skipped, missing = [], 0, []
    total = 0

    for clip_id in clip_ids:
        source = CLIPS_DIR / f"{clip_id}.mp3"
        target = OUT_DIR / f"{clip_id}.mp3"
        if not source.exists():
            missing.append(clip_id)
            continue
        if target.exists() and not args.force:
            skipped += 1
            total += target.stat().st_size
            built.append(clip_id)
            continue
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(source),
             "-ac", "1", "-ar", str(SAMPLE_RATE), "-b:a", BITRATE, str(target)],
            check=True,
        )
        total += target.stat().st_size
        built.append(clip_id)

    # The client must never guess whether a file exists. It reads this index and falls back
    # to peaks-only for anything absent, which is the same degradation the app already has
    # when the backend is unreachable.
    (OUT_DIR / "index.json").write_text(
        json.dumps(
            {
                "clips": built,
                "format": f"mp3 mono {SAMPLE_RATE} Hz {BITRATE}",
                "licence": "CC BY 4.0 — MikCil/f1-team-radio, Michele Ciletti. "
                           "Transcriptions by Cohere Labs. Source audio from Formula 1 "
                           "broadcasts. Attribution must remain in the UI.",
            },
            indent=2,
        )
        + "\n"
    )

    print(f"built {len(built) - skipped}, reused {skipped}  ({total / 1e3:.0f} KB total)")
    print(f"-> {OUT_DIR.relative_to(REPO)}")
    if missing:
        print(f"\n{len(missing)} clip(s) had no local audio — run scripts/06_fetch_audio.py:")
        for clip_id in missing:
            print(f"  {clip_id}")
        sys.exit(1)


if __name__ == "__main__":
    main()

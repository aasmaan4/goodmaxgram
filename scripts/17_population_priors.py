"""What "normal" looks like across every driver, so a thin baseline cannot invent a z.

THE PROBLEM THIS SOLVES. Every z-score in this project is measured against the driver's own
leave-one-out baseline, which is the right question to ask. It has one failure mode, and it
is not subtle: when a handful of clips happen to land close together, the MAD collapses,
the scale approaches zero, and `z = (x - centre) / scale` explodes. C33 records the symptom
— a z of **-11.9** on a Verstappen clip — and diagnoses the cause as a bimodal channel, but
the arithmetic that turned a wrong centre into a number that large is this one.

A z of -11.9 is not a strong reading. It is a division by almost nothing, and shipping it
next to an honest z of 1.4 makes the honest one look trivial by comparison.

THE FIX. Measure what the spread of each feature actually is across the whole corpus, and
refuse to let any single driver's baseline claim to be more precise than a fraction of it.
The clamp is a floor on the SPREAD, never on the centre — the centre must stay personal,
because "loud for this driver" is the entire premise. Only the claim of precision is
capped.

Measured over 68 driver-attributable clips, every scored weekend:

    feature              median      MAD-sigma
    f0_mean            141.09         27.15
    f0_std              17.85         12.52
    rms_mean             0.0950        0.0336
    pause_ratio          0.5796        0.2427
    jitter               1.8232        0.6501
    shimmer             11.1667        2.7613
    hnr                  3.0610        1.8829

`articulation_rate` is absent, and that absence is honest: it is null at segment level by
construction (C24), so there is nothing to pool.

    python scripts/17_population_priors.py          # rewrite data/population_priors.json
    python scripts/17_population_priors.py --check  # fail if the committed file is stale
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import statistics

REPO = pathlib.Path(__file__).resolve().parent.parent
FEATURES_DIR = REPO / "data" / "features"
OUT = REPO / "data" / "population_priors.json"

# Same names as fusion.AROUSAL_WEIGHTS / STRAIN_WEIGHTS, mapped to where they live in the
# stored segment prosody. pause_ratio reads the timeline measure (C24).
FEATURES = ("f0_mean", "f0_std", "rms_mean", "pause_ratio", "articulation_rate",
            "jitter", "shimmer", "hnr")
SOURCE = {"pause_ratio": "pause_ratio_timeline"}

MAD_TO_SIGMA = 1.4826
MIN_SAMPLES = 8

_COPY_SUFFIX = re.compile(r" \d+$")


def collect() -> tuple[dict[str, list[float]], int]:
    values: dict[str, list[float]] = {f: [] for f in FEATURES}
    clips = 0
    for path in sorted(FEATURES_DIR.glob("segments__*.json")):
        if _COPY_SUFFIX.search(path.stem):
            continue
        for clip in json.loads(path.read_text())["clips"]:
            if not clip.get("has_driver_speech"):
                continue
            clips += 1
            prosody = clip.get("driver_prosody") or {}
            for feature in FEATURES:
                value = prosody.get(SOURCE.get(feature, feature))
                if value is not None:
                    values[feature].append(value)
    return values, clips


def build() -> dict:
    values, clips = collect()
    if not clips:
        raise SystemExit("no segments files — run scripts/09_segment_speakers.py first")

    features = {}
    for feature, pool in values.items():
        if len(pool) < MIN_SAMPLES:
            continue
        centre = statistics.median(pool)
        # Median + MAD, matching fusion.robust_centre_scale. A mean/std prior would be
        # dragged by exactly the outliers this file exists to contain.
        spread = statistics.median([abs(v - centre) for v in pool]) * MAD_TO_SIGMA
        features[feature] = {"centre": round(centre, 4), "spread": round(spread, 4),
                             "n": len(pool)}

    return {
        "n_clips": clips,
        "source": "driver-spliced prosody, every scored driver-weekend",
        "note": "A floor on SPREAD only. Centres stay per-driver — see backend/fusion.py.",
        "features": features,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if the committed priors differ from the corpus")
    args = ap.parse_args()

    payload = build()
    rendered = json.dumps(payload, indent=2) + "\n"

    if args.check:
        if not OUT.exists() or OUT.read_text() != rendered:
            raise SystemExit(f"{OUT.relative_to(REPO)} is stale — run this script")
        print(f"priors match the corpus ({payload['n_clips']} clips)")
        return

    OUT.write_text(rendered)
    print(f"{payload['n_clips']} driver clips\n")
    print(f"{'feature':<20} {'n':>4} {'centre':>12} {'spread':>12}")
    for feature, stat in payload["features"].items():
        print(f"{feature:<20} {stat['n']:>4} {stat['centre']:>12.4f} {stat['spread']:>12.4f}")
    missing = [f for f in FEATURES if f not in payload["features"]]
    if missing:
        print(f"\nno prior for {', '.join(missing)} — fewer than {MIN_SAMPLES} usable values. "
              f"Absent rather than guessed.")
    print(f"\nwritten to {OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()

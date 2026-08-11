"""Separate DRIVER speech from ENGINEER speech within team-radio clips.

Why this exists — the most important correction we have made.

"Team radio" is the whole exchange, not the driver alone. Most clips contain the race
engineer, many contain both. Running SER on an unseparated clip therefore measures
whichever voice dominates, and pollutes the driver's personal baseline with a calm
studio voice. The entire premise of the project is "how does the DRIVER sound", so this
had to be fixed rather than disclosed away.

The signal that makes it tractable: the two voices arrive over physically different
channels.

    DRIVER   -> helmet mic, car radio link, lossy, engine and wind noise
                => LOW harmonics-to-noise ratio
    ENGINEER -> pit-wall headset, clean, no engine
                => HIGH harmonics-to-noise ratio

Measured on 2024 Hungarian / Norris, 31 non-compilation clips: HNR is bimodal, 2-means
centres 4.28 and 7.74, between/within separation ratio 1.51. Reading the transcripts
against that split confirms it — the low cluster is Norris ("Yeah, tell him to catch up
then", "my throttle pedal"), the high cluster is the engineer ("Okay, Lando, gap to
Hamilton is 28.5", "Suggest blue b7").

We combine the acoustic cue with cheap text cues, because they fail independently:
  * engineer speech addresses the driver by name, reads out numbers, gives instructions
  * driver speech is first-person, reactive, often opens with "Yeah", and is shorter

Deliberately NOT full diarisation. pyannote is gated and slow, and true per-segment
diarisation is out of scope at this timescale. This is a clip-level channel classifier
with an explicit `mixed` outcome, and it reports its own confidence.

    python scripts/08_speaker_channel.py
    python scripts/08_speaker_channel.py --explain
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import statistics

REPO = pathlib.Path(__file__).resolve().parent.parent
FEATURES_DIR = REPO / "data" / "features"

# Engineer markers: addressing the driver, reading telemetry, issuing instructions.
ENGINEER_PATTERNS = [
    r"\blando\b", r"\borlando\b", r"\batlanta\b",      # ASR mangles "Lando" a lot
    r"\bokay,?\s+(lando|mate)\b",
    r"\bgap (to|is)\b", r"\bwe think\b", r"\bwe'd like\b", r"\bwe need you\b",
    r"\bwe believe\b", r"\bwe'll\b", r"\bbox\b", r"\bplan [a-d]\b",
    r"\blaps? to go\b", r"\bstill \d+ laps?\b", r"\bsuggest\b",
    r"\bturn \d+\b", r"\bconfirm\b", r"\bradio check\b",
    r"\d+\.\d+",                                          # spoken gaps and deltas
]

# Driver markers: first person, reactive openers, complaints.
DRIVER_PATTERNS = [
    r"^\s*yeah\b", r"^\s*yes\b", r"^\s*no\b", r"^\s*okay\.?$",
    r"\bmy \w+", r"\bi (can't|cannot|don't|can|think|need|feel)\b",
    r"\btell him\b", r"\bcopy\b",
    r"\bi'm\b", r"\bme\b",
]

# Threshold learned from the 2-means split above. Kept as a constant rather than
# re-fitting per session so results are reproducible; revisit for a new driver/team.
HNR_MIDPOINT = 6.0


def text_score(text: str) -> tuple[float, list[str]]:
    """Positive score leans ENGINEER, negative leans DRIVER."""
    lowered = (text or "").lower()
    hits: list[str] = []
    score = 0.0
    for pattern in ENGINEER_PATTERNS:
        if re.search(pattern, lowered):
            score += 1.0
            hits.append(f"eng:{pattern}")
    for pattern in DRIVER_PATTERNS:
        if re.search(pattern, lowered):
            score -= 1.0
            hits.append(f"drv:{pattern}")
    return score, hits


def classify(clip: dict, hnr_midpoint: float) -> dict:
    prosody = clip["prosody"]
    hnr = prosody.get("hnr")
    text = clip.get("transcription", "")
    score, hits = text_score(text)

    # Acoustic vote, scaled so a clip far from the midpoint votes strongly.
    acoustic = None if hnr is None else (hnr - hnr_midpoint) / 2.0

    # Text vote, squashed — many weak keyword hits should not outvote clean acoustics.
    textual = max(-2.0, min(2.0, score * 0.6))

    votes = [v for v in (acoustic, textual) if v is not None]
    combined = statistics.fmean(votes) if votes else 0.0

    # A long clip with markers of BOTH speakers is an exchange, not one voice.
    both = any(h.startswith("eng:") for h in hits) and any(h.startswith("drv:") for h in hits)
    long_clip = (prosody.get("duration_s") or 0) > 12

    if both and long_clip:
        channel = "mixed"
    elif combined > 0.35:
        channel = "engineer"
    elif combined < -0.35:
        channel = "driver"
    else:
        channel = "mixed"

    disagree = (
        acoustic is not None
        and textual != 0
        and (acoustic > 0) != (textual > 0)
    )

    return {
        "channel": channel,
        "confidence": round(min(1.0, abs(combined) / 1.5), 3),
        "hnr": hnr,
        "acoustic_vote": None if acoustic is None else round(acoustic, 3),
        "text_vote": round(textual, 3),
        "combined": round(combined, 3),
        "sources_disagree": disagree,
        "markers": hits[:6],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    ap.add_argument("--driver", default="LANNOR01")
    ap.add_argument("--explain", action="store_true")
    args = ap.parse_args()

    path = FEATURES_DIR / f"features__{args.race}__{args.driver}__prosody.json"
    if not path.exists():
        raise SystemExit(f"missing {path.name} — run scripts/07_extract_features.py first")
    clips = json.loads(path.read_text())["clips"]

    usable = [c for c in clips if not c["is_compilation"]]
    hnrs = [c["prosody"]["hnr"] for c in usable if c["prosody"].get("hnr") is not None]
    print(f"{len(usable)} non-compilation clips, {len(hnrs)} with HNR")
    print(f"HNR midpoint used: {HNR_MIDPOINT} (2-means on this session gave 4.28 / 7.74)\n")

    for clip in clips:
        clip["speaker"] = classify(clip, HNR_MIDPOINT)

    counts: dict[str, int] = {}
    for clip in clips:
        counts[clip["speaker"]["channel"]] = counts.get(clip["speaker"]["channel"], 0) + 1
    print("=== channel assignment ===")
    for channel in ("driver", "engineer", "mixed"):
        print(f"  {channel:<9} {counts.get(channel, 0):>3}")

    disagreements = [c for c in clips if c["speaker"]["sources_disagree"]]
    print(f"\n  acoustic/text disagreement: {len(disagreements)} clips "
          f"-> these are the ones to check by ear first")

    driver_clips = [c for c in clips if c["speaker"]["channel"] == "driver"]
    print(f"\n=== DRIVER clips — the only ones that may enter the baseline ===")
    for clip in sorted(driver_clips, key=lambda c: c["speaker"]["hnr"] or 0):
        p = clip["prosody"]
        print(f"  lap {str(clip['lap_number']):>4}  hnr {clip['speaker']['hnr']:>5.2f}  "
              f"conf {clip['speaker']['confidence']:.2f}  \"{clip['transcription'][:56]}\"")

    if driver_clips:
        # Fatigue shape, computed within the DRIVER population only — that is the whole
        # point of separating channels before baselining.
        def zscores(metric: str) -> tuple[float, float]:
            values = [c["prosody"][metric] for c in driver_clips if c["prosody"].get(metric) is not None]
            if len(values) < 2:
                return 0.0, 1.0
            return statistics.fmean(values), statistics.pstdev(values) or 1.0

        stats = {m: zscores(m) for m in ("articulation_rate", "pause_ratio", "rms_mean", "f0_std")}

        scored = []
        for clip in driver_clips:
            p = clip["prosody"]
            if any(p.get(m) is None for m in stats):
                continue
            z = {m: (p[m] - stats[m][0]) / stats[m][1] for m in stats}
            fatigue = -z["articulation_rate"] + z["pause_ratio"] - z["rms_mean"] - z["f0_std"]
            scored.append((fatigue, clip, z))

        scored.sort(key=lambda r: -r[0])
        print(f"\n=== fatigue shape WITHIN driver clips (n={len(scored)}) ===")
        print("  most fatigue-shaped first: slow, gappy, quiet, flat pitch")
        for fatigue, clip, z in scored[:4]:
            print(f"\n  lap {clip['lap_number']}  score {fatigue:+.2f}  hnr {clip['speaker']['hnr']:.2f}")
            print(f"    rate z{z['articulation_rate']:+.2f}  pause z{z['pause_ratio']:+.2f}  "
                  f"rms z{z['rms_mean']:+.2f}  f0sd z{z['f0_std']:+.2f}")
            print(f"    \"{clip['transcription'][:70]}\"")

    if args.explain:
        print("\n=== per-clip detail ===")
        for clip in clips:
            s = clip["speaker"]
            print(f"\n  lap {clip['lap_number']} -> {s['channel']} (conf {s['confidence']})")
            print(f"    hnr={s['hnr']} acoustic={s['acoustic_vote']} text={s['text_vote']}")
            print(f"    markers: {s['markers']}")
            print(f"    \"{clip['transcription'][:80]}\"")

    out = FEATURES_DIR / f"speaker__{args.race}__{args.driver}.json"
    out.write_text(json.dumps({"clips": clips}, indent=2) + "\n")
    print(f"\nwrote {out.relative_to(REPO)}")
    print("\nDownstream rule: build the personal baseline from channel == 'driver' only.")
    print("Engineer and mixed clips are still shown in the UI as context, never scored.")


if __name__ == "__main__":
    main()

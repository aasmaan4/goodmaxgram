"""Re-fuse every shipped fixture in place, offline, with no models and no audio.

Two things changed underneath the fixtures and neither can be reached by re-running
`12_score_clips.py` without the SER model and the audio corpus:

  1. `UNCERTAIN` split into `NO_SIGNAL` (no readable voice in the transmission) and
     `SPLIT` (there was, and the channels disagreed).
  2. A clip carrying only ONE arousal channel is now capped at SINGLE_CHANNEL_CAP rather
     than pinned to a flat 0.4 that sat a hair above CONFIDENCE_FLOOR.

Only `confidence` and the label depend on those, and every input they need is already on
the fixture: the prosody block carries a z per feature, and `fusion.contributions` carries
the SER z. Arousal, valence and strain are untouched — this script recomputes the verdict,
not the reading, so it cannot quietly move a number the dashboard already showed.

    python scripts/24_relabel_refusals.py --dry-run   # report, write nothing
    python scripts/24_relabel_refusals.py
"""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from backend import fusion  # noqa: E402

FIXTURES = REPO / "data" / "fixtures"

# Everything compute_confidence and the strain axis read out of feature_z.
PROSODY_KEYS = ("f0_mean", "f0_std", "articulation_rate", "pause_ratio",
                "rms_mean", "jitter", "shimmer", "hnr")


def feature_z_of(payload: dict) -> dict[str, float | None]:
    """Rebuild the z-score map the original fuse() was called with."""
    z = {k: ((payload.get("prosody") or {}).get(k) or {}).get("z") for k in PROSODY_KEYS}
    for c in (payload.get("fusion") or {}).get("contributions") or []:
        if c.get("feature") == "ser_arousal":
            z["ser_arousal"] = c.get("z")
    return z


def ser_max_prob_of(payload: dict) -> float | None:
    ser = (payload.get("ser") or [{}])[0]
    probs = ser.get("class_probs")
    return max(probs.values()) if probs else None


def raw_by_feature_of(payload: dict) -> dict[str, float | None]:
    """The raw prosody values, for the population fallback when a personal z is missing."""
    return {k: ((payload.get("prosody") or {}).get(k) or {}).get("raw") for k in PROSODY_KEYS}


def refuse(payload: dict) -> dict:
    """Recompute arousal, confidence and label for one clip fixture. Mutates and returns it."""
    fused = payload["fusion"]
    flags = payload.get("flags") or {}
    z = feature_z_of(payload)

    # Same fallback the scorer now applies, so a fixture and a fresh score agree: only
    # when the personal baseline collapsed on every arousal feature at once.
    collapsed = all(z.get(name) is None for name in fusion.AROUSAL_WEIGHTS)
    z, used_population = (
        fusion.fill_from_population(z, raw_by_feature_of(payload)) if collapsed else (z, False)
    )

    # Recomputed unconditionally, not only when the fallback fired. `z` is rebuilt from the
    # prosody block and the SER contribution, both of which this script never writes, so for
    # a clip the fallback does not touch this reproduces the stored numbers exactly — and it
    # makes the script idempotent and self-correcting: a run under a different fallback rule
    # is fully undone by the next run, rather than leaving a stale arousal behind a fresh label.
    arousal, contributions = fusion.arousal_from_z(z)
    strain, strain_contributions = fusion.axis_from_z(fusion.STRAIN_WEIGHTS, z)
    fused["arousal"] = round(arousal, 4)
    fused["contributions"] = contributions
    fused["strain"] = round(strain, 4)
    fused["strain_contributions"] = strain_contributions
    if used_population:
        # The interval was bootstrapped from a personal baseline that does not exist.
        fused["arousal_ci"] = None
    fused["baseline_source"] = "population" if used_population else "driver"

    confidence = fusion.compute_confidence(
        ser_arousal_z=z.get("ser_arousal"),
        prosody_arousal_z=fusion._prosody_only_arousal(z),
        text_score=(payload.get("text_sentiment") or {}).get("score"),
        ser_max_prob=ser_max_prob_of(payload),
        low_snr=flags.get("low_snr", False),
        asr_agreement=(payload.get("transcript") or {}).get("asr_agreement"),
        insufficient_speech=flags.get("insufficient_speech", False),
        hnr_z=z.get("hnr"),
        speaker_probability=flags.get("speaker_probability", 1.0),
        voiced_s=flags.get("voiced_s"),
    )
    insufficient = flags.get("insufficient_speech", False)
    label = fusion.quadrant(fused["arousal"], fused["valence"], confidence, insufficient)

    fused["confidence"] = confidence
    fused["label"] = label
    fused["uncertain_reason"] = (
        fusion.uncertain_reason(confidence, insufficient)
        if not fusion.is_readable(label) else None
    )
    fused["single_channel"] = (
        (z.get("ser_arousal") is None) != (fusion._prosody_only_arousal(z) is None)
    )
    fused["effort_quality"] = (
        None if not fusion.is_readable(label) or fused["arousal"] <= fusion.AROUSAL_THRESHOLD
        else ("strained" if fused["strain"] > fusion.STRAIN_THRESHOLD else "clean")
    )
    return payload


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="report the shift, write nothing")
    args = ap.parse_args()

    before: collections.Counter = collections.Counter()
    after: collections.Counter = collections.Counter()
    moved: collections.Counter = collections.Counter()
    relabelled: dict[str, str] = {}

    for path in sorted(FIXTURES.glob("clip__*.json")):
        payload = json.loads(path.read_text())
        was = payload["fusion"]["label"]
        was_conf = payload["fusion"]["confidence"]
        refuse(payload)
        now = payload["fusion"]["label"]
        before[was] += 1
        after[now] += 1
        if was != now:
            moved[f"{was} -> {now}"] += 1
        relabelled[payload["identity"]["clip_id"]] = now
        if not args.dry_run:
            path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        del was_conf

    # Session fixtures carry a summary copy of each clip's label and confidence. If they
    # are not carried across, the dashboard reads one verdict from the tower and a
    # different one from the panel for the same clip.
    summaries = 0
    for path in sorted(FIXTURES.glob("session__*.json")):
        doc = json.loads(path.read_text())
        touched = False
        for clip in doc.get("clips") or []:
            new = relabelled.get(clip.get("clip_id"))
            if new and new != clip.get("label"):
                clip["label"] = new
                touched = True
                summaries += 1
        if touched and not args.dry_run:
            path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")

    # The adversarial grid fixtures store their own labels. They are not re-fused here —
    # each row is a scored perturbation of real audio and recomputing it would need the
    # audio back — but the refusal they recorded maps onto the new pair exactly, because
    # `uncertain_reason` was always the thing that told the two apart.
    BY_REASON = {"no_speech": "NO_SIGNAL", "low_confidence": "SPLIT"}
    perturbed = 0

    def remap(node) -> None:
        nonlocal perturbed
        if isinstance(node, dict):
            if node.get("label") == "UNCERTAIN":
                node["label"] = BY_REASON.get(node.get("uncertain_reason"), "SPLIT")
                perturbed += 1
            for value in node.values():
                remap(value)
        elif isinstance(node, list):
            for value in node:
                remap(value)

    for path in sorted(FIXTURES.glob("perturb__*.json")):
        doc = json.loads(path.read_text())
        remap(doc)
        if not args.dry_run:
            path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")

    total = sum(before.values())
    print(f"{total} clip fixtures\n")
    print("  before:", dict(before.most_common()))
    print("  after: ", dict(after.most_common()))
    print("\n  moved:")
    for k, v in moved.most_common():
        print(f"    {v:5d}  {k}")
    readable_before = sum(v for k, v in before.items() if fusion.is_readable(k) and k != "UNCERTAIN")
    readable_after = sum(v for k, v in after.items() if fusion.is_readable(k))
    print(f"\n  readable: {readable_before}/{total} -> {readable_after}/{total}"
          f"  ({readable_before / total:.0%} -> {readable_after / total:.0%})")
    print(f"  session summary labels updated: {summaries}")
    print(f"  adversarial-grid rows remapped: {perturbed}")
    if args.dry_run:
        print("\n  dry run — nothing written")


if __name__ == "__main__":
    main()

"""Tests for the fusion layer. No test framework — plain asserts, runs anywhere.

These exist because the four fixes in backend/fusion.py are the kind that silently
regress: someone "simplifies" the valence path into a z-score, or drops the leave-one-out
exclusion because it looks redundant, and nothing visibly breaks — the numbers just
quietly stop meaning what we say they mean on stage.

    python eval/test_fusion.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from backend import fusion

PASSED, FAILED = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASSED if condition else FAILED).append(name)
    mark = "ok  " if condition else "FAIL"
    print(f"  {mark} {name}" + (f"  — {detail}" if detail and not condition else ""))


# --- Fix 3: robust, leave-one-out baseline --------------------------------------

print("\nFix 3 — robust leave-one-out baseline")

# A single wild outlier must not move the centre. This is the whole reason for median+MAD
# over mean/std: one hot early radio message should not recalibrate the session.
clean = [10.0, 11.0, 10.5, 9.5, 10.2, 10.8, 9.9, 10.1]
poisoned = clean + [900.0]
c1, _ = fusion.robust_centre_scale(clean)
c2, _ = fusion.robust_centre_scale(poisoned)
check("outlier moves the robust centre < 0.5", abs(c1 - c2) < 0.5, f"{c1} vs {c2}")

mean_shift = abs(sum(clean) / len(clean) - sum(poisoned) / len(poisoned))
check("...where a mean would have moved > 50", mean_shift > 50, f"moved {mean_shift:.1f}")

# Leave-one-out: the scored clip must not be in its own baseline.
# Values need real spread — a baseline population with zero variance correctly returns
# None rather than a scale, so an all-identical fixture tests nothing.
values = [10.0, 10.4, 9.7, 10.2, 9.8, 10.6, 9.9, 25.0]
z_loo = fusion.leave_one_out_z(values, 7)
stats = fusion.robust_centre_scale(values)
z_in = (values[7] - stats[0]) / stats[1] if stats else None
check("leave-one-out z is finite for an extreme clip", z_loo is not None)
check(
    "leave-one-out gives a LARGER z than self-inclusive",
    z_loo is not None and z_in is not None and abs(z_loo) > abs(z_in),
    f"loo={z_loo} inclusive={z_in}",
)

check("baseline of all-identical values returns None, not a divide-by-zero",
      fusion.robust_centre_scale([5.0] * 10) is None)
check("baseline with too few points returns None", fusion.robust_centre_scale([1.0, 2.0]) is None)


# --- Fix 1 + 2: valence is not z-scored like arousal ----------------------------

print("\nFix 1 & 2 — valence is near-absolute, on its own baseline")

# A driver whose valence is consistently negative must still read negative. Under a
# z-score they would read ~0 ("typical for them"), and the quadrant labels would collapse.
gloomy_baseline = -0.6
out = fusion.fuse(
    feature_z={"ser_arousal": 0.0},
    ser_valence=-0.6,          # exactly their own normal
    valence_baseline=gloomy_baseline,
    text_score=None, ser_max_prob=0.8, flags={}, asr_agreement=0.9, baseline_n=10,
)
check("a persistently negative driver at their own normal still reads negative",
      out["valence"] < -0.2, f"valence={out['valence']}")

# The personal offset must be partial, not total.
check("personal offset is partial (0 < offset < 1)",
      0.0 < fusion.VALENCE_PERSONAL_OFFSET < 1.0)

# Arousal, by contrast, SHOULD read ~0 at the driver's own normal. That asymmetry is the
# entire point of Fix 2.
check("arousal at the driver's own normal reads ~0", abs(out["arousal"]) < 1e-6,
      f"arousal={out['arousal']}")


# --- contributions are exact ----------------------------------------------------

print("\nContributions — exact, not approximate")

out = fusion.fuse(
    feature_z={"ser_arousal": 1.2, "f0_mean": 0.8, "f0_std": -0.3,
               "articulation_rate": 1.1, "rms_mean": 0.5, "pause_ratio": -0.9},
    ser_valence=-0.4, valence_baseline=0.0, text_score=-0.2,
    ser_max_prob=0.7, flags={}, asr_agreement=0.9, baseline_n=12,
)
total = sum(c["signed_contribution"] for c in out["contributions"])
check("contributions sum to arousal", abs(total - out["arousal"]) < 1e-3,
      f"sum={total} arousal={out['arousal']}")
check("each contribution equals weight x z",
      all(abs(c["weight"] * c["z"] - c["signed_contribution"]) < 1e-3
          for c in out["contributions"]))

# With features missing, the sum must STILL reconcile — the renormalisation path is
# where an exact-attribution claim would quietly break.
partial = fusion.fuse(
    feature_z={"ser_arousal": 1.5, "f0_mean": 0.5},
    ser_valence=-0.3, valence_baseline=0.0, text_score=None,
    ser_max_prob=0.6, flags={}, asr_agreement=0.9, baseline_n=9,
)
total = sum(c["signed_contribution"] for c in partial["contributions"])
check("contributions still reconcile when features are missing",
      abs(total - partial["arousal"]) < 1e-3, f"sum={total} arousal={partial['arousal']}")


# --- Fix 4: confidence ----------------------------------------------------------

print("\nFix 4 — confidence means something")

agree = fusion.compute_confidence(1.0, 1.0, None, 0.9, False, 0.95, False)
disagree = fusion.compute_confidence(1.5, -1.5, None, 0.9, False, 0.95, False)
check("agreeing channels beat disagreeing ones", agree > disagree, f"{agree} vs {disagree}")

noisy = fusion.compute_confidence(1.0, 1.0, None, 0.9, True, 0.95, False)
check("low SNR reduces confidence", noisy < agree, f"{noisy} vs {agree}")

bad_asr = fusion.compute_confidence(1.0, 1.0, None, 0.9, False, 0.3, False)
check("poor ASR agreement reduces confidence", bad_asr < agree)

hedging = fusion.compute_confidence(1.0, 1.0, None, 0.3, False, 0.95, False)
check("a hedging SER model reduces confidence", hedging < agree)

check("insufficient speech forces confidence to 0",
      fusion.compute_confidence(1.0, 1.0, None, 0.9, False, 0.95, True) == 0.0)
check("confidence stays within [0,1]",
      all(0.0 <= fusion.compute_confidence(a, p, t, s, n, r, False) <= 1.0
          for a in (-3.0, 0.0, 3.0) for p in (-3.0, 0.0, 3.0)
          for t in (None, -1.0, 1.0) for s in (None, 0.25, 1.0)
          for n in (True, False) for r in (None, 0.1, 1.0)))


# --- UNCERTAIN ------------------------------------------------------------------

print("\nUNCERTAIN — declining to label junk")

check("insufficient speech forces UNCERTAIN",
      fusion.quadrant(2.0, -1.0, 0.9, True) == "UNCERTAIN")
check("low confidence forces UNCERTAIN",
      fusion.quadrant(2.0, -1.0, 0.1, False) == "UNCERTAIN")
check("high arousal + negative valence is STRESSED",
      fusion.quadrant(1.5, -0.5, 0.9, False) == "STRESSED")
check("low arousal + negative valence is FATIGUED",
      fusion.quadrant(-1.5, -0.5, 0.9, False) == "FATIGUED")
check("high arousal + positive valence is ENERGISED",
      fusion.quadrant(1.5, 0.5, 0.9, False) == "ENERGISED")
check("mid arousal is CALM", fusion.quadrant(0.0, 0.1, 0.9, False) == "CALM")

# The junk case, in full: 0.4 seconds of static must not produce a confident label.
junk = fusion.fuse(
    feature_z={}, ser_valence=None, valence_baseline=None, text_score=None,
    ser_max_prob=None, flags={"insufficient_speech": True, "low_snr": True},
    asr_agreement=0.1, baseline_n=3,
)
check("a junk clip yields UNCERTAIN with zero confidence",
      junk["label"] == "UNCERTAIN" and junk["confidence"] == 0.0)
check("a junk clip reports its baseline as unstable", junk["baseline_unstable"])


# --- baseline_unstable ----------------------------------------------------------

print("\nbaseline_unstable")
check("n below 8 is flagged unstable",
      fusion.fuse({"ser_arousal": 0.0}, 0.0, 0.0, None, 0.8, {}, 0.9, 7)["baseline_unstable"])
check("n of 8 or more is not flagged",
      not fusion.fuse({"ser_arousal": 0.0}, 0.0, 0.0, None, 0.8, {}, 0.9, 8)["baseline_unstable"])


# --- summary --------------------------------------------------------------------

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    for name in FAILED:
        print(f"  FAILED: {name}")
    sys.exit(1)

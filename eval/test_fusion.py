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


# --- the two refusals -----------------------------------------------------------

print("\nNO_SIGNAL / SPLIT — declining to label junk, and saying which kind")

check("insufficient speech forces NO_SIGNAL",
      fusion.quadrant(2.0, -1.0, 0.9, True) == "NO_SIGNAL")
check("low confidence forces SPLIT",
      fusion.quadrant(2.0, -1.0, 0.1, False) == "SPLIT")
check("the two refusals are distinct labels",
      fusion.quadrant(2.0, -1.0, 0.1, True) != fusion.quadrant(2.0, -1.0, 0.1, False))
check("neither refusal counts as readable",
      not fusion.is_readable("NO_SIGNAL") and not fusion.is_readable("SPLIT"))
check("every real quadrant counts as readable",
      all(fusion.is_readable(q) for q in ("CALM", "STRESSED", "FATIGUED", "ENERGISED")))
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
check("a junk clip yields NO_SIGNAL with zero confidence",
      junk["label"] == "NO_SIGNAL" and junk["confidence"] == 0.0)
check("a junk clip reports its baseline as unstable", junk["baseline_unstable"])


# --- baseline_unstable ----------------------------------------------------------

print("\nbaseline_unstable")
check("n below 8 is flagged unstable",
      fusion.fuse({"ser_arousal": 0.0}, 0.0, 0.0, None, 0.8, {}, 0.9, 7)["baseline_unstable"])
check("n of 8 or more is not flagged",
      not fusion.fuse({"ser_arousal": 0.0}, 0.0, 0.0, None, 0.8, {}, 0.9, 8)["baseline_unstable"])


# --- C35: the strain axis -------------------------------------------------------

print("\nC35 — strain axis")

# The property that makes a contribution panel honest: the axis IS the sum of its parts,
# for strain exactly as for arousal. Checked on a partial feature set, because that is
# where a renormalisation bug hides.
strained = fusion.fuse(
    feature_z={"ser_arousal": 1.5, "f0_mean": 1.2, "jitter": 2.0, "shimmer": 1.8, "hnr": -1.5},
    ser_valence=-0.4, valence_baseline=0.0, text_score=None, ser_max_prob=0.8,
    flags={}, asr_agreement=0.9, baseline_n=10,
)
check("strain reconciles with its contributions",
      abs(sum(c["signed_contribution"] for c in strained["strain_contributions"])
          - strained["strain"]) < 1e-9,
      f"strain={strained['strain']}")
check("rising jitter/shimmer and falling HNR read as strain", strained["strain"] > 0)

# hnr carries the only negative weight on this axis. A voice that becomes MORE periodic
# has to move strain down, or the sign is wrong and every fatigue reading is inverted.
clean_voice = fusion.fuse(
    feature_z={"ser_arousal": 1.5, "f0_mean": 1.2, "jitter": -1.5, "shimmer": -1.2, "hnr": 2.0},
    ser_valence=-0.4, valence_baseline=0.0, text_score=None, ser_max_prob=0.8,
    flags={}, asr_agreement=0.9, baseline_n=10,
)
check("a cleaner voice reads as less strain", clean_voice["strain"] < strained["strain"])

# The whole reason the axis exists: two clips with the SAME arousal and valence, separated
# only by voice quality. Valence cannot express this, so if effort_quality does not split
# them the axis is decorative.
check("same arousal, different effort quality",
      strained["effort_quality"] == "strained" and clean_voice["effort_quality"] == "clean",
      f"{strained['effort_quality']} vs {clean_voice['effort_quality']}")

# Strain is reported beside the quadrant, never folded into it. If this starts failing,
# someone has wired strain into `quadrant()` and every fixture's label has moved.
check("strain does not change the quadrant label",
      strained["label"] == clean_voice["label"], f"{strained['label']} vs {clean_voice['label']}")

# At rest, "clean" and "strained" both just mean resting, so the word is withheld.
resting = fusion.fuse(
    feature_z={"ser_arousal": 0.0, "jitter": 2.0}, ser_valence=0.0, valence_baseline=0.0,
    text_score=None, ser_max_prob=0.8, flags={}, asr_agreement=0.9, baseline_n=10,
)
check("effort_quality is withheld below the arousal threshold",
      resting["effort_quality"] is None)

# A clip with no voice-quality features must not read as strain 0 "measured". It reads 0
# because nothing reached it — and the empty contribution list is what says so.
bare = fusion.fuse(
    feature_z={"ser_arousal": 1.5}, ser_valence=0.0, valence_baseline=0.0, text_score=None,
    ser_max_prob=0.8, flags={}, asr_agreement=0.9, baseline_n=10,
)
check("no strain features means no strain contributions", bare["strain_contributions"] == [])


# --- A2: the population spread floor ---------------------------------------------

print("\nA2 — population spread floor")

# Eight clips within 0.4 Hz of each other. The MAD collapses, and without a floor the ninth
# clip 30 Hz away scores an absurd z. This is the arithmetic behind the z of -11.9 in C33.
tight = [141.0, 141.1, 141.2, 141.0, 141.3, 141.1, 141.2, 141.0, 171.0]
clamped = fusion.leave_one_out_z(tight, 8, "f0_mean")
unclamped = fusion.leave_one_out_z(tight, 8)
check("a collapsed baseline no longer manufactures a huge z",
      abs(clamped) < 10 < abs(unclamped),
      f"clamped {clamped:.2f}, unclamped {unclamped:.2f}")

# The floor may only ever widen a scale, so it may only ever pull a z toward zero. If it
# could push one outward it would be manufacturing readings rather than refusing to.
check("the floor can only shrink |z|, never grow it", abs(clamped) <= abs(unclamped))

# A healthy baseline must be left alone — the whole point is that the centre stays personal
# and a well-estimated spread is already trustworthy.
wide = [110.0, 125.0, 141.0, 155.0, 170.0, 133.0, 148.0, 160.0, 190.0]
check("a healthy baseline is untouched by the floor",
      fusion.leave_one_out_z(wide, 8, "f0_mean") == fusion.leave_one_out_z(wide, 8))

# An unknown feature name has no prior, so it must behave exactly as before.
check("an unknown feature falls through unclamped",
      fusion.leave_one_out_z(tight, 8, "not_a_feature") == unclamped)


# --- B5: recording-condition mismatch -------------------------------------------

print("\nB5 — HNR mismatch")

near = fusion.fuse(
    feature_z={"ser_arousal": 1.0, "f0_mean": 1.0, "jitter": 0.5, "hnr": 0.5},
    ser_valence=-0.2, valence_baseline=0.0, text_score=None, ser_max_prob=0.8,
    flags={}, asr_agreement=0.9, baseline_n=10,
)
far = fusion.fuse(
    feature_z={"ser_arousal": 1.0, "f0_mean": 1.0, "jitter": 0.5, "hnr": -3.5},
    ser_valence=-0.2, valence_baseline=0.0, text_score=None, ser_max_prob=0.8,
    flags={}, asr_agreement=0.9, baseline_n=10,
)
check("a large HNR deviation is flagged",
      far["channel_mismatch"] and not near["channel_mismatch"])
check("a large HNR deviation reduces confidence",
      far["confidence"] < near["confidence"],
      f"{far['confidence']} vs {near['confidence']}")
check("a clip with no HNR is not flagged",
      not fusion.fuse({"ser_arousal": 1.0}, 0.0, 0.0, None, 0.8, {}, 0.9, 10)["channel_mismatch"])


# --- the refusal reason ---------------------------------------------------------

print("\nrefusal reasons")

no_speech = fusion.fuse(
    feature_z={}, ser_valence=None, valence_baseline=None, text_score=None, ser_max_prob=None,
    flags={"insufficient_speech": True}, asr_agreement=None, baseline_n=10,
)
check("no speech refuses with reason no_speech", no_speech["uncertain_reason"] == "no_speech")

# Disagreeing channels plus bad audio: readable, but not trustworthy. A different answer
# from the one above, and the adversarial suite scores them differently.
hedged = fusion.fuse(
    feature_z={"ser_arousal": 2.0, "f0_mean": -2.0}, ser_valence=0.0, valence_baseline=0.0,
    text_score=None, ser_max_prob=0.3, flags={"low_snr": True}, asr_agreement=0.2,
    baseline_n=10,
)
check("a hedged reading refuses with reason low_confidence",
      hedged["label"] == "SPLIT" and hedged["uncertain_reason"] == "low_confidence",
      f"{hedged['label']}/{hedged['uncertain_reason']} conf={hedged['confidence']}")
check("a clip that got a real label carries no reason",
      strained["uncertain_reason"] is None)


# --- single channel -------------------------------------------------------------
#
# The regression this guards: the old flat 0.4 for "one channel missing" sat 0.05 above
# CONFIDENCE_FLOOR, so any one further penalty silently refused a clip whose surviving
# channel read perfectly well. That was the single largest cause of refusal in the corpus.

print("\nsingle channel — capped, not refused")

one_channel = fusion.fuse(
    feature_z={"f0_mean": 1.2, "f0_std": 0.8, "rms_mean": 0.5}, ser_valence=0.2,
    valence_baseline=0.0, text_score=None, ser_max_prob=None,
    flags={"low_snr": True, "voiced_s": 2.0},
    asr_agreement=1.0, baseline_n=10,
)
# The contract the cap is chosen for: one channel survives ONE ordinary penalty and no
# more. 0.55 says "one channel is worth about as much as two channels a sigma apart" —
# below that pair's best case, above the floor with room for a single doubt. A
# single-channel clip that is ALSO noisy AND from a suspect speaker still refuses, which
# is correct; the old flat 0.4 could not survive even the first penalty, and that is what
# made this the largest single cause of refusal in the corpus.
check("one channel plus one penalty still gets a real label",
      fusion.is_readable(one_channel["label"]), one_channel)
check("a single-channel clip says so on the payload",
      one_channel["single_channel"] is True)
check("a single-channel reading cannot outscore the cap",
      one_channel["confidence"] <= fusion.SINGLE_CHANNEL_CAP, one_channel["confidence"])

both_channels = fusion.fuse(
    feature_z={"ser_arousal": 1.0, "f0_mean": 1.0, "f0_std": 1.0, "rms_mean": 1.0},
    ser_valence=0.2, valence_baseline=0.0, text_score=None, ser_max_prob=None,
    flags={}, asr_agreement=1.0, baseline_n=10,
)
check("two agreeing channels are not marked single_channel",
      both_channels["single_channel"] is False)
check("two agreeing channels outscore a single channel",
      both_channels["confidence"] > fusion.SINGLE_CHANNEL_CAP, both_channels["confidence"])

no_channel = fusion.fuse(
    feature_z={}, ser_valence=None, valence_baseline=None, text_score=None,
    ser_max_prob=None, flags={}, asr_agreement=1.0, baseline_n=10,
)
check("no channel at all is a refusal, not a confident CALM",
      not fusion.is_readable(no_channel["label"]) and no_channel["confidence"] == 0.0,
      no_channel)


# --- population fallback --------------------------------------------------------
#
# The regression this guards is the worst one in the corpus: 146 clips were labelled CALM
# with no arousal evidence at all. A driver-session too thin for a baseline produced z=None
# on every feature, arousal fell out of the weighted sum as exactly 0.0, and 0.0 sits inside
# the CALM box. Silence read as calm.

print("\npopulation fallback — no baseline is not the same as average")

no_baseline = {"f0_mean": None, "f0_std": None, "rms_mean": None, "pause_ratio": None}
raws = {"f0_mean": 200.0, "f0_std": 40.0, "rms_mean": 0.18, "pause_ratio": 0.2}

before = fusion.fuse(
    feature_z=dict(no_baseline), ser_valence=0.3, valence_baseline=0.0, text_score=None,
    ser_max_prob=None, flags={}, asr_agreement=1.0, baseline_n=2,
)
check("with no baseline and no raws, arousal is 0.0 and the clip is NOT called CALM",
      before["arousal"] == 0.0 and not fusion.is_readable(before["label"]), before)

after = fusion.fuse(
    feature_z=dict(no_baseline), ser_valence=0.3, valence_baseline=0.0, text_score=None,
    ser_max_prob=None, flags={}, asr_agreement=1.0, baseline_n=2, raw_by_feature=raws,
)
check("the population fallback produces a real arousal instead of 0.0",
      after["arousal"] != 0.0, after["arousal"])
check("a clip read against the field says so",
      after["baseline_source"] == "population", after["baseline_source"])
check("a loud, fast clip read against the field is not CALM",
      after["label"] != "CALM", after["label"])

personal = fusion.fuse(
    feature_z={"ser_arousal": 1.0, "f0_mean": 1.0, "f0_std": 1.0, "rms_mean": 1.0},
    ser_valence=0.3, valence_baseline=0.0, text_score=None, ser_max_prob=None,
    flags={}, asr_agreement=1.0, baseline_n=10, raw_by_feature=raws,
)
check("a driver with a real baseline is never overwritten by the field",
      personal["baseline_source"] == "driver", personal["baseline_source"])
check("ser_arousal is never invented from the population",
      fusion.population_z("ser_arousal", 0.5) is None)


# --- summary --------------------------------------------------------------------

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    for name in FAILED:
        print(f"  FAILED: {name}")
    sys.exit(1)

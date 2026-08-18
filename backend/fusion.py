"""Fusion layer — prosody + SER + text sentiment into arousal x valence. Issue #7.

This is the core of the project, and the source guide's pseudocode for it had four real
defects. All four are fixed here, and each fix is marked so the reasoning survives.

    Fix 1  separate baseline per axis, not one shared mean/std object
    Fix 2  do NOT z-score valence the way arousal is z-scored
    Fix 3  robust, leave-one-out baseline (median + MAD, deciles trimmed)
    Fix 4  a confidence formula that means something

The layer is deliberately LINEAR. Not because linear fits best, but because a linear
combination makes each feature's contribution exactly `weight x z` — an exact attribution,
not an approximation like SHAP. That exactness is the honest answer to "why should I
trust this", and it is what the UI's contribution bars render.
"""

from __future__ import annotations

import math
import statistics

# --- weights -------------------------------------------------------------------
#
# Hand-tuned, not fitted. With a real labelled set these would be regressed; at n=30
# hand-tuning is the honest choice and must be described that way out loud. Weights sum
# to 1.0 so a contribution reads as a share of the total.
#
# Directions are from the prosody literature and are stated in docs/schema.md:
# stress raises pitch, pitch variability, rate and loudness; fatigue lowers rate and
# loudness and raises pauses. pause_ratio therefore carries a NEGATIVE weight on arousal.
AROUSAL_WEIGHTS = {
    "ser_arousal": 0.35,
    "f0_mean": 0.15,
    "f0_std": 0.15,
    "articulation_rate": 0.15,
    "rms_mean": 0.10,
    "pause_ratio": -0.10,
}

# --- strain, the second axis ----------------------------------------------------
#
# C35. jitter, shimmer and hnr have been extracted since Part 2 and reached nothing. They
# are the voice-quality measures — cycle-to-cycle instability in pitch and amplitude, and
# how much of the signal is periodic at all — and they carry the one thing arousal and
# valence between them cannot express: whether the effort is CLEAN.
#
# The distinction matters on a pit wall. A driver on a qualifying lap and a driver who is
# drowning both read high arousal. Valence separates them only if the drowning driver
# sounds unhappy, which is exactly the case where a professional does not. Voice quality
# degrades under physical load whether or not the driver complains, so it is an independent
# reading rather than a second opinion on the same one.
#
# Directions are from the voice-quality literature and are stated in docs/schema.md:
# jitter and shimmer RISE under strain, harmonics-to-noise FALLS (hence a negative weight),
# and pause structure lengthens with fatigue. Same convention as AROUSAL_WEIGHTS — |weights|
# sum to 1.0, so a contribution reads as a share of the total, and the axis is a sum rather
# than an approximation of one.
#
# pause_ratio appears on BOTH axes on purpose, with opposite signs. Gappy speech lowers
# arousal and raises strain, and those are two true statements about the same measurement.
STRAIN_WEIGHTS = {
    "jitter": 0.29,
    "shimmer": 0.26,
    "hnr": -0.29,
    "pause_ratio": 0.16,
}

# Above this, the effort in the voice is not clean. Same magnitude as AROUSAL_THRESHOLD
# and, like it, a prior rather than a fitted value until the hand-labelled set exists.
STRAIN_THRESHOLD = 0.5

# B5. Beyond this many sigma from a driver's own harmonics-to-noise, the strain axis is
# comparing RECORDING CONDITIONS rather than voices.
#
# Measured, not chosen: HNR spread inside a single driver's own clips runs to 14.4 dB
# (Verstappen) and 10.5 dB (Norris) across this corpus — broadcast radio is mixed per
# transmission and the noise floor moves with it. So a large HNR deviation has two
# explanations, a strained voice and a worse recording, and nothing in the audio
# distinguishes them. The honest response is not to drop the clip but to say the reading
# is less trustworthy. 2.5 sits at roughly the 90th percentile of |z| over the corpus
# (median 0.95, p90 2.37, p95 3.03), so it marks the tail rather than a tenth of the data.
HNR_MISMATCH_Z = 2.5

# Valence draws almost entirely on the dimensional SER model. Text sentiment is weighted
# low on purpose: race radio is short, profane, jargon-dense and ASR-corrupted, so it is
# the least trustworthy of the three channels.
VALENCE_SER_WEIGHT = 0.85
VALENCE_TEXT_WEIGHT = 0.15

# Fix 2. Valence gets at most a MILD personal offset — a fraction of the driver's own
# median, not a full z-score. At 1.0 this would become a z-score and destroy the
# semantics; at 0.0 it ignores that drivers differ in baseline affect. 0.35 splits it.
VALENCE_PERSONAL_OFFSET = 0.35

# Fix 3. Below this many clips the baseline is provisional and the payload says so.
MIN_BASELINE_N = 8

# Quadrant thresholds. Tuned on the hand-labelled set once it exists — until then these
# are priors, and eval/run_eval.py reports what they cost.
AROUSAL_THRESHOLD = 0.5
CONFIDENCE_FLOOR = 0.35

# One channel present, the other missing. There is no agreement to measure, so such a clip
# can never earn a high score — but a clean single reading is evidence, not noise, and the
# old flat 0.4 sat five points above CONFIDENCE_FLOOR: any one penalty below pushed it under
# and the clip was refused for a reason nobody could see. Capped and surfaced instead, via
# the `single_channel` key on the fused payload.
SINGLE_CHANNEL_CAP = 0.55

# Neither arousal channel survived. Nothing to read from, and nothing to disagree about.
NO_CHANNEL_CONFIDENCE = 0.0

# Above this much voiced driver speech, duration stops being a reason to doubt a reading.
# Below it, confidence tapers (see compute_confidence). This is the old hard veto in
# scripts/07_extract_features.py, converted from a refusal into a penalty; the refusal
# itself now sits at MIN_VOICED_S, low enough to admit a one-word radio call.
AMPLE_SPEECH_S = 1.5

# MAD -> sigma for a normal distribution. Makes a robust z comparable to an ordinary one.
MAD_TO_SIGMA = 1.4826

# audeering's dimensional model emits arousal / valence / dominance in [0, 1]. The model
# card names 0.5 as neutral, but CREMA-D measurement (eval/ser.md) shows the actual
# neutral-class median sits at 0.370 — and even the positive class (HAP) only reaches
# 0.445. The old value of 0.5 created a systematic positive bias: almost every clip read
# positive-valence, making FATIGUED and STRESSED harder to reach than they should be.
#
# Calibrated: CREMA-D neutral median = 0.370, negative-class average ≈ 0.358, positive
# (HAP) = 0.445. Using the neutral-class median as the zero point rather than the model
# card default, because that is what this model actually emits for speech carrying no
# intended emotion.
#
# Old value: SER_NEUTRAL = 0.5  (model card default, pre-calibration)
SER_NEUTRAL = 0.37


def ser_to_signed(value: float | None) -> float | None:
    """Map a [0,1] SER output onto [-1,1] with 0 at neutral.

    C25. This matters for VALENCE ONLY, and the reason is worth understanding rather than
    memorising: arousal is z-scored, and z-scoring is invariant to a linear shift, so the
    raw [0,1] scale washes out there harmlessly. Valence is deliberately NOT z-scored
    (Fix 2) — so an unmapped valence is compared against a threshold of 0 while sitting
    on a scale whose floor is 0. Every clip then reads positive, and FATIGUED and
    STRESSED, both of which require negative valence, become unreachable outcomes.

    The first run of the scorer did exactly that: 8 of 8 clips came back with positive
    valence and not one FATIGUED label, on a session that contains obvious complaints.
    """
    return None if value is None else 2.0 * (value - SER_NEUTRAL)


# --- Fix 3: robust, leave-one-out baseline --------------------------------------


# A2. Corpus-wide spread per feature, from `scripts/17_population_priors.py`. Loaded
# lazily and treated as optional: a missing file must not break scoring, it only removes
# the clamp below.
_PRIORS: dict[str, dict] | None = None


def population_priors() -> dict[str, dict]:
    global _PRIORS
    if _PRIORS is None:
        import json
        import pathlib

        path = pathlib.Path(__file__).resolve().parent.parent / "data" / "population_priors.json"
        try:
            _PRIORS = json.loads(path.read_text())["features"]
        except (OSError, KeyError, ValueError):
            _PRIORS = {}
    return _PRIORS


def population_z(feature: str, raw: float | None) -> float | None:
    """Z-score one raw feature against the corpus instead of against the driver.

    Used only when the driver has no personal baseline for that feature yet. A
    leave-one-out z needs other clips from the same driver-session to exist; when they do
    not, `leave_one_out_z` returns None for EVERY feature, arousal falls out of the
    weighted sum as a clean 0.0, and 0.0 sits inside the CALM box. That is how 146 clips
    in this corpus came to be labelled CALM on no arousal evidence at all - a confident
    wrong answer, which is the one failure this project is not allowed to have.

    Comparing to the field is weaker than comparing to the driver, and it is a different
    claim, so it is never silent: `baseline_source` on the payload says which was used and
    the panel changes its wording to match.

    `backend/app.py` already does this for live uploads, where a personal baseline can
    never exist. This is that path, shared rather than copied.
    """
    prior = population_priors().get(feature)
    if not prior or raw is None:
        return None
    spread = prior.get("spread")
    if not spread:
        return None
    return (raw - prior["centre"]) / spread


def fill_from_population(
    feature_z: dict[str, float | None],
    raw_by_feature: dict[str, float | None],
) -> tuple[dict[str, float | None], bool]:
    """Backfill missing personal z-scores from the population. Returns (z, used_fallback).

    Only fills what is actually missing, so a driver with a partial baseline keeps every
    personal z they earned. `ser_arousal` is deliberately never filled: the priors file
    carries no centre for it, and inventing one would be exactly the false precision the
    rest of this module exists to avoid. A clip rescued here therefore runs on prosody
    alone and is capped as `single_channel`.
    """
    filled = dict(feature_z)
    used = False
    for feature, value in feature_z.items():
        if value is not None:
            continue
        fallback = population_z(feature, raw_by_feature.get(feature))
        if fallback is not None:
            filled[feature] = fallback
            used = True
    return filled, used


# A2. A single driver's baseline may not claim to be more precise than this fraction of the
# corpus-wide spread.
#
# WHY A FLOOR ON SPREAD AND NOT ON CENTRE. The centre must stay personal — "loud for this
# driver" is the entire premise of the project, and pulling it toward a population mean
# would undo it. What a handful of clips genuinely cannot support is a claim of PRECISION:
# when several land close together the MAD collapses, the scale approaches zero, and
# `z = (x - centre) / scale` explodes. C33 records the symptom, a z of **-11.9**, and
# correctly blames a bimodal channel for the wrong centre — but the arithmetic that turned
# a wrong centre into a number that large is an unclamped scale.
#
# 0.5 is a judgement, not a measurement: half the corpus spread is the tightest a
# driver-weekend of 5–14 clips is allowed to assert. It only ever widens a scale, so it can
# only ever pull a z toward zero — it cannot manufacture a reading, only refuse to inflate
# one.
MIN_SPREAD_FRACTION = 0.5


def robust_centre_scale(values: list[float], feature: str | None = None) -> tuple[float, float] | None:
    """Median and MAD-derived scale, with the top and bottom decile trimmed.

    Why not mean/std over the first five clips, as the source guide had it: at n=5 the
    estimate is unstable, and if the driver's early radio happens to be hot, every later
    clip is measured against an inflated normal and the whole session reads as calm.

    Median + MAD is resistant to exactly that. The decile trim additionally drops the
    extremes that a 30-clip session cannot estimate reliably anyway.
    """
    usable = sorted(v for v in values if v is not None and math.isfinite(v))
    if len(usable) < 3:
        return None

    if len(usable) >= 10:
        cut = max(1, len(usable) // 10)
        usable = usable[cut:-cut]
    if len(usable) < 3:
        return None

    centre = statistics.median(usable)
    mad = statistics.median([abs(v - centre) for v in usable])
    scale = mad * MAD_TO_SIGMA

    if scale <= 1e-9:
        # MAD collapses when most values are identical. Fall back to stdev rather than
        # dividing by ~0 and emitting an absurd z.
        scale = statistics.pstdev(usable)
    if scale <= 1e-9:
        return None

    # A2. Widen — never narrow — against the corpus-wide spread for this feature.
    prior = population_priors().get(feature or "")
    if prior:
        scale = max(scale, prior["spread"] * MIN_SPREAD_FRACTION)

    return centre, scale


def leave_one_out_z(values: list[float | None], index: int,
                    feature: str | None = None) -> float | None:
    """Z-score of values[index] against the baseline of every OTHER clip.

    Fix 3, second half. If a clip contributes to the baseline it is measured against, it
    is partly explaining itself — the effect is largest exactly where it matters, on the
    extreme clips we most want to flag. A sharp judge will ask about this, and "we
    excluded it" is a much better answer than a shrug.
    """
    target = values[index]
    if target is None or not math.isfinite(target):
        return None
    others = [v for i, v in enumerate(values) if i != index]
    stats = robust_centre_scale(others, feature)
    if stats is None:
        return None
    centre, scale = stats
    return (target - centre) / scale


# --- Fix 4: confidence ----------------------------------------------------------


def compute_confidence(
    ser_arousal_z: float | None,
    prosody_arousal_z: float | None,
    text_score: float | None,
    ser_max_prob: float | None,
    low_snr: bool,
    asr_agreement: float | None,
    insufficient_speech: bool,
    hnr_z: float | None = None,
    speaker_probability: float = 1.0,
    voiced_s: float | None = None,
) -> float:
    """Agreement between the independent channels, penalised by known weaknesses.

    The source guide's formula referenced an undefined variable and did not mean
    anything. This one is deliberately simple enough to explain in a sentence: when the
    tone model and the prosody agree, we are more confident; when the audio is poor or
    the transcript is doubtful, we are less.
    """
    if insufficient_speech:
        return 0.0

    # Agreement between SER and prosody, the two channels that actually carry weight.
    # Both are z-scores on the same axis, so their gap is directly meaningful.
    if ser_arousal_z is not None and prosody_arousal_z is not None:
        gap = abs(ser_arousal_z - prosody_arousal_z)
        agreement = math.exp(-gap / 2.0)  # 1.0 when identical, ~0.6 one sigma apart
    elif ser_arousal_z is not None or prosody_arousal_z is not None:
        # One channel. Corroboration is unavailable, not failed — so this is capped well
        # below what two agreeing channels can reach, but it is not a refusal. The flat 0.4
        # this replaces sat 0.05 above CONFIDENCE_FLOOR, so a single further penalty (a
        # quiet channel, a short call) silently refused the clip while the surviving
        # channel read perfectly well. `single_channel` on the payload says which clips
        # these are, so the cap is visible rather than inferred from a number.
        agreement = SINGLE_CHANNEL_CAP
    else:
        # Neither channel. Nothing was read, so there is nothing to be confident about.
        return NO_CHANNEL_CONFIDENCE

    # Text is a weak third opinion — it can nudge confidence, never dominate it.
    if text_score is not None and prosody_arousal_z is not None:
        same_sign = (text_score < 0) == (prosody_arousal_z > 0)
        agreement = agreement * (1.05 if same_sign else 0.95)

    confidence = agreement
    if ser_max_prob is not None:
        # A categorical model hedging across four classes is telling us something.
        confidence *= 0.5 + 0.5 * ser_max_prob
    if low_snr:
        confidence *= 0.7
    if asr_agreement is not None and asr_agreement < 0.6:
        confidence *= 0.8
    # B5. A voice sitting far from its own harmonics-to-noise baseline is either strained
    # or badly recorded, and the audio cannot say which. Reduce, do not drop.
    if hnr_z is not None and abs(hnr_z) > HNR_MISMATCH_Z:
        confidence *= 0.85
        
    # Penalize confidence gracefully if the speaker is likely not the driver
    confidence *= speaker_probability

    # A short call is readable but thinner evidence, so it is read with less confidence
    # rather than refused. Below MIN_VOICED_S the clip never reaches here at all —
    # `insufficient_speech` still returns 0.0 above. This taper covers the range that used
    # to be vetoed wholesale: linear from AMPLE_SPEECH_S down, floored so that a clip which
    # every other channel agrees on is not driven to zero by duration alone.
    if voiced_s is not None and voiced_s < AMPLE_SPEECH_S:
        confidence *= max(0.5, voiced_s / AMPLE_SPEECH_S)

    return round(max(0.0, min(1.0, confidence)), 3)


# --- quadrant -------------------------------------------------------------------


# The two ways the pipeline declines to place a clip on the axes. They are separate labels
# because they are separate facts: NO_SIGNAL is a statement about the recording (there was
# no readable voice in it), SPLIT is a statement about the evidence (there was, and the
# channels did not agree). Collapsing both into one word made the recording problem look
# like an analysis failure, and made 44% of the corpus read as a shrug.
NO_SIGNAL = "NO_SIGNAL"
SPLIT = "SPLIT"
UNREADABLE = frozenset({NO_SIGNAL, SPLIT})


def is_readable(label: str | None) -> bool:
    """Did the clip get placed on the axes at all.

    Every caller that used to compare against the single "UNCERTAIN" string routes through
    here, so adding a third refusal path later cannot leave a correlation, an alert or a
    trend quietly treating it as a real reading.
    """
    return label is not None and label not in UNREADABLE


def uncertain_reason(confidence: float, insufficient_speech: bool) -> str | None:
    """Machine-readable reason behind a NO_SIGNAL or SPLIT label.

    Redundant with the label since the two refusals split apart, but kept because
    `docs/schema.md` documents it and the adversarial rows in `eval/perturbation.py` score
    the reason rather than the label.
    """
    if insufficient_speech:
        return "no_speech"
    if confidence < CONFIDENCE_FLOOR:
        return "low_confidence"
    return None


def quadrant(arousal: float, valence: float, confidence: float, insufficient_speech: bool) -> str:
    """Two axes into four readings, plus the two ways of declining to read.

    Declining is designed, not a failure — confidently labelling 0.4 seconds of static is
    the single easiest thing for a judge to break on stage. But the two refusals are
    reported apart, because "there was no voice here" and "the channels disagreed" are
    different findings and only the second is about the driver.
    """
    if insufficient_speech:
        return NO_SIGNAL
    if confidence < CONFIDENCE_FLOOR:
        return SPLIT
    if arousal < -AROUSAL_THRESHOLD and valence < 0:
        return "FATIGUED"
    if arousal > AROUSAL_THRESHOLD and valence < 0:
        return "STRESSED"
    if arousal > AROUSAL_THRESHOLD and valence >= 0:
        return "ENERGISED"
    return "CALM"


# --- arousal, extracted so the bootstrap can reuse it exactly --------------------


def axis_from_z(weights: dict[str, float],
                feature_z: dict[str, float | None]) -> tuple[float, list[dict]]:
    """The linear combination, and the contributions that make it up.

    Lifted out of `fuse()` so that `bootstrap_arousal_ci()` recomputes arousal through
    THIS function rather than through a second copy of the same arithmetic. An interval
    produced by a slightly different formula than the point estimate would be worse than
    no interval at all.

    Takes `weights` as an argument so arousal and strain go down exactly the same path,
    including the renormalisation below. Two axes computed by two near-identical functions
    is how one of them quietly stops renormalising.
    """
    contributions = []
    for feature, weight in weights.items():
        z = feature_z.get(feature)
        if z is None:
            continue
        contributions.append({
            "feature": feature,
            "weight": weight,
            "z": round(z, 4),
            "signed_contribution": round(weight * z, 4),
        })

    # The axis IS the sum. Not approximately — the schema validator checks this
    # reconciles, because a contribution panel that does not add up is a panel that lies.
    value = sum(c["signed_contribution"] for c in contributions)

    # Renormalise when features are missing, so a clip with half its features does not
    # look artificially calm. The weights are rescaled and the contributions rewritten
    # to match, preserving the exact-sum property.
    present = sum(abs(weights[c["feature"]]) for c in contributions)
    total = sum(abs(w) for w in weights.values())
    if contributions and present < total:
        scale = total / present
        for c in contributions:
            c["weight"] = round(c["weight"] * scale, 4)
            c["signed_contribution"] = round(c["weight"] * c["z"], 4)
        value = sum(c["signed_contribution"] for c in contributions)

    return value, contributions


def arousal_from_z(feature_z: dict[str, float | None]) -> tuple[float, list[dict]]:
    """The arousal axis. Kept as a named function because the bootstrap calls it."""
    return axis_from_z(AROUSAL_WEIGHTS, feature_z)


# Fixed so two runs of `make score` produce byte-identical fixtures. Same seed as the
# permutation test in correlate.py, for the same reason.
BOOTSTRAP_SEED = 20240721
BOOTSTRAP_DRAWS = 1000


def bootstrap_arousal_ci(
    populations: dict[str, list[float | None]],
    index: int,
    draws: int = BOOTSTRAP_DRAWS,
    seed: int = BOOTSTRAP_SEED,
) -> dict | None:
    """A 5th-95th percentile interval on this clip's arousal.

    WHAT IS BEING RESAMPLED, and why it is the baseline rather than the clip. The clip's
    own measurements are what they are: this driver's pitch on this call is not a sample
    of anything. The uncertainty lives in the BASELINE — "normal for this driver" is
    estimated from seven other clips, and with seven clips that estimate is loose.

    ONLY THE CENTRE IS RESAMPLED. The scale is held at its leave-one-out point estimate,
    and that is a deliberate restriction rather than an oversight. Resampling both was the
    first implementation and it produced intervals of width 13 to 41 on arousals of about
    1.7 — useless, and misleading rather than conservative. The cause is structural: at
    n=7, a resample drawn with replacement frequently lands on near-identical values, the
    MAD collapses toward zero, and z = (x - centre) / scale explodes. Those draws are not
    plausible baselines. They are the arithmetic of dividing by almost nothing, and they
    dominated the percentiles.

    So this interval answers a narrower question than the general one, and the narrower
    question is the answerable one: HOW MUCH DOES THIS READING MOVE IF THE DRIVER'S NORMAL
    SITS SOMEWHERE ELSE? It does not carry the additional uncertainty in the spread of
    that normal, so it is a floor on the true uncertainty, not the whole of it. The UI and
    the schema both say so; quoting it as a full confidence interval would overclaim in
    the one direction this project cannot afford.

    Returns None when the interval cannot be estimated at all, which renders as "—"
    rather than as a confident zero.
    """
    import random

    rng = random.Random(seed)
    others = {
        feature: [v for i, v in enumerate(values) if i != index and v is not None
                  and math.isfinite(v)]
        for feature, values in populations.items()
    }
    target = {feature: values[index] for feature, values in populations.items()}

    # The scale each feature is measured against, fixed for every draw.
    fixed = {}
    for feature, pool in others.items():
        stats = robust_centre_scale(pool)
        if stats is not None:
            fixed[feature] = stats[1]

    samples = []
    for _ in range(draws):
        feature_z = {}
        for feature, pool in others.items():
            value = target.get(feature)
            scale = fixed.get(feature)
            if value is None or not math.isfinite(value) or scale is None or len(pool) < 3:
                continue
            drawn = [pool[rng.randrange(len(pool))] for _ in range(len(pool))]
            centre = statistics.median(drawn)
            feature_z[feature] = (value - centre) / scale
        if not feature_z:
            continue
        samples.append(arousal_from_z(feature_z)[0])

    if len(samples) < draws // 10:
        return None
    samples.sort()
    low = samples[int(0.05 * (len(samples) - 1))]
    high = samples[int(0.95 * (len(samples) - 1))]
    return {"low": round(low, 4), "high": round(high, 4), "draws": len(samples)}


# --- the fusion itself ----------------------------------------------------------


def fuse(
    feature_z: dict[str, float | None],
    ser_valence: float | None,
    valence_baseline: float | None,
    text_score: float | None,
    ser_max_prob: float | None,
    flags: dict[str, bool],
    asr_agreement: float | None,
    baseline_n: int,
    raw_by_feature: dict[str, float | None] | None = None,
) -> dict:
    """Combine one clip's z-scored features into arousal, valence, label, confidence.

    `feature_z` holds leave-one-out z-scores keyed by the names in AROUSAL_WEIGHTS.
    `valence_baseline` is the driver's median SER valence — a SEPARATE baseline from the
    arousal ones (Fix 1), used only as a mild offset (Fix 2).
    """
    # Where a personal z is missing, fall back to the field before anything is computed
    # from it — otherwise the missing feature silently contributes 0.0, which is not
    # "average", it is "unmeasured", and the two must never look the same on the axes.
    #
    # Only when the personal baseline collapsed ENTIRELY. A driver missing one feature is
    # already handled correctly upstream: `axis_from_z` renormalises the weights over the
    # features that survived, so a missing pause_ratio costs precision, not correctness.
    # Backfilling that one feature from the field would mix two different comparisons into
    # one weighted sum and would mark 149 clips as field-scored when the driver's own
    # baseline in fact carried the reading. The fallback exists for the case where
    # renormalising has nothing left to renormalise over.
    baseline_source = "driver"
    collapsed = all(feature_z.get(name) is None for name in AROUSAL_WEIGHTS)
    if raw_by_feature and collapsed:
        feature_z, used_population = fill_from_population(feature_z, raw_by_feature)
        if used_population:
            baseline_source = "population"

    arousal, contributions = arousal_from_z(feature_z)
    strain, strain_contributions = axis_from_z(STRAIN_WEIGHTS, feature_z)

    # --- Fix 2: valence is near-absolute -----------------------------------------
    #
    # Arousal is relative — "activated compared to this driver's normal" is exactly the
    # right question. Valence is not. If valence were z-scored the same way, z=0 would
    # mean "typical for this driver" rather than "neutral", and the quadrant labels
    # would stop meaning anything: a persistently miserable driver would read neutral.
    # So valence keeps its own scale and takes only a partial personal offset.
    if ser_valence is None:
        valence = 0.0
    else:
        centred = ser_valence
        if valence_baseline is not None:
            centred = ser_valence - VALENCE_PERSONAL_OFFSET * valence_baseline
        valence = VALENCE_SER_WEIGHT * centred
        if text_score is not None:
            valence += VALENCE_TEXT_WEIGHT * text_score

    confidence = compute_confidence(
        ser_arousal_z=feature_z.get("ser_arousal"),
        prosody_arousal_z=_prosody_only_arousal(feature_z),
        text_score=text_score,
        ser_max_prob=ser_max_prob,
        low_snr=flags.get("low_snr", False),
        asr_agreement=asr_agreement,
        insufficient_speech=flags.get("insufficient_speech", False),
        hnr_z=feature_z.get("hnr"),
        speaker_probability=flags.get("speaker_probability", 1.0),
        voiced_s=flags.get("voiced_s"),
    )

    insufficient = flags.get("insufficient_speech", False)
    label = quadrant(arousal, valence, confidence, insufficient)

    # Which clips are running on one channel, so the cap in compute_confidence is visible
    # on the payload rather than being something you infer from a suspiciously round number.
    single_channel = (
        (feature_z.get("ser_arousal") is None) != (_prosody_only_arousal(feature_z) is None)
    )

    return {
        "arousal": round(arousal, 4),
        "valence": round(valence, 4),
        "label": label,
        "confidence": confidence,
        # Additive. None on every clip that got a real label; the UI renders it only when
        # the answer is a refusal, because "we don't know" is more useful with the because.
        "uncertain_reason": uncertain_reason(confidence, insufficient) if not is_readable(label) else None,
        "single_channel": single_channel,
        # "driver" = z-scored against this driver's own other clips, the claim the panel
        # makes by default. "population" = against the field, because no personal baseline
        # existed. The panel reads the two differently; it must never say "own baseline"
        # about a number that was not computed against one.
        "baseline_source": baseline_source,
        "contributions": contributions,
        # C35, additive. `label` is deliberately unchanged: strain is reported beside the
        # quadrant, not folded into it. Folding it in would need thresholds nobody has
        # validated, and the quadrant is what every fixture, test and screenshot already
        # means. `effort_quality` is the one derived word, and it is only meaningful when
        # arousal is high — at rest, clean and strained both just mean "resting".
        "strain": round(strain, 4),
        "strain_contributions": strain_contributions,
        # B5. Surfaced rather than folded silently into the confidence number, because
        # "this clip was recorded differently" is a different caveat from "the channels
        # disagreed" and an engineer should be able to tell them apart.
        "channel_mismatch": bool(
            feature_z.get("hnr") is not None and abs(feature_z["hnr"]) > HNR_MISMATCH_Z
        ),
        "effort_quality": (
            None if not is_readable(label) or arousal <= AROUSAL_THRESHOLD
            else ("strained" if strain > STRAIN_THRESHOLD else "clean")
        ),
        "baseline_n": baseline_n,
        "baseline_unstable": baseline_n < MIN_BASELINE_N,
    }


def _prosody_only_arousal(feature_z: dict[str, float | None]) -> float | None:
    """Arousal from prosody alone, with SER excluded.

    Needed by the confidence calculation: SER and prosody have to be compared as
    INDEPENDENT opinions, so the prosody side must not already contain the SER term.

    Returned as a weighted MEAN of z-scores rather than a weighted sum, so it lands on
    the same scale as `ser_arousal_z` and the two can be differenced directly.
    """
    weights = {k: w for k, w in AROUSAL_WEIGHTS.items() if k != "ser_arousal"}
    present = [(w, feature_z[k]) for k, w in weights.items() if feature_z.get(k) is not None]
    if not present:
        return None
    weight_total = sum(abs(w) for w, _ in present)
    if weight_total <= 1e-9:
        return None
    return sum(w * z for w, z in present) / weight_total

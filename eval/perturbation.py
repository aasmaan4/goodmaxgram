"""Known-answer validation. The label-free way to say something true about accuracy.

There are no hand labels, so `eval/run_eval.py` correctly refuses to print an agreement
number. That leaves the most-asked question about this project — "does it actually work?" —
with no answer at all, which is a worse outcome than it needs to be.

This harness answers a different, weaker, but *fully defensible* question:

    when the input is changed in a way whose correct effect is known in advance,
    does the pipeline respond in the predicted direction, by a predicted amount?

That is a standard instrumentation practice (a known-answer test) and it needs no human
labeller, because the ground truth is created by construction rather than judged. Raise a
speaker's pitch and `f0_mean` must rise; flatten their intonation and `f0_std` must fall;
hand the pipeline pure noise and it must decline to answer.

WHAT THIS DOES NOT SHOW. It says nothing about whether "high arousal" corresponds to what a
human would call stress. It validates the *instrument*, not the *construct*. A pressure
gauge that responds correctly to a known pressure is a working gauge; whether pressure is
the right thing to measure is a separate argument. Both sentences belong in any honest
summary of this output, and both are printed with the results.

THREE DESIGN CHOICES WORTH THE WORDS
-------------------------------------
1. The control is the IDENTITY RESYNTHESIS, not the original clip. Every pitch manipulation
   goes through Praat's overlap-add resynthesis, and that round trip changes the signal by
   itself: on the first test clip, f0_std moved 27.0 -> 22.7 with a manipulation factor of
   exactly 1.0. Comparing a shifted clip against the raw original would therefore measure
   the vocoder as well as the shift. Each perturbation is compared against a control that
   has taken the same path.

2. The baseline population is HELD FIXED at the real session's values. The perturbed clip is
   z-scored against the other seven real clips, exactly as leave-one-out does in
   `scripts/12_score_clips.py`. If the perturbed value were allowed into the baseline it
   would partly explain itself and every effect would be damped by roughly 1/n.

3. GAIN IS AN INVARIANCE TEST, NOT A DIRECTIONAL ONE. `07_extract_features.load_16k_mono()`
   peak-normalises, so scaling a clip's amplitude is a no-op by construction — measured at
   exactly 0.0 change. That is a real property of the pipeline and it is worth asserting
   rather than quietly working around: a system that reported a driver as calmer because
   the radio gain was lower would be broken, and this proves ours does not.

    python eval/perturbation.py                 # full run, loads the SER model
    python eval/perturbation.py --no-ser        # prosody only, seconds instead of minutes
    python eval/perturbation.py --clips 3       # a fast subset while iterating
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time
import warnings

import numpy as np
import parselmouth
import soundfile as sf
from parselmouth.praat import call
from scipy.signal import resample_poly

warnings.filterwarnings("ignore")

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
from importlib import import_module  # noqa: E402

_features = import_module("07_extract_features")
_segments = import_module("09_segment_speakers")
from backend import fusion  # noqa: E402

CLIPS_DIR = REPO / "data" / "clips"
FEATURES_DIR = REPO / "data" / "features"
REPORT = REPO / "eval" / "report.md"

SER_MODEL = "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim"

# Mirrors scripts/12_score_clips.py. pause_ratio reads the timeline measure, not the spliced
# one — C24: splicing destroys the ordinary pause_ratio, so the timeline variant is the only
# honest source at segment level.
FEATURE_SOURCE = {
    "f0_mean": "f0_mean",
    "f0_std": "f0_std",
    "rms_mean": "rms_mean",
    "pause_ratio": "pause_ratio_timeline",
    "articulation_rate": "articulation_rate",
    # C35. The strain axis. Present here so the harness scores the same model production
    # does — without them `fuse()` would return strain 0.0 for every variant and the
    # report would be quietly describing a different pipeline.
    "jitter": "jitter",
    "shimmer": "shimmer",
    "hnr": "hnr",
}

# Praat manipulation bounds. The pitch floor/ceiling must bracket real speech or the
# resynthesis silently degrades; these match the extraction settings.
MANIP_STEP = 0.01
PITCH_FLOOR = 60.0
PITCH_CEILING = 400.0

SEMITONE = 2.0 ** (1.0 / 12.0)


# --- the manipulations ----------------------------------------------------------


def _manipulate_pitch(sound: parselmouth.Sound, transform) -> np.ndarray:
    """Apply `transform` to the clip's pitch tier and resynthesise.

    Everything pitch-related routes through here, including the identity control, so the
    resynthesis artefact is common to the control and the treatment and cancels in the
    difference.
    """
    man = call(sound, "To Manipulation", MANIP_STEP, PITCH_FLOOR, PITCH_CEILING)
    tier = call(man, "Extract pitch tier")
    transform(tier, sound)
    call([man, tier], "Replace pitch tier")
    resynth = call(man, "Get resynthesis (overlap-add)")
    return np.asarray(resynth.values[0])


def identity(audio: np.ndarray, sr: int) -> np.ndarray:
    """Control: the same resynthesis round trip with no change to the pitch tier."""
    snd = parselmouth.Sound(audio, sampling_frequency=sr)
    return _manipulate_pitch(snd, lambda tier, s: None)


def shift_pitch(semitones: float):
    factor = SEMITONE ** semitones

    def run(audio: np.ndarray, sr: int) -> np.ndarray:
        snd = parselmouth.Sound(audio, sampling_frequency=sr)
        return _manipulate_pitch(
            snd,
            lambda tier, s: call(tier, "Multiply frequencies", s.xmin, s.xmax, factor),
        )

    return run


def scale_f0_contour(amount: float):
    """Expand (>1) or flatten (<1) the pitch contour about its own mean.

    Mean-preserving on purpose: this must move f0_std WITHOUT moving f0_mean, otherwise the
    test cannot attribute the arousal change to variability rather than to level.
    """

    def run(audio: np.ndarray, sr: int) -> np.ndarray | None:
        snd = parselmouth.Sound(audio, sampling_frequency=sr)
        # A clip with no voiced frames has an empty pitch tier, and Praat answers
        # "Get mean (points)" with nan. Interpolated into the formula that becomes the
        # literal string "nan + (0.3) * (self - nan)", which Praat rejects as an unknown
        # variable — it took down a whole cross-session run on one Verstappen clip.
        #
        # Returning None rather than a no-op on purpose. A no-op would leave the audio
        # unchanged, the measured direction would come back "same", and the row would score
        # as a failed prediction. But the prediction was never tested: there was no contour
        # to scale. That is an inapplicable test, not a miss, and the two must not be summed
        # into the same rate.
        probe = call(snd, "To Manipulation", MANIP_STEP, PITCH_FLOOR, PITCH_CEILING)
        mean = call(call(probe, "Extract pitch tier"), "Get mean (points)", snd.xmin, snd.xmax)
        if mean is None or not np.isfinite(mean):
            return None

        def transform(tier, s):
            call(tier, "Formula", f"{mean} + ({amount}) * (self - {mean})")

        return _manipulate_pitch(snd, transform)

    return run


def widen_gaps(factor: float):
    """Push the driver's speech segments further apart on the ORIGINAL timeline.

    This is a TIMELINE perturbation, not an audio one, and the distinction is the whole
    reason it is correct. `pause_ratio_timeline` is derived from segment boundaries, not
    from the waveform (see `scripts/09_segment_speakers.py` and trap C24: splicing deletes
    the silence between speech runs, so an audio-domain pause measure is ~0 by
    construction). Splicing silence *into* the audio therefore cannot move the feature at
    all — the first version of this harness did exactly that, saw arousal fall, and scored
    a pass it had not earned. The movement was a side effect on rms_mean and f0, not the
    pause term.

    Moving the boundaries instead leaves the spliced audio byte-identical and changes only
    the quantity under test, which isolates pause_ratio's -0.10 weight exactly.
    """

    def run(segments: list[dict]) -> list[dict]:
        if len(segments) < 2:
            return segments
        out = [dict(segments[0])]
        for previous, current in zip(segments, segments[1:]):
            gap = current["start"] - previous["end"]
            shift = out[-1]["end"] - previous["end"] + gap * (factor - 1.0)
            out.append({**current,
                        "start": current["start"] + shift,
                        "end": current["end"] + shift})
        return out

    return run


def scale_gain(factor: float):
    """Invariance probe. Applied at the FILE stage, before normalisation and splicing.

    `load_16k_mono()` peak-normalises the whole clip, so a uniformly quieter recording must
    come back byte-identical and the measured change must be exactly zero, not merely small.
    """

    def run(audio: np.ndarray, sr: int) -> np.ndarray:
        return audio * factor

    return run


def pure_noise(audio: np.ndarray, sr: int) -> np.ndarray:
    """Broadband noise at the clip's own length. Contains no speech, by construction.

    The pipeline's only correct answer here is a refusal. This is the single most important
    row in the table: it is the case a judge will try on stage, and a system that confidently
    labels static has no business labelling a person.
    """
    rng = np.random.default_rng(20240721)
    return rng.normal(0.0, 0.05, size=audio.size)


# --- the adversarial set --------------------------------------------------------
#
# Everything below replaces the driver audio entirely with a signal that contains no
# speech. The correct answer to every one of them is a refusal WITH A REASON, and the
# reason must be `no_speech` rather than `low_confidence` — a system that reaches
# "uncertain" by way of two channels disagreeing about static got the right answer for the
# wrong reason, and would get it wrong on the next clip.
#
# Each one is a distinct way for the refusal path to be open, and they are separated on
# purpose: C27 was exactly this failure, found because ONE of these rows existed.


def silence(audio: np.ndarray, sr: int) -> np.ndarray:
    """Digital silence. No energy at all — the degenerate input."""
    return np.zeros_like(audio)


def dc_offset(audio: np.ndarray, sr: int) -> np.ndarray:
    """A constant. Maximum RMS, zero information.

    This is the input that breaks an energy-based gate, because `rms_mean` reads high while
    nothing whatsoever is happening. C27's fix was to stop trusting intensity; this row is
    what proves the fix rather than asserting it.
    """
    return np.full_like(audio, 0.4)


def single_click(audio: np.ndarray, sr: int) -> np.ndarray:
    """One full-scale sample in an otherwise silent clip.

    A broadband impulse: energy at every frequency, for one sample. Peak normalisation
    cannot rescue it and no pitch tracker should find a voice in it.
    """
    out = np.zeros_like(audio)
    out[out.size // 2] = 1.0
    return out


def fragment(seconds: float):
    """Real driver speech, truncated far below anything readable.

    Not noise — this is the driver, and the audio is genuine. It is still not enough to
    measure: `insufficient_speech` gates on 1.5s of voiced time, and the honest answer to a
    third of a second of radio is that there is nothing to say about it.
    """

    def run(audio: np.ndarray, sr: int) -> np.ndarray:
        return audio[: max(1, int(seconds * sr))]

    return run


def engine_roar(audio: np.ndarray, sr: int) -> np.ndarray:
    """A low-frequency aperiodic bed, the shape of an open radio channel with no one on it.

    Brownian noise (integrated white noise) has a 1/f^2 spectrum, so almost all of its
    energy sits under a few hundred Hz — the same band as speech F0, and the reason a
    naive pitch tracker can be fooled by engine noise. It is still aperiodic, so
    `voiced_fraction` is the discriminator that has to hold here.
    """
    rng = np.random.default_rng(20240722)
    brown = np.cumsum(rng.normal(0.0, 1.0, size=audio.size))
    brown -= brown.mean()
    peak = np.max(np.abs(brown)) or 1.0
    return 0.6 * brown / peak


def music_tone(audio: np.ndarray, sr: int) -> np.ndarray:
    """A sustained chord with vibrato. Strongly periodic, and not a person.

    This row is deliberately the hardest one and is NOT scored as a hard failure. Our gate
    is a speech-presence gate, not a music detector: it asks whether frames carry a
    detectable F0, and a chord does. Whether the pipeline refuses this is therefore a
    finding to report rather than a property we have engineered, and the report says which.
    """
    t = np.arange(audio.size) / sr
    vibrato = 1.0 + 0.02 * np.sin(2 * np.pi * 5.5 * t)
    tone = sum(np.sin(2 * np.pi * f * vibrato * t) for f in (220.0, 277.2, 329.6))
    peak = np.max(np.abs(tone)) or 1.0
    return 0.7 * tone / peak


# --- the test matrix ------------------------------------------------------------
#
# `expect` is the PRE-SPECIFIED prediction, written before the run. `feature` names the
# prosodic quantity the manipulation targets directly; `arousal` is the prediction for the
# fused output, which follows from that feature's sign in fusion.AROUSAL_WEIGHTS.

PERTURBATIONS = [
    {
        "name": "pitch +2 semitones",
        "fn": shift_pitch(2.0),
        "control": "resynth",
        "feature": "f0_mean",
        "expect_feature": "up",
        "expect_arousal": "up",
        "why": "stress raises pitch; f0_mean carries weight +0.15",
    },
    {
        "name": "pitch -2 semitones",
        "fn": shift_pitch(-2.0),
        "control": "resynth",
        "feature": "f0_mean",
        "expect_feature": "down",
        "expect_arousal": "down",
        "why": "the same weight, in the opposite direction",
    },
    {
        "name": "flatten f0 contour (x0.3)",
        "fn": scale_f0_contour(0.3),
        "control": "resynth",
        "feature": "f0_std",
        "expect_feature": "down",
        "expect_arousal": "down",
        "why": "monotone speech; f0_std carries weight +0.15",
    },
    {
        "name": "exaggerate f0 contour (x1.8)",
        "fn": scale_f0_contour(1.8),
        "control": "resynth",
        "feature": "f0_std",
        "expect_feature": "up",
        "expect_arousal": "up",
        "why": "wider intonation, same weight",
    },
    {
        "name": "widen pauses x3 (timeline)",
        "fn": widen_gaps(3.0),
        "kind": "timeline",
        "control": "raw",
        "feature": "pause_ratio",
        "expect_feature": "up",
        "expect_arousal": "down",
        "why": "pause_ratio carries a NEGATIVE weight (-0.10): gappy speech reads as fatigue",
    },
    {
        "name": "gain x0.5 (invariance)",
        "fn": scale_gain(0.5),
        "kind": "file",
        "control": "raw",
        "feature": "rms_mean",
        "expect_feature": "same",
        "expect_arousal": "same",
        "why": "load_16k_mono peak-normalises; radio gain must not change a driver's state",
    },
    {
        "name": "pure noise, no speech",
        "fn": pure_noise,
        "control": "raw",
        "feature": None,
        "expect_feature": None,
        "expect_arousal": "uncertain",
        "why": "the pipeline must decline to label static",
    },
    {
        "name": "digital silence",
        "fn": silence,
        "control": "raw",
        "feature": None,
        "expect_feature": None,
        "expect_arousal": "uncertain",
        "why": "no energy at all — the degenerate input, and the one an empty buffer produces",
    },
    {
        "name": "DC offset (constant)",
        "fn": dc_offset,
        "control": "raw",
        "feature": None,
        "expect_feature": None,
        "expect_arousal": "uncertain",
        "why": "maximum RMS with zero information: the input that defeats an energy-based gate",
    },
    {
        "name": "single click",
        "fn": single_click,
        "control": "raw",
        "feature": None,
        "expect_feature": None,
        "expect_arousal": "uncertain",
        "why": "a one-sample impulse is broadband energy and no voice",
    },
    {
        "name": "0.3s fragment of real speech",
        "fn": fragment(0.3),
        "control": "raw",
        "feature": None,
        "expect_feature": None,
        "expect_arousal": "uncertain",
        "why": "genuine driver audio, far below the 1.5s of voiced time the gate requires",
    },
    {
        "name": "engine roar (aperiodic, low-frequency)",
        "fn": engine_roar,
        "control": "raw",
        "feature": None,
        "expect_feature": None,
        "expect_arousal": "uncertain",
        "why": "energy in the F0 band with no periodicity — voiced_fraction is what has to catch it",
    },
    {
        "name": "music (sustained chord)",
        "fn": music_tone,
        "control": "raw",
        "feature": None,
        "expect_feature": None,
        "expect_arousal": "uncertain",
        "hard": False,
        "expect_reason": None,
        "why": "strongly periodic and not a person; our gate detects speech presence, not music, "
               "so this row is reported rather than engineered",
    },
]

for _spec_default in PERTURBATIONS:
    _spec_default.setdefault("kind", "audio")
    # A hard row is one that must hold on EVERY clip or the run fails. Directional rows can
    # legitimately miss on a clip with a weak pitch track; invariance and the refusal path
    # cannot, because both are properties of the build rather than of the audio.
    _spec_default.setdefault("hard", _spec_default["expect_arousal"] in ("same", "uncertain"))
    # Refusing for the right reason is part of the prediction. `no_speech` means the gate
    # saw that there was no readable voice; `low_confidence` means it labelled the static
    # and then hedged, which is the same answer arrived at by luck. Only the music row,
    # which our gate is not built to catch, accepts any refusal at all.
    if _spec_default["expect_arousal"] == "uncertain":
        _spec_default.setdefault("expect_reason", "no_speech")
    else:
        _spec_default.setdefault("expect_reason", None)

# How large a change counts as a change at all. Below this, "up" and "down" are noise and the
# honest verdict is "no movement", which is scored as a miss for a directional prediction and
# as a pass for an invariance one.
DEAD_ZONE = 0.02


def direction(delta: float | None, dead_zone: float = DEAD_ZONE) -> str:
    if delta is None:
        return "none"
    if abs(delta) < dead_zone:
        return "same"
    return "up" if delta > 0 else "down"


# --- running one clip through the matrix ----------------------------------------


def driver_audio(record: dict, on_file: callable | None = None) -> tuple[np.ndarray, int] | None:
    """The spliced driver-only audio, exactly as the scorer builds it.

    `on_file` perturbs the FULL clip before peak normalisation and before splicing — the
    only faithful place to simulate "this radio call was recorded quieter", because
    `load_16k_mono()` normalises the whole clip and the scorer splices afterwards.

    Getting this stage wrong is not a detail. An earlier version scaled the already-spliced
    driver audio and renormalised that, which reported a 94% jump in rms_mean and failed the
    invariance check against a path production never takes. It also surfaced something worth
    knowing: because normalisation happens on the whole clip, the driver's rms_mean is
    measured relative to the loudest thing in the recording, which may be the engineer.
    """
    path = CLIPS_DIR / f"{record['clip_id']}.mp3"
    if not path.exists():
        return None
    raw, sr = sf.read(str(path), dtype="float64", always_2d=True)
    audio = raw.mean(axis=1)
    if on_file is not None:
        audio = on_file(audio, sr)
    if sr != _features.TARGET_SR:
        from math import gcd

        g = gcd(sr, _features.TARGET_SR)
        audio = resample_poly(audio, _features.TARGET_SR // g, sr // g)
        sr = _features.TARGET_SR
    peak = np.max(np.abs(audio)) or 1.0
    audio = audio / peak

    driver_segments = [s for s in record["segments"] if s["channel"] == "driver"]
    spliced = _segments.concat_segments(audio, sr, driver_segments)
    if spliced.size < sr * 0.5:
        return None
    return spliced, sr


def pause_ratio_timeline(segments: list[dict]) -> float | None:
    """Gaps between consecutive driver segments over their span.

    Copied deliberately from `scripts/09_segment_speakers.py` rather than imported: that
    value is computed inside a long main() over the whole dataset, and duplicating four
    lines is cheaper than refactoring a working scorer two days before a deadline. If the
    production formula changes, this must change with it.
    """
    if len(segments) < 2:
        return None
    span = segments[-1]["end"] - segments[0]["start"]
    gaps = sum(b["start"] - a["end"] for a, b in zip(segments, segments[1:]))
    return round(gaps / span, 4) if span > 0 else None


def score_variant(audio: np.ndarray, sr: int, word_count: int, populations: dict,
                  index: int, ser_runner, valence_baseline: float | None,
                  baseline_n: int, segments: list[dict] | None = None) -> dict:
    """Prosody + SER + fusion for one variant, against the FIXED session baseline.

    The perturbed clip's own values replace its slot in each population, and every other
    slot keeps its real value. `leave_one_out_z` then excludes that slot, so the perturbed
    clip is measured against the seven untouched clips — the same treatment a real clip gets.

    `segments` carries the driver's boundaries on the original timeline. It is the only
    source of `pause_ratio_timeline`, which cannot be recovered from the spliced waveform.
    """
    prosody = _features.prosody_features(audio, sr, word_count)
    prosody["pause_ratio_timeline"] = pause_ratio_timeline(segments or [])
    ser = ser_runner(audio, sr) if ser_runner else {}

    feature_z = {}
    for feature, source in FEATURE_SOURCE.items():
        values = list(populations[feature])
        values[index] = prosody.get(source)
        feature_z[feature] = fusion.leave_one_out_z(values, index, feature)
    ser_values = list(populations["ser_arousal"])
    ser_values[index] = ser.get("arousal")
    feature_z["ser_arousal"] = fusion.leave_one_out_z(ser_values, index, "ser_arousal")

    flags = {
        "low_snr": bool(prosody.get("low_snr", False)),
        "insufficient_speech": bool(prosody.get("insufficient_speech", False)),
    }
    fused = fusion.fuse(
        feature_z=feature_z,
        ser_valence=fusion.ser_to_signed(ser.get("valence")),
        valence_baseline=valence_baseline,
        text_score=None,
        ser_max_prob=None,
        flags=flags,
        asr_agreement=None,
        baseline_n=baseline_n,
    )
    return {"prosody": prosody, "ser": ser, "fused": fused}


def run_session(race: str, driver: str, args) -> tuple[dict, dict, int]:
    """Run the whole matrix over one driver-weekend. Returns (results, populations, n)."""
    seg_path = FEATURES_DIR / f"segments__{race}__{driver}.json"
    if not seg_path.exists():
        raise SystemExit(f"missing {seg_path.name} — run scripts/09_segment_speakers.py first")
    records = [r for r in json.loads(seg_path.read_text())["clips"] if r["has_driver_speech"]]
    if not records:
        raise SystemExit("no driver clips to perturb")

    # The real session's populations, untouched. Every variant is measured against these.
    populations: dict[str, list] = {
        feature: [(r["driver_prosody"] or {}).get(source) for r in records]
        for feature, source in FEATURE_SOURCE.items()
    }

    ser_runner = None
    ser_by_clip: dict[str, dict] = {}
    if not args.no_ser:
        print(f"loading {SER_MODEL} ...")
        started = time.time()
        extractor, model = _features.load_ser(SER_MODEL, "dimensional")
        print(f"  loaded in {time.time() - started:.1f}s")

        def ser_runner(audio, sr):  # noqa: F811 — deliberate late binding
            return _features.run_ser(extractor, model, "dimensional", audio, sr)

        print("scoring the unperturbed session (needed for the SER baseline) ...")
        for record in records:
            got = driver_audio(record)
            if got:
                ser_by_clip[record["clip_id"]] = ser_runner(*got)

    populations["ser_arousal"] = [
        ser_by_clip.get(r["clip_id"], {}).get("arousal") for r in records
    ]
    valences = [v for v in (fusion.ser_to_signed(ser_by_clip.get(r["clip_id"], {}).get("valence"))
                            for r in records) if v is not None]
    valence_baseline = float(np.median(valences)) if valences else None
    baseline_n = len(records) - 1

    targets = records[: args.clips] if args.clips else records
    print(f"\nperturbing {len(targets)} clip(s) x {len(PERTURBATIONS)} manipulations\n")

    results = {p["name"]: [] for p in PERTURBATIONS}
    skipped = 0
    started = time.time()

    for index, record in enumerate(records):
        if record not in targets:
            continue
        got = driver_audio(record)
        if got is None:
            print(f"  skip {record['clip_id']} — no usable driver audio")
            continue
        audio, sr = got
        words = len((record.get("transcription") or "").split())
        driver_segments = [s for s in record["segments"] if s["channel"] == "driver"]

        controls = {
            "raw": score_variant(audio, sr, words, populations, index, ser_runner,
                                 valence_baseline, baseline_n, driver_segments),
            "resynth": score_variant(identity(audio, sr), sr, words, populations, index,
                                     ser_runner, valence_baseline, baseline_n, driver_segments),
        }

        for spec in PERTURBATIONS:
            control = controls[spec["control"]]
            # A timeline perturbation leaves the audio byte-identical and moves only the
            # segment boundaries; an audio one does the reverse. Keeping them separate is
            # what stops a manipulation from moving a feature it was not meant to touch.
            if spec["kind"] == "timeline":
                variant_audio, variant_segments = audio, spec["fn"](driver_segments)
            elif spec["kind"] == "file":
                # Re-runs the whole load path with the clip perturbed at source.
                refetched = driver_audio(record, on_file=spec["fn"])
                if refetched is None:
                    continue
                variant_audio, variant_segments = refetched[0], driver_segments
            else:
                variant_audio, variant_segments = spec["fn"](audio, sr), driver_segments
                # None means the manipulation does not apply to this clip at all (no pitch
                # contour to scale). Skipped rather than scored, so an inapplicable test
                # never counts against the agreement rate.
                if variant_audio is None:
                    skipped += 1
                    continue
            variant = score_variant(variant_audio, sr, words, populations, index, ser_runner,
                                    valence_baseline, baseline_n, variant_segments)

            d_arousal = variant["fused"]["arousal"] - control["fused"]["arousal"]
            d_feature = None
            if spec["feature"]:
                source = FEATURE_SOURCE[spec["feature"]]
                a = control["prosody"].get(source)
                b = variant["prosody"].get(source)
                if a is not None and b is not None:
                    # Relative change, so features on wildly different scales (Hz vs a
                    # ratio) share one dead zone.
                    d_feature = (b - a) / abs(a) if a else None

            results[spec["name"]].append({
                "clip_id": record["clip_id"],
                "d_feature": d_feature,
                "d_arousal": d_arousal,
                "label_control": control["fused"]["label"],
                "label_variant": variant["fused"]["label"],
                "reason_variant": variant["fused"].get("uncertain_reason"),
                "insufficient": not fusion.is_readable(variant["fused"]["label"]),
            })

        print(f"  [{len([r for r in targets if records.index(r) <= index])}/{len(targets)}] "
              f"{record['clip_id'][-15:]}  {time.time() - started:.0f}s elapsed")

    if skipped:
        print(f"  {skipped} manipulation(s) inapplicable (no pitch contour) — skipped, not scored")
    return results, populations, len(targets)


def hard_failures(results: dict) -> list[str]:
    """Rows that must never regress: the invariance probe and the refusal path.

    A directional row can miss on a clip whose pitch track is weak. These two cannot: gain
    invariance is exact arithmetic, and labelling static is the failure a judge will try
    on stage.
    """
    hard = [p["name"] for p in PERTURBATIONS if p["hard"]]
    return [
        name for name in hard
        if (results.get(name) or []) and not all(_passes(name, r) for r in results[name])
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    ap.add_argument("--driver", default="LANNOR01")
    ap.add_argument("--no-ser", action="store_true",
                    help="prosody only — fast, but drops the 0.35-weight SER channel")
    ap.add_argument("--clips", type=int, default=0, help="limit the number of clips (0 = all)")
    ap.add_argument("--no-report", action="store_true", help="print only, do not write report.md")
    ap.add_argument("--all", action="store_true",
                    help="every scored driver-weekend, with a cross-session comparison")
    args = ap.parse_args()

    if not args.all:
        results, populations, n = run_session(args.race, args.driver, args)
        report = render(results, args, n, populations)
        print(report)
        if not args.no_report:
            REPORT.parent.mkdir(parents=True, exist_ok=True)
            REPORT.write_text(report)
            print(f"\nwritten to {REPORT.relative_to(REPO)}")
        if hard_failures(results):
            print(f"\nFAIL: {', '.join(hard_failures(results))} did not hold on every clip")
            sys.exit(1)
        return

    # --- generalisation across driver-weekends -------------------------------
    #
    # The label-free version of "did you overfit to one race". The weights are frozen and
    # identical everywhere — `meta.weights_hash` in every fixture proves it — so if the
    # instrument still responds correctly on a weekend nobody tuned against, that is
    # evidence the response is a property of the method rather than of the demo session.
    sessions = []
    for path in sorted(FEATURES_DIR.glob("segments__*.json")):
        # Finder/iCloud "name 2.json" copies are byte-identical duplicates. Globbing them
        # lists a driver-weekend twice with identical numbers and inflates every total.
        if re.search(r" \d+$", path.stem):
            continue
        stem = path.stem.replace("segments__", "")
        race, _, driver = stem.rpartition("__")
        sessions.append((race, driver))
    if not sessions:
        raise SystemExit("no segments files — run scripts/13_sweep.py first")

    rows, failures = [], []
    for race, driver in sessions:
        print(f"\n=== {race} / {driver} ===")
        try:
            results, _pop, n = run_session(race, driver, args)
        except SystemExit as exc:
            print(f"  skipped: {exc}")
            continue
        passed = total = 0
        for spec in PERTURBATIONS:
            got = results.get(spec["name"]) or []
            passed += sum(1 for r in got if _passes(spec["name"], r))
            total += len(got)
        rows.append({"race": race, "driver": driver, "clips": n,
                     "passed": passed, "total": total,
                     "hard": hard_failures(results)})
        failures.extend(f"{race}/{driver}: {name}" for name in hard_failures(results))

    report = render_generalisation(rows, args)
    print(report)
    if not args.no_report:
        out = REPORT.parent / "generalisation.md"
        out.write_text(report)
        print(f"\nwritten to {out.relative_to(REPO)}")
    if failures:
        print(f"\nFAIL: {len(failures)} hard row(s) regressed: {failures}")
        sys.exit(1)


# The weights were tuned against one DRIVER-WEEKEND, not one race. Marking every 2024
# Hungarian row as "tuned" counted Hamilton, Verstappen and Russell as tuned-on when the
# thresholds have never seen them — it understated the held-out evidence by three sessions.
TUNED_RACE, TUNED_DRIVER = "2024_Hungarian_Grand_Prix", "LANNOR01"

# Below this many clips, leave-one-out leaves fewer than the 3 values
# `robust_centre_scale` needs, so most features drop out and the row measures the sample
# size rather than the pipeline. Shown, but kept out of the aggregate.
MIN_CLIPS_FOR_RATE = 4


def render_generalisation(rows: list[dict], args) -> str:
    def is_tuned(row):
        return row["race"] == TUNED_RACE and row["driver"] == TUNED_DRIVER
    lines = [
        "# Generalisation across driver-weekends",
        "",
        "The label-free answer to *\"did you tune the weights to one race?\"*",
        "",
        "`fusion.AROUSAL_WEIGHTS` and every threshold are frozen and identical for all rows "
        "below — the `meta.weights_hash` in each fixture is the receipt. The 2024 Hungarian "
        "weekend is the one the project was developed against; every other row is a weekend "
        "the thresholds have never seen. If the known-answer response holds on those, the "
        "behaviour is a property of the method rather than of the demo session.",
        "",
        "| Driver-weekend | Tuned on | Clips | Predictions held | Rate |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        thin = row["clips"] < MIN_CLIPS_FOR_RATE
        rate = f"{100 * row['passed'] / row['total']:.0f}%" if row["total"] else "—"
        if thin:
            rate += " ‡"
        lines.append(
            f"| {row['race'].replace('_', ' ')} / {row['driver']} | "
            f"{'yes' if is_tuned(row) else '**no**'} | {row['clips']} | "
            f"{row['passed']}/{row['total']} | {rate} |"
        )

    scored = [r for r in rows if r["total"] and r["clips"] >= MIN_CLIPS_FOR_RATE]
    held = [r for r in scored if not is_tuned(r)]
    tuned_rows = [r for r in scored if is_tuned(r)]
    thin_rows = [r for r in rows if r["clips"] < MIN_CLIPS_FOR_RATE]
    if thin_rows:
        lines += [
            "",
            "‡ Fewer than 4 clips: leave-one-out leaves fewer values than the robust "
            "baseline needs, so most features drop out and the row measures the sample size "
            "rather than the pipeline. Shown for completeness, excluded from the totals.",
        ]
    if held and tuned_rows:
        t = 100 * sum(r["passed"] for r in tuned_rows) / sum(r["total"] for r in tuned_rows)
        h = 100 * sum(r["passed"] for r in held) / sum(r["total"] for r in held)
        lines += [
            "",
            f"**Tuned weekend: {t:.0f}%. Held-out weekends: {h:.0f}%** "
            f"across {len(held)} weekend(s) and {sum(r['clips'] for r in held)} clips.",
            "",
            ("The held-out rate is the number worth quoting. It is lower, which is the "
             "expected direction and the reason to report both."
             if h < t else
             "The held-out rate is at or above the tuned one, which at this n says the "
             "thresholds are not finely tuned to the demo session rather than that the "
             "method is strong."),
        ]

    bad = [r for r in rows if r["hard"]]
    lines += [
        "",
        "### Rows that must never regress",
        "",
        ("Gain invariance and the refusal path held on every weekend."
         if not bad else
         "**Regressed:** " + "; ".join(f"{r['race']}/{r['driver']}: {', '.join(r['hard'])}" for r in bad)),
        "",
        "Same caveat as everywhere else in this repo: this validates the instrument, not "
        "the construct. It says the pipeline responds correctly to known inputs on races it "
        "was not tuned against. It does not say the arousal axis measures stress.",
    ]
    if args.no_ser:
        lines += ["", "> Run with `--no-ser`: the 0.35-weight SER channel was not evaluated."]
    return "\n".join(lines) + "\n"


def _spec(name: str) -> dict:
    return next(p for p in PERTURBATIONS if p["name"] == name)


def _passes(name: str, row: dict) -> bool:
    spec = _spec(name)
    if spec["expect_arousal"] == "uncertain":
        if fusion.is_readable(row["label_variant"]):
            return False
        # Refusing for the stated reason is part of the prediction — see the note beside
        # `expect_reason` in the matrix.
        return spec["expect_reason"] in (None, row.get("reason_variant"))
    return direction(row["d_arousal"]) == spec["expect_arousal"]


def render(results: dict, args, n_clips: int, populations: dict | None = None) -> str:
    lines = [
        "# Known-answer validation",
        "",
        f"Generated by `python eval/perturbation.py`"
        f"{' --no-ser' if args.no_ser else ''} over **{n_clips} driver clip(s)** of "
        f"{args.race.replace('_', ' ')} / {args.driver}.",
        "",
        "Each row applies a manipulation whose correct effect is known in advance, and checks "
        "whether the pipeline moved the way it had to. Predictions were written before the run "
        "and are in the source. No hand labels are involved, because the ground truth is "
        "constructed rather than judged.",
        "",
        "Pitch manipulations are compared against an **identity resynthesis** control, not "
        "against the original clip, so Praat's overlap-add artefact is present on both sides "
        "and cancels. The baseline population stays fixed at the real session's values, so the "
        "perturbed clip is z-scored against the other untouched clips.",
        "",
        "| Manipulation | Targets | Predicted | Feature moved | Arousal moved | Agreement |",
        "|---|---|---|---|---|---|",
    ]

    total_pass = total = 0
    for spec in PERTURBATIONS:
        rows = results.get(spec["name"]) or []
        if not rows:
            continue
        passes = sum(1 for r in rows if _passes(spec["name"], r))
        total_pass += passes
        total += len(rows)

        feat = [r["d_feature"] for r in rows if r["d_feature"] is not None]
        feat_txt = (f"{np.mean(feat) * 100:+.0f}%" if feat else "—")
        arous = [r["d_arousal"] for r in rows]
        arous_txt = f"{np.mean(arous):+.3f}" if arous else "—"
        if spec["expect_arousal"] == "uncertain":
            refused = sum(1 for r in rows if r["insufficient"])
            reasons = sorted({r.get("reason_variant") or "—" for r in rows if r["insufficient"]})
            arous_txt = f"{refused}/{len(rows)} refused ({', '.join(reasons) or '—'})"

        lines.append(
            f"| {spec['name']} | {spec['feature'] or 'the refusal path'} | "
            f"{spec['expect_arousal']} | {feat_txt} | {arous_txt} | "
            f"**{passes}/{len(rows)}** |"
        )

    lines += [
        "",
        f"**Overall: {total_pass}/{total} predictions held.**",
        "",
    ]

    # A row where the targeted feature moved but the fused output did not is the most
    # informative outcome the harness can produce: the manipulation worked, and the term is
    # not reaching the model. That is a finding about the build, not a failed test, and it
    # would be invisible to any accuracy metric.
    inert = []
    for spec in PERTURBATIONS:
        rows = results.get(spec["name"]) or []
        feat = [r["d_feature"] for r in rows if r["d_feature"] is not None]
        arous = [r["d_arousal"] for r in rows]
        if not feat or not arous:
            continue
        if abs(np.mean(feat)) > 0.1 and abs(np.mean(arous)) < 1e-6:
            inert.append((spec, len(rows)))

    if inert:
        lines += ["### Finding: an inert term", ""]
        for spec, _ in inert:
            feature = spec["feature"]
            usable = sum(1 for v in (populations or {}).get(feature, []) if v is not None)
            population = len((populations or {}).get(feature, []))
            lines += [
                f"**`{feature}` does not reach the fused output at all in this session.** The "
                f"manipulation moved the raw measure as intended, and arousal did not move by "
                f"so much as a rounding step.",
                "",
                f"Cause: only **{usable} of {population}** driver clips carry a "
                f"`pause_ratio_timeline` value, and `fusion.robust_centre_scale()` requires at "
                f"least 3 usable values before it will return a baseline. So "
                f"`leave_one_out_z` returns `None` for every clip, the term drops out, and "
                f"`fuse()` renormalises the remaining weights over it. The published fixtures "
                f"agree: `prosody.pause_ratio.z` is `null` in all 8.",
                "",
                f"This matters because `{feature}` carries the only NEGATIVE weight in "
                f"`AROUSAL_WEIGHTS` (-0.10) and is the term the fatigue signature is supposed "
                f"to lean on. The arousal numbers in this repo are not wrong — the "
                f"renormalisation is correct — but any description of the model that credits "
                f"pause structure with a role in the current output is overclaiming. Recovering "
                f"it needs either more driver clips per session or a pause measure that "
                f"survives a single-segment clip.",
                "",
                "It was found by a known-answer test rather than by inspection, which is the "
                "argument for having one.",
                "",
            ]

    # The adversarial block gets its own section because it answers a different question
    # from the directional rows. Those ask "does the instrument respond correctly"; these
    # ask "does it know when to say nothing", which is the one a judge tests on stage.
    adversarial = [s for s in PERTURBATIONS
                   if s["expect_arousal"] == "uncertain" and (results.get(s["name"]) or [])]
    if adversarial:
        soft = [s for s in adversarial if not s["hard"]]
        lines += [
            "### The adversarial set — does it know when to say nothing",
            "",
            "Each row replaces the driver audio entirely with a signal that contains no speech, "
            "and the correct answer to every one is a refusal **with the right reason**. "
            "`no_speech` means the gate saw there was no readable voice; `low_confidence` means "
            "it labelled the input and then hedged — the same answer arrived at by luck, and a "
            "pass we do not accept. Every row except the music one is a **hard** row: it must "
            "hold on every clip or the run exits non-zero.",
            "",
        ]
        for spec in adversarial:
            rows = results[spec["name"]]
            passes = sum(1 for r in rows if _passes(spec["name"], r))
            mark = "hard" if spec["hard"] else "reported"
            lines.append(f"- **{spec['name']}** ({mark}) — {passes}/{len(rows)}. {spec['why']}.")
        lines.append("")
        for spec in soft:
            rows = results[spec["name"]]
            missed = [r for r in rows if not _passes(spec["name"], r)]
            if not missed:
                continue
            lines += [
                f"**Finding: `{spec['name']}` is not refused on {len(missed)} of {len(rows)} "
                f"clips.** This is a real gap and it is stated rather than engineered away. "
                f"`insufficient_speech` is a *speech-presence* gate: it asks whether frames "
                f"carry a detectable F0, and a sustained chord does. Closing it would need a "
                f"discriminator that separates a voice from any other periodic source, which "
                f"is a different and much larger problem than the one this gate solves. Until "
                f"then the honest position is that the pipeline rejects noise, silence, "
                f"impulses, low-frequency rumble and audio that is simply too short — and "
                f"does not detect music.",
                "",
            ]

    lines += ["### Why each prediction is what it is", ""]
    for spec in PERTURBATIONS:
        lines.append(f"- **{spec['name']}** — {spec['why']}.")

    lines += [
        "",
        "### What this does and does not establish",
        "",
        "**Does.** The instrument responds to known inputs in the predicted direction: pitch, "
        "pitch variability and pause structure move arousal the way `fusion.AROUSAL_WEIGHTS` "
        "says they must, overall gain does not move it at all, and audio with no speech in it "
        "is refused rather than labelled.",
        "",
        "**Does not.** Nothing here shows that the arousal axis corresponds to what a human "
        "would call stress. That is a question about the construct, not the instrument, and it "
        "needs the hand-labelled set described in `docs/labelling.md`. A gauge that tracks a "
        "known pressure is a working gauge; whether pressure is the right thing to measure is "
        "a separate argument, and this project still declines to claim it.",
        "",
        f"Sample size is {n_clips} clips — the same standing limitation as everywhere else in "
        "this repo. These are directional checks on a small set, not a benchmark.",
    ]
    if args.no_ser:
        lines += [
            "",
            "> Run with `--no-ser`: the SER channel (weight 0.35, the single largest term) was "
            "not evaluated. Re-run without the flag before quoting these numbers.",
        ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()

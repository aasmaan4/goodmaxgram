"""Score driver clips through the fusion layer and emit schema-valid fixtures. Issue #7.

This is the pipeline that turns raw features into what the API serves:

    driver-only segments (09)  ->  SER on the SPLICED driver audio
                               ->  leave-one-out robust baselines
                               ->  fusion (backend/fusion.py)
                               ->  data/fixtures/clip__*.json + session__*.json

SER runs on the DRIVER-SPLICED audio, not the whole clip. That is the entire point of
segment separation — running it on an unseparated clip measures whichever voice
dominates, which for this session is usually the race engineer.

Two features are unavailable at segment level and drop out of the fusion rather than
being faked (C24): `articulation_rate`, because apportioning words by speech-time share
makes it algebraically identical across channels, and `pause_ratio`, because splicing
deletes the silence it measures. `pause_ratio_timeline` from 09 — measured on the
original timeline — is used in its place. The fusion renormalises around what is missing,
so contributions still reconcile exactly.

    python scripts/12_score_clips.py
    python scripts/12_score_clips.py --no-ser    # skip the model load AND the SER channel

--no-ser does NOT reuse a cached SER result: it drops the channel entirely, so every clip
is scored on prosody alone with ser_arousal absent and valence at 0. That changes labels,
not just runtime. It is a fast path for iterating on plumbing, never for producing
fixtures — the docstring used to say "reuse cached SER" and it cost a set of fixtures
that had silently lost their largest term.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import sys
import time
import statistics
import warnings

import numpy as np
import parselmouth

warnings.filterwarnings("ignore")

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
from importlib import import_module

_features = import_module("07_extract_features")
_segments = import_module("09_segment_speakers")
from backend import correlate, fusion  # noqa: E402

CLIPS_DIR = REPO / "data" / "clips"
CONTEXT_DIR = REPO / "data" / "context"
FEATURES_DIR = REPO / "data" / "features"
FIXTURES_DIR = REPO / "data" / "fixtures"

SER_MODEL = "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim"
SCHEMA_VERSION = "1.0.0"

# The prosody features that feed arousal, mapped to where they live in segment prosody.
# pause_ratio comes from the timeline measure, not the spliced one — see C24.
FEATURE_SOURCE = {
    "f0_mean": "f0_mean",
    "f0_std": "f0_std",
    "rms_mean": "rms_mean",
    "pause_ratio": "pause_ratio_timeline",
    "articulation_rate": "articulation_rate",  # None at segment level; drops out
    # C35. The strain axis. These were extracted from the start and reached nothing until
    # fusion.STRAIN_WEIGHTS existed; they are read straight from the spliced driver audio,
    # unlike pause_ratio, because voice quality survives splicing and pause structure
    # does not (C24).
    "jitter": "jitter",
    "shimmer": "shimmer",
    "hnr": "hnr",
}


# C33. One gap holding this much of a session's whole f0 range means the "driver" channel
# holds two pitch populations rather than one speaker's variation.
BIMODAL_GAP_SHARE = 0.35


def speaker_suspect_f0(values: list[float | None]) -> set[int]:
    """Indices whose f0 sits in the MINORITY pitch cluster of this driver's own session.

    C33, and it is the most serious open problem in the pipeline.

    A single speaker's pitch varies continuously. Across every session with enough clips,
    the assigned driver channel instead splits into two clumps separated by a clean gap
    holding 36-68% of the entire range — Verstappen at Hungarian runs
    [101, 128, 144, 156 | 198, 203, 204, 205, 208, 219]. That is not one person under
    varying load; 101 to 219 Hz is more than an octave, and real within-speaker variation
    does not leave a hole in the middle.

    So the separation is letting a second voice through. This is exactly the C23 situation
    again: f0 is an INDEPENDENT check on the assignment, because the clustering runs on
    spectral centroid and never sees pitch — and the independent check disagrees.

    Why it matters rather than being a curiosity: the baseline is a median over this
    population, so when the minority cluster is large the median lands in the wrong mode
    and every z in the session is measured from the wrong centre. Verstappen's Hungarian
    median is 202.6 Hz while four of his ten clips sit between 101 and 156, which is how
    that session produced a z of -11.9.

    Flagged, not dropped. Dropping the minority cluster would be assuming which mode is the
    driver, and this method cannot tell — that needs a human ear (see HANDOVER §4). The
    honest move is to mark the affected clips and let every consumer decide.
    """
def _text_score_vader(text: str) -> float | None:
    try:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        analyzer = SentimentIntensityAnalyzer()
        return analyzer.polarity_scores(text)["compound"]
    except ImportError:
        return None

def speaker_probability_f0(values: list[float | None]) -> dict[int, float]:
    """Returns a continuous probability (0.0 to 1.0) of each clip being the driver."""
    usable = sorted((v, i) for i, v in enumerate(values) if v is not None and math.isfinite(v))
    if len(usable) < 4:
        return {i: 1.0 for i in range(len(values))}
    lo, hi = usable[0][0], usable[-1][0]
    spread = hi - lo
    if spread <= 0:
        return {i: 1.0 for i in range(len(values))}

    widest, cut = 0.0, None
    for (a, _), (b, _) in zip(usable, usable[1:]):
        if b - a > widest:
            widest, cut = b - a, (a + b) / 2
    if cut is None or widest / spread < BIMODAL_GAP_SHARE:
        return {i: 1.0 for i in range(len(values))}

    below = [(v, i) for v, i in usable if v < cut]
    above = [(v, i) for v, i in usable if v >= cut]
    
    minority = below if len(below) <= len(above) else above
    majority = above if len(below) <= len(above) else below
    
    maj_center = statistics.median([v for v, _ in majority])
    min_center = statistics.median([v for v, _ in minority])
    
    probs = {i: 1.0 for i in range(len(values))}
    for v, i in usable:
        d_maj = abs(v - maj_center)
        d_min = abs(v - min_center)
        if d_maj + d_min > 0:
            probs[i] = round(d_min / (d_maj + d_min), 3)
        else:
            probs[i] = 1.0
            
    return probs


def parse_utc(value: str):
    """Reuse the dataset's 7-fractional-digit handling. Never build a naive datetime."""
    return import_module("01_verify_join").parse_utc(value)


# --- SER on driver-spliced audio ------------------------------------------------


# Loaded at most once per PROCESS, not once per session. A corpus-wide re-score is 269
# sessions, and at ~30s to construct the model that was over two hours of pure loading
# before anything was scored — longer than the scoring itself.
_SER_CACHE: dict = {}


def load_ser_once():
    if not _SER_CACHE:
        print(f"loading {SER_MODEL} ...")
        started = time.time()
        extractor, model = _features.load_ser(SER_MODEL, "dimensional")
        print(f"  loaded in {time.time() - started:.1f}s")
        _SER_CACHE["pair"] = (extractor, model)
    return _SER_CACHE["pair"]


def run_ser_on_driver_audio(records: list[dict]) -> dict[str, dict]:
    """Score every driver clip's spliced audio, reusing the process-wide model."""
    extractor, model = load_ser_once()

    out: dict[str, dict] = {}
    targets = [r for r in records if r["has_driver_speech"]]
    for i, record in enumerate(targets, 1):
        path = CLIPS_DIR / f"{record['clip_id']}.mp3"
        if not path.exists():
            continue
        audio, sr = _features.load_16k_mono(path)
        driver_segments = [s for s in record["segments"] if s["channel"] == "driver"]
        spliced = _segments.concat_segments(audio, sr, driver_segments)
        if spliced.size < sr * 0.5:
            continue
        started = time.time()
        out[record["clip_id"]] = _features.run_ser(extractor, model, "dimensional", spliced, sr)
        print(f"  [{i}/{len(targets)}] {spliced.size / sr:.1f}s driver audio  "
              f"{time.time() - started:.1f}s")
    return out


# --- assembly -------------------------------------------------------------------


PEAK_BUCKETS = 420  # enough resolution for a 900px waveform at 2x


def waveform_peaks(clip_id: str, buckets: int = PEAK_BUCKETS) -> dict | None:
    """Downsampled amplitude envelope for the UI's waveform.

    We ship PEAKS, not audio. The peaks are derived data — a few hundred floats — so they
    carry none of the licence weight of the source mp3 (which stays gitignored, and whose
    redistribution is decision D4 / issue #3). wavesurfer.js v7 renders from a peaks array
    plus a duration with no audio file at all, so the waveform works in the deployed app
    without us serving a single byte of Formula 1 broadcast audio.

    This also makes the speaker separation *visible*: the UI draws driver and engineer
    segments over these peaks, which is the clearest possible demonstration of what
    scripts/09_segment_speakers.py actually does.
    """
    path = CLIPS_DIR / f"{clip_id}.mp3"
    if not path.exists():
        return None
    audio, sr = _features.load_16k_mono(path)
    if audio.size == 0:
        return None
    edges = np.linspace(0, audio.size, buckets + 1, dtype=int)
    peaks = [float(np.max(np.abs(audio[a:b]))) if b > a else 0.0
             for a, b in zip(edges[:-1], edges[1:])]
    top = max(peaks) or 1.0
    return {
        "peaks": [round(p / top, 4) for p in peaks],
        "duration_s": round(audio.size / sr, 3),
        "sample_rate": sr,
    }


def prosody_block(driver_prosody: dict | None, z_by_feature: dict[str, float | None]) -> dict:
    """The schema's prosody block: every feature as {raw, z}, either may be null."""
    block = {}
    for name in ("f0_mean", "f0_std", "articulation_rate", "pause_ratio",
                 "rms_mean", "jitter", "shimmer", "hnr"):
        source = FEATURE_SOURCE.get(name, name)
        raw = (driver_prosody or {}).get(source)
        block[name] = {"raw": raw, "z": z_by_feature.get(name)}
    return block


def weights_hash() -> str:
    """A stable fingerprint of the model's weights — both axes.

    This used to be `hash(tuple(sorted(...)))`. Python salts the hash of a str per
    process, so it produced a DIFFERENT value on every run — every fixture's
    `weights_hash` churned even when nothing changed, and two payloads from the same
    weights never matched. The field's entire purpose is to answer "were these scored
    with the same weights?", so it was answering it wrongly in both directions.

    SHA-256 of the sorted weights, truncated. Deterministic across runs and machines.

    C35: the strain weights are in the hash too. The field answers "were these scored with
    the same model?", and a fixture carrying a strain axis is not the same model as one
    that does not — so the hash has to change when the axis is added. Older fixtures will
    disagree with newer ones, which is the point.
    """
    payload = json.dumps(
        [sorted(fusion.AROUSAL_WEIGHTS.items()), sorted(fusion.STRAIN_WEIGHTS.items())],
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def context_block(lap: dict | None, clip_ctx: dict | None = None) -> dict:
    """Only the fields the frozen schema names. Extra OpenF1 columns stay out.

    `race_control_nearby` has been in the schema since 1.0.0 and has shipped empty in every
    fixture. It is filled here from the clip's own timestamp rather than the lap's, because
    a lap is 84 seconds and a radio call is a moment inside it: pairing on time answers
    "why now", pairing on lap only answers "why this lap". The offset is signed, so a reader
    can tell whether race control logged the incident BEFORE the driver spoke — which is the
    ordering that makes the message a plausible trigger — or after, which is a different
    story. Populating an existing array field keeps this additive against the frozen schema.
    """
    lap = lap or {}
    nearby = (clip_ctx or {}).get("race_control_nearby")
    return {
        "lap_duration": lap.get("lap_duration"),
        "lap_delta": lap.get("lap_delta"),
        "sector_durations": lap.get("sector_durations"),
        "is_pit_out_lap": bool(lap.get("is_pit_out_lap", False)),
        "pit_duration": lap.get("pit_duration"),
        "compound": lap.get("compound"),
        "tyre_age": lap.get("tyre_age"),
        "stint_number": lap.get("stint_number"),
        "active_flag": lap.get("active_flag"),
        "race_control_nearby": ([nearby] if nearby else lap.get("race_control_nearby") or []),
        "track_temp": lap.get("track_temp"),
        "air_temp": lap.get("air_temp"),
        "rainfall": lap.get("rainfall"),
        "position": lap.get("position"),
        "gap_ahead": lap.get("gap_ahead"),
        "gap_behind": lap.get("gap_behind"),
        "under_pressure": lap.get("under_pressure"),
        "brake_variance": lap.get("brake_variance"),
        "throttle_variance": lap.get("throttle_variance"),
        # Additive since 1.0.0. Both are per-CLIP, not per-lap: an overtake and a track
        # position are moments, and a lap is 84 seconds long.
        #
        # `overtake_nearby` is the same kind of evidence as brake_variance — it comes from
        # timing, not from the microphone, so it corroborates a voice reading instead of
        # restating it. `gap_ahead` says someone was close; this says something happened.
        "overtake_nearby": (clip_ctx or {}).get("overtake_nearby"),
        "track_position": (clip_ctx or {}).get("track_position"),
    }


def _insufficient(prosody: dict) -> bool:
    """Is there too little readable driver speech to score this clip at all?

    The same three conditions 07_extract_features.py applies, evaluated against the CURRENT
    thresholds. Duration below MIN_VOICED_S is a refusal; between there and
    fusion.AMPLE_SPEECH_S it is a confidence penalty instead (see compute_confidence).
    """
    voiced_s = prosody.get("voiced_s")
    fraction = prosody.get("voiced_fraction")
    if voiced_s is None:
        return bool(prosody.get("insufficient_speech", False))
    return bool(
        voiced_s < _features.MIN_VOICED_S
        or voiced_s <= 0
        or (fraction is not None and fraction < _features.MIN_VOICED_FRACTION)
    )


def is_confounded(lap: dict | None) -> bool:
    """Safety car, red flag, rain or a pit stop means the lap delta is not attributable."""
    if not lap:
        return False
    flag = (lap.get("active_flag") or "").upper()
    return bool(
        flag in {"SC", "VSC", "RED", "YELLOW"}
        or lap.get("rainfall")
        or lap.get("pit_duration")
        or lap.get("is_pit_out_lap")
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    ap.add_argument("--driver", default="LANNOR01")
    ap.add_argument("--no-ser", action="store_true", help="skip the model load; SER is then null")
    ap.add_argument("--all", action="store_true",
                    help="re-score every session that has segments, in one process")
    args = ap.parse_args()

    if args.all:
        pairs = sorted(
            tuple(p.name[len("segments__"):-len(".json")].split("__"))
            for p in FEATURES_DIR.glob("segments__*.json")
        )
        print(f"re-scoring {len(pairs)} session(s) with one model load\n")
        ok = failed = 0
        for i, (race, driver) in enumerate(pairs, 1):
            print(f"[{i}/{len(pairs)}] {race} / {driver}", flush=True)
            try:
                score_session(race, driver, no_ser=args.no_ser, quiet=True)
                ok += 1
            except Exception as exc:  # noqa: BLE001 — one bad session must not stop the rest
                failed += 1
                print(f"      FAILED — {str(exc)[:100]}", flush=True)
        print(f"\n{ok} session(s) re-scored, {failed} failed")
        return

    score_session(args.race, args.driver, no_ser=args.no_ser, quiet=False)


def score_session(race: str, driver: str, no_ser: bool = False, quiet: bool = False) -> None:
    args = argparse.Namespace(race=race, driver=driver, no_ser=no_ser, quiet=quiet)

    seg_path = FEATURES_DIR / f"segments__{args.race}__{args.driver}.json"
    if not seg_path.exists():
        raise SystemExit(f"missing {seg_path.name} — run scripts/09_segment_speakers.py first")
    segments = json.loads(seg_path.read_text())
    records = segments["clips"]

    # Our own ASR, if it has been run (`python eval/wer.py`). Optional on purpose: the
    # displayed transcript is still the dataset's, so a missing sidecar leaves
    # `asr_agreement` null exactly as before rather than blocking a scoring run.
    asr_path = FEATURES_DIR / f"asr__{args.race}__{args.driver}.json"
    asr = json.loads(asr_path.read_text())["clips"] if asr_path.exists() else {}
    if asr:
        print(f"ASR sidecar: {len(asr)} clip(s) from {json.loads(asr_path.read_text())['model']}")

    context = json.loads((CONTEXT_DIR / f"clip_context__{args.race}__{args.driver}.json").read_text())
    clip_ctx = {c["clip_id"]: c for c in context["clips"]}
    laps_doc = json.loads((CONTEXT_DIR / f"lap_context__{args.race}__{args.driver}.json").read_text())
    laps_by_number = {l["lap_number"]: l for l in laps_doc["laps"]}

    driver_records = [r for r in records if r["has_driver_speech"]]
    print(f"{len(driver_records)} clips with driver speech, out of {len(records)}")
    if len(driver_records) < fusion.MIN_BASELINE_N:
        print(f"  NOTE: below the {fusion.MIN_BASELINE_N}-clip baseline minimum — "
              f"every clip will carry baseline_unstable")

    ser_by_clip = {} if args.no_ser else run_ser_on_driver_audio(records)

    # --- Fix 1 + Fix 3: a SEPARATE baseline per feature, leave-one-out --------
    #
    # One shared mean/std object across both axes was defect 1 in the source guide.
    # Each feature gets its own population here, and each clip is excluded from the
    # baseline it is scored against.
    populations: dict[str, list[float | None]] = {}
    for feature, source in FEATURE_SOURCE.items():
        populations[feature] = [(r["driver_prosody"] or {}).get(source) for r in driver_records]
    populations["ser_arousal"] = [
        (ser_by_clip.get(r["clip_id"]) or {}).get("arousal") for r in driver_records
    ]

    # Valence's own baseline — separate from every arousal baseline, and used only as a
    # mild offset rather than a z-score (Fix 2).
    # C25: map [0,1] SER output onto signed [-1,1] BEFORE any comparison against zero.
    # The baseline and the per-clip value must be mapped consistently or the offset in
    # Fix 2 is applied on the wrong scale.
    valences = [v for v in (fusion.ser_to_signed((ser_by_clip.get(r["clip_id"]) or {}).get("valence"))
                            for r in driver_records) if v is not None]
    valence_baseline = float(np.median(valences)) if valences else None

    speaker_probs = speaker_probability_f0(populations.get("f0_mean", []))
    suspect_count = sum(1 for p in speaker_probs.values() if p < 0.5)
    if suspect_count > 0:
        print(f"  C33: {suspect_count}/{len(driver_records)} clips have low driver probability "
              f"from f0 — driver channel likely contaminated, passing continuous probability to fusion")

    fixtures = []
    
    # Temporal smoothing
    trend_arousal = None
    trend_valence = None
    alpha = 0.3
    
    for index, record in enumerate(driver_records):
        clip_id = record["clip_id"]
        ctx = clip_ctx.get(clip_id, {})
        lap = laps_by_number.get(record["lap_number"])
        prosody = record["driver_prosody"] or {}
        ser = ser_by_clip.get(clip_id) or {}

        feature_z = {
            # The feature NAME matters here: it is what lets `robust_centre_scale` clamp a
            # thin baseline's spread against the corpus-wide prior (A2).
            name: fusion.leave_one_out_z(values, index, name)
            for name, values in populations.items()
        }

        flags = {
            # Filled from the ASR sidecar when one exists (`eval/wer.py`). The detector
            # is length-vs-duration plus repeated-n-gram share, not `no_speech_prob`:
            # blocking repeats at decode time stops the obvious loop and leaves the
            # fluent-sentence-about-nothing case, which only the detector catches.
            "whisper_hallucination_suspected": bool((asr.get(clip_id) or {}).get("degenerate")),
            "low_snr": bool(prosody.get("low_snr", False)),
            "baseline_unstable": len(driver_records) < fusion.MIN_BASELINE_N,
            # Recomputed here rather than trusted from the segments file.
            #
            # 09 stored this flag when it ran, against whatever floor was current then, so
            # a change to the floor would otherwise need the whole segmentation pass
            # re-run to take effect. Every input it needs — voiced seconds and voiced
            # fraction — is already in that file, so the decision is made where the
            # threshold lives and the two can never disagree.
            "insufficient_speech": _insufficient(prosody),
            "confounded": is_confounded(lap),
            # Additive. True when this clip's pitch sits in the minority mode of its own
            # driver's session, which is evidence the segment may not be the driver at all.
            "speaker_probability": speaker_probs.get(index, 1.0),
            # How much voiced driver speech the reading rests on. Carried so the fusion can
            # taper confidence for a short call instead of the old all-or-nothing veto.
            "voiced_s": prosody.get("voiced_s"),
        }

        fused = fusion.fuse(
            feature_z=feature_z,
            ser_valence=fusion.ser_to_signed(ser.get("valence")),
            valence_baseline=valence_baseline,
            text_score=_text_score_vader(record.get("transcription", "")),
            ser_max_prob=None,        # dimensional model has no class probabilities
            flags=flags,
            asr_agreement=(asr.get(clip_id) or {}).get("agreement"),
            # The EFFECTIVE baseline size, not the population size. Leave-one-out means
            # this clip is scored against every OTHER clip, so it is n-1. Passing the
            # full n here reported baseline_unstable=false for all 8 clips while each
            # was actually being scored against 7 — the flag would have been reassuring
            # about exactly the thing it exists to warn us about.
            baseline_n=len(driver_records) - 1,
            # The raw values behind the same features, so fusion can fall back to the
            # corpus prior for any z the driver has no baseline to produce. Without this a
            # thin driver-session yields z=None on every feature, arousal collapses to a
            # clean 0.0 and the clip is labelled CALM on no evidence.
            raw_by_feature={name: values[index] for name, values in populations.items()},
        )
        flags["baseline_unstable"] = fused.pop("baseline_unstable")
        fused.pop("baseline_n")
        
        # Additive temporal smoothing (EMA)
        if trend_arousal is None:
            trend_arousal = fused["arousal"]
            trend_valence = fused["valence"]
        else:
            trend_arousal = (alpha * fused["arousal"]) + ((1 - alpha) * trend_arousal)
            trend_valence = (alpha * fused["valence"]) + ((1 - alpha) * trend_valence)
            
        fused["trend_arousal"] = round(trend_arousal, 4)
        fused["trend_valence"] = round(trend_valence, 4)

        # Additive. The interval comes from resampling the BASELINE, not the clip: this
        # driver's pitch on this call is not a sample of anything, but "normal for this
        # driver" is estimated from a handful of other clips and that estimate is loose.
        # Printing arousal to four decimals off a baseline of seven without showing the
        # spread is false precision, and this project says out loud that an instrument
        # hiding its error bars is a toy.
        fused["arousal_ci"] = fusion.bootstrap_arousal_ci(populations, index)

        payload = {
            "identity": {
                "clip_id": clip_id,
                "driver_id": ctx.get("driver_id", args.driver),
                "driver_number": ctx.get("driver_number"),
                "driver_acronym": context["meta"].get("driver_acronym", "NOR"),
                "driver_full_name": context["meta"].get("driver_full_name"),
                "team_name": context["meta"].get("team_name"),
                "headshot_url": context["meta"].get("headshot_url"),
                "grand_prix": args.race.replace("_", " "),
                "race_id": args.race,
                "session_key": context["meta"].get("session_key"),
                "meeting_key": context["meta"].get("meeting_key"),
                "session_date": context["meta"].get("session_date"),
                "message_timestamp_utc": ctx.get("message_timestamp_utc"),
                "duration_s": prosody.get("duration_s"),
                "lap_number": record["lap_number"],
                "lap_assignment_confidence": ctx.get("lap_assignment_confidence", "medium"),
            },
            "transcript": {
                "text": record["transcription"],
                # Honest: this is the dataset's shipped Cohere transcription, not our own
                # ASR. Whisper is issue #6. Claiming otherwise would be a free lie.
                "source_model": "cohere-transcribe-03-2026 (dataset-shipped)",
                "segments": [],
                "dataset_transcription": record["transcription"],
                # Agreement with the DATASET transcript, which is itself machine output —
                # see eval/asr.md. Not a word error rate against ground truth, and the
                # displayed text above is still the dataset's.
                "asr_agreement": (asr.get(clip_id) or {}).get("agreement"),
                "asr_text": (asr.get(clip_id) or {}).get("hypothesis"),
            },
            "prosody": prosody_block(prosody, feature_z),
            "ser": [{
                "model_name": SER_MODEL,
                "kind": "dimensional",
                "class_probs": None,
                "arousal": ser.get("arousal"),
                "valence": ser.get("valence"),
                "dominance": ser.get("dominance"),
            }],
            "text_sentiment": {"score": _text_score_vader(record.get("transcription", "")), "model_name": "vaderSentiment"},
            "fusion": fused,
            "context": context_block(lap, ctx),
            "flags": flags,
            "meta": {
                "schema_version": SCHEMA_VERSION,
                "model_versions": {"ser_dimensional": SER_MODEL, "prosody": "praat-parselmouth"},
                "weights_hash": weights_hash(),
                "data_sources": {
                    "audio": "MikCil/f1-team-radio (CC BY 4.0)",
                    "context": "OpenF1 (unofficial community API)",
                },
                "computed_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
                "speaker_separation": {
                    "method": segments["method"],
                    "driver_speech_s": record["driver_speech_s"],
                    "engineer_speech_s": record["engineer_speech_s"],
                    "separation_ratio": segments["separation_ratio"],
                    # Segment spans drive the waveform overlay in the UI — this is what
                    # makes the separation visible rather than merely asserted.
                    "segments": [
                        {"start": s["start"], "end": s["end"], "channel": s["channel"]}
                        for s in record["segments"]
                    ],
                },
                "waveform": waveform_peaks(clip_id),
            },
        }
        fixtures.append(payload)

    # --- validate before writing -------------------------------------------------
    validator = import_module("03_validate_schema")
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    written, warnings_seen = 0, []
    for payload in fixtures:
        try:
            warnings_seen += validator.validate_clip(payload, payload["identity"]["clip_id"][:40])
        except validator.SchemaError as exc:
            print(f"  SCHEMA FAIL {payload['identity']['clip_id'][:50]}: {exc}")
            continue
        out = FIXTURES_DIR / f"clip__{payload['identity']['clip_id']}.json"
        out.write_text(json.dumps(payload, indent=2) + "\n")
        written += 1

    print(f"\n=== scored ===")
    print(f"{'lap':>5} {'label':<11} {'arousal':>8} {'valence':>8} {'conf':>6}  transcript")
    for payload in sorted(fixtures, key=lambda p: (p["identity"]["lap_number"] is None,
                                                   p["identity"]["lap_number"] or 0)):
        f, i = payload["fusion"], payload["identity"]
        print(f"{str(i['lap_number']):>5} {f['label']:<11} {f['arousal']:>8.3f} "
              f"{f['valence']:>8.3f} {f['confidence']:>6.2f}  "
              f"\"{payload['transcript']['text'][:40]}\"")

    # --- session fixture ---------------------------------------------------------
    #
    # The correlation engine (issue #8) fills `lead_lag` from real pairs or leaves it
    # empty. It never invents a row: offsets with fewer than backend.correlate.MIN_PAIRS
    # paired laps are omitted, and `caveat` states what was and was not measurable.
    ordered = sorted(fixtures, key=lambda p: p["identity"]["message_timestamp_utc"] or "")
    session_clips = [{
        "clip_id": p["identity"]["clip_id"],
        "message_timestamp_utc": p["identity"]["message_timestamp_utc"],
        "lap_number": p["identity"]["lap_number"],
        "label": p["fusion"]["label"],
        "arousal": p["fusion"]["arousal"],
        "valence": p["fusion"]["valence"],
        "confidence": p["fusion"]["confidence"],
        # Error bars are drawn on the scatter, which reads the summary rather than the
        # full clip payloads.
        "arousal_ci": p["fusion"].get("arousal_ci"),
        # The map plots every call, so the summary carries the position too.
        "track_position": p["context"].get("track_position"),
    } for p in ordered]
    session = {
        "identity": dict(ordered[0]["identity"]) if ordered else {},
        # Circuit outline for the minimap, pooled during ingest from the position windows
        # the clips already required — so it costs no requests of its own.
        "track_outline": (context.get("meta") or {}).get("track_outline") or [],
        "clips": session_clips,
        "laps": [{
            "lap_number": l["lap_number"],
            # Replay Mode (#11) needs one UTC clock for laps, radio and context alike.
            # Deriving lap boundaries from durations instead would accumulate drift
            # across 70 laps and desynchronise from the clip timestamps.
            "date_start": l.get("date_start"),
            "lap_duration": l.get("lap_duration"),
            "lap_delta": l.get("lap_delta"),
            "compound": l.get("compound"),
            "tyre_age": l.get("tyre_age"),
            "active_flag": l.get("active_flag"),
            "position": l.get("position"),
            "gap_ahead": l.get("gap_ahead"),
        } for l in laps_doc["laps"]],
        "correlation": correlate.correlation_block(session_clips, laps_doc["laps"]),
        "cross_check": correlate.cross_check(session_clips, laps_doc["laps"]),
        "alerts": correlate.build_alerts(session_clips, laps_doc["laps"]),
        # Additive against the frozen 1.0.0 schema. Drives the Blind Pit Wall reveal, which
        # needs this computed server-side so the UI cannot be accused of deriving a
        # flattering number in the browser.
        "invisible_to_pace": correlate.invisible_to_pace(session_clips, laps_doc["laps"]),
        "meta": fixtures[0]["meta"] if fixtures else {"schema_version": SCHEMA_VERSION},
    }
    # A session with no scored clips has no identity to carry — `ordered` is empty, so the
    # block above leaves `identity` as {}. Writing that file anyway is not a harmless
    # no-op: `FixtureStore._add_session` keys on identity.session_key and raises KeyError,
    # so one silently-skipped weekend takes the whole API down at boot. Nineteen of these
    # shipped in the corpus sweep. Say so and write nothing.
    if not ordered:
        print(f"\nno scored clips for {args.race}/{args.driver} — no session fixture written")
        stale = FIXTURES_DIR / f"session__{args.race}__{args.driver}.json"
        if stale.exists():
            stale.unlink()
            print(f"  removed stale {stale.name}")
        print(f"\nwrote {written}/{len(fixtures)} clip fixtures to {FIXTURES_DIR.relative_to(REPO)}")
        for w in warnings_seen:
            print(f"  warning: {w}")
        return

    try:
        warnings_seen += validator.validate_session(session, "session")
        (FIXTURES_DIR / f"session__{args.race}__{args.driver}.json").write_text(
            json.dumps(session, indent=2) + "\n")
        print(f"\nwrote session fixture: {len(session['clips'])} clips, "
              f"{len(session['laps'])} laps, "
              f"{len(session['correlation']['lead_lag'])} lead/lag offsets, "
              f"{len(session['alerts'])} alerts")
        print(f"  {session['correlation']['caveat']}")
        if session["cross_check"]:
            print(f"  cross-check r={session['cross_check']['r']} n={session['cross_check']['n']}")
    except validator.SchemaError as exc:
        print(f"\n  SESSION SCHEMA FAIL: {exc}")

    print(f"\nwrote {written}/{len(fixtures)} clip fixtures to {FIXTURES_DIR.relative_to(REPO)}")
    for w in warnings_seen:
        print(f"  warning: {w}")


if __name__ == "__main__":
    main()

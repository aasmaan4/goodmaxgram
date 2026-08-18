"""Part 3 / issue #6 — prosody + SER feature extraction, and the D3 SER bake-off.

Prosody comes from Praat via parselmouth, not librosa. Two reasons:
  1. librosa cannot compute jitter or shimmer at all — the original build guide was wrong.
  2. librosa pulls numba -> llvmlite, which fails to build on this toolchain. Praat gives
     us f0, intensity, jitter, shimmer AND harmonicity from one analysis, and it is the
     reference implementation for voice quality.

Articulation rate uses the dataset's shipped transcript rather than running Whisper here,
so feature extraction stays fast. Whisper is added separately for the ASR-agreement
confidence signal (issue #6).

    python scripts/07_extract_features.py                 # prosody only, fast
    python scripts/07_extract_features.py --ser           # + both SER models (slow)
    python scripts/07_extract_features.py --ser --limit 6  # bake-off on a subset
"""

from __future__ import annotations

import argparse
import json
import pathlib
import time
import warnings

import numpy as np
import parselmouth
import soundfile as sf
from parselmouth.praat import call
from scipy.signal import resample_poly

warnings.filterwarnings("ignore")

REPO = pathlib.Path(__file__).resolve().parent.parent
CLIPS_DIR = REPO / "data" / "clips"
CONTEXT_DIR = REPO / "data" / "context"
OUT_DIR = REPO / "data" / "features"

TARGET_SR = 16_000  # what every speech model expects

# Praat pitch floor/ceiling. Race radio is heavily band-limited and compressed, so a
# generous range avoids octave errors on clipped speech.
PITCH_FLOOR = 60.0
PITCH_CEILING = 400.0

# Silence threshold relative to peak intensity, for pause detection. Engine noise raises
# the noise floor, so a fixed dB gate would call the whole clip "speech".
SILENCE_REL_DB = 25.0
MIN_PAUSE_S = 0.18

# C27. Minimum share of frames carrying a detectable pitch before a clip counts as speech.
#
# `voiced_time` alone is an INTENSITY measure, and intensity cannot tell speech from noise:
# the pause gate above is deliberately relative to each clip's own peak, so broadband static
# sits within 25 dB of its own peak everywhere and reads as one continuous utterance.
# Measured on pure Gaussian noise: voiced_time 4.9s out of 5.0s, insufficient_speech False.
# The refusal path — the thing that stops the product labelling static as a driver state —
# was therefore open, and eval/perturbation.py caught it: 2 of 8 noise clips came back with
# a confident quadrant label instead of UNCERTAIN.
#
# voiced_fraction is the right discriminator because it counts frames where Praat found an
# actual F0. Noise has no periodicity, so it scores 0.0.
#
# C34. The floor was 0.05, chosen against WHITE noise, and white noise was the easy case —
# it scores exactly 0.0, so any floor above zero passes that test and the margin looked
# enormous. Low-frequency APERIODIC energy is the hard case, and it is also the realistic
# one: an open radio channel on a car is engine rumble, not white static. Measured over the
# whole corpus (89 driver clips, each replaced by a Brownian-noise surrogate with the same
# 1/f^2 tilt, `eval/perturbation.py::engine_roar`):
#
#     floor   real clips newly refused   engine-roar clips still labelled
#     0.05                           0                               21
#     0.08                           0                                0
#
# 21 of 89 — the refusal path was open again, in the same shape as C27 and for the same
# underlying reason: the gate was validated against the one adversarial input that could
# not fail it. The weakest real driver clip that passes today measures 0.0952, so 0.08
# sits below every real clip and above every engine surrogate that is not already caught
# by the 1.5s voiced-time condition. That is a narrower margin than the old comment
# claimed, and the narrowness is the finding.
MIN_VOICED_FRACTION = 0.08

# The voiced-time floor, lowered from 1.5s.
#
# 1.5s refused 374 of 977 clips outright — 38% of the corpus, and the single largest reason
# the product said UNCERTAIN. Measured, those clips carry a MEDIAN of 1.13s of driver speech
# and a maximum of 2.37s: they are short radio calls, not junk. "Yes!", "Box box", "For
# fuck's sake" are a second of audio and unmistakable to a listener, and refusing to read
# them is a worse error than reading them cautiously.
#
# The refusal path is NOT weakened, because voiced TIME was never what protected it —
# MIN_VOICED_FRACTION is (see C27/C34 above: noise scores 0.0 there whatever its duration).
# This floor only has to exclude fragments too short for the SER model to see a syllable in.
#
# What replaces the vetoed range is a taper, not a free pass: backend/fusion.py scales
# confidence down between here and AMPLE_SPEECH_S, so a 1.0s clip is labelled at roughly
# two-thirds confidence and still falls to UNCERTAIN if nothing else about it agrees. That
# matches how every other known weakness in this project is handled — reduce, do not drop.
MIN_VOICED_S = 0.9

SER_MODELS = [
    ("audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim", "dimensional"),
    ("superb/hubert-large-superb-er", "categorical"),
]


# --- audio loading -------------------------------------------------------------


def load_16k_mono(path: pathlib.Path) -> tuple[np.ndarray, int]:
    audio, sr = sf.read(str(path), dtype="float64", always_2d=True)
    audio = audio.mean(axis=1)  # dataset is mono, but be defensive
    if sr != TARGET_SR:
        # The dataset card says 16 kHz; the actual mp3s decode at 48 kHz. Resample.
        from math import gcd

        g = gcd(sr, TARGET_SR)
        audio = resample_poly(audio, TARGET_SR // g, sr // g)
        sr = TARGET_SR
    peak = np.max(np.abs(audio)) or 1.0
    return audio / peak, sr


# --- prosody -------------------------------------------------------------------


def prosody_features(audio: np.ndarray, sr: int, word_count: int) -> dict:
    sound = parselmouth.Sound(audio, sampling_frequency=sr)
    duration = sound.get_total_duration()

    pitch = sound.to_pitch(pitch_floor=PITCH_FLOOR, pitch_ceiling=PITCH_CEILING)
    f0 = pitch.selected_array["frequency"]
    voiced = f0[f0 > 0]

    intensity = sound.to_intensity(minimum_pitch=PITCH_FLOOR)
    values = intensity.values[0]
    # Praat emits large negative dB for near-silent frames (log of ~0), not inf, so
    # isfinite() alone lets them through and wrecks the mean — measured range was
    # -145..+59 dB with a 158% CV before this floor was added. Keep only frames within
    # 60 dB of this clip's peak, which is the usable dynamic range of race radio.
    finite = values[np.isfinite(values)]
    if finite.size:
        finite = finite[finite > (np.max(finite) - 60.0)]

    # Pause detection: gate relative to this clip's own peak intensity, so it adapts to
    # each clip's noise floor instead of assuming a fixed level.
    if finite.size:
        threshold = np.max(finite) - SILENCE_REL_DB
        speech_mask = values > threshold
        frame_s = intensity.get_time_step()
        voiced_time = float(np.sum(speech_mask) * frame_s)
        # Count only pauses long enough to be real, not inter-syllabic gaps.
        pause_time, run = 0.0, 0
        for is_speech in np.append(speech_mask, True):
            if not is_speech:
                run += 1
                continue
            gap = run * frame_s
            if gap >= MIN_PAUSE_S:
                pause_time += gap
            run = 0
    else:
        voiced_time, pause_time = 0.0, 0.0

    point_process = call(sound, "To PointProcess (periodic, cc)", PITCH_FLOOR, PITCH_CEILING)
    try:
        jitter = call(point_process, "Get jitter (local)", 0, 0, 0.0001, 0.02, 1.3) * 100
        shimmer = call(
            [sound, point_process], "Get shimmer (local)", 0, 0, 0.0001, 0.02, 1.3, 1.6
        ) * 100
    except Exception:  # noqa: BLE001 — voice-quality measures fail on unvoiced clips
        jitter = shimmer = float("nan")

    harmonicity = sound.to_harmonicity_cc(minimum_pitch=PITCH_FLOOR)
    hnr_values = harmonicity.values[harmonicity.values > -200]

    def clean(value):
        value = float(value)
        return None if not np.isfinite(value) else round(value, 4)

    return {
        "duration_s": round(duration, 3),
        "voiced_s": round(voiced_time, 3),
        "f0_mean": clean(np.mean(voiced)) if voiced.size else None,
        "f0_std": clean(np.std(voiced)) if voiced.size else None,
        "f0_range": clean(np.percentile(voiced, 95) - np.percentile(voiced, 5)) if voiced.size > 4 else None,
        "voiced_fraction": clean(voiced.size / len(f0)) if len(f0) else None,
        "rms_mean": clean(np.sqrt(np.mean(audio**2))),
        "intensity_mean": clean(np.mean(finite)) if finite.size else None,
        "intensity_std": clean(np.std(finite)) if finite.size else None,
        "pause_ratio": clean(pause_time / duration) if duration else None,
        # words per second of VOICED time, not wall-clock. Keeping this separate from
        # pause_ratio is what preserves the fatigue signature (slow AND gappy).
        "articulation_rate": clean(word_count / voiced_time) if voiced_time > 0.3 else None,
        "jitter": clean(jitter),
        "shimmer": clean(shimmer),
        "hnr": clean(np.mean(hnr_values)) if hnr_values.size else None,
        "word_count": word_count,
        # Flags the schema needs.
        # Two independent ways to be unreadable, and both must be checked (C27): too little
        # speech, OR energy that is not speech at all. The second is the one that keeps the
        # UNCERTAIN path honest when a judge uploads static on purpose.
        "insufficient_speech": bool(
            voiced_time < MIN_VOICED_S
            or not voiced.size
            or (voiced.size / len(f0) if len(f0) else 0.0) < MIN_VOICED_FRACTION
        ),
        "low_snr": bool(hnr_values.size and float(np.mean(hnr_values)) < 2.0),
    }


# --- SER -----------------------------------------------------------------------


def _build_audeering_model(model_name: str):
    """audeering's model needs its own head — AutoModel silently gives you the wrong thing.

    The checkpoint is a wav2vec2 encoder plus a small regression head producing
    arousal / dominance / valence. `AutoModel` loads only the encoder, so you end up
    averaging hidden states and every clip returns nearly the same tiny number
    (measured: every clip came back at about -0.007 before this was fixed). The head
    has to be declared explicitly, matching the architecture in the model card.
    """
    import torch
    import torch.nn as nn
    from transformers.models.wav2vec2.modeling_wav2vec2 import (
        Wav2Vec2Model,
        Wav2Vec2PreTrainedModel,
    )

    class RegressionHead(nn.Module):
        def __init__(self, config):
            super().__init__()
            self.dense = nn.Linear(config.hidden_size, config.hidden_size)
            self.dropout = nn.Dropout(config.final_dropout)
            self.out_proj = nn.Linear(config.hidden_size, config.num_labels)

        def forward(self, features):
            x = self.dropout(features)
            x = torch.tanh(self.dense(x))
            x = self.dropout(x)
            return self.out_proj(x)

    class EmotionModel(Wav2Vec2PreTrainedModel):
        # transformers 5 reads this during from_pretrained; 4.x never looks at it. The
        # class declares no tied weights either way — the head is a fresh Linear pair — so
        # an empty mapping is the truthful value rather than a placate-the-loader one.
        # Without it, 5.x raises `'EmotionModel' object has no attribute
        # 'all_tied_weights_keys'` and the SER channel silently becomes unavailable.
        # backend/requirements.txt pins 4.47.1 for the Space; this keeps a laptop that has
        # already moved to 5.x working instead of making the pin a hard requirement.
        all_tied_weights_keys = {}

        def __init__(self, config):
            super().__init__(config)
            self.config = config
            self.wav2vec2 = Wav2Vec2Model(config)
            self.classifier = RegressionHead(config)
            self.init_weights()

        def forward(self, input_values, **kwargs):
            hidden = self.wav2vec2(input_values)[0].mean(dim=1)
            return hidden, self.classifier(hidden)

    return EmotionModel.from_pretrained(model_name)


def load_ser(model_name: str, kind: str):
    from transformers import AutoFeatureExtractor, AutoModelForAudioClassification

    extractor = AutoFeatureExtractor.from_pretrained(model_name)
    if kind == "dimensional":
        model = _build_audeering_model(model_name)
    else:
        # NOTE (C21): checkpoints that ship only pytorch_model.bin cannot be loaded by
        # transformers >= 4.56 unless torch >= 2.6. This machine is an Intel Mac capped
        # at torch 2.2.2 (C19), so superb/hubert-large-superb-er fails locally. It will
        # load fine on the Linux Space. Prefer models with safetensors weights.
        model = AutoModelForAudioClassification.from_pretrained(model_name)
    model.eval()
    return extractor, model


def run_ser(extractor, model, kind: str, audio: np.ndarray, sr: int) -> dict:
    import torch

    inputs = extractor(audio, sampling_rate=sr, return_tensors="pt", padding=True)
    with torch.no_grad():
        outputs = model(**inputs)

    if kind == "dimensional":
        logits = outputs[1] if isinstance(outputs, tuple) else getattr(outputs, "logits", None)
        if logits is None:
            hidden = outputs[0] if isinstance(outputs, tuple) else outputs.last_hidden_state
            logits = hidden.mean(dim=1)
        vector = logits[0].tolist()
        arousal, dominance, valence = (vector + [None, None, None])[:3]
        return {
            "kind": kind,
            "arousal": round(float(arousal), 4) if arousal is not None else None,
            "dominance": round(float(dominance), 4) if dominance is not None else None,
            "valence": round(float(valence), 4) if valence is not None else None,
            "class_probs": None,
        }

    probs = torch.softmax(outputs.logits[0], dim=-1).tolist()
    labels = [model.config.id2label[i].lower() for i in range(len(probs))]
    return {
        "kind": kind,
        "class_probs": {label: round(float(p), 4) for label, p in zip(labels, probs)},
        "arousal": None,
        "valence": None,
        "dominance": None,
    }


# --- main ----------------------------------------------------------------------


def load_clip_context(race_id: str, driver_id: str) -> list[dict]:
    path = CONTEXT_DIR / f"clip_context__{race_id}__{driver_id}.json"
    if not path.exists():
        raise SystemExit(f"missing {path.name} — run scripts/04_ingest_context.py first")
    return json.loads(path.read_text())["clips"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    ap.add_argument("--driver", default="LANNOR01")
    ap.add_argument("--ser", action="store_true", help="also run the SER models (slow on CPU)")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    clips = load_clip_context(args.race, args.driver)
    if args.limit:
        clips = clips[: args.limit]

    ser_models = {}
    if args.ser:
        for name, kind in SER_MODELS:
            print(f"loading {name} ...")
            started = time.time()
            try:
                ser_models[name] = (*load_ser(name, kind), kind)
                print(f"  loaded in {time.time() - started:.1f}s")
            except Exception as exc:  # noqa: BLE001
                print(f"  FAILED: {type(exc).__name__}: {str(exc)[:160]}")

    results, timings = [], []
    for i, clip in enumerate(clips, 1):
        path = CLIPS_DIR / f"{clip['clip_id']}.mp3"
        if not path.exists():
            continue
        started = time.time()
        audio, sr = load_16k_mono(path)
        words = len((clip.get("transcription") or "").split())
        record = {
            "clip_id": clip["clip_id"],
            "lap_number": clip["lap_number"],
            "is_compilation": clip["is_compilation"],
            "transcription": clip.get("transcription", ""),
            "prosody": prosody_features(audio, sr, words),
            "ser": [],
        }

        for name, (extractor, model, kind) in ser_models.items():
            try:
                record["ser"].append({"model_name": name, **run_ser(extractor, model, kind, audio, sr)})
            except Exception as exc:  # noqa: BLE001
                record["ser"].append({"model_name": name, "kind": kind, "error": str(exc)[:200]})

        elapsed = time.time() - started
        timings.append((record["prosody"]["duration_s"], elapsed))
        results.append(record)
        print(f"[{i}/{len(clips)}] lap {str(clip['lap_number']):>3}  "
              f"{record['prosody']['duration_s']:>5.1f}s audio  {elapsed:>5.1f}s compute")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    suffix = "prosody_ser" if args.ser else "prosody"
    out = OUT_DIR / f"features__{args.race}__{args.driver}__{suffix}.json"
    out.write_text(json.dumps({"clips": results}, indent=2) + "\n")
    print(f"\nwrote {out.relative_to(REPO)}  ({len(results)} clips)")

    if timings:
        audio_total = sum(d for d, _ in timings)
        compute_total = sum(t for _, t in timings)
        print(f"\nlatency: {compute_total:.1f}s compute for {audio_total:.1f}s audio "
              f"-> {compute_total / audio_total:.2f}x realtime")
        print(f"  per clip: {compute_total / len(timings):.2f}s average")


if __name__ == "__main__":
    main()

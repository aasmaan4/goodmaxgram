"""C5 / Adversarial Mode — the precomputed grid of degraded readings.

Every hackathon project claims robustness; almost none hand a skeptic the controls. This
script precomputes what happens to a clip's reading as the audio is deliberately wrecked,
so the dashboard can let a judge drag a slider and watch the system degrade toward
UNCERTAIN in real time.

WHY PRECOMPUTED. PRODUCT.md principle 6: the demo must not be able to fail. Scoring one
variant costs a Praat pass plus a wav2vec2 forward pass — seconds, a loaded model, and a
GPU-less laptop on conference wifi. So the whole grid is scored here, offline, and the
panel does a dictionary lookup. There is NO inference at demo time.

WHAT THE FOUR SLIDERS ARE, and why these four. They are the four ways a team radio
recording is actually bad, rather than four ways to make a waveform look wrong:

    noise        the channel is open and the car is loud
    clipping     the driver shouted into a preamp with no headroom
    bitrate      a real MP3 round trip, the codec every broadcast feed has been through
    truncation   the transmission was cut off, or we only caught the tail

`bitrate` is a genuine encode/decode through libsndfile's LAME, not a filter that
approximates one — level 1.0 really is a ~12 kbps MP3. That matters because "we simulated
compression" and "we compressed it" are different claims, and only one of them is true here.

WHAT IS REUSED. Everything that scores: `eval/perturbation.py` already knows how to splice
driver-only audio, hold the session baseline fixed, and run prosody + SER + fusion exactly
the way `scripts/12_score_clips.py` does. This script adds the four graded transforms and
the grid loop, and borrows the rest. The four transforms are deliberately NOT added to
`PERTURBATIONS` in that file: that table drives `make perturb`, the eval report and the
hard-failure gate, and a demo control has no business changing what the accuracy report says.

WHAT THE JUDGE HEARS. The audio written next to each grid point is the SPLICED DRIVER
AUDIO the scorer actually measured, not the original clip with an effect over it. So the
sound coming out of the laptop is the model's input, which is the only version of "hear
what you just did" that is not a re-enactment.

    python scripts/20_perturbation_grid.py                    # the Story Mode beats
    python scripts/20_perturbation_grid.py --no-ser           # fast, prosody only
    python scripts/20_perturbation_grid.py --clip <clip_id>   # one clip
"""

from __future__ import annotations

import argparse
import io
import json
import pathlib
import sys
import time

import numpy as np
import soundfile as sf

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from eval import perturbation as pert  # noqa: E402
from backend import fusion  # noqa: E402

_features = pert._features

FIXTURES_DIR = REPO / "data" / "fixtures"
FEATURES_DIR = REPO / "data" / "features"
AUDIO_OUT = REPO / "data" / "clips" / "perturbed"
STORY_JS = REPO / "frontend" / "src" / "lib" / "story.js"

# Slider stops. Five is enough to show a trend and few enough that the whole grid fits in
# one file the panel can hold in memory; `<input type=range>` steps over the INDEX, so the
# UI never interpolates between two readings it was not given.
LEVELS = [0.0, 0.25, 0.5, 0.75, 1.0]


# --- the four graded transforms ----------------------------------------------
#
# Each is a factory returning fn(audio, sr) -> audio, matching the shape eval/perturbation
# already uses. Level 0.0 is the identity in every one of them, so the level-0 column of
# the grid is the clip's real reading and the sliders all start at the truth.


def add_noise(level: float):
    """White noise mixed in at a falling SNR: 24 dB at the first stop, 0 dB at the last.

    0 dB means the noise carries as much power as the driver does. That is past the point
    where a person can follow the words, which is exactly the point — the reading should
    collapse before the slider runs out, and a judge should be able to hear why.
    """

    def run(audio: np.ndarray, sr: int) -> np.ndarray:
        if level <= 0:
            return audio
        snr_db = 24.0 - 24.0 * level
        speech_power = float(np.mean(audio ** 2))
        if speech_power <= 0:
            return audio
        noise_power = speech_power / (10.0 ** (snr_db / 10.0))
        # Seeded: the same slider position must produce the same reading on every run, or
        # the grid stops describing the clip and starts describing which afternoon it was
        # built on.
        rng = np.random.default_rng(20240721)
        return audio + rng.normal(0.0, np.sqrt(noise_power), size=audio.size)

    return run


def clip_signal(level: float):
    """Hard clipping, then renormalised back to the original peak.

    Renormalising is what makes this a DISTORTION test rather than a loudness test.
    `load_16k_mono()` peak-normalises anyway, so a clipped-and-quieter clip would come back
    at the same amplitude and the only measurable difference would be the harmonics that
    clipping added. This does that explicitly rather than relying on it.
    """

    def run(audio: np.ndarray, sr: int) -> np.ndarray:
        if level <= 0:
            return audio
        peak = float(np.max(np.abs(audio)))
        if peak <= 0:
            return audio
        threshold = peak * (1.0 - 0.95 * level)
        out = np.clip(audio, -threshold, threshold)
        new_peak = float(np.max(np.abs(out))) or 1.0
        return out * (peak / new_peak)

    return run


def codec(level: float):
    """A real MP3 encode and decode, at a bitrate that falls with the level.

    libsndfile 1.2 writes MPEG Layer III, so this is the actual codec rather than a
    low-pass filter standing in for one: at level 1.0 the round trip lands near 12 kbps.
    libsndfile rejects a compression level of exactly 1.0, hence the 0.9 ceiling.

    The decoder returns a slightly different number of samples than it was given — encoder
    delay and frame padding. The result is trimmed or zero-padded back to the original
    length, because the driver segment boundaries `pause_ratio_timeline` reads are measured
    on the original timeline and a drifting length would silently move them.
    """

    def run(audio: np.ndarray, sr: int) -> np.ndarray:
        if level <= 0:
            return audio
        buffer = io.BytesIO()
        sf.write(buffer, audio, sr, format="MP3", subtype="MPEG_LAYER_III",
                 compression_level=0.9 * level)
        buffer.seek(0)
        decoded, _ = sf.read(buffer, dtype="float64", always_2d=False)
        if decoded.ndim > 1:
            decoded = decoded.mean(axis=1)
        if decoded.size >= audio.size:
            return decoded[: audio.size]
        return np.pad(decoded, (0, audio.size - decoded.size))

    return run


def truncate(level: float):
    """Keep the head of the clip and throw the rest away — a transmission cut short.

    At the last stop only a tenth of the speech is left, which is below the 1.5 s of voiced
    time `insufficient_speech` gates on for most of these clips. The correct behaviour then
    is a refusal, and it should arrive because the flag fired rather than because the
    numbers happened to land in the middle.

    The floor is Praat's, not an invention: `to_intensity(minimum_pitch=60)` refuses any
    sound shorter than 6.4 / 60 = 0.107 s, and a clip cut below that raises rather than
    returning a reading. Cutting to just above it keeps the refusal coming from the
    `insufficient_speech` flag — the honest path — instead of from an exception, which is a
    different thing wearing the same answer.
    """
    # 6.4 / pitch floor is Praat's own intensity-window requirement; the 1.4x is margin for
    # the rounding down to whole samples.
    min_seconds = 1.4 * 6.4 / _features.PITCH_FLOOR

    def run(audio: np.ndarray, sr: int) -> np.ndarray:
        if level <= 0:
            return audio
        keep = 1.0 - 0.9 * level
        n = max(int(sr * min_seconds), int(audio.size * keep))
        return audio[: min(n, audio.size)]

    return run


SLIDERS = [
    {
        "name": "noise",
        "label": "Added noise",
        "fn": add_noise,
        "unit": "SNR",
        "stops": ["clean", "18 dB", "12 dB", "6 dB", "0 dB"],
        "why": "an open channel with the car loud behind the driver",
    },
    {
        "name": "clipping",
        "label": "Clipping",
        "fn": clip_signal,
        "unit": "headroom",
        "stops": ["none", "-24%", "-48%", "-71%", "-95%"],
        "why": "shouted into a preamp with no headroom; adds harmonics, not volume",
    },
    {
        "name": "bitrate",
        "label": "Codec bitrate",
        "fn": codec,
        "unit": "MP3",
        "stops": ["none", "~16 kbps", "~13 kbps", "~12 kbps", "~12 kbps"],
        "why": "a real MP3 round trip, the codec a broadcast feed has already been through",
    },
    {
        "name": "truncation",
        "label": "Truncation",
        "fn": truncate,
        "unit": "kept",
        "stops": ["all", "78%", "55%", "33%", "10%"],
        "why": "the transmission was cut off, or we only caught the tail",
    },
]


# --- clip selection -----------------------------------------------------------


def story_clip_ids() -> list[str]:
    """The Story Mode beats, read out of the frontend rather than duplicated here.

    story.js is the list a demo actually walks through, so it is the list worth being able
    to attack. Scanned as text rather than imported, because it is JavaScript; if the
    format ever changes this returns an empty list and main() stops with a message.
    """
    if not STORY_JS.exists():
        return []
    ids = []
    for line in STORY_JS.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("clip_id:"):
            continue
        for quote in ("'", '"'):
            if quote in stripped:
                ids.append(stripped.split(quote)[1])
                break
    return ids


def session_of(clip_id: str) -> tuple[str, str]:
    """(race_id, driver_id) for a clip, from the fixture that already names both."""
    path = FIXTURES_DIR / f"clip__{clip_id}.json"
    if not path.exists():
        raise SystemExit(f"no fixture for {clip_id} — is the id right?")
    identity = json.loads(path.read_text())["identity"]
    return identity["race_id"], identity["driver_id"]


# --- build --------------------------------------------------------------------


def build(race: str, driver: str, wanted: list[str], args) -> int:
    seg_path = FEATURES_DIR / f"segments__{race}__{driver}.json"
    if not seg_path.exists():
        raise SystemExit(f"missing {seg_path.name} — run scripts/09_segment_speakers.py first")

    records = [r for r in json.loads(seg_path.read_text())["clips"] if r["has_driver_speech"]]
    if not records:
        raise SystemExit(f"no driver clips in {seg_path.name}")

    # The real session's populations, exactly as eval/perturbation.py builds them. Held
    # fixed: a perturbed clip is measured against the OTHER clips' untouched values, the
    # same leave-one-out treatment a real clip gets in scripts/12_score_clips.py.
    populations: dict[str, list] = {
        feature: [(r["driver_prosody"] or {}).get(source) for r in records]
        for feature, source in pert.FEATURE_SOURCE.items()
    }

    ser_runner = None
    ser_by_clip: dict[str, dict] = {}
    if not args.no_ser:
        print(f"loading {pert.SER_MODEL} ...")
        started = time.time()
        extractor, model = pert._features.load_ser(pert.SER_MODEL, "dimensional")
        print(f"  loaded in {time.time() - started:.1f}s")

        def ser_runner(audio, sr):  # noqa: F811 — late binding, as in perturbation.py
            return pert._features.run_ser(extractor, model, "dimensional", audio, sr)

        print("scoring the unperturbed session (the SER baseline) ...")
        for record in records:
            got = pert.driver_audio(record)
            if got:
                ser_by_clip[record["clip_id"]] = ser_runner(*got)

    populations["ser_arousal"] = [
        ser_by_clip.get(r["clip_id"], {}).get("arousal") for r in records
    ]
    valences = [
        v for v in (fusion.ser_to_signed(ser_by_clip.get(r["clip_id"], {}).get("valence"))
                    for r in records) if v is not None
    ]
    valence_baseline = float(np.median(valences)) if valences else None
    baseline_n = len(records) - 1

    AUDIO_OUT.mkdir(parents=True, exist_ok=True)
    written = 0

    for index, record in enumerate(records):
        clip_id = record["clip_id"]
        if wanted and clip_id not in wanted:
            continue

        got = pert.driver_audio(record)
        if got is None:
            print(f"  skip {clip_id} — no usable driver audio")
            continue
        audio, sr = got
        words = len((record.get("transcription") or "").split())
        driver_segments = [s for s in record["segments"] if s["channel"] == "driver"]

        def score(buffer: np.ndarray, slot: int = index,
                  segments: list = driver_segments, count: int = words) -> dict:
            return pert.score_variant(buffer, sr, count, populations, slot, ser_runner,
                                      valence_baseline, baseline_n, segments)

        started = time.time()
        baseline = score(audio)
        grid: dict[str, list] = {}

        for slider in SLIDERS:
            points = []
            for step, level in enumerate(LEVELS):
                if step == 0:
                    variant, audio_name = baseline, None
                else:
                    perturbed = slider["fn"](level)(audio, sr)
                    try:
                        variant = score(perturbed)
                    except Exception as exc:  # noqa: BLE001 — see below
                        # Praat refuses some degenerate inputs outright rather than
                        # returning a poor measurement. That is still an answer, and the
                        # honest way to record it is a refusal with a reason — not a gap in
                        # the grid, and not a crash that loses the other nineteen points.
                        print(f"    {slider['name']} @ {level}: unreadable "
                              f"({type(exc).__name__})")
                        variant = {"fused": {
                            "arousal": None,
                            "valence": None,
                            # NO_SIGNAL, not SPLIT: nothing was read, so there were no
                            # channels to disagree with each other.
                            "label": "NO_SIGNAL",
                            "confidence": 0.0,
                            "uncertain_reason": "the analyser could not read this input at all",
                            "contributions": [],
                        }}
                    audio_name = f"{clip_id}__{slider['name']}__{step}.mp3"
                    # 32 kbps mono, matching scripts/14_build_audio_assets.py — the rate
                    # the pipeline resamples to anyway, so nothing the model hears is lost.
                    sf.write(str(AUDIO_OUT / audio_name), perturbed, sr,
                             format="MP3", subtype="MPEG_LAYER_III", compression_level=0.3)
                    written += 1

                points.append({
                    "level": level,
                    "step": step,
                    "stop": slider["stops"][step],
                    "audio": audio_name,
                    **variant["fused"],
                })
            grid[slider["name"]] = points

        payload = {
            "clip_id": clip_id,
            "race_id": race,
            "driver_id": driver,
            "levels": LEVELS,
            "sliders": [
                {k: s[k] for k in ("name", "label", "unit", "stops", "why")} for s in SLIDERS
            ],
            # The flags belong to the clip, not to a grid point: StatePanel renders them
            # beside the label and they describe the recording rather than the reading.
            "flags": {
                "low_snr": bool(baseline["prosody"].get("low_snr", False)),
                "insufficient_speech": bool(baseline["prosody"].get("insufficient_speech", False)),
            },
            "baseline": baseline["fused"],
            "grid": grid,
            "ser": not args.no_ser,
            "source": (
                "scripts/20_perturbation_grid.py — perturbations applied to the spliced "
                "driver audio and re-scored through backend/fusion.py against the session's "
                "own untouched baseline. Precomputed: no inference at demo time."
            ),
        }
        (FIXTURES_DIR / f"perturb__{clip_id}.json").write_text(
            json.dumps(payload, indent=2) + "\n"
        )

        base = payload["baseline"]
        worst = min(
            (p for s in grid.values() for p in s),
            key=lambda p: p["confidence"] if p["confidence"] is not None else 1.0,
        )
        print(
            f"  {clip_id[-15:]}  {base['label']} {base['confidence']:.2f}"
            f" -> worst {worst['label']} {worst['confidence']:.2f}"
            f"   {len(LEVELS) * len(SLIDERS)} points, {time.time() - started:.0f}s"
        )

    return written


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", action="append",
                    help="clip_id; repeatable. Default: the Story Mode beats")
    ap.add_argument("--no-ser", action="store_true",
                    help="prosody only — fast, but the baseline will not match the fixture")
    args = ap.parse_args()

    wanted = args.clip or story_clip_ids()
    if not wanted:
        raise SystemExit("no clips selected, and no clip_id found in frontend/src/lib/story.js")

    # Grouped by session: the populations and the SER model load once per driver-weekend
    # rather than once per clip.
    by_session: dict[tuple[str, str], list[str]] = {}
    for clip_id in wanted:
        by_session.setdefault(session_of(clip_id), []).append(clip_id)

    print(f"{len(wanted)} clip(s) x {len(SLIDERS)} sliders x {len(LEVELS)} levels")
    written = 0
    for (race, driver), clips in by_session.items():
        print(f"\n=== {race} / {driver} ===")
        written += build(race, driver, clips, args)

    print(f"\nwrote {written} perturbed clips -> {AUDIO_OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()

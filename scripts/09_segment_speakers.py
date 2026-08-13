"""Part 3 / issue #6 — SEGMENT-level driver/engineer separation.

Why this exists, when scripts/08_speaker_channel.py already classifies clips.

08 labels a whole clip `driver`, `engineer` or `mixed`. That is a blunt instrument: an
exchange where Norris says four words and the engineer says thirty gets labelled
`engineer`, and Norris's four words are discarded. On the 2024 Hungarian session that
leaves driver-only n at about 4 — below the 8 our own baseline rule requires, which means
the correlation engine cannot carry any weight.

This script recovers the discarded speech. Same physical premise as 08 — the two voices
arrive over different transmission channels — but applied to SPEECH RUNS inside each clip
rather than to the clip as a whole.

    1. gate intensity against each clip's own peak to find speech runs
    2. take mean SPECTRAL CENTROID over each run
    3. pool every run in the session and 2-means that distribution ONCE, globally
    4. high-centroid cluster = driver, low = engineer
    5. concatenate each clip's driver runs and re-derive prosody on that audio alone

Step 2 is NOT HNR, which is what 08 uses and what this script was first written around.
HNR works at clip level and collapses at segment level — within-clip spread (median
3.76 dB) is as large as the between-speaker gap (4.27 dB), so it ends up splitting loud
moments from quiet ones inside a single speaker. Full reasoning and the measurements that
killed it are in spectral_centroid() below.

Result on 2024 Hungarian / Norris: clips with usable driver speech go from 5 to 8, not to
the 15-20 originally hoped for. HNR — which is NOT used for the assignment and is
therefore an independent check — separates the two resulting populations cleanly at
2.62 vs 7.15. Pitch does not separate them (141.0 vs 142.6 Hz), which is a genuine
weakness in the evidence and is reported as such rather than omitted.

Clustering is global, not per-clip, on purpose. A clip containing only engineer speech has
no internal contrast to cluster against, so a per-clip 2-means would happily split clean
speech into "driver" and "engineer" halves and invent a driver who was never there.

Deliberately NOT diarisation. pyannote is gated and slow, and true speaker diarisation is
out of scope at this timescale. This is channel separation: it distinguishes two
transmission paths, not two identities. Two drivers on the same radio link would be
indistinguishable to it. That limitation is real and is reported, not hidden.

    python scripts/09_segment_speakers.py
    python scripts/09_segment_speakers.py --explain
"""

from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys

import numpy as np
import parselmouth

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from importlib import import_module

_features = import_module("07_extract_features")
load_16k_mono = _features.load_16k_mono
prosody_features = _features.prosody_features
PITCH_FLOOR = _features.PITCH_FLOOR
SILENCE_REL_DB = _features.SILENCE_REL_DB

REPO = pathlib.Path(__file__).resolve().parent.parent
CLIPS_DIR = REPO / "data" / "clips"
CONTEXT_DIR = REPO / "data" / "context"
OUT_DIR = REPO / "data" / "features"

# A speech run shorter than this is a syllable or a click, not a turn. Praat's harmonicity
# window is ~4 pitch periods, so below roughly 0.3s the HNR estimate is too noisy to
# cluster on anyway.
MIN_SEGMENT_S = 0.35

# Runs separated by less than this and assigned the same channel are one turn that briefly
# dipped below the intensity gate.
MERGE_GAP_S = 0.25

# A clip needs at least this much driver speech before its prosody is worth deriving.
MIN_DRIVER_SPEECH_S = 0.8

# 2-means seeds, in Hz of spectral centroid. Taken from the text-only-labelled clips —
# engineer clips fall in 1014-1697 Hz, the one clean driver clip at 2383 Hz. Seeding
# rather than random-starting keeps the assignment reproducible run to run.
#
# NOTE the direction: LOW centroid is the ENGINEER (clean headset), HIGH is the DRIVER
# (broadband engine and wind noise). This is inverted relative to the HNR convention in
# scripts/08_speaker_channel.py, where low HNR meant driver. Both describe the same
# physics; getting the sign backwards here silently swaps the two speakers.
SEED_ENGINEER, SEED_DRIVER = 1240.0, 2380.0


# --- segmentation ---------------------------------------------------------------


def speech_runs(sound: parselmouth.Sound) -> list[tuple[float, float]]:
    """Contiguous spans above this clip's own intensity gate.

    Gating relative to peak rather than at a fixed dB is what makes this survive engine
    noise — the noise floor moves between clips, so a fixed gate calls an entire clip
    "speech" on one and nothing on another.
    """
    intensity = sound.to_intensity(minimum_pitch=PITCH_FLOOR)
    values = intensity.values[0]
    times = intensity.xs()

    finite = values[np.isfinite(values)]
    if not finite.size:
        return []
    # Praat emits large negative dB for near-silent frames, not inf, so clamp to the
    # usable dynamic range of race radio before taking a peak.
    finite = finite[finite > (np.max(finite) - 60.0)]
    if not finite.size:
        return []

    mask = values > (np.max(finite) - SILENCE_REL_DB)
    step = intensity.get_time_step()

    runs, start = [], None
    for i, is_speech in enumerate(mask):
        if is_speech and start is None:
            start = times[i]
        elif not is_speech and start is not None:
            if times[i] - start >= MIN_SEGMENT_S:
                runs.append((start, times[i]))
            start = None
    if start is not None and times[-1] - start >= MIN_SEGMENT_S:
        runs.append((start, times[-1] + step))
    return runs


def segment_hnr(sound: parselmouth.Sound, runs: list[tuple[float, float]]) -> list[float | None]:
    """Mean harmonicity within each run. One analysis for the clip, sliced per run.

    Retained as a REPORTED secondary only. HNR is not used to assign channels — see
    spectral_centroid() for why it was demoted.
    """
    harmonicity = sound.to_harmonicity_cc(minimum_pitch=PITCH_FLOOR)
    values = harmonicity.values[0]
    times = harmonicity.xs()

    out: list[float | None] = []
    for start, end in runs:
        window = values[(times >= start) & (times < end)]
        window = window[window > -200]  # Praat's undefined-frame sentinel
        out.append(float(np.mean(window)) if window.size else None)
    return out


# Spectral analysis window. 512 samples at 16 kHz is 32 ms — long enough to resolve the
# codec passband edge, short enough that a run of 0.35s still yields ~20 frames.
FFT_N = 512
FFT_HOP = 256
FRAME_ENERGY_FLOOR = 0.02  # relative to the loudest frame in the run


def spectral_centroid(audio: np.ndarray, sr: int, runs: list[tuple[float, float]]) -> list[float | None]:
    """Mean spectral centroid per run, over that run's loudest frames.

    Why this replaced HNR as the channel discriminator.

    HNR looked like the right signal at clip level (2-means gave 4.28 / 7.74, separation
    ratio 1.51). At SEGMENT level it collapses: measured within-clip HNR spread is a
    median of 3.76 dB against a between-cluster gap of 4.27 dB. Within-speaker variation
    is the same size as the between-speaker difference, so a global HNR threshold splits
    loud clean moments from quiet noisy ones INSIDE one speaker rather than splitting the
    two speakers. The proof it fails: of the speech inside clips that clip-level
    classification confidently called `engineer`, an HNR threshold labelled 54% of it
    `driver`, and the resulting driver/engineer prosody distributions were identical
    (articulation_rate 3.660 vs 3.666, pause_ratio 0.004 vs 0.004).

    Spectral centroid is a property of the transmission path rather than of the moment.
    The driver's helmet mic carries broadband engine and wind noise, which pushes energy
    upward; the engineer's pit-wall headset is clean and band-limited. Measured on
    text-only labels — acoustically independent, so not circular — the engineer band is
    tight at 1014-1697 Hz across 11 clips, and the one clip with unambiguous driver-only
    text markers sits at 2383 Hz, above every engineer clip.

    Note the direction is the OPPOSITE of the naive codec story: the driver has MORE
    high-frequency energy, not less, because noise is broadband. Same underlying physics
    as low HNR, measured more stably.
    """
    window = np.hanning(FFT_N)
    freqs = np.fft.rfftfreq(FFT_N, 1 / sr)

    out: list[float | None] = []
    for start, end in runs:
        chunk = audio[int(start * sr) : int(end * sr)]
        frames = [chunk[i : i + FFT_N] for i in range(0, len(chunk) - FFT_N, FFT_HOP)]
        if len(frames) < 5:
            out.append(None)
            continue
        energy = np.array([np.sum(f**2) for f in frames])
        keep = energy > (np.max(energy) * FRAME_ENERGY_FLOOR)
        frames = [f for f, k in zip(frames, keep) if k]
        if len(frames) < 5:
            out.append(None)
            continue
        spectrum = np.abs(np.fft.rfft(np.array(frames) * window, axis=1)) ** 2
        total = spectrum.sum(axis=1) + 1e-12
        out.append(float(np.mean((spectrum * freqs).sum(axis=1) / total)))
    return out


# --- clustering -----------------------------------------------------------------


def two_means(points: list[float], seeds: tuple[float, float], iterations: int = 50) -> tuple[float, float]:
    """1-D Lloyd's algorithm. Seeded, so the split is reproducible across runs."""
    low, high = seeds
    for _ in range(iterations):
        below = [p for p in points if abs(p - low) <= abs(p - high)]
        above = [p for p in points if abs(p - low) > abs(p - high)]
        if not below or not above:
            break
        new_low, new_high = statistics.fmean(below), statistics.fmean(above)
        if abs(new_low - low) < 1e-6 and abs(new_high - high) < 1e-6:
            low, high = new_low, new_high
            break
        low, high = new_low, new_high
    return low, high


def separation_ratio(points: list[float], low: float, high: float) -> float:
    """Between-cluster spread over within-cluster spread. Below ~1.0 means no real split."""
    below = [p for p in points if abs(p - low) <= abs(p - high)]
    above = [p for p in points if abs(p - low) > abs(p - high)]
    if len(below) < 2 or len(above) < 2:
        return 0.0
    within = statistics.fmean([statistics.pstdev(below), statistics.pstdev(above)])
    return (high - low) / within if within else 0.0


# --- assembly -------------------------------------------------------------------


def merge_adjacent(segments: list[dict]) -> list[dict]:
    """Join same-channel runs split by a brief dip below the gate."""
    if not segments:
        return []
    merged = [dict(segments[0])]
    for seg in segments[1:]:
        last = merged[-1]
        if seg["channel"] == last["channel"] and seg["start"] - last["end"] <= MERGE_GAP_S:
            last["end"] = seg["end"]
            for key in ("hnr", "centroid"):
                pooled = last.get(f"_{key}", [last[key]]) + [seg[key]]
                last[f"_{key}"] = pooled
                usable = [v for v in pooled if v is not None]
                last[key] = round(statistics.fmean(usable), 3) if usable else None
        else:
            merged.append(dict(seg))
    for seg in merged:
        seg.pop("_hnr", None)
        seg.pop("_centroid", None)
        # Praat time axes are numpy floats; round() keeps the numpy type, which then
        # produces np.bool_ on comparison and breaks json.dumps. Coerce here, once.
        seg["start"] = round(float(seg["start"]), 3)
        seg["end"] = round(float(seg["end"]), 3)
        seg["duration_s"] = round(seg["end"] - seg["start"], 3)
    return merged


def concat_segments(audio: np.ndarray, sr: int, segments: list[dict]) -> np.ndarray:
    """Splice one channel's audio into a single signal for prosody.

    Splicing creates artificial discontinuities at the joins. That inflates jitter and
    shimmer slightly, so those two are reported for driver audio but are not used as
    fusion inputs — see the note written into the output file.
    """
    pieces = [audio[int(s["start"] * sr) : int(s["end"] * sr)] for s in segments]
    pieces = [p for p in pieces if p.size]
    return np.concatenate(pieces) if pieces else np.array([])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    ap.add_argument("--driver", default="LANNOR01")
    ap.add_argument("--explain", action="store_true")
    args = ap.parse_args()

    context_path = CONTEXT_DIR / f"clip_context__{args.race}__{args.driver}.json"
    if not context_path.exists():
        raise SystemExit(f"missing {context_path.name} — run scripts/04_ingest_context.py first")
    clips = [c for c in json.loads(context_path.read_text())["clips"] if not c["is_compilation"]]

    # Pass 1 — segment every clip and pool the HNR distribution.
    print(f"pass 1: segmenting {len(clips)} non-compilation clips")
    per_clip = []
    for clip in clips:
        path = CLIPS_DIR / f"{clip['clip_id']}.mp3"
        if not path.exists():
            continue
        audio, sr = load_16k_mono(path)
        sound = parselmouth.Sound(audio, sampling_frequency=sr)
        runs = speech_runs(sound)
        hnrs = segment_hnr(sound, runs)
        centroids = spectral_centroid(audio, sr, runs)
        per_clip.append({
            "clip": clip,
            "audio": audio,
            "sr": sr,
            "runs": [
                {
                    "start": round(s, 3),
                    "end": round(e, 3),
                    "hnr": None if h is None else round(h, 3),
                    "centroid": None if c is None else round(c, 1),
                }
                for (s, e), h, c in zip(runs, hnrs, centroids)
            ],
        })

    pool = [r["centroid"] for c in per_clip for r in c["runs"] if r["centroid"] is not None]
    if len(pool) < 4:
        raise SystemExit(f"only {len(pool)} usable segments — cannot cluster")

    engineer_centre, driver_centre = two_means(pool, (SEED_ENGINEER, SEED_DRIVER))
    ratio = separation_ratio(pool, engineer_centre, driver_centre)
    boundary = (engineer_centre + driver_centre) / 2

    print(f"\n{len(pool)} speech segments across {len(per_clip)} clips")
    print(f"segment-level 2-means on spectral centroid:")
    print(f"  {engineer_centre:.0f} Hz (engineer) / {driver_centre:.0f} Hz (driver)")
    print(f"separation ratio: {ratio:.2f}   decision boundary: {boundary:.0f} Hz")
    # C30. A ratio of exactly 0.0 is not a weak split, it is a DEGENERATE one: `two_means`
    # breaks out when a cluster empties and returns its seeds untouched, and
    # `separation_ratio` returns 0.0 when either side holds fewer than two points. Both
    # happen when every segment in a session lands on one side of the seeded boundary.
    #
    # The consequence used to be silent and severe. Every segment was labelled `engineer`,
    # the session produced zero driver clips, and `12_score_clips` wrote nothing while
    # reporting success — the corpus sweep recorded two weekends (2023 Monaco / Sainz and
    # 2024 Australian / Norris) as "ok" when they had in fact produced no usable output at
    # all. A pipeline that yields nothing must say so.
    #
    # Deliberately NOT fixed by re-seeding or by forcing a split at, say, the median. Both
    # would manufacture a driver/engineer boundary out of a distribution that does not
    # contain one, and every downstream number would then rest on invented speech. The
    # honest outcome is that this session's radio cannot be separated by this method.
    if ratio == 0.0 or driver_centre == SEED_DRIVER:
        raise SystemExit(
            f"separation degenerate for {args.race} / {args.driver}: one cluster is empty, so "
            f"every segment would be labelled a single channel (centres "
            f"{engineer_centre:.0f}/{driver_centre:.0f} Hz are the untouched seeds, ratio "
            f"{ratio:.2f}). Refusing to emit a session whose speaker assignment is an "
            f"artefact of the seeds rather than of the audio."
        )
    if ratio < 1.0:
        print("  WARNING: ratio below 1.0 — the two clusters overlap more than they separate.")
        print("  Treat every assignment below as unreliable and prefer the multi-race fallback.")

    # Pass 2 — assign, merge, re-derive prosody on driver audio only.
    print("\npass 2: assigning segments and re-deriving driver prosody")
    records = []
    for entry in per_clip:
        clip, audio, sr = entry["clip"], entry["audio"], entry["sr"]
        for run in entry["runs"]:
            # HIGH centroid = driver. See the note on SEED_ENGINEER/SEED_DRIVER — this
            # sign is inverted relative to the HNR rule in 08.
            run["channel"] = (
                "unknown" if run["centroid"] is None
                else ("driver" if run["centroid"] > boundary else "engineer")
            )
        segments = merge_adjacent(entry["runs"])

        driver_segments = [s for s in segments if s["channel"] == "driver"]
        engineer_segments = [s for s in segments if s["channel"] == "engineer"]
        driver_s = round(sum(s["duration_s"] for s in driver_segments), 3)
        engineer_s = round(sum(s["duration_s"] for s in engineer_segments), 3)

        record = {
            "clip_id": clip["clip_id"],
            "lap_number": clip["lap_number"],
            "transcription": clip.get("transcription", ""),
            "segments": segments,
            "driver_speech_s": driver_s,
            "engineer_speech_s": engineer_s,
            "has_driver_speech": driver_s >= MIN_DRIVER_SPEECH_S,
            "driver_prosody": None,
            "engineer_prosody": None,
        }

        total_words = len((clip.get("transcription") or "").split())
        total_speech = driver_s + engineer_s

        for channel, segs, seconds in (
            ("driver", driver_segments, driver_s),
            ("engineer", engineer_segments, engineer_s),
        ):
            if seconds < MIN_DRIVER_SPEECH_S:
                continue
            spliced = concat_segments(audio, sr, segs)
            if spliced.size < sr * 0.5:
                continue
            share = (seconds / total_speech) if total_speech else 0.0
            derived = prosody_features(spliced, sr, round(total_words * share))

            # Two features are NOT recoverable at segment level and are nulled rather
            # than reported, because both are degenerate here:
            #
            # articulation_rate — no per-segment transcript exists, so words have to be
            #   apportioned by share of speech time. That makes the rate algebraically
            #   identical for both channels: (words x share) / (share x total_speech)
            #   cancels to words/total_speech regardless of channel. The first run of
            #   this script duly reported driver 3.588 vs engineer 3.592, which is not a
            #   null result, it is arithmetic. Recovering it needs a real per-segment
            #   transcript (forced alignment or windowed Whisper).
            #
            # pause_ratio — splicing concatenates speech runs and deletes the silence
            #   between them, so the measure is ~0 by construction. Pauses must be
            #   measured on the original timeline; see driver_pause_ratio below.
            for degenerate in ("articulation_rate", "pause_ratio"):
                derived[degenerate] = None

            # Pauses on the ORIGINAL timeline: gaps between consecutive same-channel
            # segments, over the span from this channel's first to last speech. This is
            # the honest version of the measure splicing destroyed.
            if len(segs) >= 2:
                span = segs[-1]["end"] - segs[0]["start"]
                gaps = sum(b["start"] - a["end"] for a, b in zip(segs, segs[1:]))
                derived["pause_ratio_timeline"] = round(gaps / span, 4) if span > 0 else None
            else:
                derived["pause_ratio_timeline"] = None

            record[f"{channel}_prosody"] = {
                **derived,
                "word_count_estimated": True,
                "segments_spliced": len(segs),
            }

        records.append(record)

    # --- reporting ---------------------------------------------------------------
    with_driver = [r for r in records if r["has_driver_speech"]]
    print(f"\n=== result ===")
    print(f"clips with usable driver speech: {len(with_driver)} / {len(records)}")
    print(f"  (clip-level classification in 08 found 5)")
    print(f"total driver speech: {sum(r['driver_speech_s'] for r in records):.1f}s")
    print(f"total engineer speech: {sum(r['engineer_speech_s'] for r in records):.1f}s")

    def dist(channel: str, metric: str) -> tuple[float, float, int] | None:
        values = [
            r[f"{channel}_prosody"][metric]
            for r in records
            if r.get(f"{channel}_prosody") and r[f"{channel}_prosody"].get(metric) is not None
        ]
        if len(values) < 2:
            return None
        return statistics.fmean(values), statistics.pstdev(values), len(values)

    print(f"\n=== driver vs engineer prosody — the validity check ===")
    print("If separation worked, these distributions should differ.\n")
    print(f"  {'metric':<20} {'driver':>22}  {'engineer':>22}")
    for metric in ("hnr", "rms_mean", "f0_mean", "f0_std", "intensity_std", "pause_ratio_timeline"):
        d, e = dist("driver", metric), dist("engineer", metric)
        fmt = lambda s: f"{s[0]:>8.3f} ±{s[1]:<6.3f} n={s[2]:<3}" if s else f"{'—':>22}"
        print(f"  {metric:<20} {fmt(d)}  {fmt(e)}")

    if args.explain:
        print("\n=== per-clip segments ===")
        for record in records:
            print(f"\n  lap {record['lap_number']}  driver {record['driver_speech_s']}s / "
                  f"engineer {record['engineer_speech_s']}s")
            for seg in record["segments"]:
                hnr = "  n/a" if seg["hnr"] is None else f"{seg['hnr']:5.2f}"
                print(f"    {seg['start']:>6.2f}-{seg['end']:>6.2f}  hnr {hnr}  {seg['channel']}")
            print(f"    \"{record['transcription'][:70]}\"")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"segments__{args.race}__{args.driver}.json"
    out.write_text(json.dumps({
        "race_id": args.race,
        "driver_id": args.driver,
        "method": "global 2-means over per-segment spectral centroid",
        "cluster_centres_hz": {"engineer": round(engineer_centre, 1), "driver": round(driver_centre, 1)},
        "decision_boundary_hz": round(boundary, 1),
        "separation_ratio": round(ratio, 3),
        "segments_pooled": len(pool),
        "caveats": [
            "Channel separation, not diarisation — it distinguishes transmission paths, "
            "not identities. Two speakers on the same radio link are indistinguishable.",
            "articulation_rate on segment prosody is an estimate: words are apportioned by "
            "share of speech time because no per-segment transcript exists.",
            "Splicing segments creates joins that slightly inflate jitter and shimmer. "
            "Do not use those two as fusion inputs on segment-derived prosody.",
        ],
        "clips": records,
    }, indent=2) + "\n")
    print(f"\nwrote {out.relative_to(REPO)}")


if __name__ == "__main__":
    main()

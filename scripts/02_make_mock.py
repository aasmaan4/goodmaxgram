"""Part 1 / issue #4 — generate data/mock_response.json and data/mock_session.json.

The frontend builds against these for the whole event, so they must match
docs/schema.md exactly and carry realistic magnitudes.

Two kinds of value live in the output, and the distinction matters:

  REAL         — pulled from the dataset and the cached OpenF1 responses. Clip ids,
                 timestamps, lap numbers, lap and sector durations, transcripts,
                 race-control messages. These are true.
  ILLUSTRATIVE — model outputs we have not computed yet: prosody, SER, sentiment,
                 fusion. Plausible magnitudes with internally consistent arithmetic,
                 so the UI is designed around realistic data.

Every illustrative field is marked in `meta.illustrative_fields` in the output, and
`meta.is_mock` is true. Nothing here is a result. Do not quote these numbers.

    python scripts/02_make_mock.py
"""

from __future__ import annotations

import bisect
import importlib.util
import json
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT_CLIP = REPO / "data" / "mock_response.json"
OUT_SESSION = REPO / "data" / "mock_session.json"

RACE = "2024_Hungarian_Grand_Prix"
DRIVER = "LANNOR01"
SESSION_KEY = 9566
MEETING_KEY = 1241
DRIVER_NUMBER = 4

# The demo clip: Norris, lap 59, mid tyre-saving argument. Short, flat, resigned —
# our FATIGUED showcase. See docs/part0-findings.md section 3.
FEATURE_CLIP_INDEX = 24

SCHEMA_VERSION = "1.0.0"


def _load_join_helpers():
    """Reuse parse_utc() and the caching openf1() from the verification script."""
    spec = importlib.util.spec_from_file_location("vj", REPO / "scripts" / "01_verify_join.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vj = _load_join_helpers()


# --- illustrative model outputs ------------------------------------------------
# Weights match the fusion design in PLAN.md Part 4. Contributions are exact
# (weight * z) because the fusion layer is linear — that is the whole point of the
# interpretability panel, so the mock must satisfy the same arithmetic.

AROUSAL_TERMS = [
    # feature,             weight,  z
    ("ser_activation",      0.40, -1.05),
    ("f0_std",              0.25, -0.90),
    ("articulation_rate",   0.20, -1.40),
    ("rms_mean",            0.15, -1.10),
    ("pause_ratio",        -0.10,  1.60),  # more silence -> less activation
]

SER_VALENCE = -0.38
TEXT_SENTIMENT = -0.46

PROSODY_ILLUSTRATIVE = {
    #                     raw,      z
    "f0_mean":           (114.6, -1.22),
    "f0_std":            (17.8,  -0.90),
    "articulation_rate": (3.05,  -1.40),
    "pause_ratio":       (0.42,   1.60),
    "rms_mean":          (0.031, -1.10),
    "jitter":            (1.94,   0.41),
    "shimmer":           (7.21,   0.53),
}

ILLUSTRATIVE_FIELDS = [
    "prosody.*",
    "ser[*]",
    "text_sentiment",
    "fusion.*",
    "transcript.asr_agreement",
    "transcript.segments[*].no_speech_prob",
    "context.lap_delta",
    "context.brake_variance",
    "context.throttle_variance",
    "correlation.*",
    "cross_check.*",
    "alerts[*].evidence",
]


def build_fusion() -> dict:
    contributions = [
        {
            "feature": feature,
            "weight": weight,
            "z": z,
            "signed_contribution": round(weight * z, 4),
        }
        for feature, weight, z in AROUSAL_TERMS
    ]
    arousal = round(sum(c["signed_contribution"] for c in contributions), 4)
    valence = round(0.5 * SER_VALENCE + 0.5 * TEXT_SENTIMENT, 4)

    # Quadrant thresholds per PLAN.md Part 4.
    if arousal > 0.5 and valence < 0:
        label = "STRESSED"
    elif arousal < -0.5 and valence < 0:
        label = "FATIGUED"
    elif arousal > 0.5 and valence >= 0:
        label = "ENERGISED"
    else:
        label = "CALM"

    return {
        "arousal": arousal,
        "valence": valence,
        "label": label,
        "confidence": 0.68,
        "contributions": contributions,
    }


def build_prosody() -> dict:
    return {
        name: {"raw": raw, "z": z} for name, (raw, z) in PROSODY_ILLUSTRATIVE.items()
    }


def lap_lookup(laps: list[dict]) -> tuple[list, list]:
    usable = [lap for lap in laps if lap.get("date_start")]
    usable.sort(key=lambda x: x["date_start"])
    return usable, [vj.parse_utc(lap["date_start"]) for lap in usable]


def main() -> None:
    clips = vj.load_clips(RACE, DRIVER)
    laps_raw = vj.openf1("laps", session_key=SESSION_KEY, driver_number=DRIVER_NUMBER)
    race_control = vj.openf1("race_control", session_key=SESSION_KEY)
    laps, starts = lap_lookup(laps_raw)

    clip = clips[FEATURE_CLIP_INDEX]
    idx = bisect.bisect_right(starts, clip["ts"]) - 1
    lap = laps[idx]
    lap_number = lap["lap_number"]

    nearby = [
        {
            "lap_number": m.get("lap_number"),
            "category": m.get("category"),
            "flag": m.get("flag"),
            "scope": m.get("scope"),
            "message": m.get("message"),
        }
        for m in race_control
        if m.get("lap_number") and abs(m["lap_number"] - lap_number) <= 2
    ]

    fusion = build_fusion()

    clip_payload = {
        "identity": {
            "clip_id": clip["id"],
            "driver_id": clip["driver_id"],
            "driver_number": DRIVER_NUMBER,
            "driver_acronym": "NOR",
            "driver_full_name": "Lando Norris",
            "team_name": "McLaren",
            "headshot_url": None,
            "grand_prix": "2024 Hungarian Grand Prix",
            "race_id": RACE,
            "session_key": SESSION_KEY,
            "meeting_key": MEETING_KEY,
            "session_date": "2024-07-21",
            "message_timestamp_utc": clip["ts"].isoformat(),
            "duration_s": 4.6,
            "lap_number": lap_number,
            "lap_assignment_confidence": "high",
        },
        "transcript": {
            "text": clip["transcription"],
            "source_model": "openai/whisper-small",
            "segments": [
                {"start": 0.0, "end": 2.1, "text": "Turn four, turn eleven.", "no_speech_prob": 0.04},
                {"start": 2.4, "end": 4.6, "text": " It's gonna get boring.", "no_speech_prob": 0.07},
            ],
            "dataset_transcription": clip["transcription"],
            "asr_agreement": 0.94,
        },
        "prosody": build_prosody(),
        "ser": [
            {
                "model_name": "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim",
                "kind": "dimensional",
                "class_probs": None,
                "arousal": 0.31,
                "valence": 0.42,
                "dominance": 0.38,
            },
            {
                "model_name": "superb/hubert-large-superb-er",
                "kind": "categorical",
                "class_probs": {"ang": 0.11, "hap": 0.06, "neu": 0.55, "sad": 0.28},
                "arousal": None,
                "valence": None,
                "dominance": None,
            },
        ],
        "text_sentiment": {
            "score": TEXT_SENTIMENT,
            "model_name": "cardiffnlp/twitter-roberta-base-sentiment-latest",
        },
        "fusion": fusion,
        "context": {
            "lap_duration": lap.get("lap_duration"),
            "lap_delta": 0.38,
            "sector_durations": [
                lap.get("duration_sector_1"),
                lap.get("duration_sector_2"),
                lap.get("duration_sector_3"),
            ],
            "is_pit_out_lap": bool(lap.get("is_pit_out_lap")),
            "pit_duration": None,
            "compound": "HARD",
            "tyre_age": 13,
            "stint_number": 3,
            "active_flag": "GREEN",
            "race_control_nearby": nearby,
            "track_temp": 48.2,
            "air_temp": 31.4,
            "rainfall": False,
            "position": 1,
            "gap_ahead": None,
            "gap_behind": 2.41,
            "under_pressure": False,
            "brake_variance": 0.084,
            "throttle_variance": 0.121,
        },
        "flags": {
            "whisper_hallucination_suspected": False,
            "low_snr": False,
            "baseline_unstable": False,
            "insufficient_speech": False,
            "confounded": False,
        },
        "meta": {
            "schema_version": SCHEMA_VERSION,
            "is_mock": True,
            "illustrative_fields": ILLUSTRATIVE_FIELDS,
            "warning": (
                "MOCK DATA. Identity, transcript, lap and race-control values are real; "
                "all model outputs are illustrative placeholders. Do not quote these numbers."
            ),
            "model_versions": {
                "asr": "openai/whisper-small",
                "ser_dimensional": "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim",
                "ser_categorical": "superb/hubert-large-superb-er",
                "text_sentiment": "cardiffnlp/twitter-roberta-base-sentiment-latest",
                "vad": "snakers4/silero-vad",
            },
            "weights_hash": "mock-0000000",
            "data_sources": {
                "audio": "MikCil/f1-team-radio (CC BY 4.0)",
                "context": "OpenF1 api.openf1.org/v1 (unofficial)",
            },
            "computed_at": "2024-07-21T14:25:40+00:00",
        },
    }

    OUT_CLIP.write_text(json.dumps(clip_payload, indent=2) + "\n")
    print(f"wrote {OUT_CLIP.relative_to(REPO)}  (clip {clip['id']}, lap {lap_number})")

    # --- session-level payload ------------------------------------------------
    # Every clip gets a summary row so the frontend can build the scatter trail,
    # the lap chart, and Replay Mode without a backend.
    labels_cycle = ["CALM", "STRESSED", "FATIGUED", "CALM", "ENERGISED"]
    clip_rows, lap_rows = [], []

    for i, c in enumerate(clips):
        j = bisect.bisect_right(starts, c["ts"]) - 1
        if j < 0 or j >= len(laps):
            continue
        ln = laps[j]["lap_number"]
        # Deterministic pseudo-values — no RNG, so the mock is stable across runs.
        arousal = round(((i * 37) % 21 - 10) / 6.0, 3)
        valence = round(((i * 53) % 17 - 8) / 9.0, 3)
        clip_rows.append(
            {
                "clip_id": c["id"],
                "message_timestamp_utc": c["ts"].isoformat(),
                "lap_number": ln,
                "label": labels_cycle[i % len(labels_cycle)],
                "arousal": arousal,
                "valence": valence,
                "confidence": round(0.55 + ((i * 13) % 35) / 100.0, 2),
                "duration_s": round(3.0 + ((i * 7) % 90) / 10.0, 1),
                "text_preview": (c["transcription"] or "")[:80],
            }
        )

    for k, lap in enumerate(laps):
        lap_rows.append(
            {
                "lap_number": lap["lap_number"],
                # Replay Mode (#11) advances laps, radio and context off ONE UTC clock.
                # Without a lap timestamp the frontend would have to guess lap boundaries
                # from durations, and drift against the clip timestamps as it went.
                "date_start": lap.get("date_start"),
                "lap_duration": lap.get("lap_duration"),
                "lap_delta": round(((k * 29) % 19 - 9) / 10.0, 2),
                "compound": "SOFT" if lap["lap_number"] <= 18 else ("MEDIUM" if lap["lap_number"] <= 45 else "HARD"),
                "tyre_age": lap["lap_number"] if lap["lap_number"] <= 18 else (lap["lap_number"] - 18 if lap["lap_number"] <= 45 else lap["lap_number"] - 45),
                "active_flag": "GREEN",
                "position": 1 if lap["lap_number"] > 45 else 2,
                "gap_ahead": None if lap["lap_number"] > 45 else 1.8,
            }
        )

    session_payload = {
        "identity": clip_payload["identity"] | {"clip_id": None, "lap_number": None},
        "clips": clip_rows,
        "laps": lap_rows,
        "correlation": {
            "lead_lag": [
                {"offset_laps": -3, "r": 0.08, "n": 21, "permutation_p": 0.71},
                {"offset_laps": -2, "r": 0.14, "n": 22, "permutation_p": 0.55},
                {"offset_laps": -1, "r": 0.19, "n": 24, "permutation_p": 0.42},
                {"offset_laps": 0, "r": 0.33, "n": 26, "permutation_p": 0.19},
                {"offset_laps": 1, "r": 0.48, "n": 25, "permutation_p": 0.11},
                {"offset_laps": 2, "r": 0.61, "n": 24, "permutation_p": 0.09},
                {"offset_laps": 3, "r": 0.37, "n": 22, "permutation_p": 0.24},
            ],
            "method": (
                "Pearson r between fused arousal and tyre-age-adjusted lap residuals; "
                "permutation test, 10k shuffles; pit, out and non-green laps excluded"
            ),
            "caveat": (
                "n = 24 laps carrying radio. Suggestive, not significant. "
                "Co-occurrence only — we make no causal claim."
            ),
        },
        "cross_check": {
            "r": 0.44,
            "n": 24,
            "note": (
                "Fused arousal vs per-lap braking/throttle variance from car telemetry — "
                "an independent channel the audio models never see."
            ),
        },
        "alerts": [
            {
                "alert_id": "a1",
                "kind": "FATIGUE_SIGNATURE",
                "lap_range": [57, 60],
                "severity": "attention",
                "headline": "Fatigue signature, laps 57-60",
                "evidence": [
                    {"feature": "articulation_rate", "value": -1.40, "direction": "below baseline"},
                    {"feature": "pause_ratio", "value": 1.60, "direction": "above baseline"},
                    {"feature": "rms_mean", "value": -1.10, "direction": "below baseline"},
                ],
                "context_note": "lap 13 on hards, track 48.2C, no flag",
                "confounded": False,
            },
            {
                "alert_id": "a2",
                "kind": "UNEXPLAINED_AROUSAL",
                "lap_range": [61, 61],
                "severity": "watch",
                "headline": "Arousal spike with no car within a second",
                "evidence": [
                    {"feature": "f0_std", "value": 1.72, "direction": "above baseline"},
                    {"feature": "articulation_rate", "value": 1.15, "direction": "above baseline"},
                ],
                "context_note": "not explained by a battle for position",
                "confounded": False,
            },
        ],
        "meta": clip_payload["meta"],
    }

    OUT_SESSION.write_text(json.dumps(session_payload, indent=2) + "\n")
    print(f"wrote {OUT_SESSION.relative_to(REPO)}  ({len(clip_rows)} clips, {len(lap_rows)} laps)")


if __name__ == "__main__":
    main()

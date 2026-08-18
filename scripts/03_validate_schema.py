"""Validate a payload against docs/schema.md. Run it on the mocks and on backend fixtures.

Written as a plain module with no test-framework dependency so the backend can import
`validate_clip()` and self-check every fixture it serves.

The point is to stop silent contract drift. The frontend builds against the mock for
the whole event; if the backend quietly renames a field, the UI breaks at integration
time instead of here.

    python scripts/03_validate_schema.py                 # validates both mocks
    python scripts/03_validate_schema.py path/to/x.json
"""

from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent

LABELS = {"CALM", "STRESSED", "FATIGUED", "ENERGISED", "UNCERTAIN"}
LAP_CONFIDENCE = {"high", "medium", "low"}
SER_KINDS = {"categorical", "dimensional"}
ALERT_KINDS = {
    "FATIGUE_SIGNATURE",
    "STRESS_SPIKE",
    "COGNITIVE_LOAD",
    "UNEXPLAINED_AROUSAL",
}
SEVERITIES = {"info", "watch", "attention"}

PROSODY_FEATURES = [
    "f0_mean",
    "f0_std",
    "articulation_rate",
    "pause_ratio",
    "rms_mean",
    "jitter",
    "shimmer",
]

IDENTITY_FIELDS = [
    "clip_id",
    "driver_id",
    "driver_number",
    "driver_acronym",
    "driver_full_name",
    "team_name",
    "headshot_url",
    "grand_prix",
    "race_id",
    "session_key",
    "meeting_key",
    "session_date",
    "message_timestamp_utc",
    "duration_s",
    "lap_number",
    "lap_assignment_confidence",
]

CONTEXT_FIELDS = [
    "lap_duration",
    "lap_delta",
    "sector_durations",
    "is_pit_out_lap",
    "pit_duration",
    "compound",
    "tyre_age",
    "stint_number",
    "active_flag",
    "race_control_nearby",
    "track_temp",
    "air_temp",
    "rainfall",
    "position",
    "gap_ahead",
    "gap_behind",
    "under_pressure",
    "brake_variance",
    "throttle_variance",
]

FLAG_FIELDS = [
    "whisper_hallucination_suspected",
    "low_snr",
    "baseline_unstable",
    "insufficient_speech",
    "confounded",
]


class SchemaError(Exception):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SchemaError(message)


def _require_keys(obj: dict, keys: list[str], where: str) -> None:
    _require(isinstance(obj, dict), f"{where}: expected an object, got {type(obj).__name__}")
    missing = [k for k in keys if k not in obj]
    _require(not missing, f"{where}: missing {missing}")


def _num_or_none(value, where: str) -> None:
    _require(
        value is None or isinstance(value, (int, float)) and not isinstance(value, bool),
        f"{where}: expected a number or null, got {value!r}",
    )


def _utc(value, where: str) -> None:
    _require(isinstance(value, str), f"{where}: expected an ISO timestamp string")
    _require(
        value.endswith("Z") or "+" in value[10:] or value[10:].count("-") > 0,
        f"{where}: timestamp must carry an explicit UTC offset, got {value!r}",
    )


def validate_clip(payload: dict, where: str = "clip") -> list[str]:
    """Raise SchemaError on a contract violation. Return a list of soft warnings."""
    warnings: list[str] = []
    _require_keys(
        payload,
        ["identity", "transcript", "prosody", "ser", "text_sentiment", "fusion", "context", "flags", "meta"],
        where,
    )

    ident = payload["identity"]
    _require_keys(ident, IDENTITY_FIELDS, f"{where}.identity")
    _utc(ident["message_timestamp_utc"], f"{where}.identity.message_timestamp_utc")
    _require(
        ident["lap_assignment_confidence"] in LAP_CONFIDENCE,
        f"{where}.identity.lap_assignment_confidence must be one of {LAP_CONFIDENCE}",
    )

    tr = payload["transcript"]
    _require_keys(tr, ["text", "source_model", "segments", "dataset_transcription", "asr_agreement"], f"{where}.transcript")
    _require(isinstance(tr["segments"], list), f"{where}.transcript.segments must be a list")
    for i, seg in enumerate(tr["segments"]):
        _require_keys(seg, ["start", "end", "text", "no_speech_prob"], f"{where}.transcript.segments[{i}]")
        _require(seg["end"] >= seg["start"], f"{where}.transcript.segments[{i}]: end before start")

    prosody = payload["prosody"]
    _require_keys(prosody, PROSODY_FEATURES, f"{where}.prosody")
    for name in PROSODY_FEATURES:
        entry = prosody[name]
        _require_keys(entry, ["raw", "z"], f"{where}.prosody.{name}")
        _num_or_none(entry["raw"], f"{where}.prosody.{name}.raw")
        _num_or_none(entry["z"], f"{where}.prosody.{name}.z")

    _require(isinstance(payload["ser"], list), f"{where}.ser must be a list (we run more than one model)")
    _require(payload["ser"], f"{where}.ser is empty")
    for i, ser in enumerate(payload["ser"]):
        _require_keys(ser, ["model_name", "kind", "class_probs", "arousal", "valence", "dominance"], f"{where}.ser[{i}]")
        _require(ser["kind"] in SER_KINDS, f"{where}.ser[{i}].kind must be one of {SER_KINDS}")
        if ser["kind"] == "categorical":
            _require(isinstance(ser["class_probs"], dict), f"{where}.ser[{i}]: categorical model needs class_probs")
            total = sum(ser["class_probs"].values())
            if abs(total - 1.0) > 0.02:
                warnings.append(f"{where}.ser[{i}].class_probs sum to {total:.3f}, not ~1.0")

    _require_keys(payload["text_sentiment"], ["score", "model_name"], f"{where}.text_sentiment")

    fusion = payload["fusion"]
    _require_keys(fusion, ["arousal", "valence", "label", "confidence", "contributions"], f"{where}.fusion")
    _require(fusion["label"] in LABELS, f"{where}.fusion.label must be one of {LABELS}")
    _require(0.0 <= fusion["confidence"] <= 1.0, f"{where}.fusion.confidence out of [0,1]")
    _require(isinstance(fusion["contributions"], list), f"{where}.fusion.contributions must be a list")

    # The fusion layer is linear, so contributions must reconstruct arousal exactly.
    # If this drifts, the interpretability panel is lying to the judge.
    for i, c in enumerate(fusion["contributions"]):
        _require_keys(c, ["feature", "weight", "z", "signed_contribution"], f"{where}.fusion.contributions[{i}]")
        expected = c["weight"] * c["z"]
        _require(
            abs(expected - c["signed_contribution"]) < 1e-3,
            f"{where}.fusion.contributions[{i}]: signed_contribution {c['signed_contribution']} "
            f"!= weight*z {expected:.4f}",
        )
    total = sum(c["signed_contribution"] for c in fusion["contributions"])
    if abs(total - fusion["arousal"]) > 1e-2:
        warnings.append(
            f"{where}.fusion: contributions sum to {total:.4f} but arousal is {fusion['arousal']} "
            "— the interpretability panel will not reconcile"
        )

    # Label must agree with the quadrant its own numbers put it in.
    a, v = fusion["arousal"], fusion["valence"]
    if fusion["label"] != "UNCERTAIN":
        if a < -0.5 and v < 0:
            implied = "FATIGUED"
        elif a > 0.5 and v < 0:
            implied = "STRESSED"
        elif a > 0.5 and v >= 0:
            implied = "ENERGISED"
        else:
            implied = "CALM"
        if implied != fusion["label"]:
            warnings.append(
                f"{where}.fusion: label {fusion['label']} but arousal={a}, valence={v} imply {implied}"
            )

    _require_keys(payload["context"], CONTEXT_FIELDS, f"{where}.context")
    sectors = payload["context"]["sector_durations"]
    _require(
        sectors is None or (isinstance(sectors, list) and len(sectors) == 3),
        f"{where}.context.sector_durations must be null or a list of 3",
    )

    _require_keys(payload["flags"], FLAG_FIELDS, f"{where}.flags")
    for flag in FLAG_FIELDS:
        _require(isinstance(payload["flags"][flag], bool), f"{where}.flags.{flag} must be a bool")

    if payload["flags"]["insufficient_speech"] and fusion["label"] != "UNCERTAIN":
        warnings.append(
            f"{where}: insufficient_speech is set but label is {fusion['label']} — should be UNCERTAIN"
        )

    _require_keys(payload["meta"], ["schema_version", "model_versions", "data_sources"], f"{where}.meta")
    return warnings


def validate_perturb(payload: dict, where: str = "perturb") -> list[str]:
    """Validate a precomputed perturbation grid (`perturb__<clip_id>.json`).

    A third payload kind: not an AnalysisResult and not a SessionAnalysis, but a sweep of
    one clip re-scored under damaged audio. The frontend fetches these as static files
    (`Adversarial.jsx`), so a shape change here breaks the panel with no API in between —
    which is exactly the drift this script exists to catch.
    """
    warnings: list[str] = []
    _require_keys(
        payload,
        ["clip_id", "race_id", "driver_id", "levels", "sliders", "flags", "baseline", "grid", "source"],
        where,
    )

    levels = payload["levels"]
    _require(isinstance(levels, list) and levels, f"{where}.levels must be a non-empty list")
    for i, level in enumerate(levels):
        _num_or_none(level, f"{where}.levels[{i}]")
        _require(level is not None, f"{where}.levels[{i}]: a level must be a number")

    _require(isinstance(payload["sliders"], list) and payload["sliders"], f"{where}.sliders is empty")
    names = []
    for i, slider in enumerate(payload["sliders"]):
        _require_keys(slider, ["name", "label", "unit", "stops", "why"], f"{where}.sliders[{i}]")
        _require(
            isinstance(slider["stops"], list) and len(slider["stops"]) == len(levels),
            f"{where}.sliders[{i}].stops must have one entry per level ({len(levels)})",
        )
        names.append(slider["name"])
    _require(len(set(names)) == len(names), f"{where}.sliders: duplicate slider name in {names}")

    # StatePanel renders these beside the label, so both must be present and boolean.
    _require_keys(payload["flags"], ["low_snr", "insufficient_speech"], f"{where}.flags")
    for flag in ("low_snr", "insufficient_speech"):
        _require(isinstance(payload["flags"][flag], bool), f"{where}.flags.{flag} must be a bool")

    warnings += _validate_reading(payload["baseline"], f"{where}.baseline")

    grid = payload["grid"]
    _require(isinstance(grid, dict), f"{where}.grid must be an object keyed by slider name")
    _require(
        sorted(grid) == sorted(names),
        f"{where}.grid keys {sorted(grid)} do not match the declared sliders {sorted(names)}",
    )
    for name in names:
        points = grid[name]
        _require(
            isinstance(points, list) and len(points) == len(levels),
            f"{where}.grid.{name} must hold one point per level ({len(levels)})",
        )
        for step, point in enumerate(points):
            at = f"{where}.grid.{name}[{step}]"
            _require_keys(point, ["level", "step", "stop", "audio"], at)
            # The panel indexes the list by slider step, so the order is load-bearing.
            _require(point["step"] == step, f"{at}.step is {point['step']}, expected {step}")
            _require(point["level"] == levels[step], f"{at}.level does not match levels[{step}]")
            _require(
                point["audio"] is None or isinstance(point["audio"], str),
                f"{at}.audio must be a filename or null",
            )
            # Step 0 is the untouched clip, so it must reproduce the baseline reading
            # exactly — the panel opens on it and claims it is the clip's real value.
            if step == 0:
                _require(point["audio"] is None, f"{at}: the clean point must not carry damaged audio")
                for field in ("arousal", "valence", "label", "confidence"):
                    _require(
                        point[field] == payload["baseline"][field],
                        f"{at}.{field} differs from {where}.baseline.{field} — "
                        "the clean point is the baseline, not a re-reading",
                    )
            else:
                _require(point["audio"], f"{at}.audio is missing — a damaged point must be audible")
            warnings += _validate_reading(point, at)
    return warnings


def _validate_reading(reading: dict, where: str) -> list[str]:
    """Shared shape for a fused reading outside a full AnalysisResult (grid points, baseline)."""
    warnings: list[str] = []
    _require_keys(reading, ["arousal", "valence", "label", "confidence", "contributions"], where)
    _require(reading["label"] in LABELS, f"{where}.label must be one of {LABELS}")
    _num_or_none(reading["arousal"], f"{where}.arousal")
    _num_or_none(reading["valence"], f"{where}.valence")
    _require(0.0 <= reading["confidence"] <= 1.0, f"{where}.confidence out of [0,1]")
    _require(isinstance(reading["contributions"], list), f"{where}.contributions must be a list")

    for i, c in enumerate(reading["contributions"]):
        _require_keys(c, ["feature", "weight", "z", "signed_contribution"], f"{where}.contributions[{i}]")
        expected = c["weight"] * c["z"]
        _require(
            abs(expected - c["signed_contribution"]) < 1e-3,
            f"{where}.contributions[{i}]: signed_contribution {c['signed_contribution']} "
            f"!= weight*z {expected:.4f}",
        )

    # An unreadable input is recorded as a refusal with a reason, not as a gap. Either way
    # the label and the numbers have to agree with each other.
    if reading["label"] == "UNCERTAIN":
        if reading["arousal"] is not None and reading["contributions"]:
            total = sum(c["signed_contribution"] for c in reading["contributions"])
            if abs(total - reading["arousal"]) > 1e-2:
                warnings.append(
                    f"{where}: contributions sum to {total:.4f} but arousal is {reading['arousal']}"
                )
    else:
        _require(
            reading["arousal"] is not None and reading["valence"] is not None,
            f"{where}: a labelled reading must carry numbers — only UNCERTAIN may be null",
        )
        total = sum(c["signed_contribution"] for c in reading["contributions"])
        if abs(total - reading["arousal"]) > 1e-2:
            warnings.append(
                f"{where}: contributions sum to {total:.4f} but arousal is {reading['arousal']} "
                "— the interpretability panel will not reconcile"
            )
    return warnings


def validate_session(payload: dict, where: str = "session") -> list[str]:
    warnings: list[str] = []
    _require_keys(payload, ["identity", "clips", "laps", "correlation", "alerts", "meta"], where)

    _require(isinstance(payload["clips"], list), f"{where}.clips must be a list")
    for i, clip in enumerate(payload["clips"]):
        _require_keys(
            clip,
            ["clip_id", "message_timestamp_utc", "lap_number", "label", "arousal", "valence", "confidence"],
            f"{where}.clips[{i}]",
        )
        _require(clip["label"] in LABELS, f"{where}.clips[{i}].label invalid: {clip['label']}")
        _utc(clip["message_timestamp_utc"], f"{where}.clips[{i}].message_timestamp_utc")

    stamps = [c["message_timestamp_utc"] for c in payload["clips"]]
    if stamps != sorted(stamps):
        warnings.append(f"{where}.clips is not ordered by message_timestamp_utc — Replay Mode depends on it")

    corr = payload["correlation"]
    _require_keys(corr, ["lead_lag", "method", "caveat"], f"{where}.correlation")
    _require(corr["caveat"].strip(), f"{where}.correlation.caveat must not be empty — small n is stated, not hidden")
    for i, row in enumerate(corr["lead_lag"]):
        _require_keys(row, ["offset_laps", "r", "n", "permutation_p"], f"{where}.correlation.lead_lag[{i}]")
        _require(-1.0 <= row["r"] <= 1.0, f"{where}.correlation.lead_lag[{i}].r out of [-1,1]")
        _require(row["n"] > 0, f"{where}.correlation.lead_lag[{i}].n must be positive — always report n")

    for i, alert in enumerate(payload["alerts"]):
        _require_keys(
            alert,
            ["alert_id", "kind", "lap_range", "severity", "headline", "evidence", "context_note", "confounded"],
            f"{where}.alerts[{i}]",
        )
        _require(alert["kind"] in ALERT_KINDS, f"{where}.alerts[{i}].kind invalid: {alert['kind']}")
        _require(alert["severity"] in SEVERITIES, f"{where}.alerts[{i}].severity invalid")
        _require(
            isinstance(alert["lap_range"], list) and len(alert["lap_range"]) == 2,
            f"{where}.alerts[{i}].lap_range must be [start, end]",
        )
        _require(
            alert["lap_range"][0] <= alert["lap_range"][1],
            f"{where}.alerts[{i}].lap_range is reversed",
        )
        _require(alert["evidence"], f"{where}.alerts[{i}].evidence is empty — every alert must explain itself")
    return warnings


def validate_circuit(payload: dict, where: str = "circuit") -> list[str]:
    """One real lap of position, in the order it was driven.

    A third fixture kind, added with the corpus sweep. It is not a scored payload and has
    no schema.md section — it is a trace, and the only thing that can be wrong with it is
    being unusable as one. `useCircuit` reads `outline` and nothing else, and TrackMap
    draws it straight through without reordering, so an outline that is empty, or carries
    anything but [x, y] pairs, is a map that renders as a smear with no error anywhere.
    """
    warnings: list[str] = []
    _require_keys(payload, ["race_id", "grand_prix", "outline", "traced_from", "source"], where)
    _require(isinstance(payload["outline"], list) and payload["outline"],
             f"{where}.outline is empty — a circuit fixture with no lap is not a fixture")
    for i, point in enumerate(payload["outline"]):
        _require(
            isinstance(point, list) and len(point) == 2
            and all(isinstance(c, (int, float)) for c in point),
            f"{where}.outline[{i}] is not an [x, y] pair: {point!r}",
        )
    _require_keys(payload["traced_from"], ["driver_number", "samples"], f"{where}.traced_from")
    # The trace is one driver's lap by construction. Fewer samples than this and the
    # outline reads as a polygon rather than a circuit.
    if len(payload["outline"]) < 50:
        warnings.append(f"only {len(payload['outline'])} outline points — the map will look angular")
    return warnings


def _validate_file(path: pathlib.Path) -> bool:
    payload = json.loads(path.read_text())
    # Dispatch on SHAPE, not on filename, so a fixture is validated as what it contains.
    if "outline" in payload and "traced_from" in payload:
        kind, validate = "circuit", validate_circuit
    elif "clips" in payload and "correlation" in payload:
        kind, validate = "session", validate_session
    elif "grid" in payload and "sliders" in payload:
        kind, validate = "perturb", validate_perturb
    else:
        kind, validate = "clip", validate_clip
    try:
        warnings = validate(payload)
    except SchemaError as exc:
        print(f"  FAIL  {path.name} ({kind}): {exc}")
        return False
    print(f"  ok    {path.name} ({kind})")
    for w in warnings:
        print(f"        warning: {w}")
    return True


def main() -> None:
    targets = [pathlib.Path(a) for a in sys.argv[1:]] or [
        REPO / "data" / "mock_response.json",
        REPO / "data" / "mock_session.json",
    ]
    print(f"validating against docs/schema.md ({len(targets)} file(s))")
    results = [_validate_file(p) for p in targets if p.exists()]
    missing = [p for p in targets if not p.exists()]
    for p in missing:
        print(f"  SKIP  {p} does not exist")
    if not all(results) or not results:
        sys.exit(1)
    print("all valid")


if __name__ == "__main__":
    main()

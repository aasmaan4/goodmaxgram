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

# NO_SIGNAL and SPLIT are the two refusals; UNREADABLE mirrors backend/fusion.py.
UNREADABLE = {"NO_SIGNAL", "SPLIT"}
LABELS = {"CALM", "STRESSED", "FATIGUED", "ENERGISED"} | UNREADABLE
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

PERTURB_SLIDER_FIELDS = ["name", "label", "unit", "stops", "why"]

# What every reading in a perturbation grid carries. The richer fields a full scoring pass
# adds — strain, effort_quality, baseline_n — are absent from the refusal record
# scripts/20_perturbation_grid.py writes when Praat cannot read a degenerate variant, so
# requiring them here would fail a fixture that is honestly reporting a refusal.
PERTURB_READING_FIELDS = [
    "arousal",
    "valence",
    "label",
    "confidence",
    "uncertain_reason",
    "contributions",
]
PERTURB_POINT_FIELDS = ["level", "step", "stop", "audio"] + PERTURB_READING_FIELDS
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


def _check_contributions(rows, where: str) -> float:
    """Hard-check a linear-fusion contributions list and return what it sums to.

    The fusion layer is linear, so every row must reconstruct itself exactly; a caller
    that has an arousal to compare against warns when the total does not match it. If
    this drifts, the interpretability panel is lying to the judge.
    """
    _require(isinstance(rows, list), f"{where} must be a list")
    for i, c in enumerate(rows):
        _require_keys(c, ["feature", "weight", "z", "signed_contribution"], f"{where}[{i}]")
        expected = c["weight"] * c["z"]
        _require(
            abs(expected - c["signed_contribution"]) < 1e-3,
            f"{where}[{i}]: signed_contribution {c['signed_contribution']} "
            f"!= weight*z {expected:.4f}",
        )
    return sum(c["signed_contribution"] for c in rows)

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
    _require(
        fusion.get("baseline_source") in ("driver", "population"),
        f"{where}.fusion.baseline_source must be 'driver' or 'population'",
    )
    _require(
        isinstance(fusion.get("single_channel"), bool),
        f"{where}.fusion.single_channel must be a bool",
    )
    # A population-scored clip is running on prosody alone: `population_z` never invents a
    # centre for ser_arousal, so the two keys cannot contradict each other.
    if fusion.get("baseline_source") == "population" and not fusion.get("single_channel"):
        warnings.append(
            f"{where}.fusion: scored against the population but not marked single_channel "
            "— ser_arousal has no population centre, so this combination cannot arise"
        )
    _require(0.0 <= fusion["confidence"] <= 1.0, f"{where}.fusion.confidence out of [0,1]")
    total = _check_contributions(fusion["contributions"], f"{where}.fusion.contributions")
    if abs(total - fusion["arousal"]) > 1e-2:
        warnings.append(
            f"{where}.fusion: contributions sum to {total:.4f} but arousal is {fusion['arousal']} "
            "— the interpretability panel will not reconcile"
        )

    # Label must agree with the quadrant its own numbers put it in.
    a, v = fusion["arousal"], fusion["valence"]
    if fusion["label"] not in UNREADABLE:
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

    if payload["flags"]["insufficient_speech"] and fusion["label"] != "NO_SIGNAL":
        warnings.append(
            f"{where}: insufficient_speech is set but label is {fusion['label']} — should be NO_SIGNAL"
        )

    _require_keys(payload["meta"], ["schema_version", "model_versions", "data_sources"], f"{where}.meta")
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


def validate_circuit(payload: dict) -> list[str]:
    """A traced circuit outline (scripts/20, scripts/21).

    A third artefact shape, and it needs its own check rather than the clip one: it has no
    fusion, no transcript and no identity, so the clip validator rejected every one of them
    as a malformed clip. Small surface, but the outline is what the whole map is drawn
    from, so an empty or ragged one should fail here rather than render as nothing.
    """
    where = "circuit"
    _require_keys(payload, ["race_id", "outline"], where)
    outline = payload["outline"]
    _require(isinstance(outline, list) and outline, f"{where}.outline must be a non-empty list")
    for i, point in enumerate(outline[:200]):
        _require(
            isinstance(point, list) and len(point) == 2
            and all(isinstance(v, (int, float)) for v in point),
            f"{where}.outline[{i}] must be [x, y] numbers",
        )
    warnings = []
    if len(outline) < 50:
        warnings.append(f"only {len(outline)} points — the circuit will look angular")
    return warnings


def validate_perturb(payload: dict, where: str = "perturb") -> list[str]:
    """The Adversarial Mode grid written by scripts/20_perturbation_grid.py.

    Not an API payload — the frontend fetches these straight off /fixtures — so it is not
    in docs/schema.md, but it is a contract all the same. Adversarial.jsx indexes
    `grid[slider][step]` positionally and renders the level-0 point as the clip's real
    reading, so the two things worth failing CI over are that every slider has exactly one
    point per level, and that the level-0 point IS the baseline. If either drifts, the
    panel shows a judge a reading the pipeline never produced.
    """
    warnings: list[str] = []
    _require_keys(
        payload,
        ["clip_id", "race_id", "driver_id", "levels", "sliders", "flags", "baseline", "grid", "ser", "source"],
        where,
    )

    levels = payload["levels"]
    _require(isinstance(levels, list) and levels, f"{where}.levels must be a non-empty list")
    for i, level in enumerate(levels):
        _require(
            isinstance(level, (int, float)) and not isinstance(level, bool),
            f"{where}.levels[{i}] must be a number, got {level!r}",
        )
    # Level 0 is the identity in every transform, so the sliders all start at the truth.
    _require(levels[0] == 0.0, f"{where}.levels[0] must be 0.0 (the untouched audio), got {levels[0]!r}")

    _require(isinstance(payload["sliders"], list) and payload["sliders"], f"{where}.sliders is empty")
    _require(isinstance(payload["grid"], dict), f"{where}.grid must be an object keyed by slider name")

    _validate_perturb_reading(payload["baseline"], f"{where}.baseline", warnings)

    names: list[str] = []
    for i, slider in enumerate(payload["sliders"]):
        _require_keys(slider, PERTURB_SLIDER_FIELDS, f"{where}.sliders[{i}]")
        name = slider["name"]
        _require(name not in names, f"{where}.sliders[{i}]: duplicate slider name {name!r}")
        names.append(name)
        _require(
            isinstance(slider["stops"], list) and len(slider["stops"]) == len(levels),
            f"{where}.sliders[{i}].stops must carry one label per level ({len(levels)})",
        )
        _require(name in payload["grid"], f"{where}.grid has no points for slider {name!r}")

        points = payload["grid"][name]
        _require(
            isinstance(points, list) and len(points) == len(levels),
            f"{where}.grid.{name} must have one point per level ({len(levels)}), got "
            f"{len(points) if isinstance(points, list) else type(points).__name__}",
        )
        for step, point in enumerate(points):
            at = f"{where}.grid.{name}[{step}]"
            _require_keys(point, PERTURB_POINT_FIELDS, at)
            _require(point["step"] == step, f"{at}.step is {point['step']}, not its index {step}")
            _require(point["level"] == levels[step], f"{at}.level does not match levels[{step}]")
            _require(point["stop"] == slider["stops"][step], f"{at}.stop does not match the slider's label")
            _validate_perturb_reading(point, at, warnings)
            if step == 0:
                # The panel opens with every slider at rest and renders this point.
                _require(point["audio"] is None, f"{at}.audio must be null — level 0 is the untouched clip")
                for field in ("arousal", "valence", "label", "confidence"):
                    _require(
                        point[field] == payload["baseline"][field],
                        f"{at}.{field} is {point[field]!r} but the baseline says "
                        f"{payload['baseline'][field]!r} — level 0 must be the real reading",
                    )
            else:
                _require(
                    isinstance(point["audio"], str) and point["audio"],
                    f"{at}.audio must name the rendered clip — a judge has to hear what was scored",
                )

    unknown = sorted(set(payload["grid"]) - set(names))
    _require(not unknown, f"{where}.grid has points for slider(s) no slider declares: {unknown}")

    _require_keys(payload["flags"], ["low_snr", "insufficient_speech"], f"{where}.flags")
    for flag in ("low_snr", "insufficient_speech"):
        _require(isinstance(payload["flags"][flag], bool), f"{where}.flags.{flag} must be a bool")

    _require(isinstance(payload["ser"], bool), f"{where}.ser must be a bool")
    _require(str(payload["source"]).strip(), f"{where}.source must say how the grid was built")
    if not payload["ser"]:
        warnings.append(
            f"{where}: built with --no-ser, so this baseline will not match the clip fixture"
        )
    return warnings


def _validate_perturb_reading(reading: dict, where: str, warnings: list[str]) -> None:
    """One fused reading: the grid's baseline, or one point of one slider."""
    _require_keys(reading, PERTURB_READING_FIELDS, where)
    _require(reading["label"] in LABELS, f"{where}.label must be one of {LABELS}")
    _num_or_none(reading["arousal"], f"{where}.arousal")
    _num_or_none(reading["valence"], f"{where}.valence")
    _require(
        isinstance(reading["confidence"], (int, float))
        and not isinstance(reading["confidence"], bool)
        and 0.0 <= reading["confidence"] <= 1.0,
        f"{where}.confidence out of [0,1]",
    )
    if reading["uncertain_reason"] is not None and reading["label"] not in UNREADABLE:
        warnings.append(
            f"{where}: uncertain_reason is set but the label is {reading['label']} "
            "— the reason is non-null only on NO_SIGNAL or SPLIT"
        )
    total = _check_contributions(reading["contributions"], f"{where}.contributions")
    if reading["arousal"] is not None and reading["contributions"]:
        if abs(total - reading["arousal"]) > 1e-2:
            warnings.append(
                f"{where}: contributions sum to {total:.4f} but arousal is {reading['arousal']} "
                "— the interpretability panel will not reconcile"
            )


# Dispatch by filename prefix, not by guessing the payload's shape. Shape-sniffing has an
# implicit "else: assume clip" trap: every new fixture kind (circuit, then perturb) fell
# into it silently and failed CI as a malformed clip instead of failing loudly as an
# unhandled kind. Add a prefix here when a new fixture kind is introduced — with a real
# validator: a kind mapped to a check that asserts nothing is the same silence in a
# different place, and CI stops being able to tell you the fixture drifted.
VALIDATORS = {
    "clip": validate_clip,
    "session": validate_session,
    "circuit": validate_circuit,
    "perturb": validate_perturb,
    # The two mocks predate the `kind__name.json` convention, so they map under their
    # whole stem. Explicit, like everything else in this table.
    "mock_response": validate_clip,
    "mock_session": validate_session,
}


def _kind_of(path: pathlib.Path) -> str:
    """`perturb__2024_....json` -> `perturb`; `mock_session.json` -> `mock_session`.

    Splitting on `__` alone kept the extension for the two prefix-less mocks and looked
    them up as `mock_response.json`, which is in no table and never will be.
    """
    return path.name.split("__", 1)[0] if "__" in path.name else path.stem


def _validate_file(path: pathlib.Path) -> bool:
    kind = _kind_of(path)
    validate = VALIDATORS.get(kind)
    if validate is None:
        print(
            f"  FAIL  {path.name}: unrecognised fixture kind {kind!r} — add it to "
            f"VALIDATORS in scripts/03_validate_schema.py. Registered: {sorted(VALIDATORS)}"
        )
        return False
    payload = json.loads(path.read_text())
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
    # A DIRECTORY argument expands to the .json inside it. CI used to pass
    # `data/fixtures/*.json` and rely on the shell: at 1,300 fixtures that argument list is
    # near the OS limit and already fails outright on some platforms with
    # "Argument list too long". Passing the directory keeps the command length constant
    # however large the corpus gets.
    args: list[pathlib.Path] = []
    for raw in sys.argv[1:]:
        path = pathlib.Path(raw)
        args.extend(sorted(path.glob("*.json")) if path.is_dir() else [path])

    targets = args or [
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

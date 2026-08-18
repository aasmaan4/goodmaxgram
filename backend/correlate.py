"""Correlation engine and alert derivation. Issue #8.

The source guide asked for a rolling 5-lap Pearson between voice arousal and lap delta.
**That does not compute here.** Part 0 measured 26 laps with radio out of 70, and only 8
of those clips carry driver speech — a 5-lap window almost never holds two points, let
alone enough for a correlation. Rolling anything over this data produces a number with no
content.

So the statistics are rebuilt around what the data can actually support:

    5A-1  lap_delta is taken from laps that are comparable — green, no pit, no out-lap
    5A-2  pace is modelled WITHIN STINT against tyre_age, not against a rolling median.
          Tyre degradation is the dominant lap-time trend in a race; not removing it
          means a correlation with "the tyres got older", dressed up as one with voice.
    5A-3  lead/lag at offsets -3..+3, each reporting r AND n. An r without its n is
          not a finding.
    5A-4  a permutation test, not a parametric p-value. n is single digits and the
          residuals are not normal, so the t-distribution assumption behind an
          ordinary p is simply false here. Shuffling makes no such assumption.

The target sentence this produces, verbatim from the schema:

    'r=0.61 at +2 laps, permutation p=0.09, n=15 — suggestive, not significant.'

Never 'causes'. Co-occurrence only, always with n.

One honest limit stated up front: with n this small the permutation null is coarse —
there are only so many distinct shuffles — so p cannot go below roughly 1/n!. A p of 0.09
at n=6 is a weak claim by construction, and `caveat` says so in the payload rather than
in a footnote nobody reads.
"""

from __future__ import annotations

import math
import statistics

# One definition of the MAD->sigma constant, imported rather than repeated. fusion imports
# nothing from this module, so the dependency runs one way only.
from .fusion import MAD_TO_SIGMA, is_readable

# Deterministic shuffling. A fixture that changes its p-value between runs is a fixture
# nobody can review, and `make score` is expected to be reproducible.
RNG_SEED = 20240721

PERMUTATIONS = 10_000

# Offsets in laps. POSITIVE means the voice leads the lap time: arousal on lap L compared
# against the pace residual on lap L+offset.
OFFSETS = (-3, -2, -1, 0, 1, 2, 3)

# Below this many paired points a correlation is not reported at all. Three is already
# indefensible as evidence; it is here as the floor at which r is even arithmetically
# meaningful. The schema requires n on every row precisely so a reader can dismiss these.
MIN_PAIRS = 3

# A stint needs this many comparable laps before tyre_age can be regressed out of it.
# Below it, the fit would interpolate two points exactly and emit residuals of zero.
MIN_STINT_LAPS = 4

# --- alert thresholds ----------------------------------------------------------
#
# Priors, not fitted values — the same status as the fusion thresholds, and for the same
# reason: there are no hand labels yet. eval/run_eval.py is where their cost shows up
# once labels exist.
AROUSAL_HIGH = 1.0
AROUSAL_LOW = -1.0
VALENCE_NEGATIVE = 0.0
PRESSURE_GAP_S = 1.0        # gap_ahead below this is a battle, per PLAN 5B
CONFIDENCE_ATTENTION = 0.60
CONFIDENCE_FLOOR = 0.35


# --- small statistics, written out ---------------------------------------------


def pearson(xs: list[float], ys: list[float]) -> float | None:
    """Plain Pearson r. None when either series is constant — r is undefined, not zero."""
    n = len(xs)
    if n < 2 or n != len(ys):
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    dx = [x - mx for x in xs]
    dy = [y - my for y in ys]
    sxx, syy = sum(d * d for d in dx), sum(d * d for d in dy)
    if sxx <= 0 or syy <= 0:
        return None
    return sum(a * b for a, b in zip(dx, dy)) / math.sqrt(sxx * syy)


def permutation_p(xs: list[float], ys: list[float], observed: float,
                  permutations: int = PERMUTATIONS, seed: int = RNG_SEED) -> float | None:
    """Two-sided permutation p: how often does shuffled data beat the observed |r|?

    Two-sided because we have no directional hypothesis worth defending. The prosody
    literature says stress raises arousal, but whether an aroused driver then goes faster
    or slower is exactly the open question — asserting a direction to halve the p-value
    would be choosing the answer before the test.

    The observed statistic is counted in the null (the +1 in numerator and denominator),
    which is the standard small-sample correction and prevents an impossible p of 0.
    """
    if observed is None or len(xs) < MIN_PAIRS:
        return None
    import random

    rng = random.Random(seed)
    shuffled = list(ys)
    target = abs(observed)
    hits = 0
    for _ in range(permutations):
        rng.shuffle(shuffled)
        r = pearson(xs, shuffled)
        if r is not None and abs(r) >= target:
            hits += 1
    return (hits + 1) / (permutations + 1)


def jackknife(xs: list[float], ys: list[float]) -> dict | None:
    """How much of r survives deleting one pair. Returns low, high, weakest and a verdict.

    At n=4 or 5 a single extreme point can manufacture an r of 0.98 out of four otherwise
    unrelated readings — the four cluster, the fifth sits far away, and the line through
    them is arithmetic rather than evidence. This is not a hypothetical: the first run of
    this engine reported r=0.972 for voice against brake variance, and deleting one lap
    took it to near zero.

    Reporting the range makes that visible in the payload instead of leaving it for
    someone to find on stage.

    Two ways a result can be one point's doing, and both must be caught:

      collapse   deleting a pair drops |r| below half. The relationship was that pair.
      sign flip  the surviving rs land on both sides of zero. Worse than collapse — the
                 direction of the finding is decided by which point you keep.

    The second is why this returns a verdict rather than a bare range. A range of
    -1.0..0.99 has a large |low|, so a magnitude-only test calls it stable while the
    finding is in fact reversible.
    """
    n = len(xs)
    if n <= MIN_PAIRS:
        return None
    observed = pearson(xs, ys)
    if observed is None:
        return None
    values = []
    for skip in range(n):
        sub_x = [x for i, x in enumerate(xs) if i != skip]
        sub_y = [y for i, y in enumerate(ys) if i != skip]
        r = pearson(sub_x, sub_y)
        if r is not None:
            values.append(r)
    if not values:
        return None
    weakest = min(abs(r) for r in values)
    sign_flips = min(values) < 0 < max(values)
    return {
        "low": min(values),
        "high": max(values),
        "weakest_abs": weakest,
        "sign_flips": sign_flips,
        "single_point_dependent": sign_flips or weakest < abs(observed) / 2,
    }


def _ols(xs: list[float], ys: list[float]) -> tuple[float, float] | None:
    """Least-squares slope and intercept. None if x has no spread."""
    n = len(xs)
    if n < 2:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return slope, my - slope * mx


# --- pace, with tyre age removed -----------------------------------------------


def comparable_laps(laps: list[dict]) -> list[dict]:
    """Laps whose duration can be compared to another lap's.

    Excluded, and why each one would otherwise poison the fit:

      out-lap        starts from pit lane speed — seconds slower for a reason that has
                     nothing to do with the driver's state
      pit lap        contains a pit stop
      non-green      SC/VSC/yellow/red laps are delta-limited or neutralised
      no duration    OpenF1 occasionally omits it
    """
    kept = []
    for lap in laps:
        if lap.get("lap_duration") is None:
            continue
        if lap.get("is_pit_out_lap") or lap.get("pit_duration"):
            continue
        if not lap.get("is_green", (lap.get("active_flag") or "GREEN").upper() == "GREEN"):
            continue
        kept.append(lap)
    return kept


def pace_residuals(laps: list[dict]) -> dict[int, float]:
    """Lap duration with the within-stint tyre-age trend regressed out.

    5A-2. A stint's lap times drift as the tyre ages; that drift is the largest signal in
    the series and it is not about the driver. Fitting `lap_duration ~ tyre_age` per stint
    and keeping the residual leaves "faster or slower than this tyre, at this age, should
    have been" — which is the quantity a voice state could plausibly co-occur with.

    Positive residual = slower than the tyre model predicts.

    Stints shorter than MIN_STINT_LAPS are dropped rather than fitted. A two-point fit is
    exact, so its residuals are identically zero and would silently dilute every r toward
    nothing.
    """
    by_stint: dict[int, list[dict]] = {}
    for lap in comparable_laps(laps):
        by_stint.setdefault(lap.get("stint_number") or 0, []).append(lap)

    residuals: dict[int, float] = {}
    for stint_laps in by_stint.values():
        ages = [float(l.get("tyre_age") or 0) for l in stint_laps]
        times = [float(l["lap_duration"]) for l in stint_laps]
        if len(stint_laps) < MIN_STINT_LAPS:
            continue
        fit = _ols(ages, times)
        if fit is None:
            continue
        slope, intercept = fit
        for lap, age, time in zip(stint_laps, ages, times):
            residuals[lap["lap_number"]] = time - (slope * age + intercept)
    return residuals


def arousal_by_lap(clips: list[dict]) -> dict[int, float]:
    """Mean arousal per lap, over clips that actually carry a usable reading.

    Unreadable clips are excluded: the fusion layer emits them with zero confidence
    precisely because it could not read them, and averaging an unread clip into a lap
    would be inventing data.
    """
    buckets: dict[int, list[float]] = {}
    for clip in clips:
        lap = clip.get("lap_number")
        if lap is None or not is_readable(clip.get("label")):
            continue
        arousal = clip.get("arousal")
        if arousal is None:
            continue
        buckets.setdefault(int(lap), []).append(float(arousal))
    return {lap: sum(v) / len(v) for lap, v in buckets.items()}


# --- the lead/lag table --------------------------------------------------------


def lead_lag(clips: list[dict], laps: list[dict],
             offsets: tuple[int, ...] = OFFSETS,
             permutations: int = PERMUTATIONS) -> list[dict]:
    """r, n and a permutation p at each offset. Rows with too few pairs are omitted.

    Omitted, not emitted with a null r: the schema requires `n > 0` on every row, and a
    row that exists implies a measurement was possible. `method` states the floor.
    """
    arousal = arousal_by_lap(clips)
    residuals = pace_residuals(laps)
    rows = []
    for offset in offsets:
        xs, ys = [], []
        for lap_number, value in sorted(arousal.items()):
            target = residuals.get(lap_number + offset)
            if target is None:
                continue
            xs.append(value)
            ys.append(target)
        if len(xs) < MIN_PAIRS:
            continue
        r = pearson(xs, ys)
        if r is None:
            continue
        rows.append({
            "offset_laps": offset,
            "r": round(r, 3),
            "n": len(xs),
            "permutation_p": round(permutation_p(xs, ys, r, permutations) or 1.0, 4),
        })
    return rows


def cross_check(clips: list[dict], laps: list[dict]) -> dict | None:
    """Voice arousal against the driver's physical inputs on the same lap.

    PLAN 5B, and the strongest validity argument available here: brake and throttle
    variance come from the car, not from the microphone. They share no preprocessing, no
    model and no failure mode with the voice channel, so agreement between them is not
    circular the way agreement between two audio features would be.

    A null result is reported as a null result. docs/part0-findings.md says so in advance,
    which is what stops it from being quietly dropped if it comes back near zero.
    """
    arousal = arousal_by_lap(clips)
    by_number = {l["lap_number"]: l for l in laps}

    def paired(field: str) -> tuple[list[float], list[float]]:
        xs, ys = [], []
        for lap_number, value in sorted(arousal.items()):
            lap = by_number.get(lap_number)
            if not lap or lap.get(field) is None:
                continue
            xs.append(value)
            ys.append(float(lap[field]))
        return xs, ys

    # brake_variance is the PRE-SPECIFIED channel, not the winner of a search. Running
    # both and reporting whichever came out higher would be a two-test cherry-pick, and at
    # this n the higher of two random draws is high by construction. Throttle goes in the
    # note as a corroborating reading, where it cannot inflate the headline.
    xs, ys = paired("brake_variance")
    if len(xs) < MIN_PAIRS:
        return None
    r = pearson(xs, ys)
    if r is None:
        return None
    p = permutation_p(xs, ys, r)

    tx, ty = paired("throttle_variance")
    throttle_r = pearson(tx, ty) if len(tx) >= MIN_PAIRS else None

    # Both channels could simply be tracking "early race vs late race" — fuel load, tyre
    # state and traffic all change monotonically, and voice happens to be sampled at the
    # start and the end. If arousal tracks lap number on its own, this is a time confound
    # wearing an independent channel's clothes.
    laps_with_voice = [float(k) for k in sorted(arousal)]
    time_r = pearson(laps_with_voice, [arousal[int(k)] for k in laps_with_voice])

    note = [
        f"Voice arousal vs per-lap brake variance: r={round(r, 3)}, n={len(xs)}, "
        f"permutation p={round(p or 1.0, 4)}. Pre-specified channel; throttle variance "
        f"gives r={round(throttle_r, 3) if throttle_r is not None else 'n/a'} on the same laps."
    ]
    note.append(
        "These are independent channels — one is a microphone, the other is the car — "
        "which is what makes agreement between them non-circular."
    )

    jack = jackknife(xs, ys)
    if jack is not None:
        if jack["sign_flips"]:
            verdict = ("deleting one lap reverses the sign, so the direction of this "
                       "result is decided by which lap you keep. Treat it as no result.")
        elif jack["single_point_dependent"]:
            verdict = ("a single lap carries the result, so it is an artefact of leverage "
                       "rather than a relationship.")
        else:
            verdict = "no single lap carries the result."
        note.append(
            f"Leave-one-out r ranges {round(jack['low'], 3)} to {round(jack['high'], 3)}: {verdict}"
        )
    if time_r is not None and abs(time_r) > 0.3:
        note.append(
            f"Arousal also tracks lap number on its own (r={round(time_r, 3)}), so part of "
            f"this is a time confound: voice was sampled at the start and the end of the "
            f"race, where fuel, tyres and traffic all differ."
        )
    note.append("At this n it is a direction to investigate, not evidence.")

    return {"r": round(r, 3), "n": len(xs), "note": " ".join(note)}


def method_sentence(rows: list[dict], laps: list[dict]) -> str:
    fitted = len(pace_residuals(laps))
    return (
        f"Pearson r on within-stint tyre-age-adjusted lap residuals "
        f"({fitted} comparable laps; out-laps, pit laps and non-green laps excluded), "
        f"paired at lap offsets {OFFSETS[0]}..{OFFSETS[-1]}. "
        f"Two-sided permutation test, {PERMUTATIONS:,} shuffles, seed {RNG_SEED}. "
        f"Offsets with fewer than {MIN_PAIRS} pairs are omitted rather than reported."
    )


def caveat_sentence(rows: list[dict], clips: list[dict]) -> str:
    usable = len(arousal_by_lap(clips))
    if not rows:
        return (
            f"No offset had at least {MIN_PAIRS} paired laps, so no correlation is "
            f"reported. {usable} laps carry a usable voice reading. This is a statement "
            f"about how little radio there is, not evidence that voice and pace are "
            f"unrelated."
        )
    best = max(rows, key=lambda row: abs(row["r"]))
    strength = ("suggestive, not significant" if best["permutation_p"] > 0.05
                else "significant at this n, but n is tiny")
    parts = [
        f"r={best['r']} at {best['offset_laps']:+d} laps, permutation p={best['permutation_p']}, "
        f"n={best['n']} — {strength}. Co-occurrence, not causation."
    ]
    # The headline row is the largest of several tested offsets. The largest of k draws is
    # large by construction, so the p-value beside it is not the p-value of a single
    # pre-specified test and must not be read as one.
    parts.append(
        f"That row is the largest |r| of {len(rows)} offsets tested; no correction for "
        f"multiple comparisons is applied, so its p is optimistic by roughly that factor."
    )
    parts.append(
        f"With n this small the permutation null is also coarse — p cannot go much below "
        f"1/n! — so treat every row here as a direction to investigate rather than a result."
    )
    return " ".join(parts)


# --- alerts --------------------------------------------------------------------


def _evidence(feature: str, value, direction: str) -> dict:
    return {"feature": feature, "value": value, "direction": direction}


def _severity(confidence: float, confounded: bool) -> str:
    """Confounded evidence never reaches the top severity, however clear the voice was."""
    if confidence < CONFIDENCE_FLOOR:
        return "info"
    if confounded or confidence < CONFIDENCE_ATTENTION:
        return "watch"
    return "attention"


def _context_note(lap: dict | None) -> str | None:
    if not lap:
        return None
    bits = []
    compound, age = lap.get("compound"), lap.get("tyre_age")
    if compound and age is not None:
        bits.append(f"lap {age + 1} of a {compound.lower()} stint")
    flag = (lap.get("active_flag") or "").upper()
    if flag and flag != "GREEN":
        bits.append(f"{flag} on this lap")
    if lap.get("rainfall"):
        bits.append("rain")
    if lap.get("position") is not None:
        bits.append(f"P{lap['position']}")
    return ", ".join(bits) or None


def build_alerts(clips: list[dict], laps: list[dict]) -> list[dict]:
    """One alert per clip that says something, with the evidence that produced it.

    Four kinds, and the interesting one is UNEXPLAINED_AROUSAL: high arousal with no
    battle for position to explain it. A driver aroused while defending is a driver doing
    their job; a driver equally aroused in clear air is the case worth routing to a human,
    and it is the case a categorical emotion label cannot distinguish at all.

    Clips the fusion layer could not read (NO_SIGNAL or SPLIT, zero confidence) produce no alert.
    An alert asserts something; those clips assert nothing.
    """
    by_number = {l["lap_number"]: l for l in laps}
    alerts = []

    for clip in clips:
        label = clip.get("label")
        if not is_readable(label):
            continue
        confidence = float(clip.get("confidence") or 0.0)
        if confidence <= 0.0:
            continue

        arousal = clip.get("arousal")
        valence = clip.get("valence")
        if arousal is None or valence is None:
            continue
        arousal, valence = float(arousal), float(valence)

        lap_number = clip.get("lap_number")
        lap = by_number.get(lap_number) if lap_number is not None else None
        gap_ahead = (lap or {}).get("gap_ahead")
        under_pressure = bool((lap or {}).get("under_pressure")) or (
            gap_ahead is not None and float(gap_ahead) < PRESSURE_GAP_S
        )
        confounded = bool(
            (lap or {}).get("rainfall")
            or (lap or {}).get("is_pit_out_lap")
            or (lap or {}).get("pit_duration")
            or ((lap or {}).get("active_flag") or "GREEN").upper() != "GREEN"
        )

        evidence = [
            _evidence("arousal", round(arousal, 3), "high" if arousal > 0 else "low"),
            _evidence("valence", round(valence, 3), "negative" if valence < 0 else "positive"),
        ]

        kind = headline = None
        if arousal <= AROUSAL_LOW and valence < VALENCE_NEGATIVE:
            kind = "FATIGUE_SIGNATURE"
            headline = f"Fatigue signature, lap {lap_number}"
            if lap and lap.get("tyre_age") is not None:
                evidence.append(_evidence("tyre_age", lap["tyre_age"], "high"))
        elif arousal >= AROUSAL_HIGH and under_pressure:
            kind = "STRESS_SPIKE"
            headline = f"Stress spike under pressure, lap {lap_number}"
            if gap_ahead is not None:
                evidence.append(_evidence("gap_ahead", round(float(gap_ahead), 3), "low"))
        elif arousal >= AROUSAL_HIGH:
            kind = "UNEXPLAINED_AROUSAL"
            headline = f"Arousal with no battle to explain it, lap {lap_number}"
            if gap_ahead is not None:
                evidence.append(_evidence("gap_ahead", round(float(gap_ahead), 3), "high"))
        elif arousal >= 0.5 and lap and lap.get("brake_variance") is not None:
            # Moderate arousal alongside unusually busy inputs. Weakest of the four, and
            # it is `info` unless the voice reading is strong — hence no threshold on the
            # car channel beyond "we have the number", which the evidence shows.
            kind = "COGNITIVE_LOAD"
            headline = f"Elevated load, lap {lap_number}"
            evidence.append(_evidence("brake_variance", round(float(lap["brake_variance"]), 3), "high"))

        if kind is None:
            continue

        severity = _severity(confidence, confounded)
        # COGNITIVE_LOAD is the weakest of the four inferences — moderate arousal next to
        # a busy-inputs lap, with no threshold on the car channel. It is capped below
        # "attention" however confident the voice reading was, so it can never outrank a
        # stress spike or a fatigue signature in the UI's alert list.
        if kind == "COGNITIVE_LOAD" and severity == "attention":
            severity = "watch"

        alerts.append({
            "alert_id": f"{kind.lower()}__{clip.get('clip_id', 'unknown')}",
            "kind": kind,
            "lap_range": [lap_number, lap_number] if lap_number is not None else [0, 0],
            "severity": severity,
            "headline": headline,
            "evidence": evidence,
            "context_note": _context_note(lap),
            "confounded": confounded,
        })

    return sorted(alerts, key=lambda a: a["lap_range"][0])


# --- temporal smoothing --------------------------------------------------------
#
# Each clip is scored independently. But stress and fatigue do not reset between radio
# calls — a driver who was STRESSED two laps ago is probably still elevated. An
# exponential moving average across the session surfaces this without adding a model or
# giving up interpretability. Each smoothed value is exactly:
#
#     smoothed[i] = α × arousal[i] + (1 − α) × smoothed[i−1]
#
# which is still linear, still auditable, and never changes the per-clip label. It is
# displayed ALONGSIDE the per-clip reading, not instead of it.
SMOOTHING_ALPHA = 0.6  # how much the current clip dominates vs carry-forward


def session_trend(clips: list[dict]) -> list[dict]:
    """Exponentially smoothed arousal and a trend direction for each clip.

    Returns one dict per input clip (same order), each with:
      smoothed_arousal — the EMA value at this point in the session
      trend            — "rising", "stable", or "falling" vs the session median

    Clips with no usable arousal (NO_SIGNAL or SPLIT, None) carry forward the previous
    smoothed value unchanged and are marked trend=None — a gap in the data
    should not manufacture a reading, nor should it reset the accumulated state.
    """
    if not clips:
        return []

    results = []
    prev_smoothed = None

    for clip in clips:
        arousal = clip.get("arousal")
        confidence = float(clip.get("confidence") or 0.0)
        label = clip.get("label")

        # Skip clips the fusion layer could not read — they carry no information.
        usable = (
            arousal is not None
            and is_readable(label)
            and confidence > 0.0
        )

        if usable:
            a = float(arousal)
            if prev_smoothed is None:
                smoothed = a  # first usable clip: no history to blend with
            else:
                smoothed = SMOOTHING_ALPHA * a + (1 - SMOOTHING_ALPHA) * prev_smoothed
            prev_smoothed = smoothed
            results.append({"smoothed_arousal": round(smoothed, 4), "trend": None})
        else:
            # Carry forward, but don't claim a reading.
            results.append({
                "smoothed_arousal": round(prev_smoothed, 4) if prev_smoothed is not None else None,
                "trend": None,
            })

    # Derive trend relative to the session's own median smoothed arousal.
    # "Rising" means the smoothed value at this point is above the session median;
    # "falling" means below. This is session-relative, not absolute.
    smoothed_values = [r["smoothed_arousal"] for r in results if r["smoothed_arousal"] is not None]
    if len(smoothed_values) >= 2:
        median_smoothed = statistics.median(smoothed_values)
        threshold = statistics.median([abs(v - median_smoothed) for v in smoothed_values])
        if threshold < 0.05:
            threshold = 0.05  # minimum sensitivity

        for i, r in enumerate(results):
            if r["smoothed_arousal"] is None:
                continue
            # Only label trend for clips that had usable arousal.
            clip_label = clips[i].get("label")
            if not is_readable(clip_label) or float(clips[i].get("confidence") or 0) <= 0:
                continue
            delta = r["smoothed_arousal"] - median_smoothed
            if delta > threshold:
                r["trend"] = "rising"
            elif delta < -threshold:
                r["trend"] = "falling"
            else:
                r["trend"] = "stable"

    return results


def invisible_to_pace(clips: list[dict], laps: list[dict]) -> dict:
    """How many flagged moments sat on laps that looked ordinary in the timing screen.

    This is the project's thesis expressed as a number rather than a sentence. A pit wall
    already watches lap time; the claim is that some moments worth attention do not show up
    there. So: take the alerts, and ask which of them landed on a lap whose tyre-age-adjusted
    pace residual is inside the session's OWN noise band.

    The band is a robust one — median absolute deviation, not standard deviation — for the
    same reason the fusion baseline is (Fix 3): one safety-car lap or one traffic lap would
    inflate a standard deviation enough to make almost everything look "normal", which would
    flatter this metric considerably. MAD does not move.

    Deliberately conservative in two ways, because this number is a claim about our own
    usefulness and should be hard on itself:

      * a lap with NO residual at all (out-lap, pit lap, non-green, or a stint too short to
        fit) is NOT counted as invisible. Those laps are excluded from pace analysis for
        good reasons, and counting them would let the metric harvest laps that pace was
        never asked about.
      * the comparison is against this session's own spread, not a fixed threshold in
        seconds, so it cannot be tuned by choosing a flattering constant.

    The honest reading of the output is "these moments were not visible in lap time", which
    is a statement about lap time. It is NOT evidence that the voice reading was correct —
    that needs the labels this project does not have.
    """
    residuals = pace_residuals(laps)
    alerts = build_alerts(clips, laps)

    usable = [abs(v) for v in residuals.values()]
    if not usable or not alerts:
        return {
            "total_alerts": len(alerts),
            "invisible": 0,
            "band_s": None,
            "laps": [],
            "note": "No pace residuals available, so no moment can be called invisible.",
        }

    centre = statistics.median(list(residuals.values()))
    band = statistics.median([abs(v - centre) for v in residuals.values()]) * MAD_TO_SIGMA
    if band <= 1e-9:
        band = statistics.pstdev(list(residuals.values()))

    hidden, no_data = [], []
    for alert in alerts:
        lap_number = alert["lap_range"][0]
        residual = residuals.get(lap_number)
        entry = {
            "lap_number": lap_number,
            "kind": alert["kind"],
            "severity": alert["severity"],
            "pace_residual_s": None if residual is None else round(residual, 3),
        }
        # Two distinct ways lap time fails to surface a moment, and conflating them would
        # overstate the case. "Inside the noise band" means pace was measured and looked
        # ordinary. "No residual" means pace could not be measured at all — an out-lap, a
        # pit lap, a non-green lap, or a stint too short to fit a tyre-age trend. The second
        # is the weaker claim and is reported separately rather than folded into the first.
        if residual is None:
            no_data.append(entry)
        elif abs(residual - centre) < band:
            hidden.append(entry)

    comparable = len(alerts) - len(no_data)
    return {
        "total_alerts": len(alerts),
        "invisible": len(hidden),
        "no_pace_data": len(no_data),
        "comparable": comparable,
        "band_s": round(band, 3),
        "laps": hidden + no_data,
        "note": (
            f"Of {len(alerts)} flagged moments, lap time could only be compared on "
            f"{comparable}: the other {len(no_data)} fell on out-laps, pit laps or non-green "
            f"laps that pace analysis excludes. Of those {comparable}, {len(hidden)} sat "
            f"within {round(band, 2)}s of this session's median tyre-age-adjusted pace — "
            f"inside its own noise band, so the timing screen gave no reason to look. This "
            f"says what lap time did not surface; it does not say the voice reading was right."
        ),
    }


def correlation_block(clips: list[dict], laps: list[dict],
                      permutations: int = PERMUTATIONS) -> dict:
    """The `correlation` object exactly as docs/schema.md 1.0.0 names it."""
    rows = lead_lag(clips, laps, permutations=permutations)
    return {
        "lead_lag": rows,
        "method": method_sentence(rows, laps),
        "caveat": caveat_sentence(rows, clips),
    }

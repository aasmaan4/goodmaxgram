"""Tests for the correlation engine. No test framework — plain asserts, runs anywhere.

The failure mode this file exists to prevent is not a crash. It is a number that looks
like a finding and is not one: an r computed on three points, a correlation with tyre
degradation relabelled as a correlation with voice, a p-value of 0.0 that is really
"fewer shuffles than the resolution of the test", or an alert fired off a clip the fusion
layer explicitly could not read.

Every one of those ships silently and reads as a result on stage.

    python eval/test_correlate.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from backend import correlate

PASSED, FAILED = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASSED if condition else FAILED).append(name)
    mark = "ok  " if condition else "FAIL"
    print(f"  {mark} {name}" + (f"  — {detail}" if detail and not condition else ""))


def lap(number, duration=90.0, age=0, stint=1, **extra):
    base = {
        "lap_number": number, "lap_duration": duration, "tyre_age": age,
        "stint_number": stint, "is_pit_out_lap": False, "pit_duration": None,
        "active_flag": "GREEN", "is_green": True, "rainfall": False,
    }
    base.update(extra)
    return base


def clip(number, arousal, valence=0.1, label="ENERGISED", confidence=0.8):
    return {
        "clip_id": f"c{number}", "lap_number": number, "label": label,
        "arousal": arousal, "valence": valence, "confidence": confidence,
        "message_timestamp_utc": f"2024-07-21T13:{number:02d}:00+00:00",
    }


# --- comparability: which laps may be compared at all ---------------------------

print("\ncomparable laps")

mixed = [
    lap(1), lap(2, is_pit_out_lap=True), lap(3, pit_duration=22.4),
    lap(4, active_flag="SC", is_green=False), lap(5, duration=None), lap(6),
]
kept = {l["lap_number"] for l in correlate.comparable_laps(mixed)}
check("out-lap, pit lap, non-green and duration-less laps are all excluded",
      kept == {1, 6}, f"kept {sorted(kept)}")


# --- 5A-2: tyre age is removed, not correlated with ------------------------------

print("\npace residuals — tyre degradation regressed out")

# A stint that degrades perfectly linearly: 0.1s slower per lap of tyre age, nothing else
# happening. If the fit works, every residual is ~0 and no r can be manufactured from it.
degrading = [lap(n, duration=90.0 + 0.1 * n, age=n, stint=1) for n in range(12)]
residuals = correlate.pace_residuals(degrading)
check("a purely tyre-driven stint leaves residuals of ~0",
      max(abs(v) for v in residuals.values()) < 1e-9,
      f"max |residual| = {max(abs(v) for v in residuals.values())}")

# Same stint, one genuinely slow lap on top of the trend. That lap — and only that lap —
# should stand out afterwards.
with_incident = [lap(n, duration=90.0 + 0.1 * n + (2.0 if n == 7 else 0.0), age=n, stint=1)
                 for n in range(12)]
res2 = correlate.pace_residuals(with_incident)
check("one genuinely slow lap survives the fit as the largest residual",
      max(res2, key=lambda k: res2[k]) == 7, f"largest was lap {max(res2, key=lambda k: res2[k])}")

check("a stint too short to fit is dropped rather than fitted",
      correlate.pace_residuals([lap(1, age=0), lap(2, age=1)]) == {})


# --- 5A-3: r is never reported without n, and never on too few points ------------

print("\nlead/lag table")

laps = [lap(n, duration=90.0 + 0.05 * n, age=n % 20, stint=1 + n // 20) for n in range(1, 41)]
clips = [clip(n, arousal) for n, arousal in [(5, 1.2), (6, 0.4), (7, -0.8), (8, 1.9), (9, 0.2)]]
rows = correlate.lead_lag(clips, laps, permutations=500)

check("every row carries a positive n — the schema requires it",
      all(row["n"] > 0 for row in rows))
check("no row is reported below the MIN_PAIRS floor",
      all(row["n"] >= correlate.MIN_PAIRS for row in rows))
check("every r is inside [-1, 1]", all(-1.0 <= row["r"] <= 1.0 for row in rows))

# Two clips can never produce a row, however tempting the arithmetic.
thin = correlate.lead_lag([clip(5, 1.0), clip(6, -1.0)], laps, permutations=100)
check("two paired laps produce no rows at all", thin == [], f"got {thin}")


# --- permutation test -----------------------------------------------------------

print("\npermutation test")

xs = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
ys = [1.1, 1.9, 3.2, 3.9, 5.1, 6.2]
r = correlate.pearson(xs, ys)
p = correlate.permutation_p(xs, ys, r, permutations=2000)
check("a real relationship gets a small p", p is not None and p < 0.05, f"p={p}")
check("p is never exactly zero — the observed value counts in its own null",
      p > 0.0, f"p={p}")

p_again = correlate.permutation_p(xs, ys, r, permutations=2000)
check("the same input gives the same p — fixtures must be reproducible", p == p_again)

noise = [3.0, 1.0, 4.0, 1.0, 5.0, 9.0]
r_noise = correlate.pearson(xs, noise)
p_noise = correlate.permutation_p(xs, noise, r_noise, permutations=2000)
check("unrelated series do not get a significant p", p_noise > 0.05, f"p={p_noise}")

check("a constant series has undefined r, not zero", correlate.pearson([1, 1, 1], [1, 2, 3]) is None)


# --- leverage: the "too clean" detector -----------------------------------------

print("\njackknife leverage")

# Four clustered points plus one far away. Pearson reads ~0.98; deleting the outlier
# leaves nothing. This is the shape that produced the first suspicious result in the repo.
cluster_x = [1.0, 1.1, 0.9, 1.05, 8.0]
cluster_y = [2.0, 1.8, 2.2, 1.9, 9.0]
r_lev = correlate.pearson(cluster_x, cluster_y)
jack = correlate.jackknife(cluster_x, cluster_y)
check("Pearson is fooled by a single distant point", r_lev > 0.95, f"r={r_lev}")
check("the jackknife calls it single-point dependent", jack["single_point_dependent"],
      f"r={round(r_lev, 3)}, jackknife={jack}")
# This is the case a magnitude-only test misses: deleting the outlier leaves four points
# that are perfectly ANTI-correlated, so |r| stays at 1.0 while the finding reverses.
check("a sign flip is caught even though |r| stays large",
      jack["sign_flips"] and abs(jack["low"]) > 0.9,
      f"low={round(jack['low'], 3)} high={round(jack['high'], 3)}")

# A genuine relationship across well-spread points must NOT be flagged.
solid_x = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
solid_y = [2.1, 3.9, 6.2, 7.8, 10.1, 12.2]
check("a well-spread real relationship is not flagged",
      not correlate.jackknife(solid_x, solid_y)["single_point_dependent"])


# --- alerts ---------------------------------------------------------------------

print("\nalerts")

alert_laps = [
    lap(10, gap_ahead=0.4, under_pressure=True, brake_variance=40.0, compound="MEDIUM", position=2),
    lap(20, gap_ahead=9.5, under_pressure=False, brake_variance=40.0, compound="HARD", position=4),
    lap(30, gap_ahead=8.0, under_pressure=False, brake_variance=40.0, compound="HARD",
        rainfall=True, position=4),
    lap(40, gap_ahead=8.0, under_pressure=False, brake_variance=40.0, compound="HARD", position=5),
]
alert_clips = [
    clip(10, 1.5, valence=-0.4, label="STRESSED"),
    clip(20, 1.5, valence=0.2, label="ENERGISED"),
    clip(30, 1.6, valence=0.2, label="ENERGISED"),
    clip(40, -1.4, valence=-0.5, label="FATIGUED"),
]
alerts = correlate.build_alerts(alert_clips, alert_laps)
by_lap = {a["lap_range"][0]: a for a in alerts}

check("arousal while battling reads as STRESS_SPIKE", by_lap[10]["kind"] == "STRESS_SPIKE")
check("the same arousal in clear air reads as UNEXPLAINED_AROUSAL",
      by_lap[20]["kind"] == "UNEXPLAINED_AROUSAL", f"got {by_lap[20]['kind']}")
check("low arousal with negative valence reads as FATIGUE_SIGNATURE",
      by_lap[40]["kind"] == "FATIGUE_SIGNATURE")
check("every alert carries evidence — the schema rejects an empty one",
      all(a["evidence"] for a in alerts))
check("alerts are ordered by lap", [a["lap_range"][0] for a in alerts] == sorted(by_lap))

check("a confounded lap never reaches the top severity",
      by_lap[30]["confounded"] and by_lap[30]["severity"] != "attention",
      f"severity={by_lap[30]['severity']}")

# The important negative: a clip the fusion layer could not read must not assert anything.
unread = correlate.build_alerts(
    [clip(10, 2.0, valence=-0.9, label="UNCERTAIN", confidence=0.0)], alert_laps)
check("an UNCERTAIN clip produces no alert", unread == [], f"got {unread}")

zero_conf = correlate.build_alerts(
    [clip(10, 2.0, valence=-0.9, label="STRESSED", confidence=0.0)], alert_laps)
check("a zero-confidence clip produces no alert", zero_conf == [], f"got {zero_conf}")


# --- the payload block ----------------------------------------------------------

print("\ncorrelation block")

block = correlate.correlation_block(clips, laps, permutations=200)
check("block has exactly the keys the schema names",
      set(block) == {"lead_lag", "method", "caveat"}, f"got {sorted(block)}")
check("caveat is never empty — small n is stated, not hidden", bool(block["caveat"].strip()))
check("method names the permutation test", "permutation" in block["method"].lower())

empty = correlate.correlation_block([clip(5, 1.0)], laps, permutations=100)
check("with no computable offset, lead_lag is empty and the caveat explains why",
      empty["lead_lag"] == [] and "no correlation is reported" in empty["caveat"].lower(),
      empty["caveat"][:80])


print("\ntemporal smoothing — session_trend")

check("empty clips return empty trend list", correlate.session_trend([]) == [])

trend_clips = [
    clip(1, -1.5), clip(5, -1.0), clip(10, -0.5), clip(15, 0.0),
    clip(20, 0.5), clip(25, 1.0), clip(30, 1.5), clip(35, 2.0),
]
trends = correlate.session_trend(trend_clips)
check("trend list matches clip count", len(trends) == len(trend_clips))
check("monotonically rising arousal ends with a rising trend",
      trends[-1]["trend"] == "rising", f"got {trends[-1]['trend']}")
check("monotonically rising arousal starts with a falling trend",
      trends[0]["trend"] == "falling", f"got {trends[0]['trend']}")

# UNCERTAIN clips should have trend=None
uncertain_clips = [
    clip(1, 1.0),
    {"arousal": None, "label": "UNCERTAIN", "confidence": 0.0, "lap_number": 5},
    clip(10, 1.5),
]
uncertain_trends = correlate.session_trend(uncertain_clips)
check("UNCERTAIN clip gets trend=None",
      uncertain_trends[1]["trend"] is None, f"got {uncertain_trends[1]['trend']}")

# Smoothing blends: second value should not be exactly the raw arousal
two_clips = [clip(1, 0.0), clip(5, 2.0)]
two_trends = correlate.session_trend(two_clips)
smoothed_second = two_trends[1]["smoothed_arousal"]
alpha = correlate.SMOOTHING_ALPHA
expected = alpha * 2.0 + (1 - alpha) * 0.0
check("smoothed value blends current and previous",
      abs(smoothed_second - expected) < 0.01,
      f"got {smoothed_second}, expected {expected}")




print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    for name in FAILED:
        print(f"  FAILED: {name}")
    sys.exit(1)

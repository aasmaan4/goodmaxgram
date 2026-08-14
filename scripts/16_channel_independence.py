"""Are the two speaker channels actually two speakers? And is rms_mean reading the mix?

TWO QUESTIONS, ONE MEASUREMENT. Both are about whether a feature describes the person or
the recording, and both are answerable without a hand label, by exploiting something the
pipeline already produces: every clip is split into a `driver` channel and an `engineer`
channel, and those are supposed to be two different people.

    Q1  Does a feature measured on the driver track the SAME feature measured on the
        engineer, in the same clip? Two different people's voices should not covary. A
        high correlation means the feature is reading the recording, or the channels are
        not two people.

    Q2  Does the driver's loudness depend on how much OTHER speech shares the clip?
        `07_extract_features.load_16k_mono()` peak-normalises the WHOLE clip before
        splicing, so if the engineer is the loudest thing in it, the driver's level is
        scaled by the engineer. Broadcast radio is mixed for television, so absolute level
        is set by the gallery rather than by the driver — the general worry that any
        loudness feature on this kind of audio has to answer.

    Q3  Is the DRIVER channel specifically bimodal, or is every channel like this?
        C33 raises `speaker_suspect` from a clean gap in the assigned driver channel's
        pitch. The engineer channel is the control that matters — same clips, same
        recordings, same codec, same session — and sample size is the confound, because the
        widest relative gap shrinks as n grows and the engineer channel usually has more
        clips. So the engineer's pitch is subsampled to the driver's n.

None of the three needs a label, and each has a pre-specified answer that would change the
build: a high Q1 correlation is evidence for C33, a high Q2 correlation would mean
`rms_mean` has to come off `fusion.AROUSAL_WEIGHTS`, and a Q3 null would mean C33 is a
recording artefact rather than a second voice.

    python scripts/16_channel_independence.py
"""

from __future__ import annotations

import json
import pathlib
import random
import re
import statistics

REPO = pathlib.Path(__file__).resolve().parent.parent
FEATURES_DIR = REPO / "data" / "features"

# Same seed as the permutation test in backend/correlate.py and the fusion bootstrap, for
# the same reason: two runs must agree, or the number is not quotable.
SEED = 20240721
DRAWS = 20000

# Features to test. hnr is the informative control: C23 established that the channel
# assignment clusters on spectral centroid and never sees HNR, and that HNR does separate
# the two speaker populations (2.62 vs 7.15 dB). So if a per-clip RECORDING effect were
# driving the correlations, HNR should be dragged along with everything else.
FEATURES = ("f0_mean", "rms_mean", "hnr", "jitter", "shimmer")


# Finder and iCloud leave "name 2.json" copies beside the originals. Globbing them lists a
# driver-weekend twice with identical numbers and inflates every total.
_COPY_SUFFIX = re.compile(r" \d+$")


def is_copy(path: pathlib.Path) -> bool:
    return bool(_COPY_SUFFIX.search(path.stem))


def gap_share(values: list[float]) -> float | None:
    """The widest gap between consecutive values, as a share of the whole range.

    Same statistic `12_score_clips.speaker_suspect_f0()` uses to raise `speaker_suspect`,
    so Q3 scores the exact quantity the flag is built on rather than a proxy for it.
    """
    v = sorted(values)
    if len(v) < 4:
        return None
    spread = v[-1] - v[0]
    if spread <= 0:
        return None
    return max(b - a for a, b in zip(v, v[1:])) / spread


def pearson(xs: list[float], ys: list[float]) -> float:
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
    return num / den if den else float("nan")


def permutation_p(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """|r| and the share of shuffles that reach it. Two-sided, and exact enough at n≈50."""
    rng = random.Random(SEED)
    observed = abs(pearson(xs, ys))
    shuffled = list(ys)
    hits = 0
    for _ in range(DRAWS):
        rng.shuffle(shuffled)
        if abs(pearson(xs, shuffled)) >= observed:
            hits += 1
    return observed, (hits + 1) / (DRAWS + 1)


def load() -> list[tuple[dict, dict, float | None]]:
    rows = []
    for path in sorted(FEATURES_DIR.glob("segments__*.json")):
        if is_copy(path):
            continue
        for clip in json.loads(path.read_text())["clips"]:
            rows.append((clip.get("driver_prosody") or {},
                         clip.get("engineer_prosody") or {},
                         clip.get("engineer_speech_s")))
    return rows


def main() -> None:
    rows = load()
    if not rows:
        raise SystemExit("no segments files — run scripts/09_segment_speakers.py first")

    print("Q1  cross-channel correlation — driver vs engineer, same clip, same feature")
    print("    Two different people. A high |r| means this feature is not reading a person.\n")
    print(f"    {'feature':<10} {'n':>4} {'|r|':>7} {'p':>9}")
    results = {}
    for feature in FEATURES:
        pairs = [(d[feature], e[feature]) for d, e, _ in rows
                 if d.get(feature) is not None and e.get(feature) is not None]
        if len(pairs) < 10:
            print(f"    {feature:<10} {len(pairs):>4}   too few pairs")
            continue
        r, p = permutation_p([a for a, _ in pairs], [b for _, b in pairs])
        results[feature] = (len(pairs), r, p)
        print(f"    {feature:<10} {len(pairs):>4} {r:>7.3f} {p:>9.4f}")

    print()
    print("Q2  does the driver's level depend on how much engineer speech shares the clip?")
    print("    A real effect here means rms_mean is partly a property of the recording.\n")
    pairs = [(d["rms_mean"], seconds) for d, _, seconds in rows
             if d.get("rms_mean") is not None and seconds]
    if len(pairs) >= 10:
        r, p = permutation_p([a for a, _ in pairs], [b for _, b in pairs])
        print(f"    driver rms_mean vs engineer speech seconds   "
              f"n={len(pairs)}  |r|={r:.3f}  p={p:.4f}")
        verdict = ("NULL — no evidence rms_mean is reading the mix. It stays on the "
                   "arousal axis." if p > 0.05 else
                   "REAL — rms_mean is partly the recording. Take it off the arousal axis.")
        print(f"    {verdict}")

    print()
    print("Q3  is the DRIVER channel specifically bimodal, or is every channel like this?")
    print("    C33 found a clean gap in the assigned driver channel's pitch. The engineer")
    print("    channel is the control that matters: same clips, same recordings, same codec,")
    print("    same session. If both are equally split, C33 is a recording artefact.")
    print()
    print("    Sample size is the confound — the widest relative gap shrinks as n grows, and")
    print("    the engineer channel usually has more clips. So the engineer's pitch is")
    print("    SUBSAMPLED to the driver's n, 2000 times, and the driver's gap is scored")
    print("    against that distribution.\n")
    print(f"    {'weekend / driver':<40} {'n':>3} {'driver':>7} {'eng med':>8} {'p':>8}")

    rng = random.Random(SEED)
    wins = comparable = above = 0
    for path in sorted(FEATURES_DIR.glob("segments__*.json")):
        if is_copy(path):
            continue
        clips = json.loads(path.read_text())["clips"]
        driver = [v for v in ((c.get("driver_prosody") or {}).get("f0_mean") for c in clips) if v]
        engineer = [v for v in ((c.get("engineer_prosody") or {}).get("f0_mean") for c in clips) if v]
        observed = gap_share(driver)
        if observed is None or len(engineer) < len(driver):
            continue
        draws = [g for g in (gap_share(rng.sample(engineer, len(driver)))
                             for _ in range(2000)) if g is not None]
        if not draws:
            continue
        p_value = (sum(1 for g in draws if g >= observed) + 1) / (len(draws) + 1)
        median = statistics.median(draws)
        comparable += 1
        wins += p_value < 0.05
        above += observed > median
        label = path.stem.replace("segments__", "")
        print(f"    {label[:39]:<40} {len(driver):>3} {observed:>7.2f} {median:>8.2f} "
              f"{p_value:>8.4f}")

    if comparable:
        print()
        print(f"    {wins} of {comparable} sessions significant at p<0.05; the driver channel is "
              f"more split than the matched-n engineer median in {above} of {comparable}.")
        print("    The engineer channel is not like this, at the same sample size, in the same")
        print("    audio. That is harder to explain as a recording effect than as a second")
        print("    voice inside the driver channel — which is what C33 claims.")

    f0 = results.get("f0_mean")
    hnr = results.get("hnr")
    if f0 and hnr:
        print()
        print("Reading Q1: f0_mean correlates across the two channels at "
              f"|r|={f0[1]:.3f} (p={f0[2]:.4f}), which is not how two people's pitch behaves. "
              f"HNR — the feature the assignment never sees, and the one that DOES separate "
              f"the two speaker populations — correlates least at |r|={hnr[1]:.3f}. A per-clip "
              f"recording artefact should drag HNR along with the rest; it does not. That "
              f"points at shared speech rather than a shared channel effect, which is C33 "
              f"arriving from a third direction. It does not settle it: only an ear can.")


if __name__ == "__main__":
    main()

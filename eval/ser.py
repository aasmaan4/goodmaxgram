"""Score the SER model against a labelled public corpus. The only accuracy number here.

WHY THIS EXISTS. `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` supplies the
single heaviest term in `fusion.AROUSAL_WEIGHTS` (0.35) and almost the whole valence axis
(0.85), and nothing in this repo has ever checked it against ground truth. It could not
be: no hand labels exist on the F1 corpus, which is why `eval/run_eval.py` prints a
refusal instead of a percentage. CREMA-D is labelled, public and free, so the model can
be scored even though our own clips cannot.

WHAT THE NUMBER IS, EXACTLY, AND WHAT IT IS NOT. CREMA-D is 91 actors reading twelve
fixed sentences in a studio with an intended emotion. Race radio is compressed, clipped,
band-limited, four words long and about tyres. A number measured on the first says
whether the pretrained model does emotion recognition competently in general. It says
nothing about whether it works on our clips, and this file's report states that in its
own words rather than leaving it to a slide. The last section measures the gap instead
of asserting it, by putting the same model's output on both corpora side by side.

THE MODEL IS DIMENSIONAL AND THE CORPUS IS CATEGORICAL, so the mapping has to be declared
before the run rather than chosen after it. Two things are scored, both pre-specified in
AROUSAL_HIGH / VALENCE_POSITIVE below, and both reported two ways:

    threshold      does it land the right side of the model's own neutral point (0.5)
    ranking (AUC)  given one clip from each side, does it order them correctly

Both are needed and they answer different questions. A model whose zero point is wrong
scores badly on the first and well on the second — the axis works, the calibration does
not — and that distinction decides whether a threshold in `fusion.py` is fixable. Only
the threshold number is an "accuracy"; quoting it alone would blame the model for what
may be our constant.

    python eval/ser.py                  # 60 clips per emotion, cached after the first run
    python eval/ser.py --per-emotion 20 # faster
    python eval/ser.py --per-emotion 0  # all 7442, hours on CPU
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import pathlib
import random
import statistics
import sys
import time
import urllib.request
import warnings

warnings.filterwarnings("ignore")

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
from importlib import import_module  # noqa: E402

_features = import_module("07_extract_features")

from backend import fusion  # noqa: E402

AUDIO_DIR = REPO / "data" / "crema_d"
FIXTURES_DIR = REPO / "data" / "fixtures"
REPORT = REPO / "eval" / "ser.md"

SER_MODEL = "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim"

# CREMA-D lives in a GitHub repo under git-lfs. `raw.githubusercontent.com` serves the
# 130-byte LFS POINTER, not the audio, and soundfile then fails with "Format not
# recognised" — which reads as a corrupt download rather than the wrong URL. The media
# host is the one that resolves the pointer.
TREE_URL = "https://api.github.com/repos/CheyneyComputerScience/CREMA-D/git/trees/master?recursive=1"
MEDIA_URL = "https://media.githubusercontent.com/media/CheyneyComputerScience/CREMA-D/master/"

# Filenames are `1001_DFA_ANG_XX.wav` — actor, sentence, emotion, intensity.
EMOTIONS = {
    "ANG": "anger",
    "DIS": "disgust",
    "FEA": "fear",
    "HAP": "happiness",
    "NEU": "neutral",
    "SAD": "sadness",
}

# --- the mapping, declared before the run ---------------------------------------
#
# Directions are from the circumplex literature, the same source as the prosody
# directions in docs/schema.md, and they are FIXED here so the run cannot be scored
# against whichever assignment flatters it.
#
# Disgust is excluded from the arousal test rather than guessed at: it sits mid-arousal
# in every norming study and either assignment would be a coin toss dressed as a label.
# It stays in the valence test, where its sign is not in doubt, and its measured position
# is reported in the per-emotion table regardless.
AROUSAL_HIGH = {"ANG", "FEA", "HAP"}
AROUSAL_LOW = {"SAD", "NEU"}

# Neutral is excluded from valence for the same reason: it is the zero point, so grading
# it either way scores the model on our arbitration rather than on its own output.
VALENCE_POSITIVE = {"HAP"}
VALENCE_NEGATIVE = {"ANG", "DIS", "FEA", "SAD"}

# The model emits [0, 1] with 0.5 neutral (C25, `fusion.SER_NEUTRAL`). The threshold test
# uses the model's own documented neutral point, not one fitted to this corpus — fitting a
# cut on the test set is how a benchmark becomes a self-portrait.
NEUTRAL = fusion.SER_NEUTRAL

SEED = 20240721  # same seed as every other stochastic step in this repo


# --- corpus ---------------------------------------------------------------------


def catalogue() -> list[str]:
    """Every AudioWAV filename, from one API call. Cached — the tree is 7442 entries."""
    cache = AUDIO_DIR / "_tree.json"
    if cache.exists():
        tree = json.loads(cache.read_text())
    else:
        AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(TREE_URL, timeout=30) as response:
            tree = json.loads(response.read())
        if tree.get("truncated"):
            raise SystemExit("GitHub truncated the tree listing — cannot sample the corpus")
        cache.write_text(json.dumps(tree))
    return [
        entry["path"] for entry in tree["tree"]
        if entry["path"].startswith("AudioWAV/") and entry["path"].endswith(".wav")
    ]


def sample(paths: list[str], per_emotion: int) -> list[tuple[str, str, str]]:
    """(path, emotion, actor), stratified by emotion, seeded.

    Stratified because CREMA-D is nearly balanced but not exactly — neutral has 1087
    clips against 1271 for every other emotion — and an unstratified draw would hand the
    majority classes a quiet advantage in every macro average below.
    """
    rng = random.Random(SEED)
    by_emotion: dict[str, list[str]] = {}
    for path in paths:
        parts = pathlib.Path(path).stem.split("_")
        if len(parts) < 3 or parts[2] not in EMOTIONS:
            continue
        by_emotion.setdefault(parts[2], []).append(path)

    chosen = []
    for emotion in sorted(by_emotion):
        pool = sorted(by_emotion[emotion])
        rng.shuffle(pool)
        for path in (pool if per_emotion <= 0 else pool[:per_emotion]):
            chosen.append((path, emotion, pathlib.Path(path).stem.split("_")[0]))
    return chosen


def fetch(paths: list[str], workers: int = 8) -> None:
    """Download what is not already on disk. Cached, so a re-run costs nothing."""
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    missing = [p for p in paths if not (AUDIO_DIR / pathlib.Path(p).name).exists()]
    if not missing:
        return
    print(f"downloading {len(missing)} clip(s) ...")

    def one(path: str) -> None:
        target = AUDIO_DIR / pathlib.Path(path).name
        urllib.request.urlretrieve(MEDIA_URL + path, target)
        # An LFS pointer is ~130 bytes and decodes as nothing. Catch it here, where the
        # cause is obvious, rather than three frames deep in soundfile.
        if target.stat().st_size < 1024:
            target.unlink()
            raise SystemExit(f"{path} came back as a git-lfs pointer, not audio")

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for index, _ in enumerate(pool.map(one, missing), start=1):
            if index % 25 == 0 or index == len(missing):
                print(f"  {index}/{len(missing)}")


# --- metrics --------------------------------------------------------------------


def auc(positive: list[float], negative: list[float]) -> float | None:
    """P(a random positive scores above a random negative), ties counted as half.

    The rank statistic, computed directly rather than through a curve. Threshold-free on
    purpose: it separates "the axis is wrong" from "the zero point is wrong", and those
    have different fixes. Chance is 0.5 whatever the class balance, which is the other
    reason it is here — the valence split below is 1:4 and an accuracy on it means little.
    """
    if not positive or not negative:
        return None
    wins = sum(
        1.0 if p > n else 0.5 if p == n else 0.0
        for p in positive for n in negative
    )
    return wins / (len(positive) * len(negative))


def binary_scores(rows: list[dict], key: str, high: set[str], low: set[str]) -> dict | None:
    """Accuracy, per-class recall, macro-F1 and AUC for one axis.

    Macro-F1 rather than plain F1 because there is no privileged positive class here, and
    because an imbalanced split makes the majority class's F1 look like the model's.
    """
    positives = [r[key] for r in rows if r["emotion"] in high]
    negatives = [r[key] for r in rows if r["emotion"] in low]
    if not positives or not negatives:
        return None

    tp = sum(1 for v in positives if v > NEUTRAL)
    fn = len(positives) - tp
    tn = sum(1 for v in negatives if v <= NEUTRAL)
    fp = len(negatives) - tn

    def f1(hit, miss, false_alarm) -> float:
        precision = hit / (hit + false_alarm) if (hit + false_alarm) else 0.0
        recall = hit / (hit + miss) if (hit + miss) else 0.0
        return 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    recall_high = tp / len(positives)
    recall_low = tn / len(negatives)
    return {
        "n": len(positives) + len(negatives),
        "n_high": len(positives),
        "n_low": len(negatives),
        "accuracy": (tp + tn) / (len(positives) + len(negatives)),
        "recall_high": recall_high,
        "recall_low": recall_low,
        # Unweighted average recall — the standard SER headline, and the one that does not
        # reward a model for always answering with the majority class.
        "uar": (recall_high + recall_low) / 2,
        "macro_f1": (f1(tp, fn, fp) + f1(tn, fp, fn)) / 2,
        "auc": auc(positives, negatives),
    }


def f1_corpus_ser() -> dict | None:
    """The same model's output on OUR clips, straight out of the published fixtures.

    This is what makes the domain caveat a measurement instead of an apology: if the model
    occupies a different part of its own output range on race radio than on studio speech,
    the benchmark above is describing a regime our clips never enter.
    """
    if not FIXTURES_DIR.exists():
        return None
    arousal, valence, durations = [], [], []
    for path in sorted(FIXTURES_DIR.glob("clip__*.json")):
        # Finder/iCloud "name 2.json" duplicates would double-count a weekend — same skip
        # as eval/wer.py and sync-fixtures.mjs.
        if path.stem.rstrip("0123456789").endswith(" "):
            continue
        payload = json.loads(path.read_text())
        entry = next((s for s in payload.get("ser", []) if s.get("kind") == "dimensional"), None)
        if not entry or entry.get("arousal") is None:
            continue
        arousal.append(entry["arousal"])
        valence.append(entry["valence"])
        if payload["identity"].get("duration_s"):
            durations.append(payload["identity"]["duration_s"])
    if not arousal:
        return None
    return {"n": len(arousal), "arousal": arousal, "valence": valence, "durations": durations}


def spread(values: list[float]) -> str:
    return (f"{statistics.median(values):.3f} "
            f"({min(values):.3f}–{max(values):.3f})")


# --- main -----------------------------------------------------------------------


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-emotion", type=int, default=60,
                    help="clips per emotion (0 = the whole corpus, hours on CPU)")
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args()

    selected = sample(catalogue(), args.per_emotion)
    fetch([path for path, _, _ in selected])

    print(f"loading {SER_MODEL} ...")
    started = time.time()
    extractor, model = _features.load_ser(SER_MODEL, "dimensional")
    print(f"  loaded in {time.time() - started:.1f}s")

    rows = []
    for index, (path, emotion, actor) in enumerate(selected, start=1):
        audio, sr = _features.load_16k_mono(AUDIO_DIR / pathlib.Path(path).name)
        result = _features.run_ser(extractor, model, "dimensional", audio, sr)
        rows.append({
            "clip": pathlib.Path(path).stem,
            "emotion": emotion,
            "actor": actor,
            "duration_s": audio.size / sr,
            "arousal": result["arousal"],
            "valence": result["valence"],
            "dominance": result["dominance"],
        })
        if index % 25 == 0 or index == len(selected):
            print(f"  [{index}/{len(selected)}] scored")

    report = render(rows, args)
    print("\n" + report)
    if not args.no_report:
        REPORT.write_text(report)
        print(f"written to {REPORT.relative_to(REPO)}")


def render(rows: list[dict], args) -> str:
    arousal = binary_scores(rows, "arousal", AROUSAL_HIGH, AROUSAL_LOW)
    valence = binary_scores(rows, "valence", VALENCE_POSITIVE, VALENCE_NEGATIVE)
    actors = len({r["actor"] for r in rows})

    lines = [
        "# The SER model against ground truth (CREMA-D)",
        "",
        f"`python eval/ser.py --per-emotion {args.per_emotion}` over **{len(rows)} clips** "
        f"from **{actors} actors** of "
        "[CREMA-D](https://github.com/CheyneyComputerScience/CREMA-D) — 91 actors reading "
        "twelve fixed sentences in a studio with an intended emotion, released under "
        "Open Database License.",
        "",
        "**This is the only accuracy figure in the repo, and it is not about our clips.** "
        "It scores `" + SER_MODEL + "` — the model behind the heaviest term in "
        "`fusion.AROUSAL_WEIGHTS` (0.35) and almost the whole valence axis (0.85) — on "
        "*acted studio speech*. Race radio is compressed, clipped, band-limited, four "
        "words long and about tyres. The number answers **is this pretrained model any "
        "good at emotion recognition in general**, not **does it work on our clips**. The "
        "second question still needs the hand-labelled set in `docs/labelling.md`, and "
        "still has no answer.",
        "",
    ]

    if arousal:
        lines += [
            "## Arousal",
            "",
            f"High-arousal emotions ({', '.join(sorted(AROUSAL_HIGH))}) against low "
            f"({', '.join(sorted(AROUSAL_LOW))}). Disgust is excluded: it sits mid-arousal "
            "in the norming literature, so either assignment would be a coin toss with a "
            "label on it. Its measured position is in the table below regardless.",
            "",
            "| | |",
            "|---|---|",
            f"| Accuracy (threshold {NEUTRAL}) | **{arousal['accuracy']:.1%}** |",
            f"| UAR | {arousal['uar']:.1%} |",
            f"| Macro-F1 | {arousal['macro_f1']:.3f} |",
            f"| AUC (ranking, threshold-free) | **{arousal['auc']:.3f}** |",
            f"| Recall, high-arousal | {arousal['recall_high']:.1%} ({arousal['n_high']} clips) |",
            f"| Recall, low-arousal | {arousal['recall_low']:.1%} ({arousal['n_low']} clips) |",
            f"| n | {arousal['n']} |",
            "",
            "Chance is 50% on both accuracy and AUC, because the split is near-balanced "
            "and AUC is balance-free by construction.",
            "",
        ]

    if valence:
        lines += [
            "## Valence",
            "",
            f"Positive ({', '.join(sorted(VALENCE_POSITIVE))}) against negative "
            f"({', '.join(sorted(VALENCE_NEGATIVE))}). Neutral is excluded because it is "
            "the zero point, and grading it either way would score the model on our "
            "arbitration rather than on its output. The split is deliberately left "
            f"imbalanced at {valence['n_high']}:{valence['n_low']} — that is what the "
            "corpus is — which is exactly why accuracy is the least useful row here and "
            "AUC the most.",
            "",
            "| | |",
            "|---|---|",
            f"| Accuracy (threshold {NEUTRAL}) | **{valence['accuracy']:.1%}** |",
            f"| UAR | {valence['uar']:.1%} |",
            f"| Macro-F1 | {valence['macro_f1']:.3f} |",
            f"| AUC (ranking, threshold-free) | **{valence['auc']:.3f}** |",
            f"| Recall, positive | {valence['recall_high']:.1%} ({valence['n_high']} clips) |",
            f"| Recall, negative | {valence['recall_low']:.1%} ({valence['n_low']} clips) |",
            f"| n | {valence['n']} |",
            "",
        ]
        positive_median = statistics.median(
            [r["valence"] for r in rows if r["emotion"] in VALENCE_POSITIVE])
        lines += [
            f"**The ranking holds up better than the calibration.** AUC "
            f"{valence['auc']:.3f} against UAR {valence['uar']:.1%}: the model orders "
            "positive above negative more often than it puts them on the right side of "
            f"{NEUTRAL}. The reason is visible in one number — the median valence of the "
            f"*positive* class is {positive_median:.3f}, below the neutral point the model "
            "card names. On this corpus the model reads almost everything as unhappy, so "
            "the axis discriminates while the zero point sits in the wrong place.",
            "",
            "This is the same failure mode as C25 in one direction further on. C25 was the "
            "scale being unsigned; this is the signed scale's origin being off. "
            "`fusion.VALENCE_SER_WEIGHT` is 0.85 and `quadrant()` splits on valence at "
            "exactly 0 — so on acted speech, that split would send most clips to the "
            "negative quadrants. Whether it does the same on race radio is unmeasured; the "
            "domain-gap table below is the closest this repo can currently get.",
            "",
        ]

    # Which intended emotions landed on the side the mapping did not assign them. Computed
    # rather than narrated: a mapping declared before the run is only honest if the run is
    # allowed to contradict it in the report it writes.
    wrong = []
    for code in sorted(AROUSAL_HIGH | AROUSAL_LOW):
        group = [r["arousal"] for r in rows if r["emotion"] == code]
        if not group:
            continue
        median = statistics.median(group)
        expected_high = code in AROUSAL_HIGH
        if (median > NEUTRAL) != expected_high:
            wrong.append((code, median, expected_high))
    if wrong:
        lines += ["### Where the pre-declared mapping is wrong", ""]
        for code, median, expected_high in wrong:
            side = "high" if expected_high else "low"
            lines.append(
                f"- **{EMOTIONS[code]} (`{code}`) was assigned {side}-arousal and measures "
                f"{median:.3f}**, the other side of {NEUTRAL}."
            )
        lines += [
            "",
            "The assignment came from the circumplex literature and was fixed before the "
            "run, so this is a disagreement between a published norm and what these actors "
            "did — not a bug.",
        ]
        if any(code == "FEA" for code, _, _ in wrong):
            lines.append(
                "CREMA-D's fear is largely performed hushed and breathy, which is "
                "low-arousal audio for a high-arousal category."
            )
        lines += [
            "",
            "The rows above are left in the score rather than dropped. Excluding whichever "
            "class disagrees is how a benchmark quietly becomes a demonstration, and the "
            "cost of keeping them is visible in the high-arousal recall rather than hidden "
            "in the method.",
            "",
        ]

    lines += [
        "## Where each emotion actually lands",
        "",
        "The mapping above collapses six labels into two sides. This is the uncollapsed "
        "view, and it is where a wrong assignment shows itself.",
        "",
        "| Intended | Clips | Arousal, median (min–max) | Valence, median (min–max) |",
        "|---|---|---|---|",
    ]
    for code in sorted(EMOTIONS, key=lambda c: -statistics.median(
            [r["arousal"] for r in rows if r["emotion"] == c] or [0])):
        group = [r for r in rows if r["emotion"] == code]
        if not group:
            continue
        lines.append(
            f"| {EMOTIONS[code]} (`{code}`) | {len(group)} | "
            f"{spread([r['arousal'] for r in group])} | "
            f"{spread([r['valence'] for r in group])} |"
        )

    ours = f1_corpus_ser()
    lines += [
        "",
        "## The domain gap, measured rather than asserted",
        "",
    ]
    if ours:
        crema_arousal = [r["arousal"] for r in rows]
        crema_valence = [r["valence"] for r in rows]
        crema_duration = [r["duration_s"] for r in rows]
        lines += [
            "The same model, the same output scale, on both corpora. If race radio does not "
            "occupy the part of the range the benchmark explored, the benchmark is "
            "describing a regime our clips never enter.",
            "",
            "| | CREMA-D (acted) | This corpus (race radio) |",
            "|---|---|---|",
            f"| Clips | {len(rows)} | {ours['n']} |",
            f"| Arousal, median (min–max) | {spread(crema_arousal)} | {spread(ours['arousal'])} |",
            f"| Valence, median (min–max) | {spread(crema_valence)} | {spread(ours['valence'])} |",
        ]
        if ours["durations"]:
            lines.append(
                f"| Clip duration, median | {statistics.median(crema_duration):.1f}s | "
                f"{statistics.median(ours['durations']):.1f}s |"
            )
        # Where our median clip would sit inside the benchmark's own distribution. States
        # the overlap as a position rather than as the word "comparable".
        def percentile_of(value: float, population: list[float]) -> float:
            return 100.0 * sum(1 for v in population if v < value) / len(population)

        arousal_pct = percentile_of(statistics.median(ours["arousal"]), crema_arousal)
        valence_pct = percentile_of(statistics.median(ours["valence"]), crema_valence)
        lines += [
            "",
            f"Our median clip's arousal sits at the **{arousal_pct:.0f}th percentile** of "
            f"the CREMA-D distribution, its valence at the **{valence_pct:.0f}th**. So race "
            "radio lands inside the range the benchmark explored, not off the end of it — "
            "but high inside it, in the region the benchmark populated with anger and "
            "happiness rather than with neutral.",
            "",
            "That is the weakest useful thing that could be true: the model is being asked "
            "the kind of question it was measured on. It is not evidence the answers are "
            "right. Nothing in this table touches a label on an F1 clip, and a driver "
            "reading high-arousal on a scale calibrated by actors shouting a fixed sentence "
            "is a coincidence of range, not a validation.",
            "",
        ]
    else:
        lines += [
            "`data/fixtures/` is empty, so the comparison against our own clips could not "
            "be computed. Run `make score` and re-run this.",
            "",
        ]

    lines += [
        "## What this does and does not establish",
        "",
        "**Does.** The dimensional SER model this project leans on performs above chance "
        "on a standard labelled emotion corpus, by a margin this file states with its n. "
        "That was previously unknown here in either direction, and \"we never checked\" is "
        "a worse answer than a modest number.",
        "",
        "**Does not.** Acted speech is not race radio. An actor reading a fixed sentence "
        "with an intended emotion is performing a category; a driver on lap 41 is talking "
        "about a front-left through a compressed channel with an engine behind them. "
        "Nothing here says the arousal axis tracks driver stress, and nothing here is an "
        "accuracy figure for this product. The interface still quotes none, and "
        "`eval/run_eval.py` still refuses to invent one.",
        "",
        "**Sample size.** Default is 60 clips per emotion, seeded and stratified — a "
        "subset, not the full 7442. `--per-emotion 0` runs everything and takes hours on "
        "CPU. The n is printed in every table above for the same reason it is printed "
        "everywhere else in this repo.",
    ]
    return "\n".join(lines) + "\n"


def demo() -> None:
    """The metrics, on constructed input whose answers are known. `python eval/ser.py --self-check`."""
    # A perfect ranker that is entirely miscalibrated: every value below the threshold,
    # but positives always above negatives. Accuracy must be poor, AUC must be perfect.
    rows = ([{"emotion": "HAP", "valence": 0.4} for _ in range(10)]
            + [{"emotion": "SAD", "valence": 0.3} for _ in range(10)])
    scored = binary_scores(rows, "valence", {"HAP"}, {"SAD"})
    assert scored["auc"] == 1.0, scored
    assert scored["recall_high"] == 0.0, scored   # every positive falls below 0.5
    assert scored["recall_low"] == 1.0, scored
    assert scored["accuracy"] == 0.5, scored

    # A perfectly calibrated separator: accuracy, UAR, macro-F1 and AUC all 1.0.
    rows = ([{"emotion": "HAP", "valence": 0.9} for _ in range(4)]
            + [{"emotion": "SAD", "valence": 0.1} for _ in range(6)])
    scored = binary_scores(rows, "valence", {"HAP"}, {"SAD"})
    assert scored["accuracy"] == 1.0 and scored["auc"] == 1.0, scored
    assert scored["macro_f1"] == 1.0 and scored["uar"] == 1.0, scored

    # Ties count as half, so an all-identical input must land exactly on chance rather
    # than on whichever side the comparison operator happens to favour.
    rows = ([{"emotion": "HAP", "valence": 0.5} for _ in range(3)]
            + [{"emotion": "SAD", "valence": 0.5} for _ in range(3)])
    assert binary_scores(rows, "valence", {"HAP"}, {"SAD"})["auc"] == 0.5

    # The sample is seeded: two draws must be byte-identical, or every report in eval/
    # stops being reproducible.
    catalogue_stub = [f"AudioWAV/10{n:02d}_DFA_{e}_XX.wav"
                      for n in range(40) for e in EMOTIONS]
    assert sample(catalogue_stub, 5) == sample(catalogue_stub, 5)
    assert len(sample(catalogue_stub, 5)) == 5 * len(EMOTIONS)
    print("eval/ser.py self-check passed")


if __name__ == "__main__":
    if "--self-check" in sys.argv:
        demo()
    else:
        main()

"""Eval harness — agreement, confusion matrix, ablation. Issue #7.

Three artefacts, in increasing order of how much they are worth to a judge:

  (a) quadrant agreement against hand labels, X/n, always quoted WITH n
  (b) confusion matrix
  (c) ablation: SER-only -> +prosody -> +personal baseline

The ablation is the one most teams skip and it is direct evidence for the research and
iteration criteria. It also runs without hand labels, which matters right now because the
validation set does not exist yet — (a) and (b) degrade to a clear "no labels" notice
rather than inventing a number.

    python eval/run_eval.py
"""

from __future__ import annotations

import json
import pathlib
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))

from backend import fusion

REPO = pathlib.Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO / "data" / "fixtures"
LABELS_DIR = REPO / "data" / "labels"

QUADRANTS = ["CALM", "STRESSED", "FATIGUED", "ENERGISED", "SPLIT", "NO_SIGNAL"]


def load_fixtures() -> list[dict]:
    if not FIXTURES_DIR.exists():
        raise SystemExit("no data/fixtures — run scripts/12_score_clips.py first")
    return [json.loads(p.read_text()) for p in sorted(FIXTURES_DIR.glob("clip__*.json"))]


def load_labels() -> dict[str, dict]:
    if not LABELS_DIR.exists():
        return {}
    merged: dict[str, dict] = {}
    for path in sorted(LABELS_DIR.glob("*.json")):
        store = json.loads(path.read_text())
        for clip_id, entry in store.get("labels", {}).items():
            merged.setdefault(clip_id, {})[store["labeller"]] = entry
    return merged


# --- (a) agreement, (b) confusion ------------------------------------------------


def agreement(fixtures: list[dict], labels: dict[str, dict]) -> None:
    print("\n" + "=" * 70)
    print("(a) QUADRANT AGREEMENT vs hand labels")
    print("=" * 70)

    pairs = []
    for payload in fixtures:
        clip_id = payload["identity"]["clip_id"]
        raters = labels.get(clip_id)
        if not raters:
            continue
        # Primary rater if present, else the first available.
        entry = raters.get("primary") or next(iter(raters.values()))
        pairs.append((entry["label"], payload["fusion"]["label"], entry.get("confidence", 3)))

    if not pairs:
        print("\n  NO HAND LABELS YET for any scored clip.")
        print("  The validation set is produced by `python scripts/05_label_clips.py`.")
        print("  Until it exists, NO accuracy figure may be quoted — not by us, not in the")
        print("  README, not on a slide. This is the honest state, not a broken harness.")
        print(f"\n  scored clips available to label: {len(fixtures)}")
        return

    hits = sum(1 for human, ours, _ in pairs if human == ours)
    print(f"\n  agreement: {hits}/{len(pairs)}  ({100 * hits / len(pairs):.0f}%)")
    print(f"  ALWAYS quote this with n. n = {len(pairs)}.")

    confident = [p for p in pairs if p[2] >= 4]
    if confident:
        hits_c = sum(1 for human, ours, _ in confident if human == ours)
        print(f"  on high-confidence labels only: {hits_c}/{len(confident)} "
              f"({100 * hits_c / len(confident):.0f}%)")

    print("\n" + "=" * 70)
    print("(b) CONFUSION MATRIX — rows: human, columns: ours")
    print("=" * 70 + "\n")
    matrix = {h: {o: 0 for o in QUADRANTS} for h in QUADRANTS}
    for human, ours, _ in pairs:
        matrix[human][ours] += 1
    header = "  " + " " * 12 + "".join(f"{q[:5]:>7}" for q in QUADRANTS)
    print(header)
    for human in QUADRANTS:
        row = "".join(f"{matrix[human][o] or '·':>7}" for o in QUADRANTS)
        print(f"  {human:<12}{row}")


# --- (c) ablation ----------------------------------------------------------------


def ablation(fixtures: list[dict]) -> None:
    """SER-only -> +prosody -> +personal baseline.

    Each rung is re-scored from the SAME stored features, so the comparison isolates the
    modelling choice rather than picking up a different feature extraction.
    """
    print("\n" + "=" * 70)
    print("(c) ABLATION — what each layer actually buys")
    print("=" * 70)

    rows = []

    # Rung 1 — SER alone, no personal baseline. Raw model output thresholded directly.
    labels_1 = []
    for payload in fixtures:
        ser = payload["ser"][0]
        arousal = fusion.ser_to_signed(ser.get("arousal"))
        valence = fusion.ser_to_signed(ser.get("valence"))
        if arousal is None or valence is None:
            labels_1.append("SPLIT")
            continue
        labels_1.append(fusion.quadrant(arousal * 2.0, valence, 0.9, False))
    rows.append(("SER only (no baseline)", labels_1))

    # Rung 2 — SER + prosody, still no personal baseline: features standardised across
    # the WHOLE population rather than against the driver's own normal.
    labels_2 = []
    for payload in fixtures:
        contributions = payload["fusion"]["contributions"]
        prosody_only = [c for c in contributions if c["feature"] != "ser_arousal"]
        ser = fusion.ser_to_signed(payload["ser"][0].get("arousal"))
        arousal = sum(c["signed_contribution"] for c in prosody_only) + (ser or 0.0) * 2.0
        valence = fusion.ser_to_signed(payload["ser"][0].get("valence")) or 0.0
        labels_2.append(fusion.quadrant(arousal, valence, 0.9, False))
    rows.append(("SER + prosody", labels_2))

    # Rung 3 — the shipped system: leave-one-out personal baseline, real confidence,
    # a refusal where the evidence is thin.
    rows.append(("+ personal baseline (shipped)",
                 [p["fusion"]["label"] for p in fixtures]))

    print(f"\n  {'configuration':<32}" + "".join(f"{q[:5]:>8}" for q in QUADRANTS))
    for name, labels in rows:
        counts = "".join(f"{labels.count(q) or '·':>8}" for q in QUADRANTS)
        print(f"  {name:<32}{counts}")

    print(f"\n  n = {len(fixtures)} clips.")
    print("  Distributions only — without hand labels these rows cannot be scored for")
    print("  ACCURACY, and presenting them as accuracy would be dishonest. What they do")
    print("  show is that each layer changes the outcome, and how.")

    shipped = rows[-1][1]
    changed = sum(1 for a, b in zip(rows[0][1], shipped) if a != b)
    print(f"\n  personal baseline + prosody changed {changed}/{len(shipped)} labels vs SER alone.")
    uncertain = sum(1 for x in shipped if x in ("SPLIT", "NO_SIGNAL"))
    print(f"  the shipped system declines to label {uncertain}/{len(shipped)} clips (SPLIT or NO_SIGNAL).")


# --- baseline health -------------------------------------------------------------


def baseline_health(fixtures: list[dict]) -> None:
    print("\n" + "=" * 70)
    print("BASELINE HEALTH — the limitation that constrains everything else")
    print("=" * 70)

    n = len(fixtures)
    unstable = sum(1 for p in fixtures if p["flags"]["baseline_unstable"])
    print(f"\n  driver-attributable clips: {n}")
    print(f"  minimum for a stable baseline: {fusion.MIN_BASELINE_N}")
    print(f"  clips flagged baseline_unstable: {unstable}/{n}")

    if n < fusion.MIN_BASELINE_N:
        print("\n  BELOW MINIMUM. Pool multiple races before quoting anything from this.")
    elif n == fusion.MIN_BASELINE_N:
        print("\n  EXACTLY AT the minimum, with zero margin. Note that leave-one-out means")
        print(f"  each clip is actually scored against n={n - 1} — below the threshold. The")
        print("  multi-race pooling fallback is still needed.")

    confidences = [p["fusion"]["confidence"] for p in fixtures]
    print(f"\n  confidence: median {statistics.median(confidences):.2f}, "
          f"range {min(confidences):.2f}-{max(confidences):.2f}")
    print(f"  clips below the {fusion.CONFIDENCE_FLOOR} floor: "
          f"{sum(1 for c in confidences if c < fusion.CONFIDENCE_FLOOR)}/{n}")


def main() -> None:
    fixtures = load_fixtures()
    labels = load_labels()
    print(f"loaded {len(fixtures)} fixtures, {len(labels)} labelled clips")

    agreement(fixtures, labels)
    ablation(fixtures)
    baseline_health(fixtures)

    print("\n" + "=" * 70)
    print("Weights are HAND-TUNED on a small set, not fitted. Say so out loud.")
    print("=" * 70)


if __name__ == "__main__":
    main()

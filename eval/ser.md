# The SER model against ground truth (CREMA-D)

`python eval/ser.py --per-emotion 60` over **360 clips** from **91 actors** of [CREMA-D](https://github.com/CheyneyComputerScience/CREMA-D) — 91 actors reading twelve fixed sentences in a studio with an intended emotion, released under Open Database License.

**This is the only accuracy figure in the repo, and it is not about our clips.** It scores `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` — the model behind the heaviest term in `fusion.AROUSAL_WEIGHTS` (0.35) and almost the whole valence axis (0.85) — on *acted studio speech*. Race radio is compressed, clipped, band-limited, four words long and about tyres. The number answers **is this pretrained model any good at emotion recognition in general**, not **does it work on our clips**. The second question still needs the hand-labelled set in `docs/labelling.md`, and still has no answer.

## Arousal

High-arousal emotions (ANG, FEA, HAP) against low (NEU, SAD). Disgust is excluded: it sits mid-arousal in the norming literature, so either assignment would be a coin toss with a label on it. Its measured position is in the table below regardless.

| | |
|---|---|
| Accuracy (threshold 0.5) | **73.7%** |
| UAR | 78.1% |
| Macro-F1 | 0.736 |
| AUC (ranking, threshold-free) | **0.862** |
| Recall, high-arousal | 56.1% (180 clips) |
| Recall, low-arousal | 100.0% (120 clips) |
| n | 300 |

Chance is 50% on both accuracy and AUC, because the split is near-balanced and AUC is balance-free by construction.

## Valence

Positive (HAP) against negative (ANG, DIS, FEA, SAD). Neutral is excluded because it is the zero point, and grading it either way would score the model on our arbitration rather than on its output. The split is deliberately left imbalanced at 60:240 — that is what the corpus is — which is exactly why accuracy is the least useful row here and AUC the most.

| | |
|---|---|
| Accuracy (threshold 0.5) | **80.0%** |
| UAR | 60.6% |
| Macro-F1 | 0.622 |
| AUC (ranking, threshold-free) | **0.729** |
| Recall, positive | 28.3% (60 clips) |
| Recall, negative | 92.9% (240 clips) |
| n | 300 |

**The ranking holds up better than the calibration.** AUC 0.729 against UAR 60.6%: the model orders positive above negative more often than it puts them on the right side of 0.5. The reason is visible in one number — the median valence of the *positive* class is 0.445, below the neutral point the model card names. On this corpus the model reads almost everything as unhappy, so the axis discriminates while the zero point sits in the wrong place.

This is the same failure mode as C25 in one direction further on. C25 was the scale being unsigned; this is the signed scale's origin being off. `fusion.VALENCE_SER_WEIGHT` is 0.85 and `quadrant()` splits on valence at exactly 0 — so on acted speech, that split would send most clips to the negative quadrants. Whether it does the same on race radio is unmeasured; the domain-gap table below is the closest this repo can currently get.

### Where the pre-declared mapping is wrong

- **fear (`FEA`) was assigned high-arousal and measures 0.365**, the other side of 0.5.
- **happiness (`HAP`) was assigned high-arousal and measures 0.495**, the other side of 0.5.

The assignment came from the circumplex literature and was fixed before the run, so this is a disagreement between a published norm and what these actors did — not a bug.
CREMA-D's fear is largely performed hushed and breathy, which is low-arousal audio for a high-arousal category.

The rows above are left in the score rather than dropped. Excluding whichever class disagrees is how a benchmark quietly becomes a demonstration, and the cost of keeping them is visible in the high-arousal recall rather than hidden in the method.

## Where each emotion actually lands

The mapping above collapses six labels into two sides. This is the uncollapsed view, and it is where a wrong assignment shows itself.

| Intended | Clips | Arousal, median (min–max) | Valence, median (min–max) |
|---|---|---|---|
| anger (`ANG`) | 60 | 0.616 (0.208–0.999) | 0.380 (0.068–0.598) |
| happiness (`HAP`) | 60 | 0.495 (0.188–0.792) | 0.445 (0.244–0.706) |
| fear (`FEA`) | 60 | 0.365 (0.001–0.814) | 0.358 (0.160–0.570) |
| disgust (`DIS`) | 60 | 0.341 (0.069–0.734) | 0.356 (0.145–0.582) |
| neutral (`NEU`) | 60 | 0.296 (0.069–0.450) | 0.370 (0.214–0.604) |
| sadness (`SAD`) | 60 | 0.182 (-0.023–0.399) | 0.336 (0.180–0.619) |

## The domain gap, measured rather than asserted

The same model, the same output scale, on both corpora. If race radio does not occupy the part of the range the benchmark explored, the benchmark is describing a regime our clips never enter.

| | CREMA-D (acted) | This corpus (race radio) |
|---|---|---|
| Clips | 360 | 68 |
| Arousal, median (min–max) | 0.356 (-0.023–0.999) | 0.632 (0.306–0.856) |
| Valence, median (min–max) | 0.367 (0.068–0.706) | 0.613 (0.225–0.879) |
| Clip duration, median | 2.5s | 1.9s |

Our median clip's arousal sits at the **88th percentile** of the CREMA-D distribution, its valence at the **98th**. So race radio lands inside the range the benchmark explored, not off the end of it — but high inside it, in the region the benchmark populated with anger and happiness rather than with neutral.

That is the weakest useful thing that could be true: the model is being asked the kind of question it was measured on. It is not evidence the answers are right. Nothing in this table touches a label on an F1 clip, and a driver reading high-arousal on a scale calibrated by actors shouting a fixed sentence is a coincidence of range, not a validation.

## What this does and does not establish

**Does.** The dimensional SER model this project leans on performs above chance on a standard labelled emotion corpus, by a margin this file states with its n. That was previously unknown here in either direction, and "we never checked" is a worse answer than a modest number.

**Does not.** Acted speech is not race radio. An actor reading a fixed sentence with an intended emotion is performing a category; a driver on lap 41 is talking about a front-left through a compressed channel with an engine behind them. Nothing here says the arousal axis tracks driver stress, and nothing here is an accuracy figure for this product. The interface still quotes none, and `eval/run_eval.py` still refuses to invent one.

**Sample size.** Default is 60 clips per emotion, seeded and stratified — a subset, not the full 7442. `--per-emotion 0` runs everything and takes hours on CPU. The n is printed in every table above for the same reason it is printed everywhere else in this repo.

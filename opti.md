I dug through your actual code (fusion.py, advisor.py, correlate.py, app.py, the eval reports) — this is honestly one of the most rigorous hackathon codebases I've seen. Real stats (leave-one-out baselines, permutation tests, jackknife, bootstrap CIs), honest self-critique baked into the README, a refusal-to-answer path for junk audio. Most teams don't do a tenth of this. So the good news is you're not starting from a weak base — you're optimizing an already-strong one.

Here's what I'd actually spend time on before round 2, in priority order.

## 1. The biggest risk: "upload" doesn't actually work

The problem statement literally says *"you can play or upload a radio audio clip."* Right now:

- There's **no upload button anywhere in the frontend** (I checked every component).
- The backend's `/analyze` endpoint — the one meant to handle a new clip — returns a hardcoded **501 Not Implemented** ("see issue #6").
- Everything the judges will see is precomputed fixtures for 47 pre-selected clips.

This is fine as an architecture choice (never call live models during a demo, that's smart), but if a round-2 judge asks "can I give you a clip you've never seen?" the honest answer right now is no. That's a serious gap against the exact problem statement you're being judged on.

**The fix isn't as big as it sounds** — you already have all the pieces. `scripts/07_extract_features.py`, `scripts/09_segment_speakers.py`, and `scripts/12_score_clips.py` already do this exact pipeline offline. Wiring `/analyze` to call that same code on an uploaded file (even if it takes 10-15 seconds and only works for one demo clip, like PLAN.md itself says: *"Live /analyze exists and gets demoed exactly once"*) turns your weakest point into a live proof that the pipeline is real, not just a slideshow of canned results.

## 2. A calibration bug you already found but haven't fixed

This one's a quick, high-value fix. Your own `eval/ser.md` measured that the SER model's valence "neutral" point is shifted — happy actors score a median of **0.495**, not the 0.5 the model assumes. Sad/angry/fearful cluster around 0.35-0.38. So your zero point (`SER_NEUTRAL = 0.5` in fusion.py) is measurably wrong, and it drives `quadrant()` which decides FATIGUED vs CALM vs STRESSED.

You've documented this beautifully as a limitation. But you could actually **correct** it instead of just disclosing it — recentre `SER_NEUTRAL` (or add a separate calibrated constant) using the CREMA-D-measured shift, and report the corrected number alongside the old one. That's a genuine, defensible, "we found a bug in a published model and fixed our system for it" story — very strong for judges who like to see real engineering judgment, not just self-awareness.

## 3. Weights are hand-tuned — you can partially fix this without needing labels

You're upfront that `AROUSAL_WEIGHTS` and `STRAIN_WEIGHTS` are hand-picked, not fitted, because there's no labelled data. That's honest, but here's a way to improve it without needing a huge labelled set:

- You already have **known-answer perturbation tests** (raise pitch → f0_mean should rise, etc.) — 94/104 passing. That's a form of ground truth. You could turn a subset of these synthetic perturbations into a tiny regression target and fit weights against them instead of eyeballing them from literature.
- Even hand-labelling **20-30 of your 47 clips** (you already have `docs/labelling.md` planned — do it) gets you an actual accuracy number for the fusion output, which is the one number your README currently and explicitly does *not* have. That's the single most convincing thing you could add for round 2: right now your strongest claim is "we didn't cheat," a labelled subset lets you also claim "and here's roughly how good it is."

## 4. The known speaker-leakage issue

Your own README admits the driver channel sometimes contains a second voice (bimodal pitch clusters, 13/68 clips flagged). This is a real accuracy problem, not just a disclosure. If you have time, a proper diarization pass (e.g. `pyannote.audio`) instead of your current channel-heuristic would shrink this list and is a concrete, measurable win — you already have the eval machinery to prove it improved.

## 5. No temporal smoothing across a session

Right now every clip is scored independently. But stress/fatigue in real life doesn't reset between radio calls — a driver who was STRESSED two laps ago is more likely to still be elevated now. A simple, still fully transparent addition: a mild exponential smoothing or a "trend" indicator (is this clip higher or lower than the last N clips from this driver) alongside the per-clip reading. This adds real signal without giving up interpretability — it's still just arithmetic on your existing z-scores.

## 6. Corpus size — the honest ceiling

47 clips across 5 driver-weekends is thin, and you say so. If you have any time left, pulling in a few more GPs from the same public F1 team-radio dataset (same schema, same pipeline, no new code needed) mainly to push more driver-weekends past your own `MIN_BASELINE_N = 8` threshold would strengthen the "baseline_unstable" flag story — right now your demo session itself (Hungarian GP, n=8) is borderline.

## What I'd actually do with limited time before round 2

1. **Wire up `/analyze` for one real upload path** — even a slow, single-demo version. This directly answers the problem statement.
2. **Fix the valence zero-point** using your own measured CREMA-D shift — small code change, strong "we found and fixed our own bug" narrative.
3. **Hand-label 20-30 clips** and report a real accuracy number for the fusion output specifically — right now you have zero, and it's the most obvious thing judges will ask about.
4. Everything else (diarization, smoothing, more data) is good but lower priority — do them if 1-3 are done with time to spare.

If you want, I can help you actually write the `/analyze` live-inference code, or the calibration fix in `fusion.py` — just point me at which one you want to tackle first.
# Improving the Model — A Practical Roadmap

> **Status:** Living document. Last updated 2026-08-18.
> **Audience:** Contributors, judges, and future maintainers who want to know what
> "make the model better" actually means here and what to do first.

---

## Where the model stands today

The system is **not a single model** — it is a three-stage pipeline, and each stage has
a different ceiling and a different bottleneck:

```
Stage 1: Feature extraction
  ├── Praat/parselmouth prosody (f0, jitter, shimmer, HNR, RMS, pauses)
  └── audeering wav2vec2 SER (arousal, valence, dominance)

Stage 2: Linear fusion
  └── arousal = Σ(hand-tuned weight × leave-one-out z-score)
      valence = 0.85 × SER + 0.15 × text sentiment

Stage 3: Quadrant labelling
  └── arousal × valence → ENERGISED / STRESSED / FATIGUED / CALM
      (or a refusal: NO_SIGNAL = no readable voice, SPLIT = channels disagree)
```

### What is already "AI"

The SER model (`audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim`) is a **317M
parameter deep neural network** fine-tuned on the MSP-Podcast corpus for dimensional
emotion recognition. It is the largest single contributor to the arousal axis (weight
0.35). The system already uses AI — the fusion layer is where the interpretability lives.

### What is deliberately not AI

The fusion is **linear on purpose**. Each feature's contribution is exactly
`weight × z-score`, which means the contribution bars in the UI are *exact attributions*,
not SHAP approximations. This is the project's strongest trust argument against a judge
who asks "why should I believe this label?" Replacing it with a non-linear model would
need to clear a high bar: the accuracy gain must outweigh the loss of exact attribution.

---

## What data do we actually have?

### The full dataset (HuggingFace: MikCil/f1-team-radio)

| Stat | Count |
|---|---|
| **Total clips in index** | **6,144** |
| **Unique races** | **68** (2023–2025 seasons) |
| **Unique drivers** | **28** |

The audio lives in HuggingFace parquet shards and is fetched on demand with
`python scripts/06_fetch_audio.py`. It is not pre-downloaded — each session is pulled
when needed. **All 6,144 clips are available to process.**

### What we currently use

| Resource | Count | Detail |
|---|---|---|
| Local audio files (mp3) | **32** | All Norris, 2024 Hungarian GP only |
| Processed sessions (with fixtures) | **8** | See table below |
| Sessions with only context (no SER/fixtures) | **3** more | Have context + segments but not scored |

### Already-processed sessions (have fixtures in `data/fixtures/`)

| Session | Driver | Code | Fixture clips |
|---|---|---|---|
| 2024 Hungarian GP | Lando Norris | `LANNOR01` | 8 |
| 2024 Hungarian GP | Max Verstappen | `MAXVER01` | 10 |
| 2024 Hungarian GP | Lewis Hamilton | `LEWHAM01` | 8 |
| 2024 Hungarian GP | George Russell | `GEORUS01` | 3 |
| 2023 United States GP | Lando Norris | `LANNOR01` | 14 |
| 2023 Monaco GP | George Russell | `GEORUS01` | 10 |
| 2023 Miami GP | Max Verstappen | `MAXVER01` | 10 |
| 2023 Mexico City GP | Oscar Piastri | `OSCPIA01` | 5 |

**Total scored clips across all sessions: ~68**

### What's available but not yet processed

The remaining **~6,076 clips** across 68 races are sitting in HuggingFace, ready to
fetch and score. No new data collection is needed — just running the pipeline.

---

## The real bottleneck

| Resource | Current | Minimum for confidence |
|---|---|---|
| Driver-attributable clips (scored) | **~68** across 8 sessions | 150+ across 10+ sessions |
| Hand labels | **0** | 50+ (inter-rater agreement measured) |
| Race sessions (scored) | **8** (4 races, 6 drivers) | 15+ races, varied conditions |
| Drivers with fixtures | **4** (NOR, VER, HAM, RUS, PIA) | 6–8 for cross-driver validation |

Every improvement below is ordered by **impact per hour of work**, not by technical
impressiveness.

---

## Tier 1 — High impact, no model changes

These improve the output without touching `fusion.py` or training anything.

### 1.1 Add more race sessions

**Why it matters most.** The baselines ("normal for this driver") improve with more clips.
Adding sessions is the single fastest way to make the baselines stable, correlations
meaningful, and the dashboard useful across multiple races.

**How to process a new session:**

```bash
# 1. Ingest OpenF1 context (laps, stints, weather) — writes the clip_context/lap_context
#    files that 09 and 12 read. (01_verify_join.py only sanity-checks the join; it does
#    not write these files, and 07's feature extraction is called internally by 09/12,
#    not run standalone.)
python scripts/04_ingest_context.py --race <RACE_ID> --driver <DRIVER_ID>

# 2. Fetch audio from HuggingFace (one-time download per session)
python scripts/06_fetch_audio.py --race <RACE_ID> --driver <DRIVER_ID>

# 3. Segment speakers (driver vs engineer) — also extracts prosody internally
python scripts/09_segment_speakers.py --race <RACE_ID> --driver <DRIVER_ID>

# 4. Score through the fusion pipeline (loads the SER model)
python scripts/12_score_clips.py --race <RACE_ID> --driver <DRIVER_ID>
```

Or, for several sessions at once, use the sweep script — it runs this exact chain per
session, keeps going past a failing weekend, and prints a summary at the end:

```bash
python scripts/13_sweep.py --only <RACE_ID>          # one session
python scripts/13_sweep.py --all --min-clips 5       # every combo in the dataset, 5+ clips
```

---

### All available sessions by driver

Below is every driver-session combination in the dataset with **5 or more clips** — the
minimum for meaningful processing. Context files (OpenF1 laps, stints, weather) are
fetched automatically by `01_verify_join.py`. Audio is fetched by `06_fetch_audio.py`.

**Legend:**
- ✅ = already has fixtures (fully processed)
- 🔧 = has context/segments but not scored yet
- ⬜ = available in dataset, not yet fetched

---

#### Lando Norris (`LANNOR01`) — 671 clips across 68 races

The most-recorded driver in the dataset. Highest priority for multi-session baselines.

| Season | Race | Clips | Status | Notes |
|---|---|---|---|---|
| 2023 | Australian GP | ~5 | ⬜ | Early 2023 season |
| 2023 | Austrian GP | ~7 | ⬜ | Sprint format |
| 2023 | Azerbaijan GP | ~5 | ⬜ | Street circuit |
| 2023 | Bahrain GP | ~5 | ⬜ | Season opener |
| 2023 | Belgian GP | ~6 | ⬜ | Spa, variable weather potential |
| 2023 | British GP | ~7 | ⬜ | Home race |
| 2023 | Canadian GP | ~5 | ⬜ | Montréal |
| 2023 | Dutch GP | ~9 | ⬜ | Zandvoort |
| 2023 | Italian GP | ~9 | ⬜ | Monza, high-speed |
| 2023 | Japanese GP | ~8 | ⬜ | Suzuka |
| 2023 | Mexico City GP | ~10 | ⬜ | High altitude |
| 2023 | Miami GP | ~8 | ⬜ | Street-ish circuit |
| 2023 | Monaco GP | ~10 | ⬜ | Street circuit, high stress |
| 2023 | Qatar GP | ~7 | ⬜ | Sprint format, heat |
| 2023 | Saudi Arabian GP | ~6 | ⬜ | Jeddah, high-speed street |
| 2023 | Spanish GP | ~8 | ⬜ | Barcelona testing ground |
| 2023 | São Paulo GP | ~5 | ⬜ | Interlagos, potential rain |
| 2023 | United States GP | 14 | ✅ | COTA, sprint format |
| 2024 | Australian GP | ~6 | 🔧 | Has context, not scored |
| 2024 | Austrian GP | ~5 | ⬜ | Sprint + VER contact! |
| 2024 | Bahrain GP | ~7 | ⬜ | Season opener |
| 2024 | Belgian GP | ~7 | ⬜ | Spa |
| 2024 | British GP | ~5 | ⬜ | Rain-to-dry, Norris led |
| 2024 | Canadian GP | ~8 | ⬜ | Montréal |
| 2024 | Chinese GP | ~7 | ⬜ | Sprint format |
| 2024 | Dutch GP | ~5 | ⬜ | Zandvoort |
| 2024 | Hungarian GP | 8 | ✅ | **Primary session** |
| 2024 | Italian GP | ~6 | ⬜ | Monza |
| 2024 | Japanese GP | ~13 | ⬜ | **High clip count** |
| 2024 | Las Vegas GP | ~14 | ⬜ | **High clip count**, night race |
| 2024 | Mexico City GP | ~18 | ⬜ | **Highest 2024 clip count** |
| 2024 | Miami GP | ~17 | ⬜ | **High clip count** |
| 2024 | Monaco GP | ~9 | ⬜ | Street circuit |
| 2024 | Qatar GP | ~20 | ⬜ | **Highest clip count of any session** |
| 2024 | Saudi Arabian GP | ~7 | ⬜ | Jeddah |
| 2024 | Singapore GP | ~10 | ⬜ | Night, street circuit, fatigue |
| 2024 | Spanish GP | ~14 | ⬜ | **High clip count** |
| 2024 | São Paulo GP | ~16 | ⬜ | **High clip count**, rain chaos |
| 2024 | United States GP | ~17 | ⬜ | **High clip count**, sprint |
| 2025 | Abu Dhabi GP | ~6 | ⬜ | 2025 season |
| 2025 | Australian GP | ~8 | ⬜ | 2025 season |
| 2025 | Austrian GP | ~10 | ⬜ | 2025 season |
| 2025 | Bahrain GP | ~7 | ⬜ | 2025 season |
| 2025 | Belgian GP | ~7 | ⬜ | 2025 season |
| 2025 | British GP | ~7 | ⬜ | 2025 season |
| 2025 | Canadian GP | ~5 | ⬜ | 2025 season |
| 2025 | Chinese GP | ~15 | ⬜ | **High clip count**, 2025 |
| 2025 | Dutch GP | ~10 | ⬜ | 2025 season |
| 2025 | Hungarian GP | ~12 | ⬜ | 2025 season, **same track as primary** |
| 2025 | Italian GP | ~5 | ⬜ | 2025 season |
| 2025 | Japanese GP | ~8 | ⬜ | 2025 season |
| 2025 | Monaco GP | ~7 | ⬜ | 2025 season |
| 2025 | Qatar GP | ~9 | ⬜ | 2025 season |
| 2025 | Singapore GP | ~6 | ⬜ | 2025 season |

---

#### Max Verstappen (`MAXVER01`) — 511 clips across 67 races

| Season | Race | Clips | Status | Notes |
|---|---|---|---|---|
| 2023 | Australian GP | ~5 | ⬜ | |
| 2023 | Austrian GP | ~7 | ⬜ | Home race |
| 2023 | Azerbaijan GP | ~5 | ⬜ | |
| 2023 | Bahrain GP | ~5 | ⬜ | |
| 2023 | Belgian GP | ~6 | ⬜ | Spa |
| 2023 | British GP | ~7 | ⬜ | |
| 2023 | Canadian GP | ~5 | ⬜ | |
| 2023 | Dutch GP | ~9 | ⬜ | **Home race**, high emotions |
| 2023 | Italian GP | ~9 | ⬜ | |
| 2023 | Japanese GP | ~8 | ⬜ | |
| 2023 | Mexico City GP | ~10 | ⬜ | |
| 2023 | Miami GP | 10 | ✅ | |
| 2023 | Monaco GP | ~10 | ⬜ | Street circuit frustration |
| 2023 | Qatar GP | ~7 | ⬜ | |
| 2023 | Saudi Arabian GP | ~6 | ⬜ | |
| 2023 | Spanish GP | ~8 | ⬜ | |
| 2024 | Austrian GP | ~5 | ⬜ | **NOR contact incident** |
| 2024 | Bahrain GP | ~7 | ⬜ | |
| 2024 | Belgian GP | ~7 | ⬜ | |
| 2024 | Canadian GP | ~8 | ⬜ | |
| 2024 | Chinese GP | ~7 | ⬜ | |
| 2024 | Hungarian GP | 10 | ✅ | Same session as NOR |
| 2024 | Japanese GP | ~7 | ⬜ | |
| 2024 | Las Vegas GP | ~17 | ⬜ | **High clip count** |
| 2024 | Mexico City GP | ~9 | ⬜ | |
| 2024 | Miami GP | ~11 | ⬜ | |
| 2024 | Qatar GP | ~10 | ⬜ | |
| 2024 | Spanish GP | ~12 | ⬜ | **High clip count** |
| 2024 | São Paulo GP | ~7 | ⬜ | Rain chaos, recovery drive |
| 2024 | United States GP | ~10 | ⬜ | |
| 2025 | Abu Dhabi GP | ~5 | ⬜ | |
| 2025 | Italian GP | ~6 | ⬜ | |
| 2025 | Japanese GP | ~9 | ⬜ | |
| 2025 | Miami GP | ~8 | ⬜ | |
| 2025 | Qatar GP | ~7 | ⬜ | |
| 2025 | Saudi Arabian GP | ~5 | ⬜ | |
| 2025 | Spanish GP | ~11 | ⬜ | **High clip count** |
| 2025 | São Paulo GP | ~8 | ⬜ | |

---

#### Lewis Hamilton (`LEWHAM01`) — 475 clips across 64 races

| Season | Race | Clips | Status | Notes |
|---|---|---|---|---|
| 2023 | Australian GP | ~5 | ⬜ | |
| 2023 | Austrian GP | ~7 | ⬜ | |
| 2023 | Belgian GP | ~6 | ⬜ | |
| 2023 | British GP | ~7 | ⬜ | Home race |
| 2023 | Dutch GP | ~9 | ⬜ | |
| 2023 | Italian GP | ~9 | ⬜ | |
| 2023 | Japanese GP | ~8 | ⬜ | |
| 2023 | Mexico City GP | ~10 | ⬜ | |
| 2023 | Miami GP | ~8 | ⬜ | |
| 2023 | Monaco GP | ~10 | ⬜ | |
| 2023 | Saudi Arabian GP | ~6 | ⬜ | |
| 2023 | Spanish GP | ~8 | ⬜ | |
| 2024 | Bahrain GP | ~7 | ⬜ | |
| 2024 | Belgian GP | ~7 | ⬜ | |
| 2024 | British GP | ~5 | ⬜ | **Last Merc home race** |
| 2024 | Canadian GP | ~8 | ⬜ | |
| 2024 | Hungarian GP | 8 | ✅ | Same session as NOR/VER |
| 2024 | Las Vegas GP | ~15 | ⬜ | **High clip count** |
| 2024 | Mexico City GP | ~13 | ⬜ | **High clip count** |
| 2024 | Miami GP | ~19 | ⬜ | **Highest HAM clip count** |
| 2024 | Qatar GP | ~12 | ⬜ | |
| 2024 | Singapore GP | ~8 | ⬜ | |
| 2024 | Spanish GP | ~8 | ⬜ | |
| 2025 | Bahrain GP | ~6 | ⬜ | **First Ferrari season** |
| 2025 | British GP | ~5 | ⬜ | |
| 2025 | Chinese GP | ~5 | ⬜ | |
| 2025 | Miami GP | ~6 | ⬜ | |

---

#### George Russell (`GEORUS01`) — 474 clips across 62 races

| Season | Race | Clips | Status | Notes |
|---|---|---|---|---|
| 2023 | Australian GP | ~5 | ⬜ | |
| 2023 | Austrian GP | ~7 | ⬜ | |
| 2023 | Belgian GP | ~6 | ⬜ | |
| 2023 | British GP | ~7 | ⬜ | Home race |
| 2023 | Dutch GP | ~9 | ⬜ | |
| 2023 | Italian GP | ~9 | ⬜ | |
| 2023 | Japanese GP | ~8 | ⬜ | |
| 2023 | Mexico City GP | ~10 | ⬜ | |
| 2023 | Miami GP | ~8 | ⬜ | |
| 2023 | Monaco GP | 10 | ✅ | |
| 2023 | Saudi Arabian GP | ~6 | ⬜ | |
| 2023 | Spanish GP | ~8 | ⬜ | |
| 2024 | Belgian GP | ~7 | ⬜ | |
| 2024 | Canadian GP | ~8 | ⬜ | |
| 2024 | Dutch GP | ~5 | ⬜ | |
| 2024 | Hungarian GP | 3 | ✅ | Same session as NOR/VER |
| 2024 | Las Vegas GP | ~19 | ⬜ | **Highest RUS clip count** |
| 2024 | Mexico City GP | ~11 | ⬜ | |
| 2024 | Miami GP | ~10 | ⬜ | |
| 2024 | Qatar GP | ~18 | ⬜ | **High clip count** |
| 2024 | Singapore GP | ~9 | ⬜ | |
| 2024 | Spanish GP | ~10 | ⬜ | |
| 2024 | United States GP | ~10 | ⬜ | |
| 2025 | Bahrain GP | ~6 | ⬜ | |
| 2025 | Emilia Romagna GP | ~5 | ⬜ | |
| 2025 | Mexico City GP | ~7 | ⬜ | |
| 2025 | Spanish GP | ~5 | ⬜ | |

---

#### Oscar Piastri (`OSCPIA01`) — 415 clips across 67 races

| Season | Race | Clips | Status | Notes |
|---|---|---|---|---|
| 2023 | Mexico City GP | 5 | ✅ | |
| 2024 | Hungarian GP | ~5 | 🔧 | Has context, not scored |
| 2024 | Italian GP | ~6 | ⬜ | |
| 2024 | Japanese GP | ~13 | ⬜ | **High clip count** |
| 2024 | Las Vegas GP | ~7 | ⬜ | |
| 2024 | Mexico City GP | ~7 | ⬜ | |
| 2024 | Miami GP | ~17 | ⬜ | **High clip count** |
| 2024 | Monaco GP | ~6 | ⬜ | |
| 2024 | Qatar GP | ~10 | ⬜ | |
| 2024 | Singapore GP | ~7 | ⬜ | |
| 2024 | Spanish GP | ~7 | ⬜ | |
| 2024 | United States GP | ~16 | ⬜ | **High clip count** |
| 2025 | Abu Dhabi GP | ~6 | ⬜ | |
| 2025 | Austrian GP | ~8 | ⬜ | |
| 2025 | Belgian GP | ~8 | ⬜ | |
| 2025 | British GP | ~8 | ⬜ | |
| 2025 | Hungarian GP | ~11 | ⬜ | |
| 2025 | Italian GP | ~7 | ⬜ | |
| 2025 | Qatar GP | ~7 | ⬜ | |
| 2025 | Saudi Arabian GP | ~7 | ⬜ | |
| 2025 | Singapore GP | ~8 | ⬜ | |
| 2025 | São Paulo GP | ~5 | ⬜ | |

---

#### Charles Leclerc (`CHALEC01`) — 379 clips across 64 races

| Season | Race | Clips | Status | Notes |
|---|---|---|---|---|
| 2023 | Austrian GP | ~7 | ⬜ | |
| 2023 | Belgian GP | ~6 | ⬜ | |
| 2023 | Italian GP | ~9 | ⬜ | **Home race** (Monza) |
| 2023 | Japanese GP | ~8 | ⬜ | |
| 2023 | Mexico City GP | ~10 | ⬜ | |
| 2023 | Monaco GP | ~10 | ⬜ | **Home race** (Monaco) |
| 2023 | Spanish GP | ~8 | ⬜ | |
| 2024 | Bahrain GP | ~7 | ⬜ | |
| 2024 | Belgian GP | ~7 | ⬜ | |
| 2024 | Canadian GP | ~8 | ⬜ | |
| 2024 | Chinese GP | ~7 | ⬜ | |
| 2024 | Japanese GP | ~12 | ⬜ | **High clip count** |
| 2024 | Las Vegas GP | ~5 | ⬜ | |
| 2024 | Mexico City GP | ~17 | ⬜ | **High clip count** |
| 2024 | Miami GP | ~9 | ⬜ | |
| 2024 | Monaco GP | ~6 | ⬜ | Home race |
| 2024 | Qatar GP | ~10 | ⬜ | |
| 2024 | Singapore GP | ~11 | ⬜ | **High clip count** |
| 2024 | Spanish GP | ~9 | ⬜ | |
| 2024 | United States GP | ~19 | ⬜ | **Highest LEC clip count** |
| 2025 | Canadian GP | ~5 | ⬜ | |
| 2025 | Chinese GP | ~8 | ⬜ | |
| 2025 | Monaco GP | ~5 | ⬜ | |

---

#### Carlos Sainz (`CARSAI01`) — 366 clips across 57 races

| Season | Race | Clips | Status | Notes |
|---|---|---|---|---|
| 2023 | Austrian GP | ~7 | ⬜ | |
| 2023 | Australian GP | ~5 | ⬜ | |
| 2023 | Belgian GP | ~6 | ⬜ | |
| 2023 | British GP | ~7 | ⬜ | |
| 2023 | Italian GP | ~9 | ⬜ | Home (Ferrari at Monza) |
| 2023 | Japanese GP | ~8 | ⬜ | |
| 2023 | Mexico City GP | ~10 | ⬜ | |
| 2023 | Miami GP | ~8 | ⬜ | |
| 2023 | Monaco GP | ~10 | ⬜ | Has context already |
| 2023 | Qatar GP | ~7 | ⬜ | |
| 2023 | Saudi Arabian GP | ~6 | ⬜ | |
| 2023 | Spanish GP | ~8 | ⬜ | **Home race** |
| 2024 | Australian GP | ~6 | ⬜ | |
| 2024 | Bahrain GP | ~7 | ⬜ | |
| 2024 | Belgian GP | ~7 | ⬜ | |
| 2024 | Canadian GP | ~8 | ⬜ | |
| 2024 | Japanese GP | ~10 | ⬜ | |
| 2024 | Las Vegas GP | ~14 | ⬜ | **High clip count** |
| 2024 | Mexico City GP | ~13 | ⬜ | |
| 2024 | Miami GP | ~17 | ⬜ | **High clip count** |
| 2024 | Monaco GP | ~5 | ⬜ | |
| 2024 | Spanish GP | ~8 | ⬜ | Home race |
| 2024 | United States GP | ~9 | ⬜ | |
| 2025 | Qatar GP | ~5 | ⬜ | |

---

## Recommended processing priority

### Phase 1 — Same race, more drivers (validates cross-driver comparison)

Already have Hungarian GP for NOR, VER, HAM, RUS. Add:

```bash
# Piastri at Hungarian GP (context already exists)
python scripts/06_fetch_audio.py --race 2024_Hungarian_Grand_Prix --driver OSCPIA01
python scripts/12_score_clips.py --race 2024_Hungarian_Grand_Prix --driver OSCPIA01
```

### Phase 2 — Same driver, more races (stabilises per-driver baselines)

High-clip sessions for Norris — these give the most data per pipeline run:

```bash
# 20 clips — highest single-session count
python scripts/06_fetch_audio.py --race 2024_Qatar_Grand_Prix --driver LANNOR01
# 18 clips
python scripts/06_fetch_audio.py --race 2024_Mexico_City_Grand_Prix --driver LANNOR01
# 17 clips each
python scripts/06_fetch_audio.py --race 2024_Miami_Grand_Prix --driver LANNOR01
python scripts/06_fetch_audio.py --race 2024_United_States_Grand_Prix --driver LANNOR01
# 16 clips — rain chaos
python scripts/06_fetch_audio.py --race 2024_São_Paulo_Grand_Prix --driver LANNOR01
```

Then run the full pipeline (01 → 07 → 09 → 12) for each.

### Phase 3 — Stress-specific sessions (validates extreme states)

| Session | Driver | Why |
|---|---|---|
| 2024 Austrian GP | VER + NOR | On-track collision, maximum stress |
| 2024 São Paulo GP | NOR | Rain chaos, recovery drive |
| 2024 Las Vegas GP | VER (17), RUS (19), HAM (15) | Title-deciding, night race |
| 2024 Singapore GP | LEC (11), NOR (10) | Street circuit, fatigue likely |

### Phase 4 — 2025 season (different car, same drivers)

Tests whether baselines transfer across regulation changes:

| Session | Driver | Clips |
|---|---|---|
| 2025 Chinese GP | NOR | 15 |
| 2025 Hungarian GP | NOR | 12, PIA | 11 |
| 2025 Austrian GP | NOR | 10 |
| 2025 Dutch GP | NOR | 10 |
| 2025 Spanish GP | VER | 11 |

---

## Tier 2 — Moderate effort, meaningful improvement

These require some new code but no model training.

### 2.1 Learn the fusion weights (ridge regression)

**What changes:** The hand-tuned weights in `AROUSAL_WEIGHTS` and `STRAIN_WEIGHTS` become
fitted values. The fusion stays linear — every contribution bar is still exactly
`weight × z` — but the weights are chosen by data rather than by intuition.

**Requirements:**
- 50+ hand-labelled clips (see Tier 3 below)
- A simple fitting script:

```python
from sklearn.linear_model import RidgeCV

# X: n_clips × n_features (z-scores)
# y: n_clips × 1 (hand-labelled arousal on [-3, 3] or similar)
model = RidgeCV(alphas=[0.01, 0.1, 1.0, 10.0])
model.fit(X, y)
# model.coef_ → new AROUSAL_WEIGHTS
```

**What you keep:** Exact attribution. Linear fusion. The UI's contribution bars. The
trust argument. You just replace guessed weights with fitted ones.

### 2.2 Calibrate the SER model on F1 audio

The `audeering` model was trained on the MSP-Podcast corpus — clean, studio-quality
speech. F1 radio is narrow-band, compressed, with engine noise and wind. The model's
neutral point (measured at 0.37 on CREMA-D) may sit differently on this domain.

**Calibration without training:**

1. Collect 20–30 clips the team agrees are "neutral" (engineer readbacks, routine
   acknowledgements like "copy", "understood")
2. Measure the model's mean arousal and valence on those clips
3. Update `SER_NEUTRAL` in `fusion.py` to the measured value

This is a 2-hour task that could shift every valence reading in the right direction.

### 2.3 Add a second SER model (ensemble)

Run a second emotion model alongside `audeering` — for example:

- **emotion2vec** (self-supervised, speech-only, no text needed)
- **SpeechBrain emotion recognition** (CNN-based, different architecture)

Disagreement between two models is a *confidence signal*: when they agree, trust the
reading more; when they disagree, lower confidence.

---

## Tier 3 — Requires hand labels (high ceiling)

### 3.1 Build the hand-labelled validation set

**This is the single most valuable thing a human can do for the project.**

See [docs/labelling.md](labelling.md) for the protocol. The key rules:

- Labels are assigned by a human listening to the audio, not by reading model output
- Inter-rater agreement is measured (two labellers on the same clips)
- The labelled set is the **validation set** — the model is measured against it, so model
  output must never contaminate it

**Target:** 50 clips across 3+ sessions, labelled on a 5-point arousal scale and a
3-point valence scale (positive / neutral / negative).

### 3.2 Tune the quadrant thresholds

`AROUSAL_THRESHOLD = 0.5` and `CONFIDENCE_FLOOR = 0.35` are priors. With hand labels:

```python
for arousal_thresh in np.arange(0.1, 1.5, 0.1):
    for conf_floor in np.arange(0.2, 0.6, 0.05):
        labels = [quadrant(a, v, c, False) for a, v, c in clips]
        agreement = sum(l == h for l, h in zip(labels, human_labels)) / n
```

### 3.3 Train a lightweight classifier on fused features

Add a thin learned layer **on top of** the linear fusion, not instead of it. The
contribution bars still show the linear breakdown. The classifier just learns a better
decision boundary.

---

## Tier 4 — Longer-term, higher ceiling

### 4.1 Fine-tune wav2vec2 on F1 radio

Adapter-tune the `audeering` model on F1 radio audio using hand labels. Requires 100+
labelled clips and a GPU (Colab T4 is sufficient for LoRA).

### 4.2 Multi-modal fusion (audio + text + telemetry)

With n > 100, a learned fusion could discover non-linear interactions (e.g., text-voice
disagreement as a signal).

### 4.3 Temporal modelling (sequence-aware)

An LSTM or Transformer over the session's clip sequence could learn accumulation
patterns (stress building across consecutive calls).

---

## What NOT to do

| Don't | Why |
|---|---|
| Train any model on 8 clips | Memorisation, not generalisation |
| Replace linear fusion with a neural net | Loses exact attribution — the #1 trust argument |
| Claim accuracy numbers without hand labels | Circular: model wrote the "ground truth" |
| Use the model's own output as training labels | Validation set must be independent |
| Fine-tune on the validation set | Overfitting to the test set |
| Add complexity before adding data | More parameters + same data = more overfitting |

---

## Priority order (recommended)

```
1. Process high-clip Norris sessions (Qatar, Mexico, Miami)  [Tier 1, ~4 hours]
2. Process Verstappen at same races for comparison            [Tier 1, ~2 hours]
3. Add remaining Hungarian GP drivers (Piastri)               [Tier 1, ~30 min]
4. Calibrate SER neutral point on F1 audio                    [Tier 2, ~2 hours]
5. Hand-label 50 clips                                        [Tier 3, ~4 hours]
6. Fit fusion weights with ridge regression                   [Tier 2, ~2 hours]
7. Tune quadrant thresholds on labelled data                  [Tier 3, ~1 hour]
8. Fine-tune wav2vec2 on F1 radio                             [Tier 4, ~8 hours]
```

Steps 1–4 require **no hand labels** and will visibly improve the output. Steps 5–7
require a human to listen to clips but unlock real accuracy numbers. Step 8 is the
ceiling-raiser.

---

## Summary

**The data exists.** 6,144 clips across 68 races and 28 drivers sit in HuggingFace,
ready to fetch and process. We currently use ~68 scored clips from 8 sessions. The
pipeline (`fetch → verify → features → segments → score`) is fully automated — adding
a session is five commands, not new code.

The path to "better" is **more data → hand labels → learned weights → domain
adaptation**, in that order. The single highest-ROI action is processing the high-clip
Norris sessions (Qatar 20, Mexico 18, Miami 17) — tripling the baseline overnight.

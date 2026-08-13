# The Silent Co-Driver

[![CI](https://github.com/himanshufound/goodmaxgram/actions/workflows/ci.yml/badge.svg)](https://github.com/himanshufound/goodmaxgram/actions/workflows/ci.yml)

### Hear the moment the dashboard missed.

**The Silent Co-Driver** turns real F1 team radio into a focused attention queue: the few
moments in a race where an engineer should pause the numbers and listen to *how the driver
sounds*. It pairs voice signals with lap, tyre, weather, race-control, and telemetry context—then
shows exactly why a moment was surfaced.

> A decision-support instrument for driver welfare, **not** an emotion classifier and never a
> driver-performance score.

[**Open the live demo →**](https://goodmaxgram.vercel.app) · [How it works](#how-it-works) · [What-we-wont-claim](#what-we-wont-claim) · [Run it locally](#run-it-locally)

---

## The pitch in 60 seconds

Race engineers are already watching lap deltas, tyres, weather, and strategy. Radio carries a
second signal—tone—but it is easy to miss in a busy session. The Silent Co-Driver makes that
signal reviewable without pretending it is certain.

For the demo, follow **2024 Hungarian GP · Lando Norris · 32 radio clips · 70 laps**:

1. **Start in Replay Mode.** The session moves at presentation speed and pauses at a noteworthy
   radio moment.
2. **Inspect the evidence.** A waveform and transcript sit next to an arousal × valence position,
   confidence, exact feature contributions, and lap context.
3. **Listen and decide.** The system routes attention; the human makes the call. Confounds and
   uncertainty stay visible rather than being polished away.

The demo is precomputed and bundled, so it remains reliable without a live inference call or a
rate-limited motorsport API.

## Why this is different

| Instead of | The Silent Co-Driver does |
|---|---|
| A black-box “emotion score” | Uses an **arousal × valence** map, with confidence and flags beside every state. |
| Treating every loud driver alike | Normalises against that driver's own session baseline. |
| A mysterious alert | Displays the linear model's exact `weight × z` contribution for each signal. |
| Ignoring race conditions | Places each alert beside tyre age, lap timing, weather, and track-status context. |
| Hiding uncertainty | Marks insufficient speech, mixed channels, boundary joins, and provisional baselines explicitly. |

## How it works

```text
real team radio + verified UTC timestamp
        ↓
driver-channel segmentation → speech emotion regression + Praat prosody
        ↓
linear, inspectable fusion → arousal × valence + confidence + contribution bars
        ↓
cached race context → ranked moments, replay, waveform, transcript, and lap chart
```

The fusion layer is deliberately linear. That means an on-screen contribution is not a
post-hoc explanation: it is exactly the value used in the result. Voice-derived arousal is also
compared with physical driving inputs such as braking and throttle variance—an independent
channel the audio models never see.

## Built for a skeptical judge

- **Real, aligned data.** The radio dataset's timestamps were verified against OpenF1 team-radio
  timestamps at **0.0s across 32/32 tested clips**. This is *verified alignment*, not a claim of
  independent cross-validation.
- **A demo that cannot depend on luck.** Fixtures are validated and served from disk; the frontend
  also carries an offline fallback. No OpenF1 call happens during a demo.
- **A product, not a chart.** The interface is designed for a three-minute projector demo as well
  as a time-pressured pit wall: broadcast-legible, keyboard-operable, and reduced-motion aware.
- **Honest by design.** The app volunteers its limitations with the same visual weight as its
  findings. That is essential when interpreting identifiable human voices.

## What we won't claim

There are **no hand labels yet**, so this project reports **no accuracy percentage**. The current
demo has only **8 driver-attributable clips**; leave-one-out baseline scoring uses `n=7`, below the
project's own stability threshold. Every fixture therefore declares `baseline_unstable: true`.

We also do not claim that a vocal state **causes** lap degradation, that small-sample results are
statistically significant, or that the dataset and OpenF1 are independent sources. This is a
triage tool: it says “this moment deserves a human listen,” not “this is the driver's emotion.”

Read the fuller [limitations and ethics notes](docs/HANDOVER.md#4-the-standing-limitation--read-before-quoting-any-number) before quoting any result.

## Architecture

| Layer | Role |
|---|---|
| Data | CC BY 4.0 F1 radio dataset, joined by true UTC timestamp to cached OpenF1 race context |
| Voice | Segment-level driver/engineer channel assignment; `audeering` dimensional SER; Praat/parselmouth prosody |
| Reasoning | Per-driver baseline and an inspectable linear fusion layer |
| Product | FastAPI fixture API + React dashboard with waveform, replay, evidence bars, A×V plane, and lap chart |

The current transcripts are dataset-provided Cohere text; our own ASR is intentionally not
presented as complete work.

## Run it locally

Requires Python **3.11 or 3.12** (not 3.14).

```bash
make setup
make verify
make serve
```

Then, in another terminal:

```bash
cd frontend && npm install && npm run dev
```

Useful checks:

```bash
make test       # fusion and correlation tests
make validate   # frozen payload-schema validation
```

## Project guide

- [Product strategy](PRODUCT.md) — the audience, product boundary, and demo philosophy
- [Design system](DESIGN.md) — broadcast-grade visual and accessibility rules
- [Findings](docs/part0-findings.md) — data-join and feasibility investigation
- [Schema](docs/schema.md) — payload contract and uncertainty flags
- [Handover](docs/HANDOVER.md) — current status, known traps, and task queue
- [Getting started](docs/getting-started.md) — contributor setup

## Data, model, and attribution

- Radio clips: [MikCil/f1-team-radio](https://huggingface.co/datasets/MikCil/f1-team-radio),
  **CC BY 4.0**; created by Michele Ciletti, with Cohere Labs transcriptions and Formula 1
  broadcast source audio.
- Race context: [OpenF1](https://openf1.org), an unofficial community API, cached ahead of time.
- Dimensional SER: `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim`,
  **CC-BY-NC-SA** and used here for non-commercial work.

Raw audio is licence-sensitive and is not stored in this repository. This project is for driver
welfare decision support—not disciplinary, contractual, or performance-management decisions.

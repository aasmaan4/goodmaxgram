# Slipstream - Your Silent Codriver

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

The corpus is **47 driver-attributable clips across 5 driver-weekends** — Norris, Verstappen,
Russell and Piastri — switchable from the session picker. The demo follows the densest of them,
**2024 Hungarian GP · Lando Norris · 32 radio clips · 70 laps**:

1. **Press `S` for the guided tour.** Five moments in the order that makes the argument, ending
   on a driver being congratulated while his voice reads FATIGUED.
2. **Press `B` for the blind pit wall.** Every voice-derived panel switches off, leaving what a
   conventional timing screen shows. **2 of 5** flagged moments are not visible there.
3. **Press `P` to hear it.** The clip plays with the playhead tracking the waveform, and the
   driver/engineer band lights up as each speaker talks — so the speaker separation is something
   you check rather than something we assert.
4. **Inspect the evidence.** Waveform and transcript sit next to an arousal × valence position,
   confidence, exact feature contributions, lap context, and **where on the circuit the call
   happened** — a map traced from real position samples, not a stored graphic. Confounds and
   uncertainty stay visible rather than being polished away.
5. **Try to break it.** The **Break it** panel under *Why* gives you four sliders — added noise,
   clipping, codec bitrate, truncation — and the reading degrades as you drag. Cut a transmission
   to a tenth of its length and it goes `NO SIGNAL` rather than guessing. Twenty scored variants
   per clip, precomputed offline; the button plays the exact spliced audio the scorer measured.
6. **See the whole grid.** **Race** mode puts all twenty cars on the traced circuit on real
   position data, with the radio arriving when it actually did. A scored call rings its car in the
   quadrant colour; every other call rings it **grey** and says `RADIO — not analysed`. Hungary had
   144 calls and we can read 29 — showing that ratio is the point, not a shortfall.

The **rail** on the left holds the ranked queue and stays on screen while the stage beside it
changes mode, so navigating never costs you the queue. `⌘K` opens a palette over every session,
moment and mode. `R` runs Replay Mode, which plays the session in accelerated time; `D` scales the
interface up for a projector. **Methodology** in the header opens `#/methodology` — the fusion formula, the
weight table, the refusal thresholds and every eval result, in the app rather than in a Markdown
file. Its numbers are extracted from `backend/fusion.py` and `eval/*.md` at build time, so it
cannot drift from the model the way a doc does.

The demo is precomputed and bundled, so it remains reliable without a live inference call or a
rate-limited motorsport API.

### Running it over a screenshare

1. **Tick "share sound"** before sharing. Screenshare does not carry browser audio by default,
   and half of what this tool argues is audible. The player says `SOUND PLAYING` on screen so a
   silent viewer reads it as a Zoom setting rather than a broken page — but the tick is the fix.
2. Share the **browser window**, not the whole desktop. Fewer moving pixels, cleaner encode.
3. `D` if the far side reports it small. Demo mode scales type *and* spacing.
4. `S`, then `→`. Each beat now scrolls to the panel it is arguing from and rings it, so the
   caption and its evidence are on screen together. `▶ Auto` advances on a timer if you would
   rather not drive.
5. **Race mode is the one encode risk.** Twenty moving cars is now the highest-motion element in
   the product, and a low-bitrate encode turns moving dots into mush. Check it once on the actual
   call before you rely on it, and prefer `D` — the cars scale with everything else.
6. `B` last: the blind pit wall, and the two flagged moments lap time could not surface.
7. Every selection is in the address bar — `#/s/<weekend>/c/<clip>` — so any single moment is a
   link you can paste into chat or a slide. `⌘K` gets you anywhere if a question derails the run.

## Why this is different

| Instead of | The Silent Co-Driver does |
|---|---|
| A black-box “emotion score” | Uses an **arousal × valence** map, with confidence and flags beside every state. |
| One axis, so a driver attacking and a driver drowning look the same | Adds a second, independent **strain** axis from voice quality — jitter, shimmer, harmonics-to-noise. Two clips on the demo weekend both read ENERGISED; strain separates *clean effort* from *effort that is costing something*. |
| Treating every loud driver alike | Normalises against that driver's own session baseline — and **shows it**: two clips 0.1 Hz apart on raw pitch, from different drivers, read CALM and ENERGISED. |
| A mysterious alert | Displays the linear model's exact `weight × z` contribution for each signal — on both axes. |
| Ignoring race conditions | Places each alert beside tyre age, lap timing, weather, and track-status context. |
| Hiding uncertainty | Marks insufficient speech, mixed channels, boundary joins, provisional baselines, single-channel readings and recording-condition mismatches explicitly. Declining comes in two named kinds — `NO SIGNAL` (no readable voice in the transmission) and `SPLIT` (there was, and the channels disagreed) — because only the second is a statement about the driver. |
| Stopping at a label | Makes exactly **one** call, about the radio channel rather than the driver: how much traffic they can absorb right now, and the message cut to fit. |

## How it works

```text
real team radio + verified UTC timestamp
        ↓
driver-channel segmentation → speech emotion regression + Praat prosody
        ↓
linear, inspectable fusion → arousal × valence, strain, confidence, contribution bars
        ↓
cached race context → ranked moments, replay, waveform, transcript, and lap chart
        ↓
comms window → talk / keep it short / hold, with the message cut to the budget
```

The fusion layer is deliberately linear. That means an on-screen contribution is not a
post-hoc explanation: it is exactly the value used in the result. Voice-derived arousal is also
compared with physical driving inputs such as braking and throttle variance—an independent
channel the audio models never see.

**The one recommendation.** Everything above stops at *"this moment deserves a listen"*,
which is honest and is also not yet a decision. So there is exactly one recommendation, and
it is about the **radio channel**, not the driver: `OPEN` / `CAUTION` / `CLOSED` with a word
budget, plus what to say and the engineer's own message cut to fit. A comms window says a
long call is expensive right now. A driver score says one driver is worse than another —
that is the line this project does not cross, and a 0–100 risk number would be exactly that
thing under a different name.

Two rules keep it honest, and both are tested rather than asserted:

- **Every uncertainty degrades toward OPEN, never toward CLOSED.** A provisional baseline,
  a suspect speaker, a refused reading or low confidence all hand the decision back. The
  only power this layer has is to *restrict* comms, so restricting on a reading we have
  already called weak is the single failure that could do harm. On the current corpus that
  is not a hypothetical: **48 of 68 clips hand the decision straight back and say why** —
  the tool restricts comms on 11 and refuses to on the rest.
- **Safety traffic is a literal term match, never a classifier.** A model that is 96% right
  about intent is 4% wrong about a fire, and those two errors do not cost the same. The
  first term list was measured against the corpus and **fired on 10 clips, all 10 false** —
  seven on the bare word *"off"* (*"back off"*, *"forced off"*, *"run off"*). An override
  that cries wolf is one an engineer stops reading, so the list was cut to phrases that are
  unambiguous on race radio. Those ten lines are now a regression test.

## Built for a skeptical judge

- **Validated without hand labels.** There are no hand labels on this corpus, so no accuracy
  figure is quoted *for this product*.
  Instead the pipeline is put through **known-answer tests**: audio is manipulated in ways whose
  correct effect is known in advance, and the output must move as predicted. Raise the speaker's
  pitch and `f0_mean` must rise; flatten their intonation and `f0_std` must fall; halve the gain
  and *nothing* may change; hand it pure static and it must refuse to answer. **94 of 104
  predictions hold** on the demo weekend — and the misses were more useful than the hits
  (see [the report](eval/report.md)). Run it yourself with `make perturb`.
- **It refuses seven different kinds of junk, and says which.** Silence, white noise, a
  one-sample click, a DC offset, a third of a second of real speech, low-frequency engine
  rumble — each has to come back `NO SIGNAL` *with the reason* `no_speech`, not merely
  refused. Refusing static because two channels happened to disagree is the right answer
  by luck, and it does not count. **Adding the engine-rumble row found the gate open
  again**: the speech floor had been set against white noise, which scores exactly zero, so
  any floor passed. Against aperiodic low-frequency energy — an open mic on a car — **21 of
  89 clips came back confidently labelled**. Fixed, with no real clip lost (C34).
- **The tone model, scored against ground truth — on somebody else's corpus.** The
  dimensional SER model carries the heaviest single term on arousal (0.35) and almost all of
  valence (0.85), and had never been checked here against anything. It can be checked on
  **CREMA-D** — 91 actors reading fixed sentences with an intended emotion — because that
  corpus is labelled and ours is not. Over 360 clips: **73.7% arousal accuracy, 0.862 AUC**
  (`make ser`, [the report](eval/ser.md)). **This is the only accuracy number in the project
  and it is not about race radio.** An actor performing a category is not a driver talking
  about a front-left through a compressed channel; the number answers *"is this pretrained
  model any good at emotion recognition in general"*, and nothing more. The report also finds
  the model's valence **zero point is shifted** — it ranks happy above unhappy (0.729 AUC) far
  better than it puts either on the right side of neutral (60.6% UAR) — which is the term
  `quadrant()` splits on.
- **Our own ASR, measured rather than asserted.** **33.6% WER over 157 clips and 2,703
  reference words** (`make wer`, [the report](eval/asr.md)), with **zero** degenerate
  outputs — the failure where a short radio clip decodes as one phrase repeated to the
  length cap. It is scored against the dataset's own transcripts, which are themselves
  machine output, so it is *agreement*, not a word error rate against ground truth, and it
  is described that way everywhere it appears.
- **It holds on drivers and races we never tuned on.** The same frozen weights, run over
  every scored driver-weekend: **90% on the one the project was developed against, 91%
  across the six it was not** (57 clips). Gain invariance and all seven refusal rows held on
  every single one. The held-out rate being level with the tuned rate is the evidence that
  the thresholds are not fitted to the demo session — [the comparison](eval/generalisation.md),
  via `make generalise`. Per-weekend it ranges 83% to 96%, and that spread is reported
  rather than averaged away. Note the unit is a driver-weekend, not a race: Hamilton and
  Verstappen at the *tuned* Grand Prix are still held-out drivers, and both score above it.
- **Corroborated by things that never heard the audio.** Three channels, none of them a
  microphone: brake and throttle variance from car telemetry, the nearest race-control message in
  time, and **on-track overtakes**. The lap-2 call lands **9.6s after** race control logged
  `TURN 1 INCIDENT INVOLVING CAR 1 (VER)`. Lap 17's *"100% pace, please"* sits **eleven seconds
  before** he loses the position; lap 68's *"you don't need to say anything"* sits **forty-five
  seconds after** his own teammate comes past. Agreement between a microphone and a timing feed is
  not circular the way agreement between two audio features would be.
- **Real, aligned data.** The radio dataset's timestamps were verified against OpenF1 team-radio
  timestamps at **0.0s across 32/32 tested clips**. This is *verified alignment*, not a claim of
  independent cross-validation.
- **You can break it yourself, on stage.** The known-answer tests above are ours; **Break it** is
  yours. Four sliders damage the audio — noise down to 0 dB SNR, clipping, a real MP3 round trip
  down to ~12 kbps, truncation to a tenth of the transmission — and the reading, the confidence and
  the contribution bars move with them, arriving at a refusal rather than at a confident wrong
  answer. It is a **lookup, not inference**: 20 variants per clip are scored offline by
  `make grid`, because a model load on conference wifi is exactly the kind of thing that fails in
  front of an audience. Each perturbation was swept **alone** and the panel says so — the
  combinations were not computed, so they are not shown.
- **A demo that cannot depend on luck.** Fixtures are validated and served from disk; the frontend
  also carries an offline fallback. No OpenF1 call happens during a demo.
- **It runs on weekends we did not pick.** The fixture format is the contract
  ([docs/schema.md](docs/schema.md), validated at boot), so a session that satisfies it needs
  **zero** frontend changes. `make ingest RACE=… DRIVER=…` runs the whole pipeline for a
  driver-weekend the tool has never seen; with the API up, the same thing is a race id and a driver
  id at the foot of the session picker. Re-running the pipeline over the committed corpus
  reproduces **every score byte-for-byte** — only the `computed_at` stamp moves.
- **A product, not a chart.** The interface is designed for a three-minute projector demo as well
  as a time-pressured pit wall: broadcast-legible, keyboard-operable, and reduced-motion aware.
- **Honest by design.** The app volunteers its limitations with the same visual weight as its
  findings. That is essential when interpreting identifiable human voices.

## What we won't claim

There are **no hand labels yet**, so this project reports **no accuracy percentage for itself**.

The one accuracy number anywhere in this repo belongs to the *pretrained SER model*, measured on
*acted studio speech* (CREMA-D, [eval/ser.md](eval/ser.md)). It says that model does emotion
recognition competently in general. It does not say this instrument reads race radio correctly,
and the two must not be run together in a sentence. Every place the number appears — the report,
the README, the in-app methodology page — carries that distinction next to it rather than below
it.

The corpus is **47 driver-attributable clips across 5 driver-weekends**. Three of those weekends
now clear the project's own baseline threshold — 2023 United States / Norris (n=14), 2023 Miami /
Verstappen (n=10), 2023 Monaco / Russell (n=10) — and their fixtures no longer carry
`baseline_unstable`. The demo session itself still does: 2024 Hungarian has n=8, and leave-one-out
scores each clip against 7.

**The speaker separation is letting a second voice through, and we found it by checking.** In
every session with enough clips, the pitch of the assigned "driver" channel splits into two
clusters with a clean gap holding 36–68% of the range — Verstappen at Hungarian runs 101 to
219 Hz with a hole in the middle, which is not one person. Pitch is an independent check here,
because the separation clusters on spectral centroid and never sees it. 13 of 68 clips carry
`speaker_suspect` as a result, and the interface shows the flag rather than hiding it — including
on a clip in the guided tour. They are flagged, not dropped: choosing which cluster is the driver
would be assuming the answer, and that needs a human ear.

**And we went looking for the comfortable explanation rather than waiting for someone else
to.** A split like that could be an artefact of the codec, of clip length, or of the gap
statistic itself at small n. Every one of those would hit the *engineer* channel equally —
same clips, same recordings, same session. So the engineer's pitch was subsampled to the
driver's sample size, two thousand times per weekend, and scored against it: **the driver
channel is more split in 6 of 7 weekends, 4 of them at p<0.05, and nothing is significant
in the other direction** (`make channels`). The artefact explanations are gone. What is
left is a second voice, and a narrower question: not *"is this real"* but *"which mode is
him"* — which is still a question for an ear, not another metric.

Two of the seven weekends we swept produced **no usable output at all** and are excluded rather
than patched: the speaker separation degenerated into a single cluster there, and forcing a split
would have invented driver speech. `scripts/13_sweep.py` reports them as failures.

**The 94/104 above is not an accuracy figure and must not be quoted as one.** It says the
*instrument* responds correctly to known inputs — the equivalent of checking a pressure gauge
against a known pressure. It says nothing about whether the arousal axis matches what a human
would call stress. That is a question about the construct, and it needs the hand-labelled set in
[labelling.md](docs/labelling.md).

Two of the misses are worth more than the passes, and both are recorded rather than buried:

- **`pause_ratio` is inert.** It carries the only negative weight in the model and is the term
  the fatigue signature is meant to lean on — and it reaches the output on **zero** of 8 clips,
  because only 2 carry the measure and the robust baseline needs 3. The numbers are not wrong
  (the fusion renormalises correctly), but any description crediting pause structure with a role
  in the current output would be overclaiming.
- **The refusal path was open.** `insufficient_speech` tested an intensity measure, which cannot
  tell speech from static, so 2 of 8 pure-noise clips came back with a confident label. Fixed
  (C27), and the test now holds 8/8.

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

The transcripts on screen remain the dataset's Cohere text. Our own Whisper decode now runs
too, but as a *check* on that text rather than a replacement for it: `transcript.asr_agreement`
carries how closely the two land, and a clip whose decode looks degenerate is flagged rather
than displayed. Swapping the displayed text for ours would mean claiming ours is better, and
nothing measured here says that.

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
make perturb    # known-answer validation — writes eval/report.md
make wer        # ASR agreement against the dataset transcripts — writes eval/asr.md
make ser        # the SER model against CREMA-D labels — writes eval/ser.md
make channels   # are the two speaker channels actually two speakers?
make audio      # build the playable clips into frontend/public/audio/
```

Building the two data-backed modes:

```bash
make field           # Race mode: fetch, resample and pack every car's position, all 5 races
make field-outline   # recompute the traced circuit from the packed .bin — no network
make grid            # Break it: score 20 perturbed variants per Story Mode beat (loads the SER model)
make ingest RACE=2023_Monaco_Grand_Prix DRIVER=CARSAI01   # a driver-weekend from scratch
```

`make field` is network-bound and rate-limited on a cold cache (~7 min/race); the packed output is
committed, so a fresh clone runs Race mode without it. `make grid` needs the clip audio, which is
gitignored — run `python scripts/06_fetch_audio.py` first. Ingest through the API is off unless
`ENABLE_INGEST=1`, and the picker control renders disabled and labelled `demo build — precomputed
only` whenever `VITE_API_BASE` is unset.

## Project guide

- [Product strategy](PRODUCT.md) — the audience, product boundary, and demo philosophy
- [Design system](DESIGN.md) — broadcast-grade visual and accessibility rules
- [Execution trace](docs/flow.md) — what actually runs, file by file, and where each number is born
- [Findings](docs/part0-findings.md) — data-join and feasibility investigation
- [Schema](docs/schema.md) — payload contract and uncertainty flags
- [Handover](docs/HANDOVER.md) — current status, known traps, and task queue
- [Getting started](docs/getting-started.md) — contributor setup
- [5-minute demo script](docs/DEMO-SCRIPT-5MIN.md) — word for word, with stage directions

## Data, model, and attribution

- Radio clips: [MikCil/f1-team-radio](https://huggingface.co/datasets/MikCil/f1-team-radio),
  **CC BY 4.0**; created by Michele Ciletti, with Cohere Labs transcriptions and Formula 1
  broadcast source audio. **Pinned** to parquet revision `59bc9d41` (built from source
  revision `a0b99e1a`) — `refs/convert/parquet` is a moving ref, so without the pin
  "reproducible" would mean "whatever was on the Hub that afternoon".
- Race context: [OpenF1](https://openf1.org), an unofficial community API, cached ahead of time.
- Dimensional SER: `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim`,
  **CC-BY-NC-SA** and used here for non-commercial work.

Raw audio is licence-sensitive and is not stored in this repository. This project is for driver
welfare decision support—not disciplinary, contractual, or performance-management decisions.

<!-- docs-note: setup steps verified for local runs -->

<!-- docs-note: api/base-url examples are environment-dependent -->


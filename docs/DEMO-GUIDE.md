# Presentation & Demo Guide — Slipstream / The Silent Co-Driver

Everything you need to present this project in 15 minutes without having read the codebase.
Written for teammates who did not build every part.

- **Live demo:** https://goodmaxgram.vercel.app
- **In-app methodology page:** `#/methodology` (header link) — every number below is on screen there
- **Deep references:** [`README.md`](../README.md), [`PRODUCT.md`](../PRODUCT.md), [`docs/flow.md`](flow.md), [`docs/schema.md`](schema.md)

---

## Part 1 — What it is, in one paragraph

Race engineers already watch lap deltas, tyre age, weather, and strategy. Team radio carries a
second signal — **how the driver sounds** — and it is easy to miss in a busy session. Slipstream
turns real F1 team radio into a **ranked attention queue**: the few moments in a race where
someone should stop reading numbers and listen. It pairs the voice reading with lap, tyre,
weather, race-control and telemetry context, and shows the exact arithmetic behind every flag.

**It is a triage tool, not an emotion classifier.** The output is always *"this moment deserves a
human listen"*, never *"this driver is stressed"* and never a 0–100 driver score. That boundary is
the product, not a disclaimer.

### The one-sentence pitch

> "Slipstream is an attention-routing instrument over real F1 team radio — it tells a race engineer
> which thirty seconds of a two-hour session they should actually listen to, and shows its full
> reasoning so they can disagree with it."

### The problem it solves

| | |
|---|---|
| **Who** | Race / performance engineer on the pit wall. Six numbers already in front of them, zero spare attention. |
| **Pain** | The tone of a radio call is a real driver-welfare signal, and there is no instrument for it. It gets noticed in hindsight or not at all. |
| **What we do** | Rank the session's radio calls by how far the voice sits from *that driver's own normal*, and put the evidence next to the flag. |
| **What we refuse** | A driver score, an emotion label without confidence, a claim of causation between voice and lap time. |

---

## Part 2 — How it actually works

### The pipeline, end to end

```text
real team radio clip + verified UTC timestamp
        ↓  (offline)
driver/engineer channel segmentation  →  speech emotion regression (SER) + Praat prosody
        ↓
linear, inspectable fusion  →  arousal × valence, strain, confidence, contribution bars
        ↓
join to cached race context (laps, tyres, weather, race control, telemetry, positions)
        ↓
ranked moments + replay + waveform + transcript + lap chart + track map
        ↓
comms window  →  OPEN / CAUTION / CLOSED, with the engineer's message cut to a word budget
```

**Critical framing for judges: nothing is computed while you are watching.** Everything above is
an *offline* pipeline that writes JSON fixtures to disk. The web app reads those fixtures. There
is no live inference call and no live motorsport API call during the demo. That is a deliberate
reliability decision, not a shortcut — and the app says on screen which source it is reading from.

### The four layers

| Layer | What it does | Where |
|---|---|---|
| **Data** | CC BY 4.0 F1 team-radio dataset (HuggingFace, pinned to a fixed parquet revision), joined by true UTC timestamp to cached OpenF1 race context. | `scripts/00,01,04,06` |
| **Voice** | Segment-level driver/engineer channel assignment (2-means on spectral centroid); `audeering` dimensional SER model; Praat/parselmouth prosody (pitch, intensity, jitter, shimmer, HNR, articulation rate, pause ratio). | `scripts/07,09` |
| **Reasoning** | Per-driver leave-one-out baseline (z-scores against that driver's *own* session), plus a **linear** fusion layer that produces arousal, valence, strain, and confidence. | `backend/fusion.py`, `scripts/12` |
| **Product** | FastAPI fixture API + React dashboard: waveform, replay, evidence bars, arousal×valence plane, lap chart, track map, comms advisory. | `backend/app.py`, `frontend/` |

### The model, concretely

Two independent axes plus a quality axis. All weights are frozen and visible in the app.

**Arousal** (`backend/fusion.py:AROUSAL_WEIGHTS`) — how activated the voice is:

| Signal | Weight |
|---|---|
| `ser_arousal` (the pretrained SER model) | **0.35** |
| `f0_mean` (pitch) | 0.15 |
| `f0_std` (pitch variability) | 0.15 |
| `articulation_rate` | 0.15 |
| `rms_mean` (loudness) | 0.10 |
| `pause_ratio` | **−0.10** |

**Strain** (`STRAIN_WEIGHTS`) — voice *quality*, an independent axis from voice quality measures:

| Signal | Weight |
|---|---|
| `jitter` | 0.29 |
| `shimmer` | 0.26 |
| `hnr` (harmonics-to-noise) | **−0.29** |
| `pause_ratio` | 0.16 |

**Valence** is deliberately **not** z-scored — it comes almost entirely from the SER model (0.85)
and is mapped through `ser_to_signed()` rather than normalised against a baseline.

**Why linear matters — say this out loud in the demo.** Because the fusion is a weighted sum, the
contribution bar on screen is literally `weight × z`, and the bars **sum to the number**. It is not
a post-hoc explanation like SHAP or LIME approximating a black box — the attribution *is* the
computation. A schema validator checks that the bars reconcile to the arousal value on every
fixture.

**Why the per-driver baseline matters.** Every prosody feature is z-scored **leave-one-out against
that driver's own other clips in the same weekend**, not against a global scale. This is the
difference between "this driver is loud" and "this driver is loud *for him, today*". The app
demonstrates it rather than claiming it: two clips **0.1 Hz apart on raw pitch, from different
drivers, read CALM and ENERGISED** (the "Same voice, different normal" panel).

### The two axes, and why the second one exists

One axis collapses two very different states: a driver *attacking* and a driver *drowning* both
read as high arousal. Strain separates them.

- ENERGISED + clean voice → performance. **CAUTION** (keep it short).
- ENERGISED + strained voice → the effort is costing something. **CLOSED**.

On the demo weekend, two clips both read ENERGISED and strain is what tells them apart.

### The one recommendation: the comms window

Everything above stops at *"this deserves a listen"* — honest, but not yet a decision. So the
product makes exactly **one** recommendation, and it is about the **radio channel**, not the
driver: `OPEN` / `CAUTION` / `CLOSED`, with a word budget (26 / 12 / 6 words), what to say, and
the engineer's own typed message compressed to fit.

Two safety rules, both **tested** rather than asserted (`eval/test_advisor.py`):

1. **Every uncertainty degrades toward OPEN, never toward CLOSED.** Unstable baseline, suspect
   speaker, refused reading, low confidence — all hand the decision back to the human. The only
   power this layer has is to *restrict* comms, so restricting on a reading we already called weak
   is the single failure mode that could do harm. On the corpus: **48 of 68 clips hand the decision
   straight back and say why**; it restricts on 11.
2. **Safety traffic is a literal term match, never a classifier.** A model 96% right about intent
   is 4% wrong about a fire. Those errors do not cost the same. The first term list fired on 10
   clips and **all 10 were false** — seven on the bare word *"off"* ("back off", "forced off", "run
   off"). The list was cut to phrases unambiguous on race radio, and those ten lines are now a
   regression test.

---

## Part 3 — The website, component by component

Routes: `#/` is the dashboard, `#/methodology` is the built-in methodology page, and every
selection is in the URL as `#/s/<weekend>/c/<clip>` — so any single moment is a shareable link.

### Header

Session picker (5 driver-weekends), the demo-mode controls, and the **Methodology** link. The
methodology page's numbers are **extracted from `backend/fusion.py` and `eval/*.md` at build
time**, so the documentation cannot drift from the model the way a Markdown file does.

### Main panels

| Panel | Component | What it shows | What to say about it |
|---|---|---|---|
| **Clip tower / queue** | `ClipTower.jsx` | The ranked list of radio moments in the session. | "This is the actual product — the queue, not the chart." |
| **Radio** | `Playback.jsx`, `Waveform.jsx` | Waveform, playhead, transcript, and a driver/engineer speaker band that lights up as each speaker talks. | "Speaker separation is something you *check*, not something we assert." |
| **Comms** (tier 1) | `Comms.jsx` | OPEN/CAUTION/CLOSED, the reason, the word budget, and a live message-compression box. | "The one recommendation — about the channel, not the driver." Type into it live; it compresses as you type. |
| **Driver state** (tier 1) | `StatePanel.jsx` | Quadrant label, confidence, arousal (+CI), valence, strain, effort quality, and every raised uncertainty flag. | "A label never appears alone — always with confidence and flags." |
| **Why** | `Contributions.jsx` | Signed contribution bars, one per signal, that sum to the arousal number. | "This is the reasoning, not an approximation of it." |
| **Witnesses** | `Witnesses.jsx` | Corroboration from channels that never heard the audio: telemetry (brake/throttle variance), the nearest race-control message, and on-track overtakes. | The strongest evidence in the demo — see beat 2. |
| **Alerts** | — | Correlation alerts with tyre-age residuals and a fixed-seed permutation test. | |
| **Race context** | `ContextStrip.jsx` | Lap, tyre compound and age, lap timing, weather, track status, and confound badges. | |
| **Where on track** | `TrackMap.jsx` | Circuit outline **traced from real position samples**, with the call's location marked. | "Not a stored graphic — drawn from OpenF1 location data." |
| **Arousal × Valence** | `Scatter.jsx` | Every clip in the session on the two-axis plane. | |
| **Lap chart** | `LapChart.jsx` | Lap times with the radio moments overlaid. | |
| **Every driver in this race** | `Garage.jsx` | Routing attention *between people*, not just between moments. | |
| **Same voice, different normal** | `SameVoice.jsx` | Two clips 0.1 Hz apart on raw pitch reading CALM and ENERGISED. | The per-driver-baseline differentiator, shown not claimed. |
| **Brief** | `Brief.jsx` | Printable session summary. | |
| **Blind pit wall** | in `App.jsx` | Every voice-derived panel switched off — what a conventional timing screen shows. | The counterfactual. **2 of 5 flagged moments are invisible there.** |

### Keyboard controls — memorise these five

| Key | Does |
|---|---|
| `S` | **Story mode** — the five-beat guided tour, in argument order |
| `B` | **Blind pit wall** — hide everything voice-derived |
| `P` | **Play** the selected clip |
| `R` | **Replay mode** — plays the session in accelerated time |
| `D` | **Demo mode** — scales type *and* spacing for a projector |
| `↑` `↓` | Move through the queue |
| `→` | Next story beat (in story mode) |

---

## Part 4 — The 15-minute presentation plan

Timings assume one presenter driving the screen. Adjust to your team's split; the section order is
what makes the argument land.

### Before you start (do this, it matters)

1. **Tick "share sound"** in your screenshare settings. Half of what this tool argues is *audible*.
   The player prints `SOUND PLAYING` on screen so a silent viewer knows it is a Zoom setting rather
   than a broken page — but the tick is the actual fix.
2. Share the **browser window**, not the whole desktop. Cleaner encode, fewer moving pixels.
3. Press `D` if the room is large or the projector is far. Demo mode scales type *and* spacing.
4. Have the live URL open **and** a local `npm run dev` as backup. The app also carries an offline
   fallback bundle, so it renders even with the backend unreachable.
5. Open `#/methodology` in a second tab. You will want it in Q&A.

### 0:00 – 1:30 — The problem (no screen, or title slide)

- Race engineers watch six numbers. Radio carries a seventh signal — tone — and nothing surfaces it.
- Name the boundary immediately, before anyone can assume the worst: **"this is a triage tool for
  driver welfare, not an emotion classifier and never a driver score."** Saying it first is worth
  more than saying it in the Q&A.
- State what you will show: real data, a real session, and the reasoning behind every flag.

### 1:30 – 7:00 — Story mode (`S`, then `→`)

Press `S`. Five beats, each one selects a real clip and scrolls to the panel it argues from.
`▶ Auto` advances on an 18-second timer if you would rather not drive.

The session is **2024 Hungarian GP · Lando Norris · 32 radio clips · 70 laps**.

| Beat | Lap | The point |
|---|---|---|
| **1. The dispute opens** | 1 | A position is contested; the driver reads **STRESSED** — high arousal, negative valence, against *his own baseline*. |
| **2. Something else saw it too** | 2 | Race control logged `TURN 1 INCIDENT INVOLVING CAR 1 (VER)` **9.6 seconds before** this call. Corroboration from a channel that never heard the audio. **This is the strongest evidence in the demo — do not rush it.** |
| **3. It declines to answer** | 56 | Confidence **0.00**, label **NO SIGNAL**. Not enough usable driver speech, so it refuses rather than guessing. This state is *designed*, and `eval/perturbation.py` tests that it holds on pure noise. |
| **4. The peak** | 61 | Highest arousal of the session. Point at the contribution bars: "these are the exact `weight × z` values used to produce the number." |
| **5. Listen to the last one** | 70 | **The payoff.** The words are *"well done, good load of points, congrats"* — and the voice reads **FATIGUED**. Press `P` and let them hear it. |

**Land beat 5 properly.** It is the whole argument in one clip: a text-sentiment model calls this
positive; a categorical emotion model has no fatigue class to produce this reading at all; and lap
time could not have surfaced it because lap 70 has no comparable pace.

### 7:00 – 8:30 — The counterfactual (`B`)

Press `B` for the blind pit wall. Every voice-derived panel disappears; what is left is a
conventional timing screen.

> **"2 of 5 flagged moments are not visible here."**

Then press `B` again to bring it back. This is the "so what" — it makes the value concrete instead
of asserted.

### 8:30 – 11:00 — Evidence and honesty

Pick one clip and walk the panels: contribution bars → confidence → flags → race context → track
map. Then, deliberately, show a weakness. **Volunteering a limitation before a judge finds it is
worth more than any additional feature.** Good candidates:

- A clip carrying `speaker_suspect` — including one that is in the guided tour.
- The `NO SIGNAL` state from beat 3.
- The methodology page, and the line: *"there is no accuracy number for this product."*

### 11:00 – 12:30 — How we validated it without labels

This is the credibility section. See Part 5 for the exact figures — quote **two or three**, not all
of them, and land them precisely.

Recommended trio:
1. **94 of 104 known-answer predictions hold** (`make perturb`) — instrument validation.
2. **90% tuned vs 91% held-out** across driver-weekends — the thresholds are not fitted to the demo.
3. **The channel-independence test** — we went looking for the comfortable explanation ourselves.

### 12:30 – 13:30 — What we will not claim

Say this out loud rather than leaving it to Q&A. It is a strength.

- No hand labels on this corpus → **no accuracy percentage for this product**.
- The one accuracy number in the repo (73.7% / 0.862 AUC) belongs to the *pretrained SER model*,
  measured on *acted studio speech* (CREMA-D). It says that model does emotion recognition
  competently in general. It does **not** say this instrument reads race radio correctly, and those
  two sentences must never be run together.
- No claim that voice state *causes* lap degradation.
- No claim of statistical significance at small n.
- The dataset and OpenF1 are **not** independent sources.

### 13:30 – 15:00 — Close + buffer

- Restate the boundary: routes attention, shows reasoning, refuses to score people.
- Name the next step honestly: the hand-labelled set in [`docs/labelling.md`](labelling.md) is what
  would turn instrument validation into construct validation.
- Leave ~60 seconds of slack. Something will run long.

**If you are cut to 5 minutes:** story mode beats 1, 2 and 5 → blind pit wall → "no accuracy number
for this product, here is why". That is the whole argument.

---

## Part 5 — The numbers (know these cold)

Every figure below is on the in-app methodology page and in `eval/`.

### Corpus

- **47 driver-attributable clips across 5 driver-weekends** — Norris, Verstappen, Russell, Piastri.
- Demo session: **2024 Hungarian GP · Norris · 32 clips · 70 laps** (the densest).
- 68 clips total in the scored sweep across all weekends.
- Timestamps verified against OpenF1 team-radio timestamps at **0.0s across 32/32 tested clips**.
  This is *verified alignment*, not independent cross-validation.

### Known-answer (perturbation) tests — `make perturb`

There are no hand labels, so instead the pipeline is fed audio manipulated in ways whose correct
effect is known in advance, and the output must move as predicted:

- Raise the speaker's pitch → `f0_mean` must rise.
- Flatten intonation → `f0_std` must fall.
- Halve the gain → **nothing** may change (peak normalisation in `load_16k_mono()` is why this
  holds exactly).
- Pure static → it must **refuse**.

**94 of 104 predictions hold** on the demo weekend. The report is `eval/report.md`.

> **This is not an accuracy figure and must not be quoted as one.** It says the instrument responds
> correctly to known inputs — like checking a pressure gauge against a known pressure. It says
> nothing about whether the arousal axis matches what a human would call stress.

### Refusal tests

Seven kinds of junk must each come back `NO SIGNAL` **with the correct reason** (`no_speech`), not
merely uncertain: silence, white noise, a one-sample click, a DC offset, 0.3s of real speech,
low-frequency engine rumble, and more. Refusing for the wrong reason does not count.

Two findings worth telling:
- **Adding the engine-rumble row found the gate open again.** The speech floor had been set against
  white noise, which scores exactly zero — so any floor passed. Against aperiodic low-frequency
  energy (an open mic on a car), **21 of 89 clips came back confidently labelled**. Fixed, with no
  real clip lost (C34).
- **The refusal path had been open before that too.** `insufficient_speech` tested an intensity
  measure, which cannot distinguish speech from static, so 2 of 8 pure-noise clips came back
  confident. Fixed (C27); the test now holds 8/8.

### The SER model against ground truth — `make ser`

The dimensional SER model carries the heaviest single term on arousal (0.35) and almost all of
valence (0.85), and had never been checked here. CREMA-D (91 actors, fixed sentences, intended
emotion) is labelled, so it can be checked there. Over 360 clips: **73.7% arousal accuracy, 0.862
AUC** (`eval/ser.md`).

**This is the only accuracy number in the project and it is not about race radio.** The report also
finds the model's **valence zero point is shifted**: it ranks happy above unhappy (0.729 AUC) far
better than it puts either on the correct side of neutral (60.6% UAR) — which is the term
`quadrant()` splits on. We found that ourselves and it is in the report.

### Our own ASR — `make wer`

**33.6% WER over 157 clips and 2,703 reference words** (`eval/asr.md`), with **zero** degenerate
outputs (the failure where a short clip decodes as one phrase repeated to the length cap). It is
scored against the dataset's own transcripts, which are themselves machine output — so it is
**agreement**, not a word error rate against ground truth, and it is described that way everywhere.

The transcripts displayed in the UI remain the dataset's Cohere text. Our Whisper decode runs as a
**check** on it (`transcript.asr_agreement`), not a replacement — swapping it in would mean claiming
ours is better, and nothing measured here says that.

### Generalisation — `make generalise`

Same frozen weights, run over every scored driver-weekend: **90% on the weekend the project was
developed against, 91% across the six it was not** (57 clips). Gain invariance and all seven refusal
rows held on every single one. Per-weekend range is **83% to 96%**, reported rather than averaged
away.

The held-out rate being *level with* the tuned rate is the evidence that thresholds are not fitted
to the demo session. Note the unit is a **driver-weekend**, not a race: Hamilton and Verstappen at
the tuned Grand Prix are still held-out drivers, and both score above the tuned rate.

### Independent corroboration

Three channels, none of them a microphone:
- Brake and throttle variance from car telemetry.
- The nearest race-control message in time.
- On-track overtakes.

Concretely on the demo weekend:
- Lap 2's call lands **9.6s after** race control logged `TURN 1 INCIDENT INVOLVING CAR 1 (VER)`.
- Lap 17's *"100% pace, please"* sits **11 seconds before** he loses the position.
- Lap 68's *"you don't need to say anything"* sits **45 seconds after** his own teammate passes him.

Agreement between a microphone and a timing feed is not circular the way agreement between two
audio features would be.

### The speaker-separation problem (tell this one — it is the best story in the project)

**The separation is letting a second voice through, and we found it by checking.**

In every session with enough clips, the pitch of the assigned "driver" channel splits into two
clusters with a clean gap holding 36–68% of the range. Verstappen at Hungarian runs 101 to 219 Hz
with a hole in the middle — that is not one person. Pitch is an independent check here, because the
separation clusters on **spectral centroid** and never sees pitch.

**13 of 68 clips carry `speaker_suspect`**, and the interface shows the flag rather than hiding it
— including on a clip in the guided tour. They are **flagged, not dropped**: choosing which cluster
is the driver would be assuming the answer, and that needs a human ear.

**Then we went looking for the comfortable explanation ourselves.** A split like that could be an
artefact of the codec, of clip length, or of the gap statistic at small n. Every one of those would
hit the **engineer** channel equally — same clips, same recordings, same session. So the engineer's
pitch was subsampled to the driver's sample size, two thousand times per weekend, and scored against
it: **the driver channel is more split in 6 of 7 weekends, 4 of them at p<0.05, and nothing is
significant in the other direction** (`make channels`).

The artefact explanations are gone. What is left is a second voice and a narrower question: not
*"is this real"* but *"which mode is him"* — which is a question for an ear, not another metric.

Also: **two of the seven weekends we swept produced no usable output at all and are excluded rather
than patched.** The separation degenerated into a single cluster; forcing a split would have
invented driver speech. `scripts/13_sweep.py` reports them as failures.

### Two misses worth more than the passes

Both recorded in the README rather than buried:

- **`pause_ratio` is inert.** It carries the only negative weight in the arousal model and is the
  term the fatigue signature is meant to lean on — and it reaches the output on **zero** of 8 clips,
  because only 2 carry the measure and the robust baseline needs 3. The numbers are not wrong (the
  fusion renormalises correctly), but any description crediting pause structure with a role in the
  current output would be overclaiming.
- **Baseline stability.** Three weekends now clear the project's own baseline threshold — 2023 US /
  Norris (n=14), 2023 Miami / Verstappen (n=10), 2023 Monaco / Russell (n=10) — and no longer carry
  `baseline_unstable`. **The demo session still does:** 2024 Hungarian has n=8, and leave-one-out
  scores each clip against 7.

---

## Part 6 — Judge Q&A: the questions and the answers

Answer with the number, then the caveat. Never the caveat alone.

### On validity and accuracy

**"What's your accuracy?"**
> "For this product, there isn't one, and that's deliberate — there are no hand labels on this
> corpus, so quoting an accuracy figure would mean inventing a ground truth. Instead we validated
> the instrument: 94 of 104 known-answer tests hold, where we manipulate audio in ways whose correct
> effect we know in advance. The one accuracy number anywhere in the repo is 73.7% arousal accuracy,
> 0.862 AUC — and that belongs to the pretrained SER model measured on CREMA-D acted speech, not to
> this instrument on race radio."

**"So the 94/104 is your accuracy?"**
> "No, and we're careful about that everywhere. It's the equivalent of checking a pressure gauge
> against a known pressure. It says the instrument responds correctly to known inputs. It says
> nothing about whether our arousal axis matches what a human would call stress — that's a
> construct-validity question, and it needs the hand-labelled set described in `docs/labelling.md`."

**"How do you know it's not just fitted to your demo session?"**
> "Same frozen weights across every scored driver-weekend: 90% on the one we developed against, 91%
> on the six we didn't, 57 clips. Held-out level with tuned is the evidence. Per-weekend it ranges
> 83–96%, and we report the spread rather than averaging it away."

**"n=47 is tiny."**
> "It is, and we say so on screen — the demo weekend still carries `baseline_unstable` at n=8.
> That's why there's no significance claim anywhere in the project, and why the output is 'this
> deserves a listen' rather than a decision. Three of the five weekends now clear our own baseline
> threshold; the demo session isn't one of them, and we left the flag on rather than removing it."

**"Isn't OpenF1 corroboration circular — same underlying data?"**
> "We're explicit that the dataset and OpenF1 are not independent sources; the timestamp check is
> *verified alignment*, 0.0s across 32/32, not cross-validation. But the corroboration channels are
> different: brake and throttle variance from telemetry, and race-control messages. Those never
> touch audio. A microphone agreeing with a timing feed isn't circular the way two audio features
> agreeing would be."

### On the model

**"Why a linear model? Wouldn't a neural fusion be better?"**
> "Interpretability isn't a feature here, it's the product. Because the fusion is linear, the bar on
> screen is literally `weight × z` and the bars sum to the number — an exact attribution, not a SHAP
> approximation of a black box. An engineer has to be able to disagree with a specific term. A
> higher-capacity fusion would buy accuracy we can't measure anyway, at the cost of the thing that
> makes it usable."

**"Where do the weights come from?"**
> "Chosen from the prosody literature and frozen before evaluation, not fitted to this corpus —
> which is exactly why the held-out generalisation result means something. They're in
> `backend/fusion.py`, visible in the app, and a `weights_hash` in every fixture makes it impossible
> for the displayed weights to drift from the ones that produced the numbers."

**"Why two axes?"**
> "One axis collapses a driver attacking and a driver drowning — both read as high arousal. Strain
> comes from voice-quality measures — jitter, shimmer, harmonics-to-noise — and separates clean
> effort from effort that's costing something. On this weekend, two clips both read ENERGISED and
> strain is what tells them apart. It also drives the comms recommendation: ENERGISED + clean is
> CAUTION; ENERGISED + strained is CLOSED."

**"Isn't this just sentiment analysis on the transcript?"**
> "Beat 5 is the answer. The words are 'well done, good load of points, congrats' — text sentiment
> calls that positive. The voice reads FATIGUED. And a categorical emotion model has no fatigue
> class to produce that reading at all."

### On ethics and the product boundary

**"Couldn't a team use this against a driver?"**
> "That's the hardest question and it shaped the product. The output is never a driver score — the
> single recommendation is about the *radio channel*: how much traffic it can absorb right now. A
> comms window says 'a long call is expensive at this moment' and can be wrong without following
> anyone into a contract negotiation. A 0–100 risk number is the thing we refuse to build, and it
> would be exactly that under a different name. It's a hard product boundary, documented in
> `PRODUCT.md`, not a disclaimer."

**"What if it's wrong and an engineer withholds a critical call?"**
> "That's the one failure that could do harm, so it's a tested safety property, not a comment. Every
> uncertainty degrades toward OPEN, never CLOSED — unstable baseline, suspect speaker, refused
> reading, low confidence all hand the decision back. 48 of 68 clips do exactly that and say why; we
> restrict on 11. And safety-critical traffic is a literal term match that always opens the channel,
> never a classifier — a model 96% right about intent is 4% wrong about a fire."

**"Why not classify safety-critical messages with a model?"**
> "We tried a term list first and measured it: it fired on 10 clips and all 10 were false, seven of
> them on the bare word 'off' — 'back off', 'forced off', 'run off'. An override that cries wolf is
> one an engineer stops reading. We cut the list to phrases unambiguous on race radio, and those ten
> lines are now a regression test. A classifier would have the same failure with less visibility."

**"Privacy — these are identifiable people."**
> "Public broadcast radio under CC BY 4.0, attributed to the dataset author and Cohere Labs for the
> transcriptions. Raw audio is licence-sensitive and is not stored in this repo. And the project is
> explicitly scoped to driver welfare decision support — not disciplinary, contractual, or
> performance-management decisions."

### On engineering

**"Is this live?"**
> "No, and deliberately. Everything is precomputed into JSON fixtures and served from disk; the
> frontend also carries an offline fallback and states which source it's reading. No inference call
> and no rate-limited motorsport API during a demo. The pipeline is real and reproducible —
> `make sweep` runs it end to end — we just don't run it while you're watching."

**"How do I know the fixtures match the code?"**
> "The backend validates every fixture against `docs/schema.md` at boot, so a contract violation
> crashes the container on startup rather than blanking a panel in front of you. Each fixture
> carries a `weights_hash`. And the methodology page's numbers are extracted from `fusion.py` and
> `eval/*.md` at build time, so the documentation can't drift from the model."

**"What's the track map — a stored image?"**
> "Traced from real OpenF1 position samples for that session, not a stored graphic."

**"How long did this take / who did what?"**
> Answer honestly for your team. Ownership lanes are in [`docs/TEAM.md`](TEAM.md): ML (inference,
> prosody, fusion, eval), Data (dataset filtering, OpenF1 ingest, joins, correlation), Backend
> (FastAPI, fixtures, Docker), Frontend (the whole UI), Story (curation, deck, rehearsal). Progress
> was coordinated in `PLAN.md` and GitHub Issues rather than chat.

### The hostile ones

**"This feels like a solution looking for a problem."**
> "The blind pit wall is the direct answer — press `B`. Two of five flagged moments are simply not
> visible on a conventional timing screen. The lap-70 clip is the clearest: a driver being
> congratulated while his voice reads fatigued, on a lap with no comparable pace to flag it."

**"Your speaker separation is broken."**
> "Yes — partly, and we found it ourselves and showed our working. 13 of 68 clips carry
> `speaker_suspect` and the UI displays the flag, including on a clip in the guided tour. Then we
> tested every comfortable explanation: codec artefact, clip length, small-n gap statistic. All
> three would hit the engineer channel equally, so we subsampled the engineer's pitch to the
> driver's sample size two thousand times per weekend — the driver channel is more split in 6 of 7
> weekends, 4 at p<0.05, and nothing significant the other way. The artefact explanations are gone.
> We flag rather than drop, because picking which cluster is the driver would be assuming the
> answer."

**"What would you do with another month?"**
> "The hand-labelled set in `docs/labelling.md` — that's the one thing that converts instrument
> validation into construct validation and would let us quote a real accuracy figure. Then resolving
> the speaker separation with a human ear on the flagged clips, and fixing `pause_ratio`, which is
> currently inert because the robust baseline needs 3 measured clips and only 2 carry it."

---

## Part 7 — Failure drills

| If | Do |
|---|---|
| Live URL is down | Local backup: `make serve`, then `cd frontend && npm run dev`. The app also runs entirely from the bundled fixtures. |
| Audio doesn't come through | Check "share sound" is ticked. The screen prints `SOUND PLAYING` — point at it and say "this is a screenshare setting; the waveform and the speaker band still show you what's happening." |
| A panel renders blank | Press `↑`/`↓` to another clip and continue. Do not debug on stage. |
| Story mode stalls | Beats are dropped if a clip isn't in the loaded fixtures — press `→` again, or select clips manually from the queue. |
| Too small for the room | `D`. |
| You lose your place | Every selection is in the URL. Have `#/s/2024_Hungarian_Grand_Prix.../c/...` links for beats 1, 2 and 5 pasted into your notes. |
| Q&A runs long and the screen is idle | Press `S`, then `▶ Auto`. The tour makes its own argument on an 18-second timer. |

---

## Part 8 — Running it locally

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

Verification commands, if a judge asks you to prove something:

```bash
make test       # fusion, correlation, and advisor fail-safe tests
make validate   # frozen payload-schema validation
make perturb    # known-answer validation — writes eval/report.md
make wer        # ASR agreement against the dataset transcripts — writes eval/asr.md
make ser        # the SER model against CREMA-D labels — writes eval/ser.md
make channels   # are the two speaker channels actually two speakers?
```

---

## Part 9 — The five sentences to memorise

1. "It's an attention-routing instrument over real F1 team radio — it tells an engineer which thirty
   seconds of a race they should actually listen to."
2. "It's a triage tool, not an emotion classifier, and never a driver score. That's a product
   boundary, not a disclaimer."
3. "The fusion is linear, so the contribution bars on screen *are* the reasoning — they sum to the
   number. Not a post-hoc explanation of a black box."
4. "There's no accuracy figure for this product because there are no hand labels — instead, 94 of
   104 known-answer tests hold, and 90% tuned versus 91% held-out says the thresholds aren't fitted
   to the demo."
5. "Every uncertainty opens the radio, never closes it — because restricting a call on a reading we
   already called weak is the one failure that could hurt someone."

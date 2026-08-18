# Demo Brief — Slipstream (5-minute read)

Short version of [`DEMO-GUIDE.md`](DEMO-GUIDE.md). Read this the night before. Read the full guide
if you're the one driving the screen or fielding Q&A.

Live: https://goodmaxgram.vercel.app · Methodology page: `#/methodology`

---

## What it is

An attention-routing instrument over real F1 team radio. It tells a race engineer **which thirty
seconds of a two-hour session they should actually listen to** — ranked, with the full reasoning
next to each flag.

**Triage tool, not an emotion classifier. Never a driver score.** That's a product boundary, not a
disclaimer. Say it in the first 90 seconds, before anyone assumes the worst.

The problem: engineers already watch lap deltas, tyres, weather, strategy. Tone is a real
driver-welfare signal with no instrument for it — it gets noticed in hindsight or not at all.

---

## How it works

```
radio clip + verified UTC timestamp
  → driver/engineer channel split → SER model + Praat prosody
  → linear fusion → arousal × valence, strain, confidence, contribution bars
  → joined to cached race context (laps, tyres, weather, race control, telemetry)
  → ranked queue + comms window (OPEN / CAUTION / CLOSED)
```

**Nothing computes while a judge watches.** The pipeline is offline and writes JSON fixtures; the
app reads them. No live inference, no rate-limited API. Deliberate reliability decision.

**Three things to understand:**

1. **Linear fusion.** Arousal = weighted sum. `ser_arousal` 0.35, `f0_mean` 0.15, `f0_std` 0.15,
   `articulation_rate` 0.15, `rms_mean` 0.10, `pause_ratio` −0.10. So the contribution bar on
   screen is literally `weight × z` and the bars **sum to the number**. Not a SHAP approximation of
   a black box — the attribution *is* the computation.
2. **Per-driver baseline.** Every feature is z-scored leave-one-out against that driver's *own*
   clips that weekend. "Loud for him, today" — not "loud". Shown, not claimed: two clips 0.1 Hz
   apart on raw pitch, different drivers, read CALM and ENERGISED.
3. **Second axis: strain.** From jitter (0.29), shimmer (0.26), HNR (−0.29), pause_ratio (0.16).
   One axis collapses a driver *attacking* and a driver *drowning* — both high arousal. Strain
   separates clean effort from effort that's costing something.

**The one recommendation** is about the radio *channel*, not the driver: OPEN / CAUTION / CLOSED
with a word budget (26/12/6), plus the engineer's typed message compressed to fit. Two tested
safety rules:

- **Every uncertainty degrades toward OPEN, never CLOSED.** Restricting comms on a reading we
  already called weak is the one failure that could do harm. 48 of 68 clips hand the decision back
  and say why; it restricts on 11.
- **Safety traffic is a literal term match, never a classifier.** A model 96% right about intent is
  4% wrong about a fire. The first term list fired 10 times, all 10 false — seven on the bare word
  "off" ("back off", "run off"). Cut, and those ten lines are now a regression test.

---

## The screen

Session picker + **Methodology** link in the header. Every selection is in the URL
(`#/s/<weekend>/c/<clip>`), so any moment is a shareable link.

Panels: **Clip tower** (the ranked queue — the actual product) · **Radio** (waveform, transcript,
speaker band lighting up per speaker) · **Comms** (the one recommendation; type into it live) ·
**Driver state** (label + confidence + flags, never a label alone) · **Why** (contribution bars) ·
**Witnesses** (corroboration from channels that never heard audio) · **Race context** · **Where on
track** (traced from real position samples, not a stored graphic) · **A×V scatter** · **Lap chart**
· **Every driver in this race** · **Same voice, different normal**.

**Keys:** `S` story · `B` blind pit wall · `P` play · `R` replay · `D` projector scale · `↑`/`↓`
queue · `→` next beat.

---

## The 15 minutes

**Before you start: tick "share sound".** Half the argument is audible. Share the browser window,
not the desktop. Press `D` if the room is big. Have `#/methodology` open in a second tab.

| Time | What |
|---|---|
| **0:00–1:30** | The problem. State the boundary immediately: *triage tool, not an emotion classifier, never a driver score.* |
| **1:30–7:00** | **Story mode (`S`, then `→`)** — 2024 Hungarian GP · Norris · 32 clips · 70 laps. Five beats below. |
| **7:00–8:30** | **Blind pit wall (`B`)** — voice panels off. *"2 of 5 flagged moments are not visible here."* Then `B` again. |
| **8:30–11:00** | Walk one clip's evidence. Then **volunteer a weakness** — a `speaker_suspect` clip, or the NO SIGNAL state. Worth more than any extra feature. |
| **11:00–12:30** | Validation. Quote **three** numbers, not all of them (below). |
| **12:30–13:30** | What we won't claim. Say it out loud; it's a strength. |
| **13:30–15:00** | Close + buffer. Something runs long. |

**The five story beats:**

| # | Lap | Point |
|---|---|---|
| 1 | 1 | Position dispute. Reads **STRESSED** against his own baseline. |
| 2 | 2 | Race control logged `TURN 1 INCIDENT INVOLVING CAR 1 (VER)` **9.6s before** this call. Corroboration from a channel that never heard the audio. **Don't rush this one.** |
| 3 | 56 | Confidence **0.00**, **NO SIGNAL**. Not enough driver speech, so it refuses. Designed state, tested on pure noise. |
| 4 | 61 | Session's arousal peak. Point at the bars: exact `weight × z`. |
| 5 | 70 | **The payoff.** Words: *"well done, good load of points, congrats"*. Voice reads **FATIGUED**. Press `P`. Text sentiment calls it positive; a categorical model has no fatigue class; lap time couldn't surface it. |

**Cut to 5 minutes?** Beats 1, 2, 5 → blind pit wall → "no accuracy number, here's why."

---

## Numbers to know cold

- **Corpus:** 47 driver-attributable clips, 5 driver-weekends (Norris, Verstappen, Russell,
  Piastri). Demo session n=32 clips / 70 laps. Timestamps verified against OpenF1 at **0.0s across
  32/32** — verified *alignment*, not cross-validation.
- **Known-answer tests: 94 of 104 hold** (`make perturb`). Raise pitch → `f0_mean` rises; flatten
  intonation → `f0_std` falls; halve the gain → *nothing* changes; pure static → it refuses.
  **Not an accuracy figure** — it's checking a pressure gauge against a known pressure.
- **Generalisation: 90% tuned, 91% held-out** across driver-weekends, 57 clips, frozen weights.
  Range 83–96%, reported not averaged. Held-out level with tuned = thresholds aren't fitted.
- **The only accuracy number in the repo: 73.7% arousal accuracy, 0.862 AUC** — and it belongs to
  the *pretrained SER model* on *CREMA-D acted speech*. Not race radio. Never say the two in one
  sentence. (The report also finds the model's valence zero point is shifted — we found that
  ourselves.)
- **ASR: 33.6% WER, 157 clips, zero degenerate outputs.** Scored against the dataset's own machine
  transcripts, so it's *agreement*, not WER against ground truth.
- **Speaker separation is partly broken and we found it.** Driver-channel pitch splits into two
  clusters (Verstappen 101–219 Hz with a hole). **13 of 68 clips flagged `speaker_suspect`**, shown
  not hidden — including one in the tour. Then we tested every comfortable explanation (codec, clip
  length, small-n gap statistic); all three would hit the engineer channel equally, so we
  subsampled the engineer's pitch 2,000× per weekend: **driver channel more split in 6 of 7
  weekends, 4 at p<0.05, nothing significant the other way.** Flagged, not dropped — picking which
  cluster is the driver would assume the answer.
- **Two weekends produced no usable output and are excluded rather than patched.**
- **Known misses, both documented:** `pause_ratio` is inert (reaches output on 0 of 8 clips —
  crediting pause structure would be overclaiming). Demo weekend still carries `baseline_unstable`
  at n=8.

---

## The four questions you will get

**"What's your accuracy?"**
> "For this product there isn't one, deliberately — no hand labels, so quoting a figure would mean
> inventing a ground truth. We validated the instrument instead: 94 of 104 known-answer tests hold.
> The one accuracy number in the repo is 73.7% / 0.862 AUC, and that's the pretrained SER model on
> acted speech, not this instrument on race radio."

**"Couldn't a team use this against a driver?"**
> "That shaped the product. The single recommendation is about the radio *channel* — how much
> traffic it can absorb right now. A comms window can be wrong without following someone into a
> contract negotiation. A 0–100 risk number is the thing we refuse to build."

**"Isn't this just sentiment analysis on the transcript?"**
> "Beat 5. The words are 'well done, congrats' — text sentiment calls that positive. The voice
> reads FATIGUED. And a categorical emotion model has no fatigue class at all."

**"n=47 is tiny."**
> "It is, and we say so on screen — the demo weekend still carries `baseline_unstable` at n=8.
> That's why there's no significance claim anywhere, and why the output is 'this deserves a listen'
> rather than a decision."

Twenty more, with written answers, in [`DEMO-GUIDE.md` Part 6](DEMO-GUIDE.md).

---

## If it breaks

| | |
|---|---|
| No audio | Check "share sound". Screen prints `SOUND PLAYING` — point at it, keep going; the waveform and speaker band still carry it. |
| Live URL down | `make serve` + `cd frontend && npm run dev`. App also runs fully from bundled fixtures. |
| Panel blank | `↑`/`↓` to another clip. Don't debug on stage. |
| Too small | `D`. |
| Q&A runs long, screen idle | `S`, then `▶ Auto`. Tour argues on an 18-second timer. |

---

## Five sentences to memorise

1. "It tells an engineer which thirty seconds of a race they should actually listen to."
2. "Triage tool, not an emotion classifier, never a driver score — product boundary, not a
   disclaimer."
3. "The fusion is linear, so the bars on screen *are* the reasoning — they sum to the number."
4. "No accuracy figure for this product because there are no hand labels; 94 of 104 known-answer
   tests hold, and 90% tuned versus 91% held-out says nothing is fitted to the demo."
5. "Every uncertainty opens the radio, never closes it — restricting on a reading we already called
   weak is the one failure that could hurt someone."

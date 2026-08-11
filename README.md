# The Silent Co-Driver

**Attention routing for F1 race radio.** Engineers watch numbers during a race, so nobody is
listening to *how* the driver sounds. This surfaces the handful of moments in a session where
someone should have listened.

It is a **triage tool, not a diagnostic.** We do not claim to classify emotion accurately. We claim
to route attention, and to show our reasoning when we do.

---

## Status

| | |
|---|---|
| Phase | **A — vertical slice** ([timeline](PLAN.md#timeline--two-deadlines-not-one)) |
| Data foundation | ✅ join verified, context ingested. `n=22` laps with radio — but see below |
| ⚠️ Open blocker | **Team radio contains the engineer, not just the driver.** Only 5/32 clips are the driver, so driver-only `n≈4`. [Details](docs/part0-findings.md) · [handover](docs/HANDOVER.md) |
| Prosody | ✅ Praat/parselmouth, 0.46s/clip |
| SER | ✅ `audeering` dimensional model working (D3 decided) |
| Mock payloads | ✅ `data/mock_response.json` + `mock_session.json` — frontend unblocked |
| Schema | ✅ frozen at `1.0.0`, machine-validated ([docs/schema.md](docs/schema.md)) |
| Inference | not started — [#6](../../issues/6) |
| Frontend | scaffold deployed → **[goodmaxgram.vercel.app](https://goodmaxgram.vercel.app)**. Dashboard itself not built — [#10](../../issues/10) |
| Backend | not deployed yet — [#9](../../issues/9) |

Demo target: **2024 Hungarian GP · Lando Norris · 32 clips · 70 laps.**
Findings so far: [docs/part0-findings.md](docs/part0-findings.md)

### Taking over / continuing the build? → **[docs/HANDOVER.md](docs/HANDOVER.md)**
Contains a paste-ready prompt for a coding agent, the current blocking problem, and every trap
already paid for.

### New to the team? Start here → **[docs/getting-started.md](docs/getting-started.md)**

Zero to your first commit in 20 minutes. Two commands:

```bash
make setup
```

```bash
make verify
```

Then read [PLAN.md](PLAN.md) for the full build plan and claim an
[issue](../../issues). Coordination rules are in [docs/TEAM.md](docs/TEAM.md).

> **Do Step 1 first.** Every team member needs a Hugging Face account — it is a submission
> requirement, and one missing account invalidates the entry.

---

## What it does

1. Takes a real F1 team-radio clip with its true UTC timestamp.
2. Runs three things over it: ASR (words), speech emotion recognition (tone), prosodic DSP (pitch,
   rate, energy, pauses, jitter/shimmer).
3. Fuses them into **arousal × valence** — a two-axis model of affect, rather than one flat label.
   This is what lets us detect **fatigue**, which categorical emotion models have no class for and
   which is arguably the more dangerous state.
4. Z-scores against **that driver's own session baseline**, so a naturally loud driver is not
   mistaken for a stressed one.
5. Joins to official lap timing, tyre stints, weather, race control and car telemetry — then asks
   whether elevated arousal *precedes* lap degradation, while controlling for tyre age, safety cars
   and rain.

## Why it should be believed

- **Two independent channels.** Voice-derived arousal is cross-checked against the driver's physical
  inputs (braking and throttle variance) from car telemetry — data the audio models never see. This
  is the one genuinely independent comparison in the project, which is why it carries the weight.
- **Exact interpretability.** The fusion layer is linear, so each feature's contribution is
  `weight × z` — an exact attribution, not an approximation.
- **Confounds are shown, not hidden.** Every alert carries tyre age, track status and weather, and
  is flagged when the lap is not attributable.
- **Honest statistics.** Small n is stated everywhere. Permutation tests, not bare p-values.

---

## Data sources

### Team radio audio
[**`MikCil/f1-team-radio`**](https://huggingface.co/datasets/MikCil/f1-team-radio) — 14,681 clips,
149 Grands Prix, 43 drivers, 2018–2025. Includes real UTC `message_timestamp`, which is what makes
honest lap alignment possible.

> **Provenance note.** Verified in Part 0: dataset `message_timestamp` matches OpenF1
> `team_radio.date` to **0.0s across 32/32 clips** tested. That confirms our lap join is correct,
> but it also means the two are **not independent sources** — both derive from the same F1
> livetiming feed. We claim "verified alignment", not "cross-validated against an independent
> source". See [docs/part0-findings.md](docs/part0-findings.md).

> Licensed **CC BY 4.0**. Created by **Michele Ciletti**. Transcriptions by **Cohere Labs**
> (Cohere Transcribe 03-2026). Source audio from **Formula 1 broadcasts**.

### Lap timing, telemetry and race context
[**OpenF1**](https://openf1.org) (`api.openf1.org/v1`) — laps, stints, pit stops, race control,
weather, intervals, positions, car telemetry, driver metadata.

> OpenF1 is an **unofficial community API** and is **not affiliated with Formula 1** or any F1
> company. Coverage begins with the 2023 season. Free tier: 3 requests/second, 30 requests/minute.

**Note on the two audio sources:** dataset clips are CC BY 4.0 and safe to redistribute with
attribution. OpenF1's `team_radio.recording_url` points at FOM-hosted audio which is **not** CC BY —
those URLs are used for live inference only and are never redistributed here.

---

## Models

All from the Hugging Face Hub. None trained by us; the fusion layer and correlation engine are ours.

| Job | Model |
|---|---|
| ASR | `openai/whisper-small` *(candidate; may swap for `distil-small.en` on CPU)* |
| **SER (dimensional) — primary** | `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` — regresses arousal/valence/dominance directly, trained on MSP-Podcast (**spontaneous, not acted**). **CC-BY-NC-SA, non-commercial.** Needs its own regression head; `AutoModel` silently returns the wrong thing |
| SER (categorical) | `superb/hubert-large-superb-er` — loads on the Linux Space only; ships `.bin` weights which transformers ≥4.56 refuses under torch <2.6 |
| Text sentiment | `cardiffnlp/twitter-roberta-base-sentiment-latest` |
| Voice activity + voice quality | **Praat** via `praat-parselmouth` — f0, intensity, jitter, shimmer, HNR. Replaces `librosa`, which cannot compute jitter/shimmer at all |

Final selection is recorded in the decision log at the bottom of [PLAN.md](PLAN.md).

---

## Limitations

Stated up front, because they matter more than a headline number.

- SER models are trained largely on **acted** emotion in studios. Real, spontaneous, radio-compressed
  speech is out of distribution. We compensate with prosody and personal baselines; we do not pretend
  the problem is solved.
- Dataset transcriptions are **ASR-generated**, not human gold labels.
- **We have no hand labels yet.** The blind labelling tool exists
  (`scripts/05_label_clips.py`); the validation set is still to be produced. No accuracy figure
  should be quoted until it is, and when it is, it gets quoted with its n.
- **Team radio is the whole exchange, not the driver alone.** Only 5 of 32 clips in our demo
  session are the driver; the rest are the race engineer or mixed. We separate the channels
  acoustically (driver audio is radio-compressed, so it has markedly lower harmonics-to-noise
  ratio), which is a real correction but leaves driver-only `n` small. Stated, not hidden.
- Correlation is **co-occurrence, never causation**, and n is small. Every figure is reported with n.
- Radio timestamps are joined to lap boundaries; messages near a boundary carry lower confidence.

## Ethics

This is decision support for driver welfare, not performance management. It infers affect from the
voices of identifiable people, which is why the output is framed as "someone should listen to this",
never as a score, and never as grounds for a disciplinary or contractual decision.

---

## Quickstart

Requires **Python 3.11 or 3.12** — not 3.14 (no torch wheels).

```bash
uv venv --python 3.11 && source .venv/bin/activate
```

Then see [docs/TEAM.md](docs/TEAM.md) for the branch and review workflow.

# Handover — pick up here

**For a teammate taking over, or for their coding agent.** The paste-ready agent prompt is at
the bottom ([§9](#9-paste-this-into-your-agent)). Everything above it is the human-readable version.

Repo state at handover: **clean, pushed, in sync with `origin/main`.** 8 commits, 38 tracked files.

---

## 1. What this project is, in one paragraph

Engineers watch numbers during an F1 race, so nobody is listening to *how the driver sounds*. We
build an **attention-routing dashboard** that surfaces the few moments in a session where someone
should have listened. It is a **triage tool, not an emotion classifier** — we do not claim accurate
emotion detection, we claim to route attention and to show our reasoning. Two axes (arousal ×
valence) instead of one flat label, which is what lets us detect **fatigue** — a state categorical
emotion models have no class for. Z-scored against each driver's **own** baseline, joined to real
lap telemetry.

Read in this order: **[getting-started.md](getting-started.md)** → **[../PLAN.md](../PLAN.md)** →
**[part0-findings.md](part0-findings.md)** → **[schema.md](schema.md)** when you touch API data.

---

## 2. Timeline

**~12h to a progress submission, then until Aug 15 for the final.** Phases are in
[PLAN.md](../PLAN.md#timeline--two-deadlines-not-one). The 12h checkpoint is judged on **visible
progress**, so a working thin slice beats five half-built parts.

---

## 3. What is done

| | |
|---|---|
| Data join dataset↔OpenF1 | ✅ verified, 32/32 timestamps at +0.0s offset |
| Full OpenF1 context ingest | ✅ 10 endpoints → per-lap + per-clip tables, committed |
| Prosody extraction | ✅ Praat/parselmouth, 0.46s/clip, discriminates well |
| Speaker channel separation | ⚠️ clip-level done, **segment-level needed** — see §4 |
| SER model choice (D3) | ✅ audeering, working, verified sane |
| Mock payloads | ✅ frontend unblocked, schema-validated |
| Schema | ✅ frozen at `1.0.0`, machine-validated, negative-tested |
| Hand labels | ❌ **needs a human** |
| Fusion layer + eval | ❌ not started |
| Backend / Dockerfile | ❌ not started |
| Frontend | ❌ not started |
| Deploys | ❌ needs account access |

**Demo target:** 2024 Hungarian GP · Lando Norris · `session_key=9566` · 32 clips · 70 laps.

---

## 4. THE BLOCKING PROBLEM — read this before choosing what to do

**Team radio contains the race engineer, not just the driver.** Only **5 of 32 clips are Norris**;
20 are the engineer, 7 mixed. Running SER on an unseparated clip measures the wrong person and
poisons the personal baseline — which breaks the core premise ("how does the *driver* sound").

We nearly demoed the wrong voice: the clip originally chosen as the FATIGUED showcase — lap 59,
*"Turn four, turn eleven. It's gonna get boring"* — has the **highest HNR in the session (10.64)**.
That is the engineer coaching tyre-saving.

**Why it is solvable.** The two voices arrive over physically different channels:

| | path | HNR |
|---|---|---|
| Driver | helmet mic → lossy car radio link, engine + wind noise | **low** |
| Engineer | pit-wall headset, clean | **high** |

Measured: HNR is bimodal, 2-means centres **4.28 / 7.74**, separation ratio **1.51**, and the
transcripts confirm the split. `scripts/08_speaker_channel.py` already does clip-level
classification from HNR plus text cues.

**Cost as it stands:** driver-only `n` is **~4**, not 22. Our own rule needs 8 clips for a stable
baseline. The correlation engine cannot carry weight at n=4.

### Priority 1 — segment-level separation

Clip-level classification throws away driver speech that sits *inside* `mixed` and `engineer`
clips. Recovering it is the single highest-value task in the repo.

Approach: compute HNR (and intensity) in **sliding windows** across each clip, cluster windows into
two channels, then emit driver-only segments. parselmouth already gives windowed harmonicity, so
this is mostly bookkeeping — no new dependency, no gated model. Then re-derive prosody per
driver-segment rather than per clip.

Do **not** reach for pyannote: it is gated, slow, and true diarisation is out of scope at this
timescale.

**Success test:** driver-attributable clips rise from 5 toward 15–20, and the `articulation_rate` /
`pause_ratio` / `rms_mean` distributions for driver segments look different from engineer segments.

### Fallbacks if it stalls

1. **Pool multiple races for the baseline.** Norris appears 5× in the top-15 densest
   driver-weekends. This fixes the baseline (not per-race correlation) and doubles as the Phase D
   cross-event baseline experiment.
2. **Reframe to exchange level** — score the interaction, not the driver. Honest but gives up the
   differentiator. Disclosed fallback only.

---

## 5. Task queue after that

| # | Task | Issue |
|---|---|---|
| 1 | Segment-level speaker separation (§4) | [#6](../../issues/6) |
| 2 | Fusion layer + eval harness — **the project's core** | [#7](../../issues/7) |
| 3 | FastAPI backend + precomputed fixtures + Dockerfile | [#9](../../issues/9) |
| 4 | Frontend against `data/mock_response.json` | [#10](../../issues/10) |
| 5 | Correlation engine + confound control | [#8](../../issues/8) |
| 6 | Replay Mode (core, not stretch) | [#11](../../issues/11) |

Fusion has four **already-diagnosed** defects to avoid — separate baseline per axis, do not z-score
valence like arousal, robust leave-one-out baseline, and rewrite the broken confidence formula.
Details in [PLAN.md Part 4](../PLAN.md) and issue #7. Read them before writing fusion code.

---

## 6. Rules — non-negotiable

1. **Never commit to `main`.** Branch (`part7/waveform`), PR, self-merge is fine at this pace.
2. **Push at least once an hour**, even unfinished. `wip:` commits are welcome. Progress is
   monitored; an unpushed branch is invisible work.
3. **`docs/schema.md` is frozen at 1.0.0.** Additive changes only. A breaking change needs a
   version bump, a matching `data/mock_response.json` update in the same commit, and a
   `BREAKING: schema —` PR title.
4. **No secrets in git.** Tokens in `.env` (gitignored). If one leaks, say so and rotate — rewriting
   history does not un-leak a live token.
5. **No raw audio in git.** Licence-sensitive and large. Each person runs
   `python scripts/06_fetch_audio.py` once.
6. **Cache every API response to disk.** OpenF1 is rate-limited (3 req/s, 30 req/min), unofficial,
   and **must never be called during the demo.** Reuse the `openf1()` helper in
   `scripts/01_verify_join.py`.
7. **`main` always runs.** Break it, fix or revert immediately.
8. **Run `python scripts/03_validate_schema.py`** on anything that emits API payloads.
9. **Stuck for 20 minutes → say so** in the issue with the `blocked` label. Silent struggling is the
   most expensive thing anyone does at this pace.

---

## 7. Traps already paid for — do not rediscover these

| ID | Trap |
|---|---|
| **C13** | Clip `id` embeds **local** time; `message_timestamp` is **UTC** (an 11h gap in one real row). Never parse the id for time. Dataset ships **7** fractional digits — `fromisoformat` rejects that. Reuse `parse_utc()`. |
| **C14** | 3% of clips are **multi-speaker compilations** (>400 transcript chars, up to 1,894). Exclude them. Apply a ~2s duration floor. |
| **C15** | OpenF1 has **no meeting name** — `2024_Hungarian_Grand_Prix` won't match `country_name='Hungary'`/`location='Budapest'`. Match on the clock; see `resolve_session()`. |
| **C16** | **Team radio contains the engineer.** See §4. |
| **C17** | Dataset audio is **48 kHz**, not the 16 kHz the card claims. Models need 16k — resample. |
| **C18** | **librosa is unnecessary and unbuildable here** (`numba`→`llvmlite` fails). Praat/parselmouth gives f0, intensity, jitter, shimmer **and** HNR — a superset. librosa cannot compute jitter/shimmer at all. |
| **C19** | This dev Mac is **Intel x86_64**. PyTorch dropped macOS x86_64 after **2.2.2**, forcing `numpy<2` and `transformers<5`. No MPS, 4 threads. **The Linux Space has none of these limits — local and Space requirements must differ.** The `download.pytorch.org/whl/cpu` index is for the Space; on Mac it silently resolves an ancient build. |
| **C20** | HF `datasets-server` is **flaky** (500/502 mid-session). Read the parquet with DuckDB instead — audio is `STRUCT(bytes BLOB, path VARCHAR)`. |
| **C21** | `superb/hubert-large-superb-er` ships only `pytorch_model.bin`; transformers ≥4.56 needs torch ≥2.6 for `.bin`. Fails locally, works on the Space. Prefer safetensors checkpoints. |
| **C22** | `audeering/...-msp-dim` needs its **own** `RegressionHead`/`EmotionModel`. `AutoModel` loads only the encoder and **silently** returns ~-0.007 for every clip. See `_build_audeering_model()`. |
| — | Praat emits large **negative dB** for silent frames, not `inf` — `isfinite()` alone gave a 158% CV spanning −145..+59 dB. Gate to 60 dB below peak. |
| — | Pin the **wavesurfer.js** major version explicitly (we use **v7**; the v6 regions API differs a lot and agents mix them). |
| — | Whisper **hallucinates on static** — invents plausible text on noise. VAD-gate, `condition_on_previous_text=False`, threshold `no_speech_prob`, cap output length vs duration. |
| — | HF Space rebuilds take **15–25 min**. There is **no Docker on the dev machine**, so the Dockerfile cannot be validated locally — write it defensively. Port **7860**, and `ENV HF_HOME=/app/.cache` **before** the model-prefetch `RUN`. |

---

## 8. Things we must never claim

| Don't say | Why |
|---|---|
| "94% accurate" | Validation set is small. Quote the agreement count **and** n. |
| "Stress **causes** slow laps" | Co-occurrence only. |
| "Statistically significant" | n≈22 laps, and ~4 driver-only. Permutation test, state n. |
| "Cross-validated against two independent sources" | Dataset and OpenF1 share the F1 livetiming feed — verified at 0.0s. Say **"verified alignment"**. |
| "Parallel inference" | Sequential on 2 vCPU. |
| "Official F1 data" | OpenF1 is an **unofficial** community API. |

Attribution is a licence obligation: dataset **CC BY 4.0** (Michele Ciletti / Cohere Labs /
Formula 1 broadcasts); `audeering` SER is **CC-BY-NC-SA**, non-commercial.

**Needs a human, not an agent:** hand-labelling (the validation set — real ears), HF token + Space
and Vercel creation, the demo video, and the pitch.

---

## 9. Paste this into your agent

```
You are picking up a live hackathon project mid-build. Repo:
https://github.com/himanshufound/goodmaxgram  (clean, pushed, in sync)

Deadline: ~12h to a progress submission, then until Aug 15 for the final.

FIRST, ORIENT — do this before writing any code:
1. Read docs/HANDOVER.md in full. It is written for you.
2. Read docs/getting-started.md, then PLAN.md, then docs/part0-findings.md.
3. Read docs/schema.md if you will touch anything that emits API payloads.
4. Run:  make setup  &&  make verify
   Expect: "matched within 90s: 32/32", "median offset: +0.0s",
   "distinct laps with radio: 26", and "all valid".
   Python must be 3.11 or 3.12 — NOT 3.14 (no torch wheels).
5. Run:  python scripts/06_fetch_audio.py     (audio is gitignored; ~5 MB)

WHAT THIS PROJECT IS
An attention-routing dashboard over real F1 team radio: it surfaces the few
moments in a race where someone should have listened to how the driver sounds.
It is a TRIAGE TOOL, NOT AN EMOTION CLASSIFIER. Two axes (arousal x valence)
rather than one flat label, which is what lets it detect FATIGUE — a state
categorical emotion models have no class for. Z-scored against each driver's
OWN baseline. Joined to real lap telemetry from OpenF1.
Demo target: 2024 Hungarian GP, Lando Norris, session_key=9566.

YOUR PRIORITY 1 — segment-level speaker separation
Team radio contains the race ENGINEER, not just the driver. Only 5 of 32 clips
are Norris (20 engineer, 7 mixed). Unseparated SER measures the wrong person and
poisons the personal baseline, which breaks the core premise. Driver-only n is
~4, and a stable baseline needs 8, so the correlation engine cannot carry weight
until this is fixed.

It is tractable because the channels differ physically: driver audio comes over
a lossy car radio link with engine noise (LOW harmonics-to-noise ratio),
engineer audio from a clean pit-wall headset (HIGH HNR). Measured: HNR is
bimodal, 2-means centres 4.28/7.74, separation ratio 1.51, transcripts confirm.
scripts/08_speaker_channel.py already does CLIP-level classification.

Your job: SEGMENT-level. Compute HNR and intensity in sliding windows across
each clip, cluster windows into two channels, emit driver-only segments, then
re-derive prosody per driver-segment instead of per clip. parselmouth already
gives windowed harmonicity — no new dependency. Do NOT use pyannote (gated,
slow, out of scope).
Success: driver-attributable clips rise from 5 toward 15-20, and driver-segment
prosody distributions differ from engineer-segment ones.
If it stalls, fall back to pooling multiple races for the baseline (Norris
appears 5x in the top-15 densest driver-weekends) and say so explicitly.

THEN, IN ORDER
2. Fusion layer + eval harness (issue #7) — the core of the project. Four
   defects are already diagnosed in PLAN.md Part 4; read them BEFORE writing
   fusion code: separate baseline per axis; do NOT z-score valence the way you
   z-score arousal; robust leave-one-out baseline; the confidence formula in the
   original guide is broken and must be rewritten.
3. FastAPI backend + precomputed fixtures + Dockerfile (issue #9)
4. Frontend against data/mock_response.json (issue #10)
5. Correlation engine + confound control (issue #8)
6. Replay Mode (issue #11) — core, not stretch

RULES
- Never commit to main. Branch, PR, self-merge is fine at this pace.
- Push at least once an hour even if unfinished. wip: commits are fine.
- docs/schema.md is FROZEN at 1.0.0. Additive changes only. A breaking change
  needs a version bump plus a matching mock_response.json update in the same
  commit, and a "BREAKING: schema —" PR title.
- Run python scripts/03_validate_schema.py on anything emitting API payloads.
- No secrets in git. No raw audio in git.
- Cache every OpenF1 response to disk. It is rate-limited (3 req/s, 30 req/min),
  unofficial, and must NEVER be called during the demo. Reuse the openf1()
  helper in scripts/01_verify_join.py.
- Reuse parse_utc() from scripts/01_verify_join.py. Never build a naive datetime.
- Tick the PLAN.md checkboxes as you go. That is the status report.

TRAPS ALREADY PAID FOR — section 7 of docs/HANDOVER.md has the full table.
The ones that will bite you fastest:
- Clip `id` embeds LOCAL time; message_timestamp is UTC (11h gap in a real row).
  Never parse the id for time. Dataset has 7 fractional digits.
- Audio is 48 kHz despite the dataset card saying 16 kHz. Resample.
- Do NOT add librosa. It fails to build here (numba/llvmlite) and Praat via
  parselmouth is a strict superset — it also does jitter/shimmer, which librosa
  cannot do at all.
- This Mac is Intel x86_64: torch caps at 2.2.2, forcing numpy<2 and
  transformers<5. The Linux Space has no such limit, so local and Space
  requirements must DIFFER. Do not unify them.
- audeering SER needs its own RegressionHead/EmotionModel class. AutoModel
  loads only the encoder and SILENTLY returns ~-0.007 for every clip.
- 3% of clips are multi-speaker compilations (>400 chars). Exclude them.
- No Docker on this machine, so the Dockerfile cannot be validated locally.
  Write it defensively: port 7860, ENV HF_HOME=/app/.cache BEFORE the
  model-prefetch RUN. Space rebuilds cost 15-25 min each.

NEVER CLAIM
- an accuracy percentage without n
- that stress CAUSES slow laps (co-occurrence only)
- "statistically significant" (n is ~22 laps, ~4 driver-only)
- "cross-validated against two independent sources" — the dataset and OpenF1
  share the F1 livetiming feed. Say "verified alignment".
- "parallel inference" (sequential on 2 vCPU)
- "official F1 data" (OpenF1 is unofficial)

Attribution is a licence obligation: dataset CC BY 4.0 (Michele Ciletti /
Cohere Labs / Formula 1 broadcasts); audeering SER is CC-BY-NC-SA,
non-commercial.

TASKS THAT NEED A HUMAN — do not attempt, flag them instead:
hand-labelling clips (that is the validation set), HF token and Space creation,
Vercel project creation, recording the demo video, the pitch.

WORKING STYLE
Prefer honest, verifiable results over impressive-sounding ones. If an analysis
returns a null or weak result, report it plainly — a null result on an
independent channel is a real finding and is worth more than a quiet drop. When
you find a problem with the plan, write it into PLAN.md as a numbered issue
(we are at C22) and into docs/part0-findings.md, then keep building.
```

---

## 10. Quick command reference

```bash
make setup                                  # venv on Python 3.11 + deps
make verify                                 # survey + join + schema validation
python scripts/06_fetch_audio.py            # clip audio (gitignored, ~5 MB)
python scripts/07_extract_features.py       # prosody, ~0.5s/clip
python scripts/07_extract_features.py --ser # + audeering SER, ~5s/clip
python scripts/08_speaker_channel.py        # driver/engineer classification
python scripts/05_label_clips.py            # blind labelling (needs a human)
python scripts/03_validate_schema.py        # check payloads against the schema
make mock                                   # regenerate + validate the mocks
```

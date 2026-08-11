# Getting started — read this first

You have just joined. This gets you from zero to your first commit. **Budget 20 minutes.**

If you only read one thing: **Step 1 is mandatory and has a hard deadline.** Do it now, before
anything else.

---

## Step 1 — Hugging Face account (5 min, do it NOW)

**Every team member must have a Hugging Face account. This is a submission requirement — if one
person is missing an account, the whole entry is invalid.**

1. Create an account at [huggingface.co/join](https://huggingface.co/join)
2. **Screenshot your logged-in profile page.** Put it in `docs/submission/hf-<yourname>.png`
3. Create an access token: Settings → Access Tokens → New token, **read** scope is enough
4. Do **not** commit the token. It goes in `.env` (gitignored):

```bash
cp .env.example .env
```

Then edit `.env` and paste your token in. If you ever commit a token by accident, say so
immediately and rotate it — rewriting history does not un-leak a live token.

---

## Step 2 — Clone and set up (5 min)

```bash
git clone https://github.com/himanshufound/goodmaxgram.git && cd goodmaxgram
```

Then:

```bash
make setup
```

That creates a virtualenv on **Python 3.11** and installs `requirements.txt`.

> **Why 3.11 and not your system Python:** at least one of our laptops defaults to Python **3.14**,
> which PyTorch has no wheels for. `pip install torch` fails with a confusing resolver error rather
> than a clear "unsupported version". If `make setup` complains that `uv` is missing:
> `brew install uv`.

Activate it in every new terminal:

```bash
source .venv/bin/activate
```

---

## Step 3 — Prove your setup works (2 min)

```bash
make verify
```

This runs both Part 0 scripts. Everything is already cached in the repo, so it should finish in
seconds without touching the network.

You should see, among other output:

```
matched within 90s: 32/32
median offset: +0.0s
assigned to a lap: 29/32
distinct laps with radio: 26
```

If you see those numbers, your environment is correct and the data foundation is intact. If the
survey script starts downloading, someone deleted `data/context/clip_index.parquet` — it will refetch
in ~3 minutes (metadata columns only, not the 2.5 GB of audio).

---

## Step 4 — Read three documents, in this order (8 min)

Do not skip this. Most of the expensive mistakes in this project are already written down.

| Order | Doc | Why | Time |
|---|---|---|---|
| 1 | **[part0-findings.md](part0-findings.md)** | What we already verified, what race we picked and why, and the four gotchas we found the hard way | 3 min |
| 2 | **[../PLAN.md](../PLAN.md)** | The 15-part plan. Skim it all, then read your part properly. **Part 11 is the issue register — read that whole section.** | 4 min |
| 3 | **[TEAM.md](TEAM.md)** | How we branch, commit and coordinate | 1 min |

Then, when you start writing code that produces or consumes API data:

- **[schema.md](schema.md)** — the frozen backend↔frontend contract. Additive changes only.

---

## Step 5 — Claim an issue

The [Issues](../../issues) already exist, one per part, labelled by lane. **Assign yourself before
you write a line of code.** If it is already assigned, pick another or comment on it.

| If you are on… | Start with | Then |
|---|---|---|
| **ML** | [#2](../../issues/2) SER bake-off (45 min, unblocks Part 3) | [#6](../../issues/6) inference core → [#7](../../issues/7) fusion + eval |
| **Data** | [#5](../../issues/5) OpenF1 ingest | [#8](../../issues/8) correlation engine |
| **Backend** | [#4](../../issues/4) **`data/mock_response.json` — highest priority in the repo** | [#9](../../issues/9) FastAPI + Docker |
| **Frontend** | [#10](../../issues/10) dashboard (build against the mock, do not wait for a backend) | [#11](../../issues/11) Replay Mode |
| **Story** | [#5](../../issues/5) clip curation + hand-labelling | [#12](../../issues/12) video, deck, rehearsal |

**Two things gate other people, so they come first:**

- **[#4](../../issues/4) `mock_response.json`** — the entire frontend lane is blocked until this
  exists. Whoever is on backend, do this before anything else.
- **[#1](../../issues/1) time budget** — decides whether Replay Mode is core or a stretch goal.
  Answer it early.

---

## Step 6 — Your first contribution

```bash
git checkout -b part7/waveform
```

Work, then:

```bash
git add -A && git commit -m "feat: waveform with stress-coloured regions"
```

```bash
git push -u origin part7/waveform
```

Then open a PR. **You may merge your own PR** — at hackathon pace the PR exists so others can *see*
the change, not to gate it. Do not sit waiting for a review.

**One exception:** a PR touching `docs/schema.md` needs one other person to look at it, because it
breaks other people's work. Title it `BREAKING: schema — …`.

Rules that matter:

- **Push at least once an hour, even if unfinished.** Progress is monitored, and an unpushed branch is
  invisible work. `wip: prosody, f0 works, jitter not yet` is worth more than a perfect commit that
  lands at hour 20.
- **Never commit to `main` directly.**
- **`main` always runs.** If your merge breaks it, fix or revert immediately.
- Commit prefixes: `feat:` `fix:` `docs:` `chore:` `wip:` `data:`

---

## Step 7 — Know these gotchas before you hit them

Every one of these is already confirmed. They will cost you an hour each if you rediscover them.

### Data and time

- **Never parse a clip `id` for a timestamp.** The `id` embeds **local** time; `message_timestamp` is
  **UTC**. A real row differs by 11 hours. Join on `message_timestamp` only.
- **The dataset ships 7 fractional-second digits.** `datetime.fromisoformat` rejects that on some
  versions — truncate to 6. Use `parse_utc()` in `scripts/01_verify_join.py`, don't reinvent it.
- **3% of clips are multi-speaker compilations** (>400 transcript chars, up to 1,894). One contains
  driver, engineer and post-race debrief in a single file. **Exclude them** — they break the
  "one clip = one state" assumption. Also apply a ~2s duration floor; the shortest clip is 0.05s.
- **OpenF1 has no meeting name.** You cannot match `2024_Hungarian_Grand_Prix` by name against
  `country_name='Hungary'` / `location='Budapest'`. Match on the clock — see `resolve_session()`.
- **OpenF1 is 2023+ only.** 58% of the dataset is unusable for the correlation half.

### API and rate limits

- **OpenF1 free tier is 3 req/s and 30 req/min.** A naive loop gets throttled and may silently
  produce partial data. Sleep between calls, make ingest resumable, assert row counts afterwards.
- **Cache every response to disk on first fetch**, and reuse the `openf1()` helper that already does
  this. Cached responses are committed on purpose — the demo must never depend on the network.
- **`car_data` is ~3.7 Hz per driver.** Fetch in lap-sized windows, aggregate to per-lap variance
  immediately, keep only aggregates in git.

### Models and inference

- **`librosa` cannot compute jitter or shimmer.** Use `praat-parselmouth`. The original build guide
  was wrong about this.
- **Use `librosa.yin`, not `pyin`** — `pyin` is far too slow for our latency budget.
- **Whisper hallucinates on static.** It invents plausible text on noise and silence, which looks
  like fraud on stage. VAD-gate the input, set `condition_on_previous_text=False`, threshold
  `no_speech_prob`, cap output length against duration.
- **Inference on the free HF Space is effectively sequential** — 2 vCPU, and torch already saturates
  both. Do not put "parallel inference" on the architecture slide.

### Frontend

- **Pin the wavesurfer.js major version explicitly.** The v7 regions API differs substantially from
  v6, and coding assistants will happily mix the two. We use **v7**.
- **Every numeric field in the schema may be `null`.** Render a missing value as `—`, never `0`,
  `NaN`, or a crash. Prosody extraction legitimately fails on 0.4 seconds of static.

### Deployment

- **HF Space rebuilds take 15–25 minutes.** Validate the Dockerfile with a local `docker build`
  first. Budget about six rebuilds total for the whole event.
- Port **7860**. `ENV HF_HOME=/app/.cache` must come **before** the model-prefetch `RUN`.

---

## Step 8 — Understand what we are actually claiming

You will be asked about this by a judge, so everyone should be able to say it.

**We built a triage tool, not an emotion classifier.** We do not claim to detect emotion accurately.
We claim to route attention — to surface the few moments in a 90-minute race where a human should
have listened — and to show our reasoning when we do.

Three sentences worth memorising:

1. *"Arousal × valence instead of a flat label, which is what lets us detect **fatigue** — a state
   categorical emotion models have no class for, and arguably the more dangerous one."*
2. *"We z-score against each driver's **own** session baseline, so a naturally loud driver isn't
   mistaken for a stressed one."*
3. *"Voice-derived arousal is cross-checked against the driver's **physical inputs** — braking and
   throttle variance from telemetry the audio models never see."*

### Things we must never say

| Don't say | Because |
|---|---|
| "94% accurate" | Our validation set is ~30 hand-labelled clips. Quote the agreement count and the n, always. |
| "Stress **causes** slow laps" | We show co-occurrence. Say co-occurrence. |
| "Statistically significant" | n≈26 laps with radio. Use the permutation test result and state n. |
| "Cross-validated against two independent sources" | The dataset and OpenF1 share the same upstream livetiming feed — verified at 0.0s offset. Say "verified alignment". |
| "Parallel inference" | It is sequential on 2 vCPU. |
| "Official F1 data" | OpenF1 is an **unofficial** community API. Say so. |

Attribution is a licence obligation, not politeness: dataset is **CC BY 4.0** (Michele Ciletti /
Cohere Labs / Formula 1 broadcasts), and the `audeering` SER model is **CC-BY-NC-SA**,
non-commercial.

---

## Step 9 — When you get stuck

**Twenty minutes is the limit.** Comment on your issue and add the `blocked` label. At hackathon
pace, silent struggling is the single most expensive thing anyone does — someone else has probably
already hit your problem.

Also useful when behind: **PLAN.md Part 12 is the cut list**, in order. Cutting early is cheap.
Cutting at hour 22 is not. Never cut the fusion layer, the arousal×valence visual, the contribution
bars, the eval numbers, or the demo video.

---

## Reference — where things live

```
PLAN.md                        the 15-part plan + issue register + cut list + judge Q&A
README.md                      what this is, data sources, attribution, limitations
Makefile                       make setup / make verify / make join
requirements.txt               pinned deps. Add yours here and say so in the PR.
docs/
  getting-started.md           this file
  TEAM.md                      branching, commits, coordination rules
  schema.md                    FROZEN backend<->frontend contract
  part0-findings.md            verified results, chosen race, gotchas
scripts/
  00_survey_dataset.py         caches dataset metadata from remote parquet
  01_verify_join.py            verifies the dataset<->OpenF1 join; has parse_utc + openf1 helpers
data/
  context/clip_index.parquet   6,144 clips (2023+), metadata only, committed
  context/raw/*.json           cached OpenF1 responses, committed on purpose
  mock_response.json           <- issue #4, blocks the frontend lane
```

Reuse `parse_utc()` and `openf1()` from `scripts/01_verify_join.py` rather than writing your own —
they already handle the timezone and caching traps documented above.

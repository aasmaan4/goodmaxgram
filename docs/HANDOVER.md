# Handover — pick up here

**For a teammate taking over, or for their coding agent.** The paste-ready agent prompt is
at the bottom ([§9](#9-paste-this-into-your-agent)). Everything above it is the
human-readable version.

Repo state before this handover refresh: **clean, pushed, in sync with `origin/main`**.
Production was confirmed live at `2dfeda1` on 2026-08-12. Pull latest `main` before
continuing.

> **Doing the hand-labelling?** That has its own document — **[labelling.md](labelling.md)**.
> Read that instead. It is the one task no model may do, and the reason is explained there.

---

## 1. What this project is, in one paragraph

Engineers watch numbers during an F1 race, so nobody is listening to *how the driver
sounds*. We build an **attention-routing dashboard** that surfaces the few moments in a
session where someone should have listened. It is a **triage tool, not an emotion
classifier** — we do not claim accurate emotion detection, we claim to route attention and
to show our reasoning. Two axes (arousal × valence) instead of one flat label, which is
what lets us detect **fatigue** — a state categorical emotion models have no class for.
Z-scored against each driver's **own** baseline, joined to real lap telemetry.

Read in this order: **[getting-started.md](getting-started.md)** → **[flow.md](flow.md)** →
**[../PLAN.md](../PLAN.md)**
→ **[part0-findings.md](part0-findings.md)** → **[schema.md](schema.md)** when you touch
API data → **[deploy.md](deploy.md)** when you ship.

---

## 2. Timeline

**Final submission Aug 15.** Phases are in
[PLAN.md](../PLAN.md#timeline--two-deadlines-not-one). A working thin slice beats five
half-built parts.

---

## 3. What is done

| | |
|---|---|
| Data join dataset↔OpenF1 | ✅ verified, 32/32 timestamps at +0.0s offset |
| Full OpenF1 context ingest | ✅ 13 endpoints → per-lap + per-clip tables, cached. Adds `overtakes` and `location` |
| Prosody extraction | ✅ Praat/parselmouth, 0.46s/clip |
| Clip-level speaker separation | ✅ `scripts/08_speaker_channel.py` |
| **Segment-level speaker separation** | ✅ `scripts/09_segment_speakers.py` — driver clips **5 → 8** per session. Degenerate cases now refuse (C30) rather than emitting 0 clips as success |
| SER model choice (D3) | ✅ audeering, working, verified sane |
| **Fusion layer + eval harness** | ✅ all four defects fixed, 28/28 unit tests |
| **Backend + Vercel API** | ✅ FastAPI mounted under `/api`, fixtures validated at boot |
| **Dockerfile** | ✅ kept for Render/Fly/HF PRO, unused by production Vercel |
| **Frontend scaffold + Vercel** | ✅ live at [goodmaxgram.vercel.app](https://goodmaxgram.vercel.app), auto-deploys on push |
| Schema | ✅ frozen at `1.0.0`, machine-validated, negative-tested |
| Hand labels | ❌ **needs a human** — [labelling.md](labelling.md) |
| **Known-answer validation** | ✅ `make perturb` — label-free, [eval/report.md](../eval/report.md). Found C27 and the inert `pause_ratio` |
| **Generalisation across weekends** | ✅ `make generalise` — same frozen weights on every session, tuned vs held-out, [eval/generalisation.md](../eval/generalisation.md) |
| **Corpus sweep** | ✅ `make sweep` — **47 driver clips across 5 weekends** (was 8 across 1). `baseline_unstable` now clears on 3 of 5 |
| **Overtakes + circuit map** | ✅ on-track position changes within ±45s of each call, and a map traced from real `location` samples rather than a stored graphic |
| **Bootstrap intervals** | ✅ `fusion.arousal_ci` — 90% interval from resampling the baseline centre; drawn as whiskers on the scatter |
| **Corroboration strip** | ✅ voice / car / timing, counted per clip; 1-witness and 0-witness said out loud |
| **Counterfactual** | ✅ closed-form "how far would one feature have to move to flip this" — solved, not sampled |
| **Session brief** | ✅ printable deliverable with scope boundary and attribution |
| **Audio playback (D4 resolved)** | ✅ `make audio` — 47 clips, mono 16 kHz 32 kbps, 1.9 MB, served from `frontend/public/audio/` |
| **Blind Pit Wall** | ✅ `B` — voice channel off; 2 of 5 flagged moments not visible in lap time |
| **Story Mode** | ✅ `S` — five-beat guided tour, closes on the lap-70 FATIGUED call |
| **CI** | ✅ `.github/workflows/ci.yml` — tests, schema on every fixture, frontend build |
| **Frontend dashboard** | ✅ live at [goodmaxgram.vercel.app](https://goodmaxgram.vercel.app) — waveform with speaker overlay, A×V scatter, contribution bars, lap chart, demo mode |
| Design system | ✅ [PRODUCT.md](../PRODUCT.md) + [DESIGN.md](../DESIGN.md), contrast verified |
| Agent guidelines | ✅ [AGENTS.md](../AGENTS.md) — auto-loaded by most coding agents |
| Correlation engine | ✅ [#8](../../issues/8) — tyre-age residuals, lead/lag, permutation test, alerts |
| **ASR** | ✅ `make wer` — Whisper with anti-loop decode settings and a degenerate detector. **33.6% agreement over 157 clips / 2,703 reference words**, 0 degenerate. Sidecar fills `transcript.asr_agreement`. Displayed text is still the dataset's, on purpose. VAD remains open |
| **Strain axis** | ✅ C35 — jitter/shimmer/HNR were extracted from Part 2 and reached nothing. Now `fusion.STRAIN_WEIGHTS`, with `effort_quality` splitting clean effort from strained |
| **Adversarial refusal suite** | ✅ 7 constructed inputs, each must refuse *with the reason* `no_speech`. Found C34 |
| **Comms layer** | ✅ `backend/advisor.py` — window, word budget, action, message compression. Fail-safe direction pinned by `eval/test_advisor.py` |
| **Channel independence** | ✅ `make channels` — third independent line of evidence on C33, and a measured null that keeps `rms_mean` on the arousal axis |
| Replay Mode | ✅ [#11](../../issues/11) — accelerated session transport, scrubber, pause-on-alert |
| HF Space | 🚫 not the production path — see [deploy.md](deploy.md); Vercel serves UI + API |

**Demo target:** 2024 Hungarian GP · Lando Norris · `session_key=9566` · 32 clips · 70 laps.

Current end-to-end output, from `make score`:

```
  lap label        arousal  valence   conf
    1 STRESSED       1.248   -0.046   0.66
    2 ENERGISED      0.547    0.088   0.99
    3 ENERGISED      1.034    0.409   0.82
   56 UNCERTAIN     -1.176   -0.244   0.00
   61 ENERGISED      1.690    0.218   0.67
   70 FATIGUED      -1.357   -0.260   0.59
 None CALM          -0.618    0.043   0.95
 None UNCERTAIN     -1.321    0.080   0.00
```

---

## 4. The standing limitation — read before quoting any number

**Partly retired.** The corpus is now **47 driver-attributable clips across 5 driver-
weekends**, and `baseline_unstable` clears on three of them: 2023 United States / Norris
(n=14), 2023 Miami / Verstappen (n=10), 2023 Monaco / Russell (n=10). The multi-race
fallback that used to live in this section has been done — `make sweep`.

**What still stands.** The demo session itself is the weak one: 2024 Hungarian has n=8, and
leave-one-out scores each clip against 7, so its fixtures still carry
`baseline_unstable: true` and are right to. 2023 Mexico City / Piastri has n=5.

Team radio contains the race engineer, not just the driver. Segment-level separation
recovers driver speech buried inside `mixed` and `engineer` clips, but it recovers 8 of 31
on the demo weekend, not the 15–20 originally hoped for.

**Two of seven swept weekends produced nothing usable and are excluded, not patched.** On
2023 Monaco / Sainz and 2024 Australian / Norris the separation degenerated to a single
cluster — every segment labelled `engineer`, zero driver clips. Before C30 the pipeline
reported those as successes and shipped session fixtures with `clips=0`. Forcing a split
by re-seeding or cutting at the median would have manufactured a boundary the audio does
not contain, so they fail loudly instead.

**The separation is the biggest open problem, and it is worse than "pitch is a weak
discriminator".** See **C33**: the assigned driver channel is bimodal in every session with
enough clips, which means a second voice is getting through. 13 of 68 clips now carry
`flags.speaker_suspect`. Until that is resolved by ear, treat every per-driver baseline as
provisional regardless of what `baseline_unstable` says — that flag counts clips, and C33 is
about whether the clips are the right person.

**Honest weakness in the separation itself:** pitch does *not* separate the driver and
engineer populations (141.0 vs 142.6 Hz). HNR does (2.62 vs 7.15) and is an independent
check, since it is not used for the assignment. But final validation of speaker
separation needs a human ear, not another metric.

**Two new lines of evidence, and both point the same way (`make channels`).**

*First — the channels covary when they should not.* If they really held two people, a
feature measured on the driver should not track the same feature measured on the engineer
*in the same clip*:

| feature | n | \|r\| | permutation p |
|---|---|---|---|
| `f0_mean` | 39 | **0.469** | 0.0030 |
| `rms_mean` | 40 | 0.413 | 0.0081 |
| `hnr` | 40 | 0.243 | 0.1463 |
| `jitter` | 39 | 0.130 | 0.4252 |
| `shimmer` | 39 | 0.058 | 0.7259 |

Two people's pitch does not covary at r=0.47. There are two explanations — the channels
share a speaker, or a per-clip recording effect moves both estimates — and the ordering
discriminates: **HNR does not reach significance**, and HNR is the feature the assignment
never sees (C23) and the one that *does* separate the two speaker populations. A recording
artefact should drag it along. It does not.

*Second, and stronger — the engineer channel is not like this.* The engineer channel is the
control that matters: same clips, same recordings, same codec, same session. Sample size is
the confound (the widest relative gap shrinks as n grows, and the engineer channel usually
has more clips), so the engineer's pitch is subsampled to the driver's n, 2,000 times:

| weekend / driver | n | driver gap | engineer median | p |
|---|---|---|---|---|
| 2023 Mexico City / OSCPIA01 | 5 | 0.37 | 0.46 | 0.83 |
| 2023 Miami / MAXVER01 | 9 | **0.68** | 0.37 | 0.0125 |
| 2023 Monaco / GEORUS01 | 10 | **0.37** | 0.25 | 0.0005 |
| 2023 United States / LANNOR01 | 14 | **0.63** | 0.27 | 0.0005 |
| 2024 Hungarian / LANNOR01 | 8 | 0.49 | 0.38 | 0.24 |
| 2024 Hungarian / LEWHAM01 | 8 | **0.64** | 0.29 | 0.0005 |
| 2024 Hungarian / MAXVER01 | 10 | 0.36 | 0.25 | 0.077 |

**4 of 7 significant at p<0.05, and the driver channel is more split than the matched-n
engineer median in 6 of 7 — with nothing significant in the other direction.** This is the
result that closes off the comfortable explanation. C33 could have been an artefact of
codec, of clip length, or of the gap statistic itself at small n; every one of those would
hit the engineer channel equally, and none of them does. What is left is a second voice
inside the assigned driver channel.

It still does not say **which** cluster is the driver, and that is the whole difficulty:
choosing would assume the answer. It needs an ear. But the question is now narrower — it is
no longer "is this real?" but "which mode is him?".

**The same script closes a different question with a null.** Absolute loudness on broadcast
audio is set by the gallery, not the driver, so `rms_mean` carrying weight on the arousal
axis needed an answer. Driver `rms_mean` against how much engineer speech shares the clip:
**r=0.065, p=0.66, n=48** — no evidence it is reading the mix. It stays. Reported because a
null on a real question is worth as much as a hit (rule 10).

---

## 4b. Investigated and rejected — do not rebuild these

Both were plausible, both were measured, and both failed on the data. Recorded so the
next person spends the twenty minutes reading this instead of the afternoon building it.

**Response latency / "Dead Air" — the driver's reply time as a fatigue signal.** The idea:
time from the engineer's last segment to the driver's first, z-scored per driver, on the
theory that an overloaded driver answers slower. The data does not support it. Across all
47 driver clips there are 34 measurable engineer→driver handovers, and **15 of them (44%)
are under 0.15 seconds**, which is not a human turn-taking latency. The cause is
structural: `MERGE_GAP_S = 0.25` in `09_segment_speakers.py` merges adjacent runs that are
closer than 0.25s *when they share a channel*, so a sub-0.15s "handover" exists precisely
and only where the clusterer split one continuous utterance across two channels. It
measures the segmenter, not the driver. After discarding those, ~14 usable latencies remain
across 4 drivers — 3 or 4 each, against a per-driver baseline threshold of 8. Revisit only
if segment boundaries are ever validated by ear (see §4), because that is the assumption
the whole measure rests on.

**Data-derived 2-means seeds — measured, and reverted.** The seeds in
`09_segment_speakers.py` are hardcoded at 1240/2380 Hz and were derived from one session,
so the obvious suspicion is that C30's degeneracies are a seeding artefact rather than a
property of the audio. **They are.** Seeding from the pool's own quartiles instead recovers
all three refused weekends: Sainz separates at 605/1206 Hz with ratio 3.06 and yields 9
driver clips, Australian/Norris at 623/1308 (ratio 4.17), Hungarian/Piastri at 679/1439
(ratio 4.23). Sainz's real clusters are nowhere near the hardcoded seeds, which is exactly
why every one of his segments fell on one side of the fixed boundary. It is worth +19 clips.

It was still reverted, for two measured reasons. **It does not fix C33**: re-swept with
data-derived seeds, f0 bimodality is unchanged at 9 of 9 sessions, so the contamination is
not a seeding problem. And it **removes the only detectable failure mode** — with fixed
seeds a bad session announces itself with `separation_ratio == 0.00`, whereas data-derived
seeds always find two clusters and always report a healthy-looking 2.4–4.2, including on a
session that may contain one speaker. That is the "invent a driver who was never there"
failure this script's own docstring warns about, made silent.

So: the fixed seeds are demonstrably wrong for some drivers AND the alternative is not
safe to ship blind. Both facts are needed by whoever resolves this properly, and resolving
it properly means validating a handful of segments by ear first (§4). Do that before
changing the seeds, not after.

**Mini-sector flags — see C28.** Same shape of failure: a plausible signal that turned out
to be measuring the data source rather than the race.

---

## 5. Task queue

| # | Task | Issue | Blocked by |
|---|---|---|---|
| 0 | **Demo video** — Story Mode (`S`) is built to be recorded straight through, and `▶ Auto` now advances the beats on a timer, so this is one unattended take | — | a human |
| 1 | **Hand labels** — human-only validation set | — | teammate's ears |
| 2 | Threshold tuning against hand labels | [#7](../../issues/7) | **hand labels** |
| 3 | ~~ASR (Whisper)~~ — **done**. `make wer`, 33.6% agreement over 157 clips, sidecar feeds `asr_agreement`. VAD is still open | [#6](../../issues/6) | nothing |
| 4 | Multi-race baseline pooling | — | a scope decision — ask first |
| 5 | Serve audio, or waveform peaks only? | [#3](../../issues/3) | a decision (D4) |
| 6 | Demo video, deck, pitch | — | human account/content work |

**Recommended order:** get hand labels first, because they gate threshold tuning and any
accuracy claim. In parallel, a coding agent can prepare the multi-race baseline experiment,
but pooling is a scope decision before implementation.

**Newly opened by this round of work:**

| # | Task | Why |
|---|---|---|
| 7 | Resolve C33 with a calibrated speaker gate | `make channels` is a third independent line of evidence (below). Embedding-based identity with a published false-accept rate is the only route that does not assume the answer |
| 8 | Delete the Finder `… 2.json` duplicates | 25 in `data/fixtures`, 3 in `data/features`. They double a weekend in anything that globs. CI now fails on duplicate `clip_id`s, and the session-discovery globs skip them, but the files should go |
| 9 | Tighten the ASR degenerate detector | It missed a 6-word clip decoded as 19 invented words. A dataset-transcript length comparison would catch it, at the cost of no longer being independent of the reference |

**Needs a human, not an agent:** hand-labelling ([labelling.md](labelling.md)), the demo
video, the pitch, and any Vercel account setting changes.

---

## 6. Rules — non-negotiable

1. **Never commit to `main`.** Branch (`part7/waveform`), PR, self-merge is fine at this pace.
2. **Push at least once an hour**, even unfinished. `wip:` commits are welcome. An
   unpushed branch is invisible work.
3. **`docs/schema.md` is frozen at 1.0.0.** Additive changes only. A breaking change needs
   a version bump, a matching `data/mock_response.json` update in the same commit, and a
   `BREAKING: schema —` PR title.
4. **No secrets in git.** Tokens in `.env` (gitignored). **The repo is public.** If a token
   leaks, say so and rotate — rewriting history does not un-leak a live token.
5. **No raw audio in git.** Licence-sensitive and large. Run `python scripts/06_fetch_audio.py`.
6. **Cache every API response to disk.** OpenF1 is rate-limited (3 req/s, 30 req/min),
   unofficial, and **must never be called during the demo.** Reuse the `openf1()` helper in
   `scripts/01_verify_join.py`.
7. **`main` always runs.** Break it, fix or revert immediately.
8. **Run `make test && make validate`** before any PR that touches fusion or payloads.
9. **Stuck for 20 minutes → say so** in the issue with the `blocked` label.
10. **Report null results.** A weak or null finding on an independent channel is a real
    finding and is worth more than a quiet drop.

---

## 7. Traps already paid for — do not rediscover these

| ID | Trap |
|---|---|
| **C13** | Clip `id` embeds **local** time; `message_timestamp` is **UTC** (11h gap in one real row). Never parse the id for time. Dataset ships **7** fractional digits — `fromisoformat` rejects that. Reuse `parse_utc()`. |
| **C14** | 3% of clips are **multi-speaker compilations** (>400 transcript chars). Exclude them. Apply a ~2s duration floor. |
| **C15** | OpenF1 has **no meeting name** — match on the clock; see `resolve_session()`. |
| **C16** | **Team radio contains the engineer.** See §4. |
| **C17** | Dataset audio is **48 kHz**, not the 16 kHz the card claims. Resample. |
| **C18** | **librosa is unnecessary and unbuildable here** (`numba`→`llvmlite` fails). Praat/parselmouth is a strict superset — librosa cannot compute jitter/shimmer at all. |
| **C19** | This dev Mac is **Intel x86_64**. PyTorch stops at **2.2.2**, forcing `numpy<2` and `transformers<5`. Linux/Docker hosts do not share that local constraint. `requirements.txt`, `backend/requirements.txt`, and `api/requirements.txt` may differ — do not unify them casually. |
| **C20** | HF `datasets-server` is **flaky**. Read the parquet with DuckDB instead. |
| **C21** | `superb/hubert-large-superb-er` ships only `pytorch_model.bin`; needs torch ≥2.6. Fails locally on this Intel Mac; use a newer Linux/Docker stack if you revisit it. Prefer safetensors. |
| **C22** | `audeering/...-msp-dim` needs its **own** `RegressionHead`/`EmotionModel`. `AutoModel` **silently** returns ~-0.007 for every clip. |
| **C23** | **Segment-level separation must NOT use HNR.** Within-clip HNR spread (median 3.76 dB) is as large as the between-speaker gap (4.27 dB), so it splits loud moments from quiet ones *inside one speaker*. Use **spectral centroid** — and note the driver has *more* HF energy, not less, because engine noise is broadband. |
| **C24** | **`articulation_rate` is degenerate at segment level**, not merely noisy — apportioning words by time share makes it algebraically identical across channels. `pause_ratio` dies to splicing. Both nulled; use `pause_ratio_timeline`. |
| **C25** | **audeering SER emits `[0,1]`, 0.5 = neutral, not signed `[-1,1]`.** Breaks **valence only** — arousal is z-scored and a z-score is shift-invariant, but valence deliberately is not (Fix 2), so unmapped it read positive for every clip and **FATIGUED became unreachable**. Use `fusion.ser_to_signed()`. |
| **C26** | **`baseline_n` must be the leave-one-out size (`n-1`), not the population size.** Otherwise `baseline_unstable` reports "stable" while every clip is scored against an under-strength baseline. |
| **C27** | **`insufficient_speech` cannot be an intensity test.** `voiced_time` comes from an intensity gate that is relative to each clip's own peak, so broadband static sits within 25 dB of its own peak everywhere and reads as one continuous utterance — measured 4.9s of "speech" in 5.0s of pure noise. The refusal path was open and 2 of 8 noise clips got a confident label. Gate on **`voiced_fraction`** (frames with a detectable F0): 0.0 for noise, 0.095–0.469 on real driver clips, floor at 0.05. |
| **C28** | **`laps.segments` (mini-sectors) are unusable in a race.** OpenF1's docs say "segments are not available during races" and the data agrees: code 2048 ("yellow sector") appears on **69 of 70 laps** while race control logged one yellow, and only 9 of 19 "purple" laps beat the median. Only 2064 (pitlane) is trustworthy — and it duplicates `is_pit_out_lap`. Do not build a local-flag signal on this. |
| **C29** | **OpenF1 answers a filter that matches nothing with a 404, not an empty array.** One 404 on `pit` aborted a whole weekend and cost 3 of 7 in the first corpus sweep, including both halves of the two-driver baseline proof. Endpoints that can legitimately be empty pass `optional=True` to `openf1()`, which caches `[]`. **`laps` must stay non-optional** — without it there is no context and a real outage has to fail loudly. |
| **C30** | **Speaker separation can degenerate silently, and used to report success.** `two_means` breaks out when a cluster empties and returns its seeds untouched, so the tell is exact: centres equal to the seeds (1240/2380 Hz) and `separation_ratio == 0.00`. Every segment then labels `engineer`, the session yields 0 driver clips, and `12_score_clips` wrote a `clips=0` session fixture while the sweep logged "ok". Now a hard stop. **Do not fix by re-seeding or splitting at the median** — that manufactures a boundary the audio does not contain. |
| **C31** | **`12_score_clips.py --no-ser` drops the SER channel entirely; it does not reuse a cached one.** The docstring said "reuse cached SER" and it cost a set of fixtures that silently lost their largest term (weight 0.35), moving STRESSED and FATIGUED to UNCERTAIN. Never produce fixtures with it. |
| **C32** | **Praat's `Get mean (points)` returns `nan` on an empty pitch tier**, and f-string interpolation turns that into the literal `nan + (0.3) * (self - nan)`, which Praat rejects as an unknown variable. It killed a whole cross-session run on one unvoiced clip. Probe the mean before building the formula, and treat the manipulation as **inapplicable** rather than as a failed prediction — an untested row must not be summed into an agreement rate. |
| **C33** | **The "driver" channel is bimodal in every session — the separation is letting a second voice through.** A single speaker's pitch varies continuously; the assigned driver channel instead splits into two clumps with a clean gap holding **36–68% of the whole f0 range** in 7 of 7 sessions with enough clips. Verstappen at Hungarian: `[101, 128, 144, 156 \| 198, 203, 204, 205, 208, 219]` — more than an octave, with a hole in the middle. f0 is an **independent** check (the clustering uses spectral centroid and never sees pitch), and it disagrees with the assignment. Consequence: the baseline median can land in the wrong mode, which is how that session produced a z of **-11.9**. Clips in the minority cluster now carry `flags.speaker_suspect` (13 of 68). **Flagged, not dropped** — choosing a mode would be assuming which one is the driver, and only a human ear can settle it. |
| **C34** | **The refusal gate was validated against the one input that could not break it.** `MIN_VOICED_FRACTION` was set to 0.05 against *white* noise, which scores exactly 0.0 — so any floor above zero passed, and the margin looked enormous. The realistic adversarial input is not white static, it is an open channel on a car: low-frequency **aperiodic** energy, which Praat's tracker locks onto often enough to score 0.05–0.12. Measured over the whole corpus (89 driver clips, each replaced by a Brownian-noise surrogate): at the old floor **21 of 89 were confidently labelled**. At 0.08, zero pass and **no real clip is lost** — the weakest real driver clip measures 0.0952. Same shape as C27, one level down: the gate was tested against the easy case. Adversarial rows live in `eval/perturbation.py`; add the hard version, not the convenient one. |
| **C35** | **`jitter`, `shimmer` and `hnr` were extracted from Part 2 and reached nothing for weeks.** They were in every features file, in `prosody_block`, visible in the payload — and absent from `AROUSAL_WEIGHTS`, so no scored output ever depended on them. Nothing failed, because a feature that is computed and unused looks exactly like a feature that is working. They now carry `fusion.STRAIN_WEIGHTS`. If you add a feature, add the assertion that something consumes it in the same commit. |
| — | Praat emits large **negative dB** for silent frames, not `inf`. Gate to 60 dB below peak. |
| — | **A duplicate fixture file is invisible on the API and visible in the demo.** `data/fixtures/` had accumulated 25 Finder-style `… 2.json` copies. `FixtureStore` keys on `clip_id` so the served API silently deduped them — but `sync-fixtures.mjs` copies the whole directory and `api.js` fetches every file the bundle index lists, so the **offline** path showed each of those calls twice. The path that exists to be trusted during a demo was the one that broke — the bundle indexed **93 clips for a 68-clip corpus**. `sync-fixtures.mjs` now excludes them from the index and says how many it skipped, `15_publish_fixtures.py` warns on any repeated `clip_id`, and CI fails on one. None of them deletes: those files are untracked and not a build step's to remove. |
| — | Pin **wavesurfer.js** to **v7** explicitly (already pinned in `frontend/package.json`; the v6 regions API differs a lot and agents mix them). |
| — | Whisper **hallucinates on static**. VAD-gate, `condition_on_previous_text=False`, threshold `no_speech_prob`, cap output length vs duration. |
| — | Production is **Vercel**, same-origin UI + API under `/api`. The old HF Space path is not active because HF now requires PRO for Docker/Gradio Spaces. The Dockerfile remains useful for Render, Fly, or HF PRO, but is unused by Vercel. |

---

## 8. Things we must never claim

| Don't say | Why |
|---|---|
| any accuracy percentage | **There are no hand labels yet.** The eval harness prints a refusal instead of a number, on purpose. |
| "94/104 accuracy" | That is the **known-answer** result: the instrument responds correctly to known inputs. It is not agreement with a human judgement and must never be presented as one. Say "94 of 104 known-answer predictions held". |
| that pause structure feeds the current output | `pause_ratio` reaches the fused output on **zero** of 8 clips — only 2 carry `pause_ratio_timeline` and the robust baseline needs 3. The weight exists; the term is inert. |
| "Stress **causes** slow laps" | Co-occurrence only. |
| "Statistically significant" | n=8 driver clips. Permutation test, state n. |
| "Cross-validated against two independent sources" | Dataset and OpenF1 share the F1 livetiming feed. Say **"verified alignment"**. |
| "Parallel inference" | Sequential on 2 vCPU. |
| "Official F1 data" | OpenF1 is an **unofficial** community API. |
| "33.6% word error rate" | It is **agreement with the dataset transcript**, which is itself Cohere machine output — two models can agree and both be wrong. Say "33.6% WER against the dataset transcripts". A real WER still needs a human reference. |
| "The transcripts you see are ours" | They are still the dataset's. Our Whisper decode runs as a *check* on them (`transcript.asr_agreement`), not as a replacement — swapping the displayed text would be claiming ours is better, and nothing measured says that. |
| "Our ASR does not hallucinate" | Zero degenerate outputs over 157 clips **under a detector we wrote**, which catches length-vs-duration and repeated n-grams. The worst clip decoded 6 reference words as 19 invented ones and the detector did not fire. Say "no degenerate output was detected", and say what the detector looks for. |

Attribution is a licence obligation: dataset **CC BY 4.0** (Michele Ciletti / Cohere Labs /
Formula 1 broadcasts); `audeering` SER is **CC-BY-NC-SA**, non-commercial.

---

## 9. Paste this into your agent

```
You are picking up a live hackathon project mid-build. Repo:
https://github.com/himanshufound/goodmaxgram  (PUBLIC; production confirmed live at 2dfeda1 on 2026-08-12)

Final submission deadline: Aug 15.

FIRST, ORIENT — before writing any code:
1. Read AGENTS.md at the repo root. It is the rules file and is short.
2. Read docs/HANDOVER.md in full. It is written for you.
3. Read PLAN.md, then docs/part0-findings.md.
4. Read docs/schema.md before touching anything that emits API payloads.
5. Read PRODUCT.md and DESIGN.md before touching any UI.
6. Run:  make setup && make verify && make test
   Expect "matched within 90s: 32/32", "median offset: +0.0s", "all valid",
   and "28 passed, 0 failed".
   Python must be 3.11 or 3.12 — NOT 3.14 (no torch wheels).
7. Run:  python scripts/06_fetch_audio.py     (audio is gitignored, ~5 MB)
8. Run:  make score && make eval

WHAT THIS PROJECT IS
An attention-routing dashboard over real F1 team radio: it surfaces the few
moments in a race where someone should have listened to how the driver
sounds. It is a TRIAGE TOOL, NOT AN EMOTION CLASSIFIER. Two axes (arousal x
valence) rather than one flat label, which is what lets it detect FATIGUE — a
state categorical emotion models have no class for. Z-scored against each
driver's OWN baseline. Joined to real lap telemetry from OpenF1.
Demo target: 2024 Hungarian GP, Lando Norris, session_key=9566.

WHAT ALREADY WORKS — DO NOT REBUILD ANY OF THIS
- Data join dataset<->OpenF1, verified at 0.0s across 32/32 clips
- OpenF1 context fully ingested and cached to data/context/
- Prosody via Praat/parselmouth (NOT librosa — see C18)
- Speaker separation, clip-level (08) AND segment-level (09, spectral centroid)
- Fusion layer + eval harness, 28/28 unit tests (backend/fusion.py)
- FastAPI backend over precomputed fixtures (backend/), served by Vercel under /api
- React dashboard, LIVE at https://goodmaxgram.vercel.app, auto-deploys from main
- Correlation engine (#8): tyre-age residuals, lead/lag, permutation test,
  pressure/confound alerts, and car-input cross-check metrics
- Replay Mode (#11): accelerated session transport, scrubber, speed controls,
  visible-arrival timeline, and pause-on-alert
- Design system committed in PRODUCT.md + DESIGN.md

YOUR TASK QUEUE, in order
1. If you are the human doing labels: read docs/labelling.md in full. Do not
   ask the coding agent to infer, draft, or generate labels. Run
   python scripts/06_fetch_audio.py, then python scripts/05_label_clips.py.
2. Threshold tuning (issue #7) once labels exist. Until then, do not quote an
   accuracy number; make eval refuses to print one on purpose.
3. ASR (Whisper) + VAD (issue #6 remainder). Transcripts today are the
   dataset's shipped Cohere text, not ours, and the UI says so. Whisper
   hallucinates on static: VAD-gate, condition_on_previous_text=False,
   threshold no_speech_prob, cap output length against duration.
4. Multi-race baseline pooling. This fixes the n=7 leave-one-out baseline
   weakness and doubles as the cross-event experiment, but it is a scope
   decision: ask before starting.
5. Decide D4: serve the demo audio in the app, or keep waveform peaks only.
   Current production remains peaks/transcript/fixtures, which keeps the
   licence surface smaller.
6. Demo video, deck, and pitch. These are human tasks, not agent work.

THE STANDING LIMITATION — read before quoting any number
Driver-attributable clips: 8. Our own minimum for a stable baseline: 8. Zero
margin, and leave-one-out means each clip is scored against n=7, below the
threshold. Every fixture correctly carries baseline_unstable: true. The
fallback is pooling multiple races (Norris appears 5x in the top-15 densest
driver-weekends) — that is a SCOPE DECISION, ask first.

RULES
- Never commit to main. Branch, PR, self-merge is fine at this pace.
- Push at least once an hour even if unfinished. wip: commits are fine.
- docs/schema.md is FROZEN at 1.0.0. Additive changes only. A breaking change
  needs a version bump plus a matching mock_response.json update in the same
  commit, and a "BREAKING: schema —" PR title.
- Run make test && make validate before any PR touching fusion or payloads.
- The repo is PUBLIC. No secrets in git. No raw audio in git.
- Cache every OpenF1 response. It is rate-limited (3 req/s, 30 req/min),
  unofficial, and must NEVER be called during the demo.
- Reuse parse_utc() from scripts/01_verify_join.py. Never build a naive
  datetime.
- Use issues/PRs as the live status report. Update PLAN.md only when you
  intentionally change scope; docs/HANDOVER.md is the current pickup point.

DO NOT DO THE HAND-LABELLING. See docs/labelling.md. Those labels are the
validation set; a model-generated label makes every accuracy number
downstream circular and undetectably fake. If asked, decline and explain.

TRAPS ALREADY PAID FOR — docs/HANDOVER.md section 7 has the full table
(C13-C26). The ones that will bite you fastest:
- Clip `id` embeds LOCAL time; message_timestamp is UTC (11h gap in a real
  row). Never parse the id for time. Dataset ships 7 fractional digits, which
  fromisoformat rejects.
- Audio is 48 kHz despite the dataset card saying 16 kHz. Resample.
- Do NOT add librosa. It fails to build here (numba/llvmlite) and Praat via
  parselmouth is a strict superset — it also does jitter/shimmer, which
  librosa cannot do at all.
- This Mac is Intel x86_64: torch caps at 2.2.2, forcing numpy<2 and
  transformers<5. Linux/Docker hosts do not share that local constraint, so
  requirements.txt and backend/requirements.txt may differ. Do not unify them
  casually.
- audeering SER needs its own RegressionHead/EmotionModel class. AutoModel
  loads only the encoder and SILENTLY returns ~-0.007 for every clip.
- audeering SER outputs [0,1] with 0.5 neutral, NOT signed [-1,1]. Breaks
  VALENCE ONLY, because arousal is z-scored and z-scores are shift-invariant
  while valence deliberately is not. Unmapped, every clip reads positive and
  FATIGUED becomes unreachable. Use fusion.ser_to_signed().
- Segment-level speaker separation uses SPECTRAL CENTROID, not HNR. Within-clip
  HNR spread is as large as the between-speaker gap.
- baseline_n must be the leave-one-out size (n-1), not the population size.
- Production is Vercel, not HF Space. Frontend and API deploy together from
  main; API paths live under /api. The Dockerfile is kept for non-Vercel hosts
  such as Render, Fly, or HF PRO.

NEVER CLAIM
- any accuracy percentage — there are NO hand labels yet, and make eval prints
  a refusal instead of a number on purpose
- that stress CAUSES slow laps (co-occurrence only, never the word "causes")
- "statistically significant" (n = 8 driver clips)
- "cross-validated against two independent sources" — the dataset and OpenF1
  share the F1 livetiming feed. Say "verified alignment".
- "parallel inference" (sequential on 2 vCPU)
- "official F1 data" (OpenF1 is unofficial)
- that we transcribe the audio — transcripts are the dataset's shipped Cohere
  text; our own ASR is issue #6 and is not built

Attribution is a licence obligation: dataset CC BY 4.0 (Michele Ciletti /
Cohere Labs / Formula 1 broadcasts); audeering SER is CC-BY-NC-SA,
non-commercial. It is in the UI footer and must stay there.

IF YOU TOUCH THE UI
Read PRODUCT.md and DESIGN.md first. Colour is protocol, never decoration —
one hue means one thing everywhere, and colour is never the only channel
(quadrant carries hue AND text AND position on the plane). Null renders as
"—", never 0. Never show a label without its confidence and flags. Verify
contrast rather than assuming it: FATIGUED shipped at 4.15:1 before it was
measured, and it is the one label this project exists to surface.

WORKING STYLE
Prefer honest, verifiable results over impressive-sounding ones. If an
analysis returns a null or weak result, report it plainly — a null result on
an independent channel is a real finding and is worth more than a quiet drop.
Distrust a result that looks too clean: C23's separation ratio of 2.47 looked
excellent and was circular. Validate against something the method did not
use. When you find a problem with the plan, write it into PLAN.md as a
numbered issue (we are at C26) and keep building — three of the most valuable
findings so far (C23, C24, C25) were defects in our OWN approach.
```

## 10. Quick command reference

```bash
make setup                                  # venv on Python 3.11 + deps
make verify                                 # survey + join + schema validation
make test                                   # fusion unit tests — 28 must pass
make score                                  # segments → SER → fusion → fixtures
make eval                                   # agreement + confusion + ablation
make serve                                  # local backend on :7860
make warm URL=https://goodmaxgram.vercel.app/api # served payload contract check
make mock                                   # regenerate + validate the mocks
python scripts/06_fetch_audio.py            # clip audio (gitignored, ~5 MB)
python scripts/05_label_clips.py            # blind labelling — HUMAN ONLY
python scripts/03_validate_schema.py X.json # check a payload against the schema
cd frontend && npm install && npm run dev   # frontend
```

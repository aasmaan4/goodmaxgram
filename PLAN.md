# PS1 — The Silent Co-Driver — BUILD PLAN

> Team of several + Claude Code. Lanes and issue ownership are in docs/TEAM.md.
> New here? Start with **docs/getting-started.md**, then this file.

**One-line thesis:** this is a signal-routing problem, not a prediction problem. Deliverable is an
attention-routing dashboard that surfaces the handful of moments in a race where someone should
have listened — not an emotion classifier claiming accuracy it cannot defend.

**Core differentiators (memorise, they drive every build decision):**

1. Arousal × Valence instead of a flat label → detects **fatigue**, which categorical SER models have no class for.
2. **Personal baselines** — z-scored against that driver's own session, not a global scale.
3. **Real telemetry + real radio timestamps** — 14.7k CC BY radio clips joined on UTC to OpenF1 laps,
   stints, weather, race control and car telemetry. Alignment **verified** at 0.0s across 32/32
   clips. (Not "independent corroboration" — both share the F1 livetiming feed. See findings §1.)
4. **Lead/lag analysis, properly controlled** — does elevated arousal precede lap degradation, after
   removing tyre age, safety cars, and weather?
5. **Interpretability** — linear fusion means exact per-feature attribution, not a softmax.
6. **Two-channel validation** — voice-derived arousal cross-checked against the driver's *physical
   inputs* (braking/throttle variance from telemetry the audio model never sees). Converging
   evidence, not a single fragile signal.

---

# TIMELINE — two deadlines, not one

**D1 resolved: ~12h to a progress submission, then until Aug 15 (~3 more days) for the final.**

This is a fundamentally better position than the single-24h-sprint the source guide assumes, and it
changes what we should build. Two rules follow from it:

1. **The 12h checkpoint is judged on *visible progress*, not completeness.** Optimise for a repo and
   two live URLs that read as serious work — not for five half-finished parts.
2. **The extra days should buy depth that raises the ceiling, not just slack.** See Phase D.

## Phase A — next 12h: ship a vertical slice

**Goal: one clip goes in, a real label comes out, both URLs are live.** One complete thin path beats
five partial ones. A judge glancing at the repo at hour 12 should see a working system, not scaffolding.

| Priority | Item | Issue |
|---|---|---|
| 1 | `data/mock_response.json` — unblocks the frontend lane entirely | [#4](../../issues/4) |
| 2 | Vercel API live under `/api`, serving validated fixtures | [#4](../../issues/4), [#9](../../issues/9) |
| 3 | Vercel frontend live, rendering one clip from the mock or API | [#10](../../issues/10) |
| 4 | SER bake-off decided (D3) | [#2](../../issues/2) |
| 5 | Inference core running locally on the 2024 Hungarian clips | [#6](../../issues/6) |
| 6 | Fusion v1 + quadrant labels on ~20 hand-labelled clips | [#5](../../issues/5), [#7](../../issues/7) |

**Phase A done when:** Vercel returns 200 for both the frontend and `/api`, the dashboard renders a
real fused result for at least one clip, and `README` status table says so. Everything after this is
depth.

> Do not attempt the correlation engine, Replay Mode, or car telemetry in Phase A. They are Phase B/C.

## Phase B — day 2: the differentiators

| Item | Issue |
|---|---|
| Full OpenF1 ingest (stints, weather, race_control, intervals, pit, position) | [#5](../../issues/5) |
| Correlation engine 5A — tyre-age residuals, lead/lag, permutation test | [#8](../../issues/8) |
| Confound control + `confounded` badges surfaced in the UI | [#8](../../issues/8), [#10](../../issues/10) |
| Contribution bars in the frontend | [#10](../../issues/10) |
| Eval harness: agreement, confusion matrix, 3-row ablation | [#7](../../issues/7) |

## Phase C — day 3: what makes it look like a product

| Item | Issue |
|---|---|
| **Replay Mode — now CORE, not stretch** | [#11](../../issues/11) |
| `car_data` cross-validation (voice vs braking/throttle variance) | [#8](../../issues/8) |
| Stress-vs-pressure disambiguation via `intervals` | [#8](../../issues/8) |
| Two-driver baseline proof (2023 Monaco, Sainz + Russell) | [#5](../../issues/5) |
| Hardening: all clips, junk handling, latency, error states | [#9](../../issues/9), [#10](../../issues/10) |

## Phase D — extra-time investments the 24h plan could never afford

These exist *only* because we have 3 days. Each directly attacks a question a judge will ask, and
each is the kind of thing almost no hackathon team ever has time for.

- [ ] **Scale the labelled set from ~30 to ~100 clips.** This is the highest-value use of extra time
      in the whole project. Our accuracy claim is currently limited by n=30. We have 6,144 clips
      indexed and labelling is ~1 min each, so ~100 clips is roughly 2 hours of focused work.
      "Agreement on 100 hand-labelled clips" is a categorically stronger claim than on 30, and it
      makes the confusion matrix and ablation table actually meaningful.
- [ ] **Second-race generalisation test.** Tune on 2024 Hungarian, then evaluate **unchanged** on
      2023 Monaco. Report both numbers. This is the direct answer to *"did you just overfit your
      weights to one race?"* — and being able to say "held up on a race we didn't tune on" is worth
      more than any single accuracy figure.
- [ ] **Per-driver baseline across multiple races.** Does a driver's baseline hold between events, or
      is it session-specific? Either answer is a genuine finding and strengthens differentiator #2.
- [ ] **Inter-rater check on labels.** Have a second person label 20 of the same clips blind, report
      agreement between labellers. If humans only agree 80% of the time, that is the real ceiling on
      any model — and stating that ceiling is a sophisticated, honest move that reframes the whole
      accuracy conversation in our favour.
- [ ] **Optional light fine-tune.** Only with 100+ labels and only if Phases A–C are complete. A
      small classification head on frozen SER embeddings. Report it as an experiment with honest
      numbers, not as the headline.

## Phase E — final half-day: submission

Non-negotiable, and it does **not** get compressed just because there is more total time.

- [ ] **Record the demo video.** Hard gate — mp4 exists or we are not finished.
- [ ] Three slides: architecture · ablation + generalisation · limitations + ethics
- [ ] Rehearse twice, out loud, with a timer
- [ ] Buffer. Everything above will overrun.

## Scoping guardrail

More time invites scope creep, which is the main risk of a 3-day window. The cut list (Part 12) still
applies, and **Phase D items are cut before Phases A–C items**, no matter how interesting they are.
A polished vertical slice with honest numbers beats a sprawling half-built system.

---

## PART 0 — Decisions before hour 0

Four decisions gate everything downstream. ~45 min total.

- [ ] **D1. Confirm actual time budget.** Guide assumes 24h. If ≥48h, Replay Mode (Part 8) moves
      from stretch goal to core scope.
- [ ] **D2. Audio source — RESOLVED.** Use `MikCil/f1-team-radio` on the HF Hub.
      14,681 clips · 149 GPs · 43 drivers · 2018-03-25 → 2025-12-07 · 2.57 GB parquet.
      Fields: `id`, `driver_id`, `racing_number`, `grand_prix`, `race_id`, `session_date`,
      `message_timestamp` (UTC), `audio` (mp3 @16kHz), `transcription`.
      License **CC BY 4.0** — attribution required: Michele Ciletti, Cohere Labs (transcription),
      Formula 1 broadcasts. This replaces the guide's yt-dlp scraping path entirely.

- [ ] **D2b. Context/telemetry source — RESOLVED.** Use **OpenF1** (`api.openf1.org/v1`).
      Free, **no API key, no signup**. 18 endpoints. JSON or CSV. Historical **2023 onwards**,
      plus real-time at ~3s latency. Unofficial (not F1-affiliated).
      **Rate limits: 3 req/s, 30 req/min** on the free tier.
      Verified field shapes:
      - `team_radio` → `meeting_key`, `session_key`, `driver_number`, `date` (UTC),
        `recording_url` (FOM-hosted mp3). **This is the dataset's upstream source** — use it to
        cross-validate the dataset's timestamps, and as the live path for anything post-dataset.
      - `laps` → `date_start` (UTC), `lap_number`, `lap_duration`, `duration_sector_1/2/3`,
        `i1_speed`, `i2_speed`, `st_speed`, `is_pit_out_lap`, `segments_sector_1/2/3`
      - plus `car_data` (throttle, brake, drs, n_gear, rpm, speed @~3.7 Hz) · `stints`
        (compound, tyre_age_at_start, lap_start/lap_end) · `race_control` (flag, category, message,
        scope, lap_number) · `weather` (track/air temp, humidity, rainfall, wind) · `pit`
        (pit_duration) · `intervals` (gap_to_leader, interval) · `position` · `drivers`
        (name_acronym, team_name, headshot_url, country_code) · `sessions`/`meetings` (circuit,
        session_name, gmt_offset, year)

      **Why this matters more than it looks:** the source guide's correlation engine has exactly one
      dependent variable (lap time) and zero covariates, which is why its r is fragile. OpenF1 turns
      that into a properly controlled analysis — tyre age, track status, weather, and race pressure
      all become controls — and `car_data` gives an **independent physical stress proxy** (braking
      and throttle variance) to cross-check the voice signal against. See Part 5.

      → **HARD CONSTRAINT: the chosen race must be 2023 or later**, or OpenF1 has no telemetry for it.
      Narrows the dataset's 2018–2025 span to 2023–2025. Note it in Part 2.

- [ ] **D2c. Verification spike — 30 min, highest-value pre-build check.**
      Pick one 2023+ race. For one driver:
      (a) pull dataset clips and OpenF1 `team_radio` for the same session — do the UTC timestamps
      agree? (b) join clip timestamps to OpenF1 `laps.date_start` — does lap assignment look sane
      (messages cluster around pit windows and incidents, not uniformly)?
      If both pass, Issue A1 (the guide's biggest risk) is dead and you can claim real alignment.
- [ ] **D3. SER model choice.** Test `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim`
      before committing to `superb/hubert-large-superb-er`. The audeering model is trained on
      MSP-Podcast (spontaneous, not acted) and regresses arousal/valence/dominance directly — if
      it works on race radio the whole thesis strengthens. License CC-BY-NC-SA (non-commercial:
      fine for a hackathon, must credit, must not claim commercial use).
      **Decision: keep both.** Two SER views is a fusion input, not redundancy, and it strengthens
      the "not one ready-made tool" argument.
- [ ] **D4. Audio redistribution stance.** Dataset is CC BY 4.0, so redistributing clips is
      permitted with attribution — this is materially safer than scraped YouTube audio.
      Still decide: does the deployed app serve audio, or only waveform peaks + transcripts +
      results? **Recommend: serve audio for the ~30 demo clips with attribution in the UI footer.**
      CC BY covers it and playback makes the fatigue demo far more visceral.

**Part 0 done when:** timestamp join verified on one race, SER model shortlist tested on 3 clips,
D1/D4 answered in writing at the bottom of this file.

---

## PART 1 — Skeleton and contract · first 90 min

Order matters. Do not reorder.

- [ ] Monorepo created: `backend/`, `frontend/`, `data/`, `eval/`, `notebooks/`, `docs/`.
      Public GitHub repo, README stub from minute one.
- [ ] **Deployment target resolved.** Production is Vercel, same-origin frontend + API under `/api`.
- [ ] **FREEZE THE RESPONSE SCHEMA.** Highest-leverage act of the entire build. Fields:

  **identity** — `clip_id`, `driver_id`, `racing_number`, `grand_prix`, `race_id`,
  `session_date`, `message_timestamp_utc`, `duration_s`, `lap_number`, `lap_assignment_confidence`

  **transcript** — `text`, `segments[]` (`start`, `end`, `text`, `no_speech_prob`),
  `source_model`, `dataset_transcription` (the Cohere text, for cross-check),
  `asr_agreement` (similarity between the two)

  **prosody** — for each of `f0_mean`, `f0_std`, `articulation_rate`, `pause_ratio`,
  `rms_mean`, `jitter`, `shimmer`: both `raw` and `z` (z-scored vs that driver's baseline)

  **ser** — `model_name`, `class_probs{}`, plus `arousal`/`valence`/`dominance` when using audeering.
  Repeated per SER model in a list.

  **text_sentiment** — `score`, `model_name`

  **fusion** — `arousal`, `valence`, `label` (CALM/STRESSED/FATIGUED/ENERGISED), `confidence`,
  **`contributions[]`** (`feature`, `weight`, `z`, `signed_contribution`) ← the interpretability payload

  **context** (all from OpenF1, all cached — this block is what makes the correlation defensible) —
  `lap_duration`, `lap_delta`, `sector_durations[]`, `is_pit_out_lap`, `pit_duration`,
  `compound`, `tyre_age`, `stint_number`, `track_status` / `active_flag`,
  `race_control_messages_nearby[]`, `track_temp`, `air_temp`, `rainfall`,
  `gap_ahead`, `gap_behind`, `position`, `under_pressure` (derived: gap < 1.0s),
  `brake_variance`, `throttle_variance` (derived from `car_data` over the lap)

  **flags** — `whisper_hallucination_suspected`, `low_snr`, `baseline_unstable`,
  `insufficient_speech`, `confounded` (SC/VSC/rain/pit on this lap)

  **meta** — `schema_version`, `model_versions{}`, `weights_hash`, `data_sources{}`

- [ ] `data/mock_response.json` committed, schema-valid, realistic values. Frontend builds against
      this from hour 1 and never waits on the backend.
- [ ] Vercel project connected to repo, frontend live, `/api/health` and `/api/version` return 200.
- [ ] `VITE_API_BASE=/api` wired for Production and Preview.

**Part 1 done when:** Vercel frontend + `/api` work, schema is frozen in `docs/schema.md`, mock JSON committed.

---

## PART 2 — Data curation · 1.5–2h · mostly human work

The dataset removes the scraping work. What remains is judgement, and it cannot be delegated.

- [ ] Pick target race + 2 drivers. Criteria: **2023 or later** (OpenF1 coverage floor) · a long
      green-flag stint (the fatigue signal needs uninterrupted running) · high radio volume for both
      drivers · a recognisable name on screen. Two drivers is mandatory — it powers the
      personal-baseline proof shot (Part 10).
      Find `session_key` / `meeting_key` via OpenF1 `sessions` + `meetings` first; every other
      endpoint keys off them.
- [ ] Pull only the audio rows you need. **Do not download 2.57 GB.** Stream or filter the parquet by
      `race_id` + `driver_id`. Cache the filtered subset to `data/clips/`.
- [ ] **OpenF1 ingest script — write once, run once, cache everything to `data/context/`.**
      Endpoints to pull for the chosen `session_key` and both `driver_number`s:
      `laps` · `stints` · `pit` · `race_control` · `weather` · `intervals` · `position` ·
      `drivers` · `sessions` · `meetings` · `team_radio` (for timestamp cross-validation) ·
      `car_data` (large — see below).
      **Respect 3 req/s / 30 req/min.** Sleep between calls, chunk `car_data` by time window, make
      the script resumable, and write raw JSON to disk before any parsing.
      `car_data` at ~3.7 Hz over a 2-hour race per driver is tens of MB — fetch in lap-sized windows,
      aggregate to per-lap `brake_variance` / `throttle_variance` immediately, and keep only the
      aggregates in git. **Never call OpenF1 live during the demo.**
- [ ] Timestamp join implemented: each clip → lap number, via `message_timestamp` falling inside
      `[laps.date_start, next laps.date_start)`. Rule for messages spanning a lap boundary:
      **assign to the lap containing the message start.** Emit `lap_assignment_confidence` (low when
      the message starts within 2s of a boundary, or where `laps` has gaps).
      Watch `gmt_offset` from `sessions` — confirm you are comparing UTC to UTC, not local time.
- [ ] Cross-validate: dataset `message_timestamp` vs OpenF1 `team_radio.date` for the same session.
      Agreement is a slide. Disagreement is a bug you need to know about now, not at hour 20.
- [ ] *(optional, 20 min)* `fastf1` for the same race as a second opinion on lap timing.
      One sentence on the limitations slide — "lap alignment cross-checked against two independent
      timing sources" — is cheap credibility. Cut it if time is tight; OpenF1 alone is sufficient.
- [ ] Curate ~30 clips (not 20 — you will discard some). Target mix:
      6 clearly calm · 6 clearly stressed/angry · 6 end-of-stint flat/depleted ·
      6 genuinely ambiguous · 6 junk (static, crosstalk, sub-second, silence).
      Junk clips are for robustness testing, not for the accuracy number.
- [ ] **Hand-label them yourself, before running any model.** Two values per clip: quadrant label,
      and your own 1–5 confidence in that label. One sitting. Blind to model output.
      Contaminate this set and the number you quote judges is worthless.
- [ ] Attribution text drafted for README + UI footer (Ciletti / Cohere Labs / F1 broadcasts).

**Part 2 done when:** `data/` holds 30 curated clips, both drivers' laps CSVs, a labels CSV, and
every clip has a lap number attached.

**Human-only:** race/driver choice, clip selection by ear, hand-labelling, attribution wording.

---

## PART 3 — Inference core · 3–4h

Build and validate locally. Deploy later. Every component independently testable on the 30 clips.

- [ ] **VAD first.** Silero VAD, not RMS thresholding. Engine noise raises the noise floor and
      destroys naive silence detection. Pause ratio and voiced-duration both come from VAD.
- [ ] **ASR — Whisper.** Guard hallucination explicitly:
      VAD-gate the input, `condition_on_previous_text=False`, drop segments above a
      `no_speech_prob` threshold, hard-cap output length against audio duration.
      Set `whisper_hallucination_suspected` when tripped.
      → Run Whisper even though the dataset ships transcriptions: keeps the "three HF models"
      story true, and the Whisper-vs-Cohere agreement becomes a free confidence signal.
      If CPU latency becomes the binding constraint, switch to `distil-small.en` or
      `faster-whisper` (CTranslate2) — but then use **segment-level** timestamps, not word-level.
- [ ] **Prosody.** `librosa` for f0 (`yin`, not `pyin` — `pyin` is slow), RMS, spectral stats.
      **`librosa` cannot compute jitter/shimmer** — the source guide is wrong on this.
      Use `praat-parselmouth` for jitter and shimmer. It is the correct tool and reads as credible DSP.
- [ ] **Rate: two separate numbers.** `articulation_rate` = words per second of *voiced* time;
      `pause_ratio` = silence / total. Collapsing them into one "speech rate" destroys the fatigue
      signal, which is precisely slow-AND-gappy.
- [ ] **SER.** Both models from D3. Log raw logits, not just argmax.
- [ ] **Text sentiment.** Lowest-value component — race radio is short, profane, jargon-dense and
      ASR-corrupted, so a Twitter-sentiment model reads nearly everything as negative.
      Build it, weight it low, first on the cut list.
- [ ] Batch runner: one command produces schema-valid JSON for all 30 clips, cached to
      `data/results/`. Idempotent, resumable.

**Part 3 done when:** 30/30 clips produce schema-valid JSON locally, junk clips included, no crashes.

---

## PART 4 — Fusion + eval harness · 3h · THIS IS THE PROJECT

The source guide's fusion pseudocode has four real defects. Fix all four.

- [ ] **Fix 1 — separate baseline per axis.** The guide reuses one `baseline.mean/std` object for
      both arousal and valence. Wrong. Two independent baselines.
- [ ] **Fix 2 — do not z-score valence the way you z-score arousal.** Z-scoring arousal against the
      driver's own session is the good idea ("activated relative to their normal"). Z-scoring
      valence destroys its semantics: `z=0` becomes "typical for this driver", not "neutral", so
      the quadrant labels stop meaning anything. Keep valence on a near-absolute scale with at most
      a mild personal offset. **Being able to explain this distinction out loud is 20 seconds that
      wins a technical judge.**
- [ ] **Fix 3 — robust, leave-one-out baseline.** The guide's first-5-clips mean/std is unstable at
      n=5 and poisoned if early radio is hot. Use median + MAD over all of that driver's clips,
      excluding top/bottom decile, and **exclude the clip being scored** — otherwise a clip helps
      set the baseline it is measured against, which is circular and a sharp judge will catch it.
      Expose `baseline_unstable` when n < 8.
- [ ] **Fix 4 — confidence formula.** The guide's expression references an undefined variable and
      means nothing. Replace with: agreement between the three normalised signals (SER, prosody,
      text), scaled by SER max prob, penalised by low SNR and by `asr_agreement`. Simple,
      explainable, honest.
- [ ] **Contributions come free.** Fusion is linear, so each feature's contribution is exactly
      `weight × z`. That is an *exact* attribution, not an approximation like SHAP. Return it in
      the payload — it becomes the UI's "why" panel and your best answer to "why should I trust it".
- [ ] Quadrant thresholds tuned on the labelled set. Add a **fifth outcome: UNCERTAIN**, for low
      confidence or insufficient speech. A system that declines to label junk reads as mature.
- [ ] **`eval/` harness** producing three artefacts:
      (a) quadrant agreement X/30 vs your hand labels,
      (b) confusion matrix,
      (c) **ablation table: SER-only → +prosody → +personal baseline.**
      The ablation table is direct evidence for the *research* and *iteration* criteria and costs
      ~30 minutes. Most teams submit nothing here.
- [ ] Weights hand-tuned on the 30-clip set. Honest framing rehearsed: "hand-tuned on a small
      validation set; with real labelled data we'd fit them."

**Part 4 done when:** `eval/` prints agreement + confusion matrix + 3-row ablation table, and the
fusion output includes exact per-feature contributions.

---

## PART 5 — Correlation engine · 2.5h · rewrite the guide's statistics, then exploit OpenF1

The guide specifies rolling 5-lap Pearson correlation with lap time as the only variable and no
covariates. **That will not compute** — real radio density is 10–30 messages per driver per race
across 50+ laps, so a 5-lap window rarely holds 5 clips. You get NaN or n=2 noise. And with no
covariates, any r you do get is confounded by tyres, fuel, weather, and safety cars.

**5A — fix the baseline analysis**

- [ ] `lap_delta` = lap time − rolling 5-lap median, **excluding** in-laps, out-laps
      (`is_pit_out_lap`), laps with a `pit_duration`, and any lap where `race_control` shows
      non-green status (SC / VSC / red / yellow in-sector). Skip this and your correlation is
      measuring safety cars — an F1-literate judge spots it instantly. This also closes bug B7.
- [ ] **Better than a rolling median: model `lap_delta` within stint against `tyre_age`.**
      `stints` gives `compound` + `tyre_age_at_start`, so you can regress out tyre degradation
      properly instead of approximating it with a moving window. Residual = the anomaly you actually
      care about. This is a straight upgrade over the guide.
- [ ] **Lead/lag scatter** replaces rolling correlation: arousal at lap N vs `lap_delta` residual at
      N+k for k ∈ −3…+3. Plot every point. Report r **and n** per offset.
- [ ] **Permutation test instead of raw Pearson significance.** Shuffle arousal against laps ~10k
      times, report where the observed r falls. At n≈15 this is the statistically correct move and
      sounds more rigorous than a bare r.
      Target sentence: *"r = 0.61 at +2 laps, permutation p = 0.09, n = 15 — suggestive, not
      significant."* That sentence wins trust. "Statistically significant" loses it.

**5B — the OpenF1 upgrades. This is where you leave every other team behind.**

- [ ] **Confound control, stated explicitly.** For every alert, check and report: was it raining
      (`weather.rainfall`, `track_temperature`)? Was the driver on old tyres (`tyre_age`)? Was there
      a flag (`race_control`)? Set the `confounded` flag and **show it in the UI**. A system that
      says "this lap was slow, but it was also lap 3 of a wet stint" is dramatically more credible
      than one that silently attributes it to stress.
- [ ] **Stress vs pressure disambiguation — sharpens your #1 differentiator.**
      `intervals` gives `gap_to_leader` and `interval`. Derive `under_pressure` = gap < 1.0s.
      Now you can separate *"aroused because someone is attacking them"* from *"aroused because
      they're coming apart."* Both are high arousal; only one is a welfare signal. No categorical
      SER model can make this distinction, and neither can any team using lap time alone.
- [ ] **Independent physical cross-check — the strongest validity argument you have.**
      `car_data` gives throttle, brake, DRS, gear, rpm, speed at 3.75 Hz (measured).
      **Use the count-based metrics: `throttle_reversals` and `brake_applications`.**
      ⚠️ Measured on the real ingest: std-based `brake_variance`/`throttle_variance` have a
      coefficient of variation of only 1.7% / 1.3%, because the std of a 0–100 duty-cycle signal
      over a lap is dominated by circuit layout (identical every lap), not driver state. The
      count-based metrics vary ~5× more (CV 8.0% / 7.0%). Full table in docs/schema.md.
      Even so, 8% CV is modest — **if the cross-check returns near zero, report it.** A null result
      on an independent channel is an honest finding and beats quietly dropping the analysis.
      Then test: does voice-derived arousal track **driver input smoothness**, not just lap time?
      If it does, you have converging evidence from two fully independent channels — voice and
      hands. That is a genuine research finding, not a dashboard readout, and it is the answer to
      *"how do you know your emotion signal is real?"* that no accuracy number can give.
- [ ] **External validation from `race_control`.** If your detector flags elevated arousal at the
      exact lap where race control logged an incident, penalty, or yellow flag, that is **external
      validity for free** — a real-world event independently corroborating your signal. Find these
      cases in your chosen race and put one on a slide. Distinguish clearly from 5B's confound
      handling: an incident *corroborates* an arousal spike; rain *confounds* a lap-time spike.
- [ ] Alert rules over the fused series, each carrying its evidence fields plus context so the UI can
      explain itself: sustained low arousal across consecutive messages (fatigue) · arousal spike +
      positive `lap_delta` residual · elevated pause ratio (cognitive load) · arousal spike **without**
      `under_pressure` (the interesting case — not explained by a battle).
- [ ] Never use the word "causes". Co-occurrence only, always with n.

**Part 5 done when:** lead/lag table with per-offset r and n · permutation p-values · tyre-age-adjusted
residuals · ≥2 alerts with confound flags populated · one voice-vs-driver-input comparison plotted ·
one `race_control` corroboration case identified.

---

## PART 6 — Backend + deploy · 2h build, plus slow iteration

- [ ] FastAPI. **Models loaded once at module scope**, never per-request.
- [ ] Endpoints: `/health` · `/version` · `/clips` (fixture list) · `/clips/{id}` (precomputed
      result) · `/session/{driver}` (laps + correlation payload) · `/analyze` (live upload).
- [ ] **Ship precomputed fixtures.** All 30 clip results baked in as JSON. Every demo path reads
      fixtures → instant, zero risk. Live `/analyze` exists and gets demoed exactly once, never
      load-bearing. **This is the single biggest de-risking move in the build.**
- [ ] Optional Dockerfile specifics for non-Vercel hosts:
      port **7860** · `ENV HF_HOME=/app/.cache` set **before** the model-prefetch `RUN` ·
      CPU-only torch wheel index to cut image size and build time · non-root uid 1000 ·
      CORS allowlist for the exact Vercel domain.
- [ ] Served payload contract check works with `make warm URL=https://goodmaxgram.vercel.app/api`.

**Part 6 done when:** deployed Vercel `/api` returns full payloads for all fixtures, and `/analyze`
returns a clear unavailable response until live ASR/VAD lands.

---

## PART 7 — Frontend · 4–5h

Single screen, done well. Built against `mock_response.json` from hour 1.

- [ ] Layout: waveform (top-left) · transcript (below it) · driver state + confidence (top-right) ·
      **A×V scatter** (right, with session history trail) · lap chart with stress overlay (full
      width) · alert cards (bottom).
- [ ] **Pin the wavesurfer.js major version explicitly** in the build prompt. The v7 regions API
      differs substantially from v6 and an agent will happily mix them. Choose v7, state it.
- [ ] **Contribution bars panel** — the piece the source guide omits. Signed horizontal bars showing
      which prosodic feature drove the call. This is differentiator #5 made visible, and it is
      mathematically exact because the fusion is linear.
- [ ] A×V scatter: quadrants labelled, current point highlighted, history trail, colours consistent
      with waveform regions and alert cards.
- [ ] Design rules: `#0a0a0a` background, single `#e10600` accent, greys between. JetBrains Mono for
      all numbers, Inter for prose. Colour = state, identically everywhere:
      calm blue · stressed red · fatigued amber · energised green · uncertain grey.
- [ ] Pipeline progress stepper during live inference ("Transcribing… → Analysing tone… →
      Correlating…"). Silence reads as broken.
- [ ] **Empty, loading, and error states — all three.** Judges will click something you didn't plan for.
- [ ] Confidence rendered as a band or ring, never a bare decimal.
- [ ] **Free polish from OpenF1 `drivers`:** `headshot_url`, `team_name`, `name_acronym`,
      `country_code` in the header. Real driver photo + team colour turns this from a demo into a
      product for ~15 minutes of work. Use `sessions`/`meetings` for the header line
      ("VER · Singapore GP 2023 · Race · Lap 47").
- [ ] **Context strip** under the lap chart: compound + tyre age, track/air temp, rainfall flag,
      active flag status, gap ahead/behind. Sourced from the `context` schema block. This is what
      makes the tool look like telemetry software rather than an ML demo.
- [ ] **Confound badges on alert cards.** When `confounded` is set, the card says so inline
      ("⚠ lap 3 of a wet stint — lap delta not attributable"). Judges trust a system that
      volunteers its own caveats far more than one that hides them.
- [ ] Dataset + API attribution in the footer: dataset CC BY 4.0 (Michele Ciletti / Cohere Labs /
      Formula 1 broadcasts), lap and telemetry data via OpenF1 (unofficial, not F1-affiliated).

**Part 7 done when:** one fixture click renders every panel correctly, and all three degenerate
states are reachable without a crash.

---

## PART 8 — Replay Mode · 2h · highest wow-per-hour in the plan

Not in the source guide. This is the upgrade that makes yours look like a tool and everyone else's
look like a notebook.

- [ ] Session timeline scrubber: play the race in accelerated time. Radio messages arrive at their
      real timestamps, the dashboard updates, the lap chart fills in, alerts pop as they would have
      fired live.
- [ ] All data is precomputed, so this is pure frontend state over a timeline — **no extra inference,
      no latency risk.**
- [ ] Pause-on-alert, so the demo can stop exactly on the fatigue moment.
- [ ] **OpenF1 makes this much richer than a radio timeline.** Everything is on the same UTC clock,
      so the replay can show position, gap ahead/behind, tyre age, and flag status changing alongside
      the voice state. Race control messages scroll in as they were issued. The driver's state is
      now embedded in a live race context, not floating on its own.
- [ ] **Stretch (only if the hackathon overlaps a real session):** OpenF1 is real-time at ~3s
      latency, and `team_radio` exposes `recording_url` live. Point the same pipeline at a live
      `session_key` and the "future work: live streaming radio" line becomes a working demo instead
      of a promise. Treat as a bonus — never let it onto the critical path, and note the audio at
      `recording_url` is FOM-hosted, **not** covered by the dataset's CC BY licence (see D5).

**Part 8 done when:** a full race replays in under 60s, pauses on the fatigue alert, and shows tyre
age + gaps + flags advancing in step with the voice state.

---

## PART 9 — Hardening · 2h

- [ ] All 30 clips through the **deployed** endpoint. 30/30 or fix it.
- [ ] Junk clips degrade gracefully → `UNCERTAIN` + "insufficient signal", never a crash and never a
      confident label.
- [ ] Latency measured and stated honestly. On 2 vCPU, Whisper + HuBERT is ~10–25s for a 12s clip
      and is **effectively sequential** — torch already saturates both cores.
      **Do not put "parallel inference" on the architecture slide if it isn't.** Getting caught on
      that is expensive.
- [ ] Local fallback: the whole stack runs on your laptop if venue wifi dies.
- [ ] Served payload contract checked with `make warm URL=https://goodmaxgram.vercel.app/api`.

**Part 9 done when:** 30/30 on deployed, junk handled, latency number written on the slide.

---

## PART 10 — Demo, deck, pitch · 3h · DO NOT COMPRESS

- [ ] **Record the demo video before polishing anything.** Hard gate. mp4 exists or you are not
      finished, regardless of how good the app looks.
- [ ] Demo a **fatigue** case, not an angry one. Everyone demos angry. Fatigue is where your system
      does something theirs structurally cannot.
- [ ] **Play the clip audio out loud during the pitch.** Judges hear the flat, depleted voice, then
      see FATIGUED with contribution bars showing low rate + low RMS + high pause ratio. Visceral.
      Free. Nobody else will do it. CC BY 4.0 covers the playback with attribution.
- [ ] **Two-driver proof shot:** same acoustic profile, two drivers, two different labels — because
      their baselines differ. One slide that *proves* differentiator #2 instead of asserting it.
- [ ] Slides, three only: architecture · ablation table · limitations + ethics.
- [ ] **Ethics slide** (cheap, and almost nobody has one): emotion inference on identifiable
      employees · consent · decision-support not performance-management · explicitly not for
      disciplinary use.
- [ ] 90s pitch structure: 15s problem · 45s demo (fatigue, then correlation) · 20s architecture
      ("these three are off-the-shelf; this fusion layer is ours") · 10s limits.
- [ ] **Rehearse twice, out loud, with a timer.** Almost nobody does, and it is immediately obvious
      who did.

---

## PART 11 — Issues, ranked by damage

### A. Project-killers

| # | Issue | Mitigation | Status |
|---|---|---|---|
| A1 | Clip→lap alignment fabricated | **RESOLVED** — dataset's real UTC `message_timestamp` joins to OpenF1 `laps.date_start`, same timebase, cross-validated against OpenF1 `team_radio.date`. Verify in D2c spike. | mitigated |
| A2 | Whisper hallucinates text on static/silence — looks like fraud on stage | VAD gate + `no_speech_prob` threshold + length cap + `whisper_hallucination_suspected` flag surfaced in UI | Part 3 |
| A3 | Correlation statistics don't compute at n≈15, and are confounded by tyres/weather/SC | Lead/lag scatter + permutation test + tyre-age residuals + OpenF1 confound controls; report n everywhere; never say "significant" | Part 5 |
| A4 | Wifi dies / deploy unavailable mid-pitch | Precomputed fixtures + contract check + recorded video + local fallback | Parts 6, 9 |

### B. Correctness bugs already in the source guide

| # | Bug |
|---|---|
| B1 | Shared baseline object used for both axes |
| B2 | Z-scoring valence destroys its semantics (z=0 ≠ neutral) |
| B3 | `confidence` formula references an undefined variable; means nothing |
| B4 | n=5 baseline unstable, and includes the clip being scored → circular |
| B5 | "librosa → jitter/shimmer" — librosa does not do this; needs parselmouth |
| B6 | "Parallel inference" is sequential in practice on 2 vCPU |
| B7 | `lap_delta` has no SC/VSC/pit-lap exclusion → correlation measures safety cars |
| B8 | Rolling 5-lap Pearson is not computable at real radio density |
| B9 | Only one variable (lap time) and zero covariates → any r found is confounded. Fixed in 5B. |

### C. Practical friction

- **C1.** Vercel is the production path. Docker remains optional for Render, Fly, or HF PRO; validate
  the Dockerfile locally before using one of those hosts.
- **C2.** wavesurfer v6-vs-v7 API drift; pin the version in every prompt.
- **C3.** Text sentiment near-useless on race radio; low weight, first to cut.
- **C4.** Dataset transcriptions are ASR-generated (Cohere), not gold. Cross-check, don't trust blindly.
- **C5.** 2.57 GB dataset — stream/filter, never bulk-download.
- **C6.** Dataset has no lap numbers; the join is still your code (but now on real timestamps).
- **C7.** Dataset has no emotion labels; hand-labelling remains mandatory.
- **C8.** Clip durations range 0.05–256s. Enforce a duration floor (~2s) and cap (~30s) or prosody
  features become garbage at both ends.
- **C9. OpenF1 rate limits: 3 req/s, 30 req/min.** A naive ingest loop will get throttled and the
  agent may not notice, silently producing partial data. Sleep between calls, make the script
  resumable, log every response code, and assert row counts after ingest.
- **C10. `car_data` volume.** ~3.7 Hz per driver over a race. Fetch in lap-sized windows, aggregate
  to per-lap variance immediately, commit only aggregates. Do not try to hold it all in memory.
- **C11. OpenF1 covers 2023+ only.** Hard constraint on race choice (Part 2). The dataset's 2018–2022
  clips are unusable for the correlation half of the project.
- **C12. OpenF1 is unofficial and can go down or change.** Cache every response to disk on first
  fetch. Never call it live during the demo. Fixtures only.
- **C13. Timezone traps.** Dataset `message_timestamp`, OpenF1 `date`/`date_start` are UTC;
  `sessions.gmt_offset` exists precisely because local time differs. Assert UTC-vs-UTC in the join
  and write a test on one known clip.
  **Confirmed live:** the dataset `id` embeds **local** time while `message_timestamp` is UTC — row 0
  has id `...20180325_161424` (16:14 Melbourne) against timestamp `05:14:31Z`, an 11-hour gap.
  Never parse the id for time. Also: the dataset ships **7 fractional digits**, which
  `datetime.fromisoformat` rejects on some versions — truncate to 6.
- **C14. Compilation clips.** 182 clips (3.0% of 2023+) exceed 400 transcript chars and are
  **multi-message compilations with more than one speaker** — verified, e.g. a 2023 Singapore
  `ALEALB01` clip containing driver, engineer and post-race debrief in one file. Clip durations run
  0.05s–256s. This breaks the core "one clip = one driver, one state, one lap" assumption and would
  corrupt both SER output and the personal baseline.
  **Handling: exclude by length/duration threshold; do not attempt diarisation.** Apply a duration
  floor (~2s) as well. 3% is a cheap loss.
- **C21. `superb/hubert-large-superb-er` cannot load locally.** It ships only
  `pytorch_model.bin`, and transformers >= 4.56 refuses `.bin` checkpoints unless torch >= 2.6 —
  we are capped at 2.2.2 by C19. Use a newer Linux/Docker stack if you revisit it. Prefer
  safetensors checkpoints for any second SER model.
- **C22. `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` needs its own head class.**
  `AutoModel` loads only the wav2vec2 encoder, so you silently average hidden states and every
  clip returns roughly the same tiny value (measured: ~-0.007 for all clips). Declare the
  `RegressionHead` + `EmotionModel` classes explicitly as in the model card. After the fix the
  outputs are sane and discriminating (arousal 0.40-0.78, valence 0.43-0.64 across 6 clips).
- **C25. audeering SER outputs `[0,1]`, not signed `[-1,1]` — and this breaks VALENCE ONLY.**
  The model emits arousal / valence / dominance in `[0,1]` with **0.5 as neutral**. Measured on
  this session: valence spans 0.367–0.760, arousal 0.306–0.762, nothing ever negative.
  The subtle part is *why only valence breaks*. Arousal is z-scored, and a z-score is invariant to
  a linear shift, so the raw scale washes out harmlessly there. Valence is deliberately **not**
  z-scored (Fix 2) — so an unmapped valence gets compared against a threshold of 0 while sitting on
  a scale whose floor is 0. Every clip then reads positive, and **FATIGUED and STRESSED, which both
  require negative valence, become unreachable outcomes.** The first run of
  `scripts/12_score_clips.py` did exactly this: 8 of 8 clips positive, zero FATIGUED, on a session
  that plainly contains complaints. Fixed by `fusion.ser_to_signed()`; map before any comparison
  against zero, and map the baseline and the per-clip value consistently.
- **C26. `baseline_n` must be the LEAVE-ONE-OUT size, not the population size.** With 8 driver
  clips and leave-one-out scoring, each clip is measured against 7 — below the 8-clip minimum. The
  scorer originally passed the full population size, so `baseline_unstable` came back **false for
  all 8 clips** while every one of them was in fact scored against an under-strength baseline. The
  flag was reassuring us about precisely the thing it exists to warn about. Pass `n - 1`.
- **C16. TEAM RADIO CONTAINS THE ENGINEER, NOT JUST THE DRIVER — project-threatening, mitigated.**
  Most clips are the race engineer; some contain both voices. Unseparated SER measures the wrong
  person and poisons the personal baseline. Detectable because the channels differ physically:
  driver = helmet mic over a lossy car radio link with engine noise (**low HNR**), engineer =
  clean pit-wall headset (**high HNR**). Measured: HNR is bimodal, 2-means centres 4.28/7.74,
  separation ratio 1.51, and transcripts confirm the split.
  **We nearly demoed the engineer** — the originally chosen clip (lap 59, "Turn four, turn
  eleven") has the highest HNR in the session at 10.64.
  Implemented in `scripts/08_speaker_channel.py` (acoustic + text cues → driver/engineer/mixed).
  **Consequence: only 5 of 32 clips are driver speech, 4 with a lap number.** Honest driver-only
  n is ~4, not 22, and the baseline needs 8.
  **Fix: (a) segment-level separation inside clips to recover driver speech from `mixed` and
  `engineer` clips — that is where the lost signal is; (b) pool multiple races for the baseline,
  which doubles as the Phase D cross-event baseline experiment.** Disclosed fallback: score the
  exchange rather than the driver.
  **Status: (a) is implemented in `scripts/09_segment_speakers.py` and moved driver-attributable
  clips from 5 to 8 — see C23. That meets the baseline minimum of 8 exactly, with no margin, so
  (b) is still needed.**
- **C23. Segment-level separation must NOT use HNR — use spectral centroid.** HNR is the right
  discriminator at clip level (C16) and collapses at segment level. Measured within-clip HNR
  spread is a median of **3.76 dB** against a between-cluster gap of **4.27 dB**: within-speaker
  variation is as large as the between-speaker difference, so a global HNR threshold splits loud
  clean moments from quiet noisy ones *inside one speaker*. Proof it fails — of speech inside
  clips that C16's classifier confidently called `engineer`, an HNR threshold labelled **54%** of
  it `driver`, and the resulting driver/engineer prosody distributions were identical
  (articulation_rate 3.660 vs 3.666, pause_ratio 0.004 vs 0.004).
  **Spectral centroid works** because it is a property of the transmission path, not of the
  moment: the helmet mic carries broadband engine and wind noise, the pit-wall headset does not.
  Note the direction is the **opposite** of the naive codec story — the driver has *more*
  high-frequency energy, because noise is broadband. Validated on text-only labels (acoustically
  independent, so not circular): engineer clips fall in a tight **1014–1697 Hz** band across 11
  clips, the one unambiguous driver-text clip sits at **2383 Hz**.
  After the swap, agreement with clip-level labels is coherent — 08-`driver` clips are 65% driver
  speech, 08-`mixed` 39%, 08-`engineer` **3%**. HNR is not used for the assignment and therefore
  serves as an independent check: it separates the two resulting populations at **2.62 vs 7.15**.
  **Honest weakness: pitch does NOT separate them (141.0 vs 142.6 Hz).** For two different
  speakers that is weaker evidence than we would like, and it is why the final validation of this
  still needs a human ear, not another metric.
- **C24. `articulation_rate` is not recoverable at segment level — it is degenerate, not null.**
  No per-segment transcript exists, so words must be apportioned by share of speech time. That
  makes the rate algebraically identical for both channels: `(words × share) / (share × total)`
  cancels to `words / total` regardless of channel. The first run duly reported driver 3.588 vs
  engineer 3.592, which looks like a null result and is actually arithmetic. `pause_ratio` fails
  differently — splicing segments deletes the silence between them, so it is ~0 by construction.
  **Both are nulled in segment prosody.** `pause_ratio` is replaced by `pause_ratio_timeline`,
  measured on the original timeline as gaps between consecutive same-channel segments. Recovering
  a real articulation rate needs forced alignment or windowed Whisper.
- **C17. Dataset audio is 48 kHz, not the 16 kHz the dataset card states.** Every speech model
  expects 16 kHz. Resample (`scripts/07_extract_features.py` does).
- **C18. librosa is unnecessary and unbuildable here.** `librosa` → `numba` → `llvmlite` fails to
  compile. Praat via parselmouth gives f0, intensity, jitter, shimmer **and** HNR — a superset of
  what we needed, and jitter/shimmer are things librosa cannot do at all. Extraction runs at
  0.05x realtime.
- **C19. This dev machine is an Intel Mac (x86_64, i5-8279U).** PyTorch dropped macOS x86_64 after
  **2.2.2**, which caps the whole stack: torch 2.2.2 needs `numpy<2`, and transformers 5.x needs
  torch>=2.5, so `transformers<5` too. No MPS, 4 threads. Linux/Docker hosts do not share these
  limits, so **requirements for local dev, Docker hosts, and Vercel functions may differ** — do not
  unify them casually. Also: the `download.pytorch.org/whl/cpu` index is for Linux; on macOS it silently
  resolves an ancient build. Plain PyPI torch is already CPU-only on Mac.
- **C20. HF `datasets-server` is flaky.** It returned 500/502 for this dataset mid-session while
  the parquet kept working. Do not depend on it: `scripts/06_fetch_audio.py` pulls audio straight
  out of the parquet with DuckDB (audio is `STRUCT(bytes BLOB, path VARCHAR)`).
- **C15. OpenF1 session lookup cannot be done by name.** The dataset says
  `2024_Hungarian_Grand_Prix`; OpenF1 has `country_name='Hungary'`, `location='Budapest'`,
  `circuit_short_name='Hungaroring'` and **no meeting name**. Match on the clock instead — nearest
  `Race` session to the median clip timestamp. Implemented in `scripts/01_verify_join.py`.

### D. Legal / ethical

- **D1.** Dataset is CC BY 4.0 — redistribution fine **with attribution**. Credit Michele Ciletti,
  Cohere Labs, Formula 1 broadcasts in README and UI footer. Materially safer than scraped audio.
- **D2.** `audeering` SER model is CC-BY-NC-SA — non-commercial. Fine for a hackathon; credit it;
  do not claim commercial readiness.
- **D3.** Emotion inference on identifiable people. Expect the question. Have the ethics slide.
- **D4.** OpenF1 is unofficial and explicitly not F1-affiliated. Say "unofficial community API" in the
  README and on the architecture slide. Cheap honesty, and it pre-empts the question.
- **D5. Do not conflate the two audio sources.** Dataset mp3s are CC BY 4.0 and safe to redistribute
  with attribution. OpenF1 `team_radio.recording_url` points at **FOM-hosted** audio, which is *not*
  CC BY — use those URLs for live/ad-hoc inference only, never bake them into the repo or the
  deployed app as redistributed files.

---

## PART 12 — Cut list, in order

Supabase → live-session stretch (Part 8) → `fastf1` second-opinion cross-check → text sentiment →
`intervals` pressure disambiguation → word-level timestamps (use segment-level) → `car_data`
cross-validation → lead/lag offsets (keep offset 0 only) → live upload (fixtures only) → Replay Mode.

**Never cut:** fusion layer · A×V visual · contribution bars · eval/ablation numbers ·
confound flags (`weather`/`race_control`/`stints` — they are what make the correlation honest) ·
demo video.

> Note `car_data` sits late in the cut list on purpose: it is the strongest validity argument you
> have (Part 13 #1), so cut it only under real time pressure. If you do cut it, drop the
> "converging evidence" claim from the pitch entirely — do not keep the claim without the analysis.

---

## PART 13 — Upgrades over the source guide, by score-per-hour

1. **Voice-vs-driver-input cross-validation** (5B, `car_data`) — converging evidence from two fully
    independent channels. The single best answer to "how do you know the signal is real?", and
    nothing in the source guide comes close. ~1h given the ingest is already written.
2. **Replay Mode** (Part 8) — product, not notebook. ~2h, zero inference cost.
3. **Confound control with visible badges** (5B, `weather`/`race_control`/`stints`) — turns a
    fragile correlation into a controlled one, and volunteering caveats builds more trust than
    hiding them. This is what separates "we found r=0.6" from "we found r=0.6 and here's what we
    ruled out."
4. **Contribution bars** — exact linear attribution, made visible. Answers "why trust it" with a picture.
5. **Stress-vs-pressure disambiguation** (`intervals`) — high arousal under attack ≠ high arousal
    coming apart. Sharpens the core differentiator; impossible for anyone using lap time alone.
6. **Ablation table** — hard evidence for the research + iteration criteria. ~30 min.
7. **Two-driver baseline proof shot** — proves differentiator #2 instead of claiming it.
8. **Tyre-age-adjusted lap residuals** (`stints`) — a real regression instead of the guide's
    rolling-median approximation.
9. **`race_control` external validation** — a real logged incident corroborating your arousal spike
    is stronger evidence than any accuracy figure.
10. **Permutation test** — turns a weak r into a rigorous statement.
11. **Play the audio in the pitch** — free, visceral, nobody does it.
12. **Ethics + limitations slide** — cheap credibility.
13. **Driver headshot + team colour + context strip** (`drivers`, `weather`, `stints`) — ~15 min for
    a large jump in perceived product maturity.
14. **Counterfactual line** — "at baseline pause ratio, this reads CALM." Trivial with a linear model.
15. **Two SER models fused** — strengthens "not one ready-made tool".
16. **`UNCERTAIN` state + graceful junk handling** — judges will upload garbage; handling it is a
    visible maturity signal.
17. **ASR agreement (Whisper vs Cohere) as a confidence input** — free, only possible because of
    this dataset.
18. **Live session demo** (Part 8 stretch, OpenF1 real-time) — only if the event overlaps a real
    session. Bonus, never critical path.

---

## PART 14 — Judge Q&A

| Q | A |
|---|---|
| "How accurate is it?" | "Quadrant agreement is X/30 on our hand-labelled set. That's small — we'd want hundreds of labelled clips before claiming accuracy. It's built as a triage tool, not a diagnostic." |
| "Isn't this just Whisper?" | "Whisper gives us words. The stress signal is in prosody and tone — two SER models, prosodic DSP, and our fusion layer. Whisper alone tells you *what* was said and nothing about *how*." |
| "Does stress cause slow laps?" | "We show co-occurrence, not causation. The lead/lag view is the interesting part: elevated arousal tends to appear before degradation, which is what makes it usable as an early signal. r=0.61 at +2 laps, permutation p=0.09, n=15 — suggestive, not conclusive. And we control for tyre age, track status, and weather, so it isn't just measuring a safety car." |
| "What if the driver is just loud?" | "Exactly why we z-score against each driver's own session baseline, leave-one-out, instead of a global scale. Here are two drivers with the same acoustic profile and different labels." |
| "Where's the data from?" | "14,681 real team-radio clips from a CC BY 4.0 dataset, joined on UTC timestamps to OpenF1 — an open community F1 API — for lap timing, tyre stints, weather, race control, and car telemetry. Named session, real laps, cross-validated timestamps." |
| **"How do you know your emotion signal is real and not noise?"** | **The strongest answer you have.** "Two independent channels agree. Voice-derived arousal tracks the driver's physical inputs — braking and throttle variance from car telemetry — which the audio model never sees. Converging evidence from the voice and the hands." |
| "Couldn't that slow lap just be rain, or old tyres?" | "It could, and we check. Every alert carries its context — compound, tyre age, track temperature, rainfall, flag status — and we mark it confounded when the lap isn't attributable. Here's one we flagged against ourselves." |
| "Isn't high arousal just racing hard?" | "That's why we bring in gaps. If the interval ahead is under a second, elevated arousal is competitive pressure. When there's no one near them and arousal is still climbing, that's the case worth surfacing." |
| "Why should I trust the label?" | Point at the contribution bars. "The fusion is linear, so this attribution is exact, not approximated." |
| "Is that an official F1 API?" | "No — OpenF1 is an unofficial community API, and we say so in the README. It's the same underlying timing feed, and we cross-validated our radio timestamps against it independently." |
| "What's next?" | "Live streaming radio — OpenF1 is real-time at about three seconds, so the path is already open. Then per-driver fine-tuning on real labelled data, and multi-driver comparison across a session." |

---

## PART 15 — Submission checklist

- [ ] Frontend URL (Vercel), live
- [ ] Backend API (`https://goodmaxgram.vercel.app/api`), live, schema-valid
- [ ] Public repo, README naming every HF model, the dataset with CC BY 4.0 attribution, and OpenF1
      (flagged as unofficial / not F1-affiliated)
- [ ] 90s demo video (mp4)
- [ ] Architecture slide (honest about sequential inference)
- [ ] Ablation table slide
- [ ] Limitations + ethics slide
- [ ] `eval/` output committed — agreement, confusion matrix, ablation

---

## Decision log

Fill these in as Part 0 resolves.

Full results: **[docs/part0-findings.md](docs/part0-findings.md)**

- **D1 time budget:** _____ ← **still needed**
- **D2 audio source:** ✅ `MikCil/f1-team-radio` (CC BY 4.0). 6,144 clips usable (2023+).
- **D2b context source:** ✅ OpenF1 `api.openf1.org/v1` (free, no auth, 2023+, 3 req/s · 30 req/min).
  Fields verified against the live API.
- **D2c spike:** ✅ **PASSED.** 32/32 timestamps matched, median offset +0.0s. 29/32 clips
  lap-assigned, 26 distinct laps. Radio bursty (6.5× longest/median). Race-control overlap on 12
  laps. **Issue A1 closed.**
  ⚠️ **But 0.0s means same provenance, not independent corroboration** — both derive from the F1
  livetiming feed. Claim "verified alignment", never "cross-validated against an independent source."
- **D3 SER model(s):** _____ ← **next task**
- **D4 audio in deployed app:** ☐ serve dataset audio w/ attribution / ☐ peaks + transcript only
  (never serve OpenF1 `recording_url` files — see D5)
- **Race + drivers chosen:** ✅ **Primary: 2024 Hungarian GP · LANNOR01 (car 4) · n=32, 26 laps.**
  Densest driver-weekend in 2023+, all clips inside the race session, and it carries the documented
  Norris/Piastri team-orders arc.
  **Two-driver proof: 2023 Monaco · CARSAI01 (28) + GEORUS01 (23)** — densest pair where both are
  high-volume, different teams, so genuinely different baselines.
- **`session_key` / `meeting_key`:** ✅ 2024 Hungarian Race = `session_key=9566`, `meeting_key=1241`,
  Budapest, `gmt_offset=02:00`
- **Python version:** ✅ 3.11 via `uv venv --python 3.11`. **Machine default is 3.14 — torch has no
  wheels for it.**
- **`car_data` cross-check attempted:** ☐ yes / ☐ cut for time
<!-- docs-note: milestone sequencing reviewed for readability -->


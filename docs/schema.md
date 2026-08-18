# Response Schema — `schema_version: 1.0.0`

**This is the contract between backend and frontend. It is frozen.**

The frontend builds against [`data/mock_response.json`](../data/mock_response.json), never against a
running backend. That is deliberate: it means frontend and backend can be built in parallel and
integration is a non-event instead of a 4am crisis.

## Rules

1. **Additive changes only** during the build. Adding a field is free. Renaming, removing, or
   changing the type of a field is a **breaking change**.
2. A breaking change requires: a bump to `meta.schema_version`, an update to
   `data/mock_response.json` in the same commit, and a heads-up in the repo (see
   [TEAM.md](TEAM.md)).
3. **Every numeric field may be `null`.** The frontend must render a missing value as "—", never as
   `0`, `NaN`, or a crash. Prosody extraction legitimately fails on 0.4-second clips of static.
4. **Never trust `label` alone.** Always render it alongside `fusion.confidence` and `flags`.
5. Timestamps are **UTC, ISO 8601, with an explicit offset or `Z`**. No naive datetimes anywhere.
   See the timezone note at the bottom — this has already bitten us once.

---

## `GET /clips/{clip_id}` → `AnalysisResult`

### `identity`
| Field | Type | Notes |
|---|---|---|
| `clip_id` | string | Dataset `id`, e.g. `2023_Singapore_Grand_Prix_VERMAX01_1_20230917_...` |
| `driver_id` | string | Dataset format: surname + initials + number, e.g. `VERMAX01` |
| `driver_number` | int | OpenF1 join key |
| `driver_acronym` | string | e.g. `VER` — from OpenF1 `drivers` |
| `driver_full_name` | string \| null | OpenF1 `drivers` |
| `team_name` | string \| null | OpenF1 `drivers` |
| `headshot_url` | string \| null | OpenF1 `drivers` |
| `grand_prix` | string | e.g. `2023 Singapore Grand Prix` |
| `race_id` | string | Dataset format, e.g. `2023_Singapore_Grand_Prix` |
| `session_key` | int | OpenF1 |
| `meeting_key` | int | OpenF1 |
| `session_date` | string (date) | `YYYY-MM-DD` |
| `message_timestamp_utc` | string (datetime) | **authoritative clock for all joins** |
| `duration_s` | float | |
| `lap_number` | int \| null | null when the join fails |
| `lap_assignment_confidence` | `"high"` \| `"medium"` \| `"low"` | low = within 2s of a lap boundary, or gap in `laps` |

### `transcript`
| Field | Type | Notes |
|---|---|---|
| `text` | string | our ASR output |
| `source_model` | string | e.g. `openai/whisper-small` |
| `segments` | array | `{start, end, text, no_speech_prob}` — floats in seconds, relative to clip start |
| `dataset_transcription` | string \| null | the Cohere text shipped with the dataset |
| `asr_agreement` | float \| null | 0–1 similarity between the two. Low = suspect. Feeds confidence. |

### `prosody`
Each of the following is an object `{raw: float|null, z: float|null}`. `z` is the z-score against
this driver's session baseline, **leave-one-out** (this clip excluded from its own baseline).

`f0_mean` · `f0_std` · `articulation_rate` · `pause_ratio` · `rms_mean` · `jitter` · `shimmer`

| Field | Unit | Direction of interest |
|---|---|---|
| `f0_mean` | Hz | rises with stress |
| `f0_std` | Hz | pitch instability, rises with stress |
| `articulation_rate` | words / **voiced** second | rises with stress, drops with fatigue |
| `pause_ratio` | 0–1, silence / total | rises with fatigue and cognitive load |
| `rms_mean` | normalised | drops with fatigue |
| `jitter` | % | vocal strain (parselmouth, not librosa) |
| `shimmer` | % | vocal strain (parselmouth, not librosa) |

> `articulation_rate` and `pause_ratio` are **separate on purpose.** Collapsing them into one
> "speech rate" destroys the fatigue signature, which is specifically slow *and* gappy.

### `ser`
An **array** — we run more than one SER model on purpose.
| Field | Type | Notes |
|---|---|---|
| `model_name` | string | |
| `kind` | `"categorical"` \| `"dimensional"` | |
| `class_probs` | object \| null | categorical models, e.g. `{ang, hap, neu, sad}` |
| `arousal` | float \| null | dimensional models only (audeering) |
| `valence` | float \| null | dimensional models only |
| `dominance` | float \| null | dimensional models only |

### `text_sentiment`
`{ score: float|null, model_name: string }` — score in `[-1, 1]`.
Weighted low. Race radio is short, profane, jargon-dense and ASR-corrupted.

### `fusion`
| Field | Type | Notes |
|---|---|---|
| `arousal` | float | z-scored against the driver's own baseline. The **centre** is always personal; the **spread** is floored at half the corpus-wide spread for that feature (`data/population_priors.json`), so a baseline whose clips happen to land together cannot claim a precision it does not have and emit a z of ±12 |
| `valence` | float | **near-absolute scale, NOT z-scored the same way** — see note below |
| `label` | `"CALM"` \| `"STRESSED"` \| `"FATIGUED"` \| `"ENERGISED"` \| `"SPLIT"` \| `"NO_SIGNAL"` | The last two are the refusals. `NO_SIGNAL` = no readable voice in the transmission; `SPLIT` = there was, and the channels disagreed past the confidence floor. They replaced a single `UNCERTAIN`, which collapsed a recording problem and an analysis result into one word |
| `confidence` | float | 0–1 |
| `arousal_ci` | object \| null | **added 1.0.0+, additive.** `{low, high, draws}` — a 5th–95th percentile interval on `arousal`, from 1,000 bootstrap resamples of the leave-one-out baseline at a fixed seed. **Only the baseline CENTRE is resampled; the scale is held at its point estimate.** Resampling both explodes at n=7 (a resample of near-identical values collapses the MAD, and z divides by almost nothing), which produced intervals of width 13–41 on arousals of ~1.7. So this is a FLOOR on the uncertainty, not the whole of it, and must not be quoted as a full confidence interval |
| `contributions` | array | `{feature, weight, z, signed_contribution}` |
| `single_channel` | bool | **added 1.0.0+, additive.** True when exactly one of the two arousal channels (SER, prosody) was available. Such a clip has no corroboration to measure, so its confidence is capped at `SINGLE_CHANNEL_CAP` (0.55) — below the best a pair of agreeing channels reaches, above the floor with room for one penalty |
| `baseline_source` | `"driver"` \| `"population"` | **added 1.0.0+, additive.** `driver` = z-scored against this driver-session's own other clips, the default claim. `population` = against the corpus prior, used **only** when the personal baseline collapsed on every arousal feature at once. A partial baseline is not backfilled: `axis_from_z` renormalises over the features that survived. The panel changes its wording to match, because a number scored against the field must never be labelled "vs own baseline" |
| `uncertain_reason` | `"no_speech"` \| `"low_confidence"` \| null | **added 1.0.0+, additive.** Non-null only when the label is a refusal (`NO_SIGNAL` or `SPLIT`), and redundant with it since the two split apart — kept because the adversarial rows score the reason. `no_speech` = the audio never carried a readable voice; `low_confidence` = it did, and the channels disagreed. Two different things to tell an engineer, and `eval/perturbation.py` scores the adversarial rows on the reason, not just the label |
| `strain` | float | **added 1.0.0+, additive.** The second axis: voice quality, z-scored against the driver's own baseline like `arousal`. Rises with jitter and shimmer, falls with harmonics-to-noise, rises with pause structure. Independent of `valence` — a driver can be strained without sounding unhappy, which is the normal case for a professional |
| `strain_contributions` | array | `{feature, weight, z, signed_contribution}` — same exact-sum property as `contributions`, over `fusion.STRAIN_WEIGHTS` |
| `effort_quality` | `"clean"` \| `"strained"` \| null | **added 1.0.0+, additive.** Null below `AROUSAL_THRESHOLD` and on either refusal: at rest, clean and strained both just mean resting |
| `channel_mismatch` | bool | **added 1.0.0+, additive.** True when this clip's harmonics-to-noise sits more than 2.5σ from the driver's own. Measured cause: HNR spread *within one driver* runs to 14.4 dB on this corpus, because broadcast radio is mixed per transmission. A large deviation is either a strained voice or a worse recording and the audio cannot distinguish them, so confidence is reduced by 0.85 and the caveat is shown rather than the clip dropped |

> **Why valence is treated differently.** Z-scoring *arousal* against the driver's own session is the
> good idea: "activated relative to their normal". Z-scoring *valence* the same way destroys its
> meaning, because `z = 0` then means "typical for this driver", not "neutral" — and the quadrant
> labels depend on valence sign being interpretable. Arousal is relative. Valence is near-absolute.

> **`contributions` is exact, not estimated.** The fusion layer is linear, so a feature's
> contribution *is* `weight × z`. No SHAP, no approximation. Render these as signed bars.

> **Why a strain axis at all.** Arousal cannot separate a driver on a qualifying lap from a
> driver who is drowning — both read high. Valence separates them only if the drowning
> driver *sounds* unhappy, which is exactly the case where a professional does not. Voice
> quality degrades under physical load regardless of what the driver says about it, so it
> is an independent reading rather than a second opinion on the same one.
>
> `label` deliberately does **not** move: strain is reported beside the quadrant, never
> folded into it. Folding it in would need thresholds nobody has validated, and the
> quadrant is what every fixture, test and screenshot in this repo already means. Note also
> that `pause_ratio` appears on both axes with opposite signs — gappy speech lowers arousal
> and raises strain, and both are true statements about the same measurement.

### `context`
All from OpenF1, all pre-cached. This block is what makes the correlation defensible.

| Field | Type | Source endpoint |
|---|---|---|
| `lap_duration` | float \| null | `laps` |
| `lap_delta` | float \| null | derived — residual after tyre-age adjustment |
| `sector_durations` | `[float, float, float]` \| null | `laps` |
| `is_pit_out_lap` | bool | `laps` |
| `pit_duration` | float \| null | `pit` |
| `compound` | string \| null | `stints` |
| `tyre_age` | int \| null | `stints` (derived from `tyre_age_at_start` + lap offset) |
| `stint_number` | int \| null | `stints` |
| `active_flag` | string \| null | `race_control` — `GREEN` / `YELLOW` / `SC` / `VSC` / `RED` |
| `race_control_nearby` | array | `race_control` messages within **±30s of the clip timestamp**, each `{offset_s, category, flag, scope, sector, message}`. `offset_s` is signed: negative means race control logged it *before* the driver spoke. Pairs on time rather than on lap, because a lap is ~84s and a radio call is a moment inside it |
| `track_temp` | float \| null | `weather` |
| `air_temp` | float \| null | `weather` |
| `rainfall` | bool \| null | `weather` |
| `position` | int \| null | `position` |
| `gap_ahead` | float \| null | `intervals` |
| `gap_behind` | float \| null | derived from `intervals` |
| `under_pressure` | bool \| null | derived: `gap_ahead < 1.0` |
| `brake_applications` | int \| null | **primary** smoothness metric — discrete off→on brake events per lap |
| `throttle_reversals` | int \| null | **primary** smoothness metric — throttle direction changes per lap |
| `brake_variance` | float \| null | std of brake over the lap. **Weak — see note.** Kept for completeness |
| `throttle_variance` | float \| null | std of throttle over the lap. **Weak — see note.** Kept for completeness |
| `throttle_mean` | float \| null | mean throttle over the lap |
| `speed_mean` / `speed_max` | float \| null | from `car_data` |
| `overtake_nearby` | object \| null | **added 1.0.0+, additive.** Closest on-track position change involving this driver within **±45s of the clip timestamp**: `{seconds_after_radio, direction, other_driver_number, position}`. `direction` is `made` or `lost`; `seconds_after_radio` is signed, and negative means the pass happened *before* the driver spoke, which is the ordering that makes it a candidate trigger. From `overtakes` — timing, not audio, so it corroborates a voice reading rather than restating it |
| `track_position` | object \| null | **added 1.0.0+, additive.** `{x, y}` from `location` at the moment of the call, in OpenF1 units (tenths of a metre). Null for clips outside the timed session |

> **Which telemetry metric to use for the voice cross-check.** Measured on 2024 Hungarian /
> Norris, 70 laps:
>
> | metric | coefficient of variation | range |
> |---|---|---|
> | `throttle_reversals` | **8.0%** | 23–33 |
> | `brake_applications` | **7.0%** | 10–14 |
> | `throttle_mean` | 2.9% | 49.3–58.4 |
> | `brake_variance` | 1.7% | 40.9–44.7 |
> | `throttle_variance` | 1.3% | 40.4–44.3 |
>
> The std-based "variance" metrics barely move, because the standard deviation of a 0–100
> duty-cycle signal over a full lap is dominated by **circuit layout** — which is identical every
> lap — rather than by driver state. The count-based metrics vary ~5× more and are the ones that
> can actually carry a signal. **Use `throttle_reversals` and `brake_applications` for the
> cross-check in PLAN.md 5B.**
>
> Even 8% CV is modest. If the cross-check comes back near zero, report that honestly — a null
> result on an independent channel is a real finding and far better than quietly dropping it.

### `flags`
All booleans, all default `false`.

`whisper_hallucination_suspected` · `low_snr` · `baseline_unstable` · `insufficient_speech` ·
`confounded`

| Flag | Set when | Frontend must |
|---|---|---|
| `whisper_hallucination_suspected` | ASR output length implausible vs duration, or high `no_speech_prob`, or low `asr_agreement` | mark the transcript as unreliable |
| `low_snr` | estimated SNR below threshold | reduce confidence display |
| `baseline_unstable` | fewer than 8 clips for this driver | show "baseline provisional" |
| `insufficient_speech` | voiced duration below ~1.5s | force `label = NO_SIGNAL` |
| `confounded` | SC/VSC/red, rain, or pit on this lap | badge the alert: lap delta not attributable |

### `meta`
`schema_version` · `model_versions` (object) · `weights_hash` (string) · `data_sources` (object) ·
`computed_at` (UTC datetime)

---

## `GET /session/{session_key}/{driver_number}` → `SessionAnalysis`

| Field | Type | Notes |
|---|---|---|
| `identity` | object | driver + session metadata, as above |
| `clips` | array | `AnalysisResult` summaries, ordered by `message_timestamp_utc` |
| `laps` | array | `{lap_number, date_start, lap_duration, lap_delta, compound, tyre_age, active_flag, position, gap_ahead}` |
| `correlation.lead_lag` | array | `{offset_laps, r, n, permutation_p}` for offsets −3…+3 |
| `correlation.method` | string | human-readable, e.g. `"Pearson r on tyre-age-adjusted lap residuals; permutation test, 10k shuffles"` |
| `correlation.caveat` | string | rendered verbatim in the UI. Small n is stated, not hidden. |
| `cross_check` | object \| null | `{r, n, note}` — voice arousal vs `brake_variance`/`throttle_variance` |
| `alerts` | array | see below |

### `alerts[]`
| Field | Type |
|---|---|
| `alert_id` | string |
| `kind` | `"FATIGUE_SIGNATURE"` \| `"STRESS_SPIKE"` \| `"COGNITIVE_LOAD"` \| `"UNEXPLAINED_AROUSAL"` |
| `lap_range` | `[int, int]` |
| `severity` | `"info"` \| `"watch"` \| `"attention"` |
| `headline` | string — e.g. `"Fatigue signature, laps 45–47"` |
| `evidence` | array of `{feature, value, direction}` |
| `context_note` | string \| null — e.g. `"lap 3 of a wet stint"` |
| `confounded` | bool |

> `UNEXPLAINED_AROUSAL` is the interesting one: elevated arousal with **no** `under_pressure`, i.e.
> not explained by a battle for position.

---

## `data/fixtures/perturb__<clip_id>.json` — the adversarial grid

Not an endpoint. A third payload kind, precomputed by `scripts/20_perturbation_grid.py` and
fetched as a static file by `Adversarial.jsx`, so nothing sits between the file and the UI to
absorb a shape change. `scripts/03_validate_schema.py` validates it alongside the other two.

| Field | Type | Notes |
|---|---|---|
| `clip_id` · `race_id` · `driver_id` | string | the clip the grid attacks |
| `levels` | array of float | the damage steps, `0.0` first — the clean clip |
| `sliders[]` | array | `{name, label, unit, stops, why}`; `stops` has one label per level |
| `flags` | object | `{low_snr, insufficient_speech}` — properties of the recording, not of a reading |
| `baseline` | object | the clip's undamaged reading, in `fusion` shape |
| `grid` | object | one key per slider name, each an array of one point per level, **in step order** |
| `source` | string | how the grid was produced, rendered as provenance |

Each grid point is a `fusion` reading plus `{level, step, stop, audio}`. `audio` is the filename
under `/audio/perturbed/` of the exact input the scorer measured, and is `null` only at step 0.

> **Step 0 is the baseline, not a re-reading.** The panel opens on it and calls it the clip's real
> value, so `grid[slider][0]` must equal `baseline` field for field. Only refused points may
> carry a null `arousal`/`valence` — that is a refusal with a reason, which is an answer; a gap
> in the grid is not.

---

## Other endpoints

| Endpoint | Returns |
|---|---|
| `GET /health` | `{status: "ok"}` |
| `GET /version` | `{schema_version, model_versions, git_sha}` |
| `GET /clips` | array of `{clip_id, driver_id, lap_number, label, confidence, duration_s}` |
| `POST /analyze` | `AnalysisResult` — live upload path, demoed once, never load-bearing |

Errors: `{error: {code, message, retryable}}` with a sane HTTP status. The frontend has a real error
state; use it.

---

## Timezone rule — read this

The dataset's `id` embeds **local** session time. `message_timestamp` is **UTC**.

Real example from row 0:
- `id` ends `20180325_161424` → 16:14 local (Melbourne)
- `message_timestamp` is `2018-03-25T05:14:31.022Z` → 05:14 UTC

Those differ by 11 hours. OpenF1 `sessions.gmt_offset` exists for exactly this reason.

**Join on `message_timestamp` (UTC) against OpenF1 `laps.date_start` (UTC). Never parse the id for
time. Never build a naive datetime.** There is a test for this; keep it passing.

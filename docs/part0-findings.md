# Part 0 findings — foundations verified

Everything here is reproducible:

```bash
python scripts/00_survey_dataset.py && python scripts/01_verify_join.py
```

---

## 1. The dataset↔OpenF1 join works. Issue A1 is closed.

For **2024 Hungarian GP, LANNOR01 (Norris, car 4)**, OpenF1 `session_key=9566`:

| Check | Result |
|---|---|
| Dataset clips vs OpenF1 `team_radio` entries | 32 vs 32 |
| Timestamps matched within 90s | **32/32** |
| Median offset | **+0.0s** (range +0.0s .. +0.0s) |
| Clips assigned to a lap | 29/32 |
| Clips outside the timed session | 3 (grid + post-race — correctly excluded) |
| Distinct laps carrying radio | **26** |
| Lap span | 1 → 70 |

**We can state honestly that lap alignment is real, not guessed.** The original build guide's
approach (scraping YouTube replays and eyeballing clip times) would have made the correlation engine
meaningless. This is the single biggest risk in the project and it is now retired.

### The important caveat — do not overclaim this

The agreement is **exactly 0.0s across all 32 clips.** That is not two sources agreeing; that is one
source. The dataset was almost certainly built from the same F1 livetiming feed that OpenF1 reads,
so `message_timestamp` and `team_radio.date` are the *same field*.

- ✅ Correct claim: "our lap alignment is verified against the timing provider's own clock"
- ❌ Wrong claim: "cross-validated against an independent source"

The genuinely independent comparison in this project is **voice arousal vs car telemetry**
(braking/throttle variance) — different sensors, different pipeline, no shared provenance. That is
where the validity argument belongs. See PLAN.md 5B.

> If we want a second timing opinion cheaply, `fastf1` reads a different distribution of the same
> data and would at least catch a systematic ingestion error. Optional, 20 min, PLAN.md Part 2.

---

## 2. Radio is bursty, which is a good sign

| Metric | Value |
|---|---|
| Median gap between messages | 133s |
| Shortest gap | 32s |
| Longest gap | 864s |
| Longest / median ratio | **6.5×** |
| Busiest laps | 18, 39, 61 (2 messages each) |

Real radio clusters around events. Near-uniform spacing would have suggested synthetic or
reconstructed timestamps. It is bursty, so it isn't.

**Race-control overlap:** laps with both a radio message and an official race-control entry —
`1, 2, 3, 48, 49, 53, 56, 57, 58, 59, 61, 64`. Radio spikes where real incidents happened. That is
the external-validation hook described in PLAN.md 5B, confirmed present in this race.

---

## 3. Demo race selected

**Primary: 2024 Hungarian GP · LANNOR01 · n=32 clips, 26 laps with radio.**

Why this one:

- **Densest driver-weekend in the entire 2023+ range.** n is the binding constraint on the whole
  correlation engine, so this matters more than anything else.
- All 32 clips fall inside the race session (12:22–14:43 UTC) — no practice/quali dilution.
- The race has a **real, documented emotional arc**: the Norris/Piastri team-orders standoff. The
  transcripts carry it plainly — *"Max has to give the position"* (lap 1), *"100% pace, please. 100%
  pace."* (lap 17), and a sustained argument through laps 48–64 that lines up with the race-control
  overlap above. A narrative the judges may already recognise, with stress and frustration that are
  genuinely present rather than hoped for.

**Two-driver baseline proof: 2023 Monaco GP · CARSAI01 (28) + GEORUS01 (23).** The densest pair where
*both* drivers have high volume — different teams, so genuinely different vocal baselines, which is
exactly what differentiator #2 needs to demonstrate.

### Density across 2023+ (top driver-weekends)

| Race | Driver | Clips |
|---|---|---|
| 2024 Hungarian | LANNOR01 | **32** |
| 2023 Monaco | CARSAI01 | 28 |
| 2023 United States | LANNOR01 | 23 |
| 2023 Monaco | GEORUS01 | 23 |
| 2023 Miami | MAXVER01 | 22 |
| 2024 Australian | LANNOR01 | 22 |
| 2023 Mexico City | OSCPIA01 | 22 |

Norris appears 5× in the top 15 — he is simply the chattiest driver on the radio, which is useful.

---

## 4. Scale reality check

| | |
|---|---|
| Total clips in dataset | 14,681 |
| Clips from 2023+ (usable with OpenF1) | **6,144** |
| Cost of the 2023+ constraint | 58% of the dataset unusable for correlation |
| Best single driver-weekend | 32 clips |

**n is small and that is a fact of the domain, not a flaw in our pipeline.** Drivers send tens of
radio messages per race, not hundreds. This is why PLAN.md Part 5 uses a permutation test and reports
n everywhere instead of quoting a bare correlation coefficient. Any team claiming a strong,
significant correlation on this data has either not looked at their sample size or is not telling you
about it.

---

## 5. New issue found: compilation clips (C14)

Transcript length distribution across 6,144 clips:

| | chars |
|---|---|
| min | 3 |
| p25 | 48 |
| median | 77 |
| p75 | 125 |
| p95 | 311 |
| max | **1,894** |

Most clips are single radio calls (~77 chars). But **182 clips (3.0%) exceed 400 characters**, and
inspection shows these are **multi-message compilations containing more than one speaker**.

Real example, `ALEALB01` at 2023 Singapore 13:58:01 — a single "clip" containing the driver, the
engineer, and post-race debrief:

> "Okay, check a flag, check a flag, P11, P11... It was a good race, Alex. As you say, strategy was
> on point... We will review it after the race."

This breaks a core assumption: **one clip = one driver, one emotional state, one lap.** A compilation
averages several states across several minutes and would corrupt both the SER output and the personal
baseline.

**Handling:** exclude clips over a length/duration threshold from the baseline and from the
correlation set. Do not attempt to split them — diarisation is out of scope at this timescale. 3% is
a cheap loss. Add a duration floor too: the minimum clip is 0.05s, which cannot produce meaningful
prosody.

Recorded as issue **C14** in PLAN.md.

---

## 5b. Telemetry metric choice — measured, not assumed

The full ingest (`scripts/04_ingest_context.py`) pulled 3.75 Hz car telemetry for all 70 laps and
aggregated it per lap. Coefficient of variation across green, non-out laps:

| metric | CV | range |
|---|---|---|
| `throttle_reversals` | **8.0%** | 23–33 |
| `brake_applications` | **7.0%** | 10–14 |
| `throttle_mean` | 2.9% | 49.3–58.4 |
| `speed_mean` | 1.8% | 173.8–192.2 |
| `brake_variance` (std) | 1.7% | 40.9–44.7 |
| `throttle_variance` (std) | 1.3% | 40.4–44.3 |

**The std-based metrics are nearly useless here.** The standard deviation of a 0–100 duty-cycle
signal over a full lap is dominated by the circuit layout — the same corners in the same order every
lap — not by how the driver is coping. The count-based metrics vary about 5× more, because they
capture discrete input decisions.

**Decision: the voice↔telemetry cross-check uses `throttle_reversals` and `brake_applications`.**

Caught before building the analysis on it, which is the point of doing the ingest early. Note that
even 8% CV is modest: if the cross-check comes back near zero, we report that. A null result on a
genuinely independent channel is an honest finding, and much better than silently dropping the
analysis and keeping the claim.

### Ingest results, same run

| | |
|---|---|
| Laps with a usable `lap_delta` | 65/70 |
| Laps excluded | 5 — pit, out-lap, non-green |
| Laps with telemetry | 70 |
| Clips assigned to a lap | 29/32 |
| Compilation clips to exclude (C14) | 1 |
| Real stints | MEDIUM → HARD → MEDIUM |
| **n for correlation** (laps with radio *and* a clean delta) | **22** |

n = 22 is the honest number the correlation engine has to work with. Plan accordingly: permutation
test, report n, no significance claims.

---

## 5c. CRITICAL — team radio contains the engineer, not just the driver

**This is the most important finding so far and it changes the plan.**

"Team radio" is the whole exchange. Most clips are the race engineer talking; some contain
both voices. Running SER on an unseparated clip measures whichever voice dominates, and
pollutes the driver's personal baseline with a calm studio voice. Since the entire premise
is *"how does the **driver** sound"*, this had to be fixed, not disclosed away.

### It is detectable, because the two voices use different physical channels

| | channel | harmonics-to-noise ratio |
|---|---|---|
| **Driver** | helmet mic → car radio link, lossy, engine + wind noise | **low** |
| **Engineer** | pit-wall headset, clean, no engine | **high** |

Measured on 31 non-compilation clips: HNR is **bimodal**. 2-means centres **4.28 / 7.74**,
between/within separation ratio **1.51**. Reading transcripts against the split confirms it:

- low HNR → *"Yeah, tell him to catch up then"* (2.39), *"my throttle pedal"* (5.82) — Norris
- high HNR → *"Okay, Lando, gap to Hamilton is 28.5"* (7.04), *"Suggest blue b7"* (9.67) — engineer

`scripts/08_speaker_channel.py` combines the acoustic cue with cheap text cues (engineer
addresses the driver by name and reads numbers; driver is first-person, reactive, opens with
"Yeah") and emits `driver` / `engineer` / `mixed` with a confidence and a disagreement flag.

### We nearly demoed the wrong voice

The demo clip we had selected — **lap 59, *"Turn four, turn eleven. It's gonna get boring"*** —
has the **highest HNR in the session at 10.64**. It is the **engineer** coaching tyre-saving,
not Norris. We would have stood on stage presenting a FATIGUED reading of the race engineer.

### The consequence is severe

| | |
|---|---|
| Clips classified `driver` | **5** |
| Clips classified `engineer` | 20 |
| Clips classified `mixed` | 7 |
| Driver clips **with** a lap number | **4** |

So the honest `n` for a driver-only correlation is **~4, not 22.** And our own rule sets
`baseline_unstable` below 8 clips — we have 5.

### Three ways forward, and what we recommend

1. **Segment-level separation inside clips (recommended).** The 7 `mixed` and many `engineer`
   clips almost certainly contain driver responses. Sliding-window HNR over each clip, then
   cluster segments, recovers driver audio that clip-level classification throws away. This is
   where most of the lost signal is, and parselmouth already gives us windowed HNR.
2. **Pool multiple races for the baseline.** Norris appears 5× in the top-15 densest
   driver-weekends. If ~16% of clips are driver speech, ~190 total clips yields ~30 driver
   clips. This fixes the *baseline* but not per-race correlation — and it doubles as the
   Phase D "does a baseline hold across events?" experiment.
3. **Reframe to exchange level.** Score the interaction rather than the driver. Honest but
   substantially weaker, and it gives up the differentiator.

Do 1 and 2. Keep 3 as the disclosed fallback.

### Why this is still good news for the pitch

Almost no team will notice this at all — they will run SER over whole team-radio clips and
report driver emotion. Being able to say *"team radio contains both voices, we separate them
acoustically because the driver's audio is radio-compressed, and here is the bimodal HNR
distribution that proves it"* is a stronger technical moment than any accuracy number. It also
makes the honest small-n statement unavoidable, which is the right posture anyway.

Recorded as **C16** in PLAN.md.

---

## 5d. Prosody discriminates well — much better than telemetry

Coefficient of variation across 32 clips, via Praat:

| feature | CV | range |
|---|---|---|
| `pause_ratio` | **46.1%** | 0.11–0.66 |
| `f0_std` | **34.7%** | 10.5–43.6 |
| `rms_mean` | 33.0% | 0.04–0.14 |
| `hnr` | 29.4% | 2.4–10.6 |
| `jitter` | 22.1% | 1.13–3.16 |
| `articulation_rate` | 19.1% | 2.01–4.70 |
| `shimmer` | 11.7% | 6.96–11.44 |
| `f0_mean` | 9.9% | 101.9–184.6 |

Compare the telemetry metrics in 5b, where the best was 8%. **The voice carries far more
per-clip variation than the car does**, which supports the core thesis and suggests the
voice→telemetry cross-check will be the weaker of the two analyses. Plan the pitch accordingly.

**Bug found and fixed:** `intensity_mean` initially had a 158% CV spanning −145 to +59 dB.
Praat emits large negative dB for near-silent frames rather than `inf`, so an `isfinite()`
filter lets them through. Gating to frames within 60 dB of the clip peak gives a sane
69.1 dB mean, 5.3% CV, 61.7–74.7 range.

### librosa is not needed at all

`librosa` → `numba` → `llvmlite` fails to build on this toolchain. Rather than fight it, we
dropped librosa: **Praat via parselmouth provides f0, intensity, jitter, shimmer and HNR**,
which is everything we wanted plus voice-quality measures librosa cannot compute at all.
Extraction runs at **0.05× realtime — 0.46s per clip**, so the whole session processes in
under 15 seconds.

---

## 6. Environment finding: Python 3.14 will not work

The machine's default `python3` is **3.14.6**. PyTorch has no wheels for 3.14, so
`pip install torch` fails confusingly. Use **3.11**:

```bash
uv venv --python 3.11
```

Recorded in README quickstart and docs/TEAM.md.

---

## 7. Method note — how the OpenF1 session lookup works

Matching a dataset `race_id` to an OpenF1 session **by name does not work.** The dataset says
`2024_Hungarian_Grand_Prix`; OpenF1 `sessions` exposes `country_name='Hungary'`,
`location='Budapest'`, `circuit_short_name='Hungaroring'` — and no meeting name at all. "Hungarian"
appears nowhere.

`scripts/01_verify_join.py` therefore matches **on the clock**: it picks the `Race` session whose
`date_start` is nearest the median clip timestamp, and refuses to guess if the nearest is more than
12h away. Name-agnostic, works for races that cross midnight UTC, and it uses the same field the
join itself depends on.

---

## Part 0 checklist status

- [x] **D2** audio source — `MikCil/f1-team-radio`, CC BY 4.0
- [x] **D2b** context source — OpenF1, verified reachable, fields confirmed against the live API
- [x] **D2c** timestamp join verified — 32/32 at 0.0s, 29/32 lap-assigned, bursty, RC overlap present
- [x] Race + drivers selected — 2024 Hungarian / Norris; 2023 Monaco / Sainz + Russell
- [x] Environment — Python 3.11 venv, duckdb, metadata cached without downloading audio
- [ ] **D1** time budget — still needed from the team
- [ ] **D3** SER model bake-off — next
- [ ] **D4** serve audio in the deployed app or peaks only

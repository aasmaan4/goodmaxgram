# flow.md — what actually runs, file by file

The other docs say what the project *is*. This one answers the question a new contributor
actually has: **when I press play, what code runs, in what order, and where does each
number come from?**

Two flows, and they share nothing at runtime. The offline flow produces fixtures. The
online flow reads them. Nothing is computed while a judge is watching.

---

## Flow A — offline, produces the fixtures

Run in order. Every step writes to disk, so any step can be re-run alone.

| # | File | Reads | Writes | Notes |
|---|---|---|---|---|
| 00 | `scripts/00_survey_dataset.py` | HF parquet (DuckDB — C20) | `data/survey.json` | What is in the dataset at all |
| 01 | `scripts/01_verify_join.py` | dataset + OpenF1 | `data/context/raw/` | Proves clip timestamps line up with OpenF1. Owns `parse_utc()` and `openf1()` — reuse them, do not rewrite (C13, C29) |
| 04 | `scripts/04_ingest_context.py` | OpenF1 (cached) | `data/context/{clip,lap}_context__*.json` | 13 endpoints → per-lap and per-clip tables |
| 06 | `scripts/06_fetch_audio.py` | dataset | `data/clips/*.mp3` | Gitignored. Licence-sensitive, never committed |
| 07 | `scripts/07_extract_features.py` | `data/clips/` | — (library) | Praat/parselmouth prosody. **Owns `MIN_VOICED_FRACTION` (C27, C34) and `load_16k_mono()`, which peak-normalises the whole clip** — that normalisation is why gain invariance holds exactly |
| 09 | `scripts/09_segment_speakers.py` | `data/clips/` | `data/features/segments__*.json` | 2-means on spectral centroid (C23). Refuses to emit a degenerate split (C30). Produces `pause_ratio_timeline`, the only honest pause measure after splicing (C24) |
| 12 | `scripts/12_score_clips.py` | `segments__*`, `*_context__*`, `asr__*` | `data/fixtures/clip__*.json`, `session__*.json` | SER on the **spliced driver audio only**, leave-one-out baselines, `fusion.fuse()`, correlation, `speaker_suspect` (C33) |
| 15 | `scripts/15_publish_fixtures.py` | `data/fixtures/` | same, in place | Adds the `advisory` block. Rules-only, so it is seconds, not a re-score |
| 14 | `scripts/14_build_audio_assets.py` | `data/clips/` | `frontend/public/audio/` | Needs ffmpeg. App degrades to peaks-only without it |

`make score` = 09 → 12 → 15. `make sweep` = the whole thing for every weekend, then 15.

### Where each number is born

- **`prosody.*`** — `07_extract_features.prosody_features()`. Raw values only.
- **`prosody.*.z`** — `fusion.leave_one_out_z()`, called from `12_score_clips`. The clip is
  scored against every *other* clip in its own driver-weekend.
- **`fusion.arousal`** — `fusion.axis_from_z(AROUSAL_WEIGHTS, …)`. Literally the sum of
  `contributions[].signed_contribution`; the schema validator checks that it reconciles.
- **`fusion.strain`** — the same function with `STRAIN_WEIGHTS` (C35).
- **`fusion.valence`** — deliberately *not* z-scored. `ser_to_signed()` first (C25).
- **`fusion.confidence`** — `compute_confidence()`. Agreement between SER and prosody,
  penalised by SNR, ASR agreement, and HNR mismatch (B5).
- **`fusion.arousal_ci`** — `bootstrap_arousal_ci()`. Resamples the baseline **centre**
  only; a floor on the uncertainty, not the whole of it.
- **`advisory.*`** — `backend/advisor.py`, from the values above plus the transcript.
- **`context.*`** — `12_score_clips.context_block()`, straight from cached OpenF1.
- **`correlation` / `alerts`** — `backend/correlate.py`, tyre-age residuals plus a
  permutation test with a fixed seed.

### Side measurements — they change decisions, they do not feed the payload

| Command | File | Answers |
|---|---|---|
| `make perturb` | `eval/perturbation.py` | Does the instrument respond correctly to known inputs, and does it refuse junk *for the stated reason*? |
| `make generalise` | same, `--all` | Do the frozen weights behave the same on weekends nobody tuned on? |
| `make wer` | `eval/wer.py` | How close is our own ASR to the dataset transcript? Writes `data/features/asr__*.json`, which step 12 reads |
| `make channels` | `scripts/16_channel_independence.py` | Are the two speaker channels two people? Is `rms_mean` reading the mix? |
| `make test` | `eval/test_*.py` | The fusion fixes, the correlation guards, and the advisor's fail-safe direction |

---

## Flow B — online, what happens when the page loads

```
frontend/src/main.jsx
  └─ App.jsx  →  api.js: loadSession()
                   ├─ VITE_API_BASE set?  →  fromBackend()
                   │     GET /version  →  GET /clips  →  GET /clips/{id} (one per row)
                   │     →  GET /session/{session_key}/{driver_number} (one per driver)
                   └─ otherwise, or on ANY failure  →  fromBundle()
                         GET /fixtures/index.json  →  every file it lists
```

- **Backend** is `backend/app.py` (FastAPI). It loads `backend/fixtures.py::FixtureStore`
  **at boot** and validates every fixture against `docs/schema.md` there — a contract
  violation crashes the container on startup, where we see it, rather than blanking a panel
  in front of a judge. `FixtureStore` keys clips on `clip_id`, which silently dedupes
  duplicate files; the bundled path does not.
- **The bundle** in `frontend/public/fixtures/` is rebuilt from `data/fixtures/` by
  `frontend/scripts/sync-fixtures.mjs`, which runs on `predev` and `prebuild`. You do not
  sync it by hand.
- **Failure is designed, not incidental.** Any error in `fromBackend()` falls through to
  the bundle and the UI states which source it is reading. It never presents bundled data
  as live.

### Which component renders which field

| Component | Reads |
|---|---|
| `StatePanel.jsx` | `fusion.label`, `confidence`, `arousal`(+`_ci`), `valence`, `strain`, `effort_quality`, `channel_mismatch`, every set `flags.*` |
| `Contributions.jsx` | `fusion.contributions` — signed bars that must sum to `arousal` |
| `Comms.jsx` | `advisory.*`, and re-implements the compression rules client-side so the box responds as you type. Backend wins if they ever disagree |
| `Playback.jsx` / `Waveform.jsx` | `meta.waveform.peaks`, `meta.speaker_separation.segments`, audio from `frontend/public/audio/` |
| `ContextStrip.jsx` | `context.*`, plus `flags.confounded` |
| `LapChart.jsx` / `Scatter.jsx` / `TrackMap.jsx` | the session fixture: laps, every clip's A×V position, real `location` samples |
| `ClipTower.jsx` | the ranked queue — the actual product |
| `Brief.jsx` | the printable session summary |

### Keyboard

`S` story mode · `B` blind pit wall · `P` play · `R` replay · `D` projector scale ·
`↑`/`↓` move through the queue.

---

## If you change one thing, what has to be re-run

| You changed | Re-run |
|---|---|
| `fusion.AROUSAL_WEIGHTS` / `STRAIN_WEIGHTS` | `make score` (or `make sweep`) — `weights_hash` changes, and every fixture must agree |
| `backend/advisor.py` | `make publish` only. Seconds, no models |
| `07_extract_features.py` | `make score` — features are stored in `segments__*.json`, so 09 has to run again too |
| `docs/schema.md` | `make validate`, and the mocks in the same commit. Additive only; a breaking change needs a version bump |
| anything in `data/fixtures/` | nothing — the bundle rebuilds on `npm run dev` / `build` |

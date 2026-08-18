# Onboarding shortcuts. See docs/getting-started.md
#
# The only two you need on day one:
#   make setup    - create the venv and install deps
#   make verify   - prove your setup works

PY := .venv/bin/python

.PHONY: help setup verify survey join mock validate clean-cache serve warm score eval test perturb generalise sweep audio field publish channels wer priors ser

help:
	@echo "make setup     create .venv on Python 3.11 and install requirements.txt"
	@echo "make verify    survey + join + validate — proves your setup works"
	@echo "make serve     run the backend locally on :7860, same port as the Space"
	@echo "make warm URL=https://...hf.space   keep the Space awake + check the contract"
	@echo "make score     re-score driver clips into data/fixtures/ (loads the SER model)"
	@echo "make publish   re-derive the comms block into the fixtures (no models, seconds)"
	@echo "make eval      agreement + confusion matrix + ablation table"
	@echo "make ser       score the SER model against CREMA-D — the only accuracy number"
	@echo "make channels  cross-channel independence — C33 evidence + the rms_mean null"
	@echo "make wer       our own ASR against the dataset transcripts (loads Whisper)"
	@echo "make priors    re-measure the corpus-wide spread floor (no models)"
	@echo "make perturb   known-answer validation — no hand labels needed"
	@echo "make generalise  the same tests on every weekend, tuned vs held-out"
	@echo "make sweep     re-ingest and re-score the whole corpus (slow, hits OpenF1)"
	@echo "make audio     transcode the scored clips for in-app playback"
	@echo "make field     fetch + pack every driver's positions for Race Simulation (slow first run)"
	@echo "make test      unit tests — fusion, correlation, comms, index shape"
	@echo "make survey    re-run the dataset survey (cached; delete the parquet to refetch)"
	@echo "make join      re-run the dataset<->OpenF1 join verification"
	@echo "make join RACE=2023_Monaco_Grand_Prix DRIVER=CARSAI01"
	@echo "make mock      regenerate data/mock_response.json and mock_session.json"
	@echo "make validate  check the mocks against docs/schema.md"
	@echo "make clean-cache   delete cached API responses and force a refetch"

setup:
	@command -v uv >/dev/null 2>&1 || { echo "uv not found. Install: brew install uv"; exit 1; }
	uv venv --python 3.11
	uv pip install -r requirements.txt
	@echo
	@echo "Done. Now run: make verify"

verify: survey join validate
	@echo
	@echo "Setup verified. Read docs/getting-started.md, then claim an issue."

# Regenerate the frontend's mock payloads from real cached data.
mock:
	$(PY) scripts/02_make_mock.py
	$(PY) scripts/03_validate_schema.py

# Backend fixtures should pass this too:
#   python scripts/03_validate_schema.py backend/fixtures/*.json
validate:
	$(PY) scripts/03_validate_schema.py

# Port 7860 matches the Space, so the frontend's VITE_API_BASE is the only thing that
# differs between local and deployed.
serve:
	$(PY) -m uvicorn backend.app:app --reload --port 7860

# Free Spaces sleep on inactivity. Run this before a demo — it also re-validates a
# served payload against the frozen schema each cycle.
warm:
	@test -n "$(URL)" || { echo "usage: make warm URL=https://<user>-<space>.hf.space"; exit 1; }
	$(PY) scripts/11_warm_ping.py $(URL)

# Full inference pipeline: segments -> SER on driver audio -> fusion -> fixtures -> bundle.
score:
	$(PY) scripts/09_segment_speakers.py
	$(PY) scripts/12_score_clips.py
	$(MAKE) publish

# The comms layer is rules-only, so this is a second, not a re-score. The offline bundle
# is handled separately: frontend/scripts/sync-fixtures.mjs runs on predev and prebuild.
publish:
	$(PY) scripts/15_publish_fixtures.py
	$(PY) scripts/03_validate_schema.py

eval:
	$(PY) eval/run_eval.py

# The one accuracy figure in the repo, and it is about the MODEL on acted studio speech,
# not about this product on race radio. Loads the SER model and downloads ~360 CREMA-D
# clips into data/crema_d/ (cached, gitignored). Writes eval/ser.md.
ser:
	$(PY) eval/ser.py

# Label-free, and it answers two questions at once: whether the two speaker channels
# behave like two people (C33), and whether rms_mean is reading the broadcast mix.
channels:
	$(PY) scripts/16_channel_independence.py

# What "normal" looks like across every driver. Feeds the spread floor in
# fusion.robust_centre_scale — a thin baseline may not claim to be more precise
# than half the corpus spread. Re-run after `make sweep` changes the corpus.
priors:
	$(PY) scripts/17_population_priors.py

# Loads Whisper. Writes eval/asr.md and an asr__* sidecar per weekend, which
# 12_score_clips reads to fill transcript.asr_agreement. Optional: a missing
# sidecar leaves that field null rather than failing a scoring run.
wer:
	$(PY) eval/wer.py --model openai/whisper-base.en

# Known-answer tests. Loads the SER model; add --no-ser for the fast prosody-only pass.
perturb:
	$(PY) eval/perturbation.py

# The label-free answer to "did you tune the weights to one race?". Runs the known-answer
# matrix on every scored weekend and reports the tuned session against the held-out ones.
generalise:
	$(PY) eval/perturbation.py --all

# Slow and network-bound: re-ingests OpenF1 context and re-scores every weekend in the
# corpus. Everything is cached, so a second run is cheap, but the first is not.
sweep:
	$(PY) scripts/13_sweep.py
	$(MAKE) publish

# Needs ffmpeg. Writes frontend/public/audio/ — the app degrades to peaks without it.
audio:
	$(PY) scripts/14_build_audio_assets.py

# Race Simulation. Fetches every driver's position for every race in the corpus and packs
# it to data/field/*.bin. Network-bound and rate-limited on the first run (~7 min/race),
# free afterwards — every response is cached like the rest of the OpenF1 pulls.
field:
	$(PY) scripts/18_fetch_field.py --all

# Recompute the circuit outline from the .bin files already on disk. No network — use this
# after changing OUTLINE_CELL_M rather than paying for a full refetch.
field-outline:
	$(PY) scripts/18_fetch_field.py --all --outline-only

# C5 / Adversarial Mode. Loads the SER model and scores 20 variants per Story Mode beat,
# so it is minutes, not seconds — and it is the whole point that this happens here rather
# than in front of a judge.
grid:
	$(PY) scripts/20_perturbation_grid.py

# C1 / Any-Session Mode. The whole pipeline for one driver-weekend the tool has not seen.
# Minutes: rate-limited OpenF1, a parquet pull, and the SER model.
#   make ingest RACE=2023_Monaco_Grand_Prix DRIVER=CARSAI01
ingest:
	@test -n "$(RACE)"   || { echo "RACE is required:   make ingest RACE=<race_id> DRIVER=<driver_id>"; exit 1; }
	@test -n "$(DRIVER)" || { echo "DRIVER is required: make ingest RACE=<race_id> DRIVER=<driver_id>"; exit 1; }
	$(PY) scripts/19_ingest_session.py --race $(RACE) --driver $(DRIVER)

test:
	$(PY) eval/test_fusion.py
	$(PY) eval/test_correlate.py
	$(PY) eval/test_advisor.py
	$(PY) eval/test_index_shape.py

survey:
	$(PY) scripts/00_survey_dataset.py

RACE ?= 2024_Hungarian_Grand_Prix
DRIVER ?= LANNOR01

join:
	$(PY) scripts/01_verify_join.py --race $(RACE) --driver $(DRIVER)

# Cached OpenF1 responses are committed on purpose (tiny, and the API is rate-limited).
# Only clear them if you suspect they are stale.
clean-cache:
	rm -rf data/context/raw
	@echo "cleared. next run refetches from OpenF1 — mind the 3 req/s limit"
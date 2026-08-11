# Onboarding shortcuts. See docs/getting-started.md
#
# The only two you need on day one:
#   make setup    - create the venv and install deps
#   make verify   - prove your setup works

PY := .venv/bin/python

.PHONY: help setup verify survey join clean-cache

help:
	@echo "make setup    create .venv on Python 3.11 and install requirements.txt"
	@echo "make verify   run both Part 0 scripts — proves your setup works"
	@echo "make survey   re-run the dataset survey (cached; delete the parquet to refetch)"
	@echo "make join     re-run the dataset<->OpenF1 join verification"
	@echo "make join RACE=2023_Monaco_Grand_Prix DRIVER=CARSAI01"
	@echo "make clean-cache   delete cached API responses and force a refetch"

setup:
	@command -v uv >/dev/null 2>&1 || { echo "uv not found. Install: brew install uv"; exit 1; }
	uv venv --python 3.11
	uv pip install -r requirements.txt
	@echo
	@echo "Done. Now run: make verify"

verify: survey join
	@echo
	@echo "Setup verified. Read docs/getting-started.md, then claim an issue."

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

# AGENTS.md

**Read this before writing any code in this repo.** It is loaded automatically by most
coding agents. If you are a human, it is still the shortest accurate description of how we
work here.

Full context: [docs/HANDOVER.md](docs/HANDOVER.md) · [PLAN.md](PLAN.md) ·
[PRODUCT.md](PRODUCT.md) · [DESIGN.md](DESIGN.md)

---

## The project in five lines

An attention-routing dashboard over real F1 team radio. It surfaces the few moments in a
session where someone should have listened to *how the driver sounds*.

**It is a triage tool, not an emotion classifier.** We do not claim accurate emotion
detection. We claim to route attention and to show our reasoning. Every design and
engineering decision follows from that sentence.

---

## The one thing you must not do

**Do not produce hand labels.** Not by running `scripts/05_label_clips.py`, not by writing
`data/labels/*.json`, not by inferring them from transcripts or existing model output, not
as a "draft for the human to check".

Those labels are the validation set — the independent yardstick the model is measured
against. A model-written label makes every accuracy number downstream circular, and
undetectably so from the file alone. If asked, decline and point at
[docs/labelling.md](docs/labelling.md).

---

## Hard rules

1. **Never commit to `main`.** Branch → PR → self-merge is fine at this pace.
2. **Push at least once an hour**, even unfinished. `wip:` commits are welcome. An unpushed
   branch is invisible work.
3. **`docs/schema.md` is frozen at `1.0.0`.** Additive changes are free. A breaking change
   needs a version bump, a matching `data/mock_response.json` update *in the same commit*,
   and a `BREAKING: schema —` PR title.
4. **Run `make test && make validate` before any PR** that touches fusion or payloads.
5. **The repo is public.** No secrets in git, ever. Tokens live in `.env` (gitignored). If
   one leaks, say so and rotate it — rewriting history does not un-leak a live token.
6. **No raw audio in git.** Licence-sensitive and large. Run `python scripts/06_fetch_audio.py`.
7. **Never call OpenF1 at request time or during a demo.** It is rate-limited (3 req/s,
   30 req/min) and unofficial. Everything needed is cached in `data/context/`. Reuse the
   `openf1()` helper in `scripts/01_verify_join.py`.
8. **Reuse `parse_utc()`.** Never construct a naive datetime. See C13.
9. **`main` always runs.** Break it, fix or revert immediately.
10. **Stuck for 20 minutes → say so** in the issue with the `blocked` label.

---

## How we handle being wrong

This matters more here than the code style, because three of the most valuable findings in
the project so far were defects in our *own* approach, found mid-build:

- **C23** — the handover told us to use HNR for segment-level speaker separation. It
  doesn't work. Measured within-clip HNR spread is as large as the between-speaker gap.
- **C24** — `articulation_rate` at segment level is *degenerate*, not merely noisy. The
  "null result" it produced was arithmetic wearing a costume.
- **C25** — the SER model emits `[0,1]`, not signed `[-1,1]`. Unmapped, every clip read
  positive and FATIGUED became an unreachable outcome.

So:

- **Report null and weak results plainly.** A null result on an independent channel is a
  real finding, and it is worth more than a quiet drop.
- **Distrust a result that looks too clean.** C23's separation ratio of 2.47 looked
  excellent and was circular — it measured HNR separation after clustering on HNR.
- **Validate against something the method did not use.** That is why HNR is deliberately
  *not* used for the current assignment: it now serves as an independent check.
- **When you find a problem with the plan, write it into PLAN.md as a numbered issue**
  (we are at **C26**) and keep building.

---

## Things we never claim

| Don't say | Why |
|---|---|
| any accuracy percentage | **There are no hand labels yet.** `make eval` prints a refusal instead of a number, deliberately. |
| "stress **causes** slow laps" | Co-occurrence only. Never the word "causes". |
| "statistically significant" | n = 8 driver clips. Permutation test, and always state n. |
| "cross-validated against two independent sources" | The dataset and OpenF1 share the F1 livetiming feed. Say **"verified alignment"**. |
| "parallel inference" | Sequential on 2 vCPU. |
| "official F1 data" | OpenF1 is an **unofficial** community API. |
| "we transcribe the audio" | Transcripts are currently the dataset's shipped Cohere text. Our own ASR is [#6](../../issues/6). |

Attribution is a **licence obligation**, not a courtesy: dataset **CC BY 4.0** (Michele
Ciletti / Cohere Labs / Formula 1 broadcasts); `audeering` SER is **CC-BY-NC-SA**,
non-commercial. It appears in the UI footer and must stay there.

---

## The standing limitation

**Driver-attributable clips: 8. Our own minimum for a stable baseline: 8.** Zero margin —
and because the baseline is leave-one-out, each clip is scored against **n=7**, below the
threshold. Every fixture correctly carries `baseline_unstable: true`.

Do not quote anything from the correlation engine without this caveat. The fallback
(pooling multiple races) is a **scope decision** — ask before starting it.

---

## Commands

```bash
make setup     # venv on Python 3.11 + deps
make verify    # survey + join + schema validation
make test      # fusion unit tests — 28 must pass
make score     # segments → SER on driver audio → fusion → fixtures
make eval      # agreement + confusion matrix + ablation
make serve     # local backend on :7860
make warm URL=https://goodmaxgram.vercel.app/api   # served payload contract check
cd frontend && npm run dev          # dashboard on :5173
```

Python must be **3.11 or 3.12**. Not 3.14 — no torch wheels.

---

## Architecture in one pass

```
data/clips/*.mp3            gitignored, fetched locally
  └─ 07_extract_features    Praat/parselmouth prosody  (NOT librosa — C18)
  └─ 09_segment_speakers    driver/engineer split by SPECTRAL CENTROID (C23)
       └─ 12_score_clips    SER on driver-spliced audio → leave-one-out baselines
            └─ backend/fusion.py   linear fusion → arousal × valence + exact contributions
                 └─ data/fixtures/*.json   schema-validated
                      ├─ backend/app.py    FastAPI, validates at boot, serves from disk
                      └─ frontend/         React dashboard, also bundles fixtures offline
```

**Fusion is linear on purpose.** That makes each feature's contribution *exactly*
`weight × z` — an exact attribution, not a SHAP-style approximation. It is the strongest
trust argument the project has, and the UI renders it. Do not replace it with something
non-linear for a small accuracy gain without raising it first.

---

## Traps already paid for

The full table is [docs/HANDOVER.md §7](docs/HANDOVER.md) (C13–C26). The five that will
bite you fastest:

| | |
|---|---|
| **C13** | Clip `id` embeds **local** time; `message_timestamp` is **UTC** — an 11-hour gap in a real row. Never parse the id for time. The dataset ships **7** fractional digits, which `fromisoformat` rejects. |
| **C19** | This dev Mac is Intel x86_64: torch caps at 2.2.2, forcing `numpy<2` and `transformers<5`. Linux/Docker hosts do not share that local constraint. **`requirements.txt`, `backend/requirements.txt`, and `api/requirements.txt` may differ — do not unify them casually.** |
| **C22** | `audeering/…-msp-dim` needs its **own** `RegressionHead`/`EmotionModel`. `AutoModel` loads only the encoder and **silently** returns ~-0.007 for every clip. |
| **C25** | That same model emits `[0,1]` with 0.5 neutral, **not** signed `[-1,1]`. Breaks valence only, because arousal is z-scored and z-scores are shift-invariant. Use `fusion.ser_to_signed()`. |
| **—** | Production is **Vercel**, same-origin UI + API under `/api`. HF Space is not the active path because HF now requires PRO for Docker/Gradio Spaces. The Dockerfile remains useful for Render, Fly, or HF PRO, but Vercel does not use it. |

---

## Frontend specifics

Design system is committed: [PRODUCT.md](PRODUCT.md) (strategy, users, anti-references) and
[DESIGN.md](DESIGN.md) (tokens, type, motion). Read both before touching UI.

- **Colour is protocol, never decoration.** One hue means one thing everywhere — quadrant,
  tyre compound, flag, sector.
- **Colour is never the only channel.** Quadrant carries hue *and* label text *and*
  position on the arousal × valence plane. Deuteranopia collapses the red/green
  distinction F1 graphics lean on.
- **Null renders as "—", never `0`.** Prosody legitimately fails on 0.4s of static; a
  missing value shown as zero is a lie.
- **Never show a label without its confidence and flags.** `docs/schema.md` rule 4 is a UI
  requirement.
- **Verify contrast, don't assume it.** FATIGUED shipped at 4.15:1 before it was measured —
  the one label the project exists to surface. Body text ≥ 4.5:1, large ≥ 3:1.
- `prefers-reduced-motion` on every animation. This design has many.

---

## Needs a human — do not attempt

- **Hand-labelling** — [docs/labelling.md](docs/labelling.md)
- **Vercel account settings**
- **The demo video and the pitch**

Flag these rather than working around them.
<!-- docs-note: contributor guidance wording reviewed -->


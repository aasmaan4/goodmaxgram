---
title: The Silent Co-Driver API
emoji: 🏎️
colorFrom: red
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
license: cc-by-4.0
---

# The Silent Co-Driver — API

Attention routing for F1 race radio. Serves precomputed analysis of team-radio clips
joined to lap telemetry.

**Triage tool, not an emotion classifier.** It routes attention and shows its reasoning;
it does not claim accurate emotion detection.

| Endpoint | Returns |
|---|---|
| `GET /health` | `{status: "ok"}` |
| `GET /version` | schema version, model versions, git SHA, fixture source |
| `GET /clips` | clip index |
| `GET /clips/{clip_id}` | full `AnalysisResult` |
| `GET /session/{session_key}/{driver_number}` | `SessionAnalysis` |
| `POST /analyze` | live path — disabled by default, never load-bearing |

Response contract: [`docs/schema.md`](https://github.com/himanshufound/goodmaxgram/blob/main/docs/schema.md),
frozen at `1.0.0`. Fixtures are validated against it at container boot, so a contract
violation kills the container rather than reaching a client.

Check `fixture_source` on `/version`: `mock` means the fusion layer has not yet produced
real output, `precomputed` means it has.

## Attribution

Audio: [`MikCil/f1-team-radio`](https://huggingface.co/datasets/MikCil/f1-team-radio),
**CC BY 4.0** — Michele Ciletti. Transcriptions by Cohere Labs. Source audio from Formula 1
broadcasts.

Context data: [OpenF1](https://openf1.org) — an **unofficial** community API, not
affiliated with Formula 1.

SER model: `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim`, **CC-BY-NC-SA**,
non-commercial.

## Ethics

Decision support for driver welfare, not performance management. It infers affect from
the voices of identifiable people, which is why output is framed as "someone should listen
to this" — never as a score, and never as grounds for a disciplinary or contractual
decision.

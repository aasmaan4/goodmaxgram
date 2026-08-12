"""FastAPI backend for The Silent Co-Driver. Issue #9.

Design constraints, all from PLAN.md Part 6 and the traps already paid for:

  * Every demo path reads a PRECOMPUTED fixture from disk. No inference, no OpenF1 call,
    no model load on the request path. OpenF1 is rate-limited, unofficial, and must never
    be touched during the demo.
  * Fixtures are validated against docs/schema.md at startup. A contract violation kills
    the container on boot rather than showing a judge a broken panel.
  * Live inference (`POST /analyze`) is OPT-IN via ENABLE_LIVE=1 and is never
    load-bearing. Default off keeps the image small and the Space rebuild fast — rebuilds
    cost 15-25 minutes each and there is no Docker on the dev machine to test against.
  * Models, if enabled at all, load once at module scope. Never per request.

    uvicorn backend.app:app --port 7860
"""

from __future__ import annotations

import os
import pathlib
import subprocess

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .fixtures import FixtureStore

SCHEMA_VERSION = "1.0.0"
PORT = int(os.environ.get("PORT", 7860))
ENABLE_LIVE = os.environ.get("ENABLE_LIVE") == "1"

MODEL_VERSIONS = {
    "ser_dimensional": "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim",
    "ser_categorical": "superb/hubert-large-superb-er",
    "asr": "openai/whisper-small",
    "text_sentiment": "cardiffnlp/twitter-roberta-base-sentiment-latest",
    "prosody": "praat-parselmouth",
}


def git_sha() -> str:
    """Build-time SHA if the host set one, else ask git, else unknown.

    The Docker build sets GIT_SHA because the image has no .git directory. Vercel sets
    VERCEL_GIT_COMMIT_SHA for the same reason and does it automatically, so `/version`
    still answers "which commit is running" there — the question a deploy log answers
    slowly and this answers in one request.
    """
    if sha := os.environ.get("GIT_SHA"):
        return sha
    if sha := os.environ.get("VERCEL_GIT_COMMIT_SHA"):
        return sha[:7]
    try:
        root = pathlib.Path(__file__).resolve().parent.parent
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root, capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001 — never let version reporting break boot
        return "unknown"


GIT_SHA = git_sha()

# Load and validate once, at import. Boot fails loudly on a bad fixture.
STORE = FixtureStore().load()

app = FastAPI(
    title="The Silent Co-Driver",
    description="Attention routing for F1 race radio. Triage tool, not an emotion classifier.",
    version=SCHEMA_VERSION,
)

# The frontend is on Vercel, the API on an HF Space — different origins, so CORS is
# mandatory rather than optional. Allowing "*" is deliberate: everything served here is
# public precomputed fixture data with no auth and no user content, so there is no
# credential to protect, and a wrong origin allowlist is a silent demo-time failure.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    """Schema says errors are {error: {code, message, retryable}}. The frontend has a
    real error state and depends on this shape."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {
            "code": exc.status_code,
            "message": exc.detail,
            "retryable": exc.status_code >= 500,
        }},
    )


# --- meta ----------------------------------------------------------------------


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/version")
def version() -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "model_versions": MODEL_VERSIONS,
        "git_sha": GIT_SHA,
        # Not in the frozen schema, but additive fields are free and this one answers
        # "am I looking at real output or the mock?" without reading the deploy log.
        "fixture_source": STORE.source,
        "clips_loaded": len(STORE.clips),
        "sessions_loaded": len(STORE.sessions),
        "live_inference_enabled": ENABLE_LIVE,
        "schema_warnings": STORE.warnings,
    }


# --- clips ---------------------------------------------------------------------


@app.get("/clips")
def list_clips() -> list[dict]:
    return STORE.index()


@app.get("/clips/{clip_id}")
def get_clip(clip_id: str) -> dict:
    payload = STORE.clip(clip_id)
    if payload is None:
        raise HTTPException(status_code=404, detail=f"no fixture for clip_id {clip_id!r}")
    return payload


@app.get("/session/{session_key}/{driver_number}")
def get_session(session_key: int, driver_number: int) -> dict:
    payload = STORE.session(session_key, driver_number)
    if payload is None:
        raise HTTPException(
            status_code=404,
            detail=f"no fixture for session {session_key}, driver {driver_number}",
        )
    return payload


# --- live path -----------------------------------------------------------------


@app.post("/analyze")
def analyze() -> dict:
    """Live upload path. Demoed once, never load-bearing.

    Disabled unless ENABLE_LIVE=1. Returning a clear 503 beats shipping an image that
    carries 1.2 GB of model weights for a path the demo does not depend on.
    """
    if not ENABLE_LIVE:
        raise HTTPException(
            status_code=503,
            detail="live inference is disabled; set ENABLE_LIVE=1 and rebuild with "
                   "PREFETCH_MODELS=1 to enable it. Precomputed fixtures are unaffected.",
        )
    raise HTTPException(
        status_code=501,
        detail="live inference is enabled but not yet implemented — see issue #6 (ASR/VAD)",
    )

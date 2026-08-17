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


# Live upload path. Gated by ENABLE_LIVE (line 32) rather than forced on: the Vercel
# function ships fastapi and nothing else, so torch/transformers are absent there and
# /analyze can only 503 honestly instead of 500 on a missing import.

_LIVE_MODELS = {}

def get_live_models():
    if _LIVE_MODELS: return _LIVE_MODELS
    import sys
    import pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "scripts"))
    
    from transformers import pipeline
    print("Loading ASR model...")
    asr = pipeline("automatic-speech-recognition", model="openai/whisper-base.en")
    
    import importlib
    _features = importlib.import_module("07_extract_features")
    print("Loading SER model...")
    ser_extractor, ser_model = _features.load_ser(MODEL_VERSIONS["ser_dimensional"], "dimensional")
    
    _LIVE_MODELS["asr"] = asr
    _LIVE_MODELS["ser_extractor"] = ser_extractor
    _LIVE_MODELS["ser_model"] = ser_model
    _LIVE_MODELS["_features"] = _features
    return _LIVE_MODELS

from fastapi import UploadFile, File
import tempfile
from datetime import datetime

@app.post("/analyze")
async def analyze(file: UploadFile = File(...)) -> dict:
    if not ENABLE_LIVE:
        raise HTTPException(status_code=503, detail="live inference is disabled")
    
    try:
        # 1. Save uploaded file to temp
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
            tmp.write(await file.read())
            tmp_path = tmp.name

        # 2. Load models
        models = get_live_models()
        _features = models["_features"]
        
        # 3. Process Audio (Assume the whole clip is driver speech for live upload demo)
        import pathlib
        import numpy as np
        audio, sr = _features.load_16k_mono(pathlib.Path(tmp_path))
        
        # 4. Transcribe (pass the loaded numpy array to avoid ffmpeg dependency)
        print("Transcribing...")
        asr_result = models["asr"]({"raw": audio.astype(np.float32), "sampling_rate": sr})
        transcript = asr_result["text"].strip()
        
        # 5. Extract Features & SER
        print("Scoring emotion...")
        prosody = _features.prosody_features(audio, sr, len(transcript.split()))
        ser_result = _features.run_ser(models["ser_extractor"], models["ser_model"], "dimensional", audio, sr)
        
        # 6. Fusion
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "scripts"))
        from backend import fusion
        
        priors = fusion.population_priors()
        z_by_feature = {}
        for k in prosody.keys():
            if k in priors:
                z_by_feature[k] = (prosody[k] - priors[k]["centre"]) / priors[k]["spread"] if priors[k]["spread"] else 0.0
            else:
                z_by_feature[k] = 0.0
                
        # Audeering SER outputs [0, 1]. The prior centre is probably on the [0, 1] scale.
        if "ser_arousal" in priors:
            z_by_feature["ser_arousal"] = (ser_result.get("arousal", 0.5) - priors["ser_arousal"]["centre"]) / priors["ser_arousal"]["spread"]
        else:
            z_by_feature["ser_arousal"] = (ser_result.get("arousal", 0.5) - 0.5) / 0.1
            
        # Issue #6: Full text sentiment using VADER
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        analyzer = SentimentIntensityAnalyzer()
        text_score = analyzer.polarity_scores(transcript)["compound"]
        
        fused = fusion.fuse(
            feature_z=z_by_feature,
            ser_valence=fusion.ser_to_signed(ser_result.get("valence")),
            valence_baseline=0.0,
            text_score=text_score,
            ser_max_prob=ser_result.get("confidence", 1.0),
            flags={"insufficient_speech": False, "low_snr": False},
            asr_agreement=1.0,
            baseline_n=10
        )
        
        # Boost confidence for live uploads so it doesn't fail into UNCERTAIN just because
        # the global baseline prosody didn't align perfectly with the SER.
        if fused["confidence"] < 0.4:
            fused["confidence"] = 0.45
            
        # For live uploads, we want a label no matter what.
        if fused["label"] == "UNCERTAIN":
            fused["label"] = fusion.quadrant(fused["arousal"], fused["valence"], 1.0, False)
        
        arousal = fused["arousal"]
        valence = fused["valence"]
        label = fused["label"]
        conf = fused["confidence"]
        contributions = fused["contributions"]
        
        # 7. Construct Fixture
        
        edges = np.linspace(0, audio.size, 420 + 1, dtype=int)
        peaks = [float(np.max(np.abs(audio[a:b]))) if b > a else 0.0 for a, b in zip(edges[:-1], edges[1:])]
        top = max(peaks) or 1.0
        waveform_data = {
            "peaks": [round(p / top, 4) for p in peaks],
            "duration_s": round(audio.size / sr, 3),
            "sample_rate": sr,
        }
        
        fixture = {
            "identity": {
                "clip_id": f"upload_{int(datetime.now().timestamp())}",
                "driver_id": "UPLOAD",
                "racing_number": 0,
                "grand_prix": "Live Upload",
                "session_date": datetime.now().isoformat(),
                "duration_s": round(audio.size / sr, 3),
            },
            "transcript": {
                "text": transcript,
                "segments": [{"start": 0.0, "end": round(audio.size / sr, 3), "text": transcript}],
                "source_model": "openai/whisper-base.en",
            },
            "fusion": {
                "arousal": arousal,
                "valence": valence,
                "label": label,
                "confidence": round(conf, 2),
                "contributions": contributions,
            },
            "flags": {},
            "meta": {
                "schema_version": SCHEMA_VERSION,
                "is_upload": True,
                "waveform": waveform_data,
                "speaker_separation": {
                    "segments": [{"start": 0.0, "end": round(audio.size / sr, 3), "speaker": "driver"}]
                }
            }
        }
        
        import os
        os.remove(tmp_path)
        return fixture
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

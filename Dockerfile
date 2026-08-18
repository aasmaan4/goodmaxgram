# Hugging Face Space, Docker SDK.
#
# WRITTEN BLIND. There is no Docker on the dev machine, so this cannot be built or run
# locally before pushing, and a Space rebuild costs 15-25 minutes. Every choice below is
# therefore the defensive one: pinned base image, no clever multi-stage, no build step
# that can half-succeed, and the expensive model prefetch gated behind a build arg that
# is OFF by default so the first build is minutes rather than half an hour.

FROM python:3.11-slim

# HF Spaces run the container as uid 1000. Creating the user and owning /app up front
# avoids the classic permission failure where the app cannot write its own cache.
RUN useradd -m -u 1000 user
WORKDIR /app

# HF_HOME MUST be set BEFORE any RUN that touches the Hub, or the prefetch writes to
# /root/.cache, that layer is discarded, and the container re-downloads ~1.2 GB on the
# first request instead — which looks like a hung demo.
ENV HF_HOME=/app/.cache \
    HF_HUB_DISABLE_TELEMETRY=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=7860
RUN mkdir -p /app/.cache && chown -R user:user /app

COPY --chown=user:user backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r /app/backend/requirements.txt

# Optional heavy path. Default 0 keeps the image small and the rebuild fast; the demo
# does not depend on it. Turn on with:  --build-arg PREFETCH_MODELS=1
#
# This used to fetch only AutoFeatureExtractor, which is a few KB of preprocessor JSON and
# none of the weights. backend/app.py's live path loads whisper-base.en AND the audeering
# checkpoint through a custom regression head, so ~1.5 GB still arrived on the first
# /analyze call — precisely the hung demo the HF_HOME comment above guards against.
# snapshot_download warms the same cache blobs from_pretrained later reads, and needs no
# custom EmotionModel class (scripts/ is not copied in until further down).
ARG PREFETCH_MODELS=0
RUN if [ "$PREFETCH_MODELS" = "1" ]; then \
      pip install --no-cache-dir \
        torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu && \
      pip install --no-cache-dir \
        transformers==4.47.1 praat-parselmouth==0.4.5 soundfile==0.12.1 \
        scipy==1.14.1 numpy==2.2.1 && \
      python -c "from huggingface_hub import snapshot_download as d;  ig=['*.msgpack','*.h5','*.onnx','*tf_model*','*flax*'];  d('audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim', ignore_patterns=ig);  d('openai/whisper-base.en', ignore_patterns=ig)" ; \
    else \
      echo "skipping model prefetch (PREFETCH_MODELS=0) — fixtures-only image" ; \
    fi

# Source last: the layers above change rarely, so an app edit rebuilds in seconds.
# scripts/ is needed at runtime — the backend imports the schema validator from it and
# self-checks every fixture on boot.
COPY --chown=user:user backend/  /app/backend/
COPY --chown=user:user scripts/  /app/scripts/
# Mocks, fixtures and features. .dockerignore keeps the heavy, demo-irrelevant parts of
# data/ out — raw OpenF1 cache and clip audio — so this stays small. The backend needs
# no audio: waveform playback is decision D4 (issue #3) and is not settled.
COPY --chown=user:user data/ /app/data/

# The image has no .git, so bake the SHA in:  --build-arg GIT_SHA=$(git rev-parse --short HEAD)
ARG GIT_SHA=unknown
ENV GIT_SHA=${GIT_SHA}

USER user
EXPOSE 7860

# Boot fails loudly if a fixture violates docs/schema.md — that is intentional. A dead
# container is a visible problem; a container serving a malformed payload is not.
CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "7860"]

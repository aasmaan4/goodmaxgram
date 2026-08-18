# Deploying

**One target.** Frontend and API both deploy to the same Vercel project, from `main`.

| | where | status |
|---|---|---|
| Frontend | [goodmaxgram.vercel.app](https://goodmaxgram.vercel.app) | live, git-linked to `main`, auto-deploys on push |
| API | same origin, under `/api` | Python function, `api/index.py` |

## Why not the Hugging Face Space

The original plan was a Docker Space, and most of this repo was built against it —
`Dockerfile`, `backend/requirements.txt`, `docs/space-README.md`, `scripts/11_warm_ping.py`.
**Hugging Face now requires PRO for Docker and Gradio Spaces**; the free tier is Static
only, which cannot run FastAPI. Discovered 2026-08-12, after the Space was created and
pushed to.

Nothing was wasted and nothing was deleted. The backend was already a pure
read-JSON-from-disk service, so it moved hosts in three files. The Dockerfile still
describes a correct image for any host that builds Dockerfiles — Render and Fly both do,
and HF PRO would work unchanged.

What the move bought us, beyond the $9:

* **No cold start.** The free Space slept on inactivity and needed warming before a demo.
  Same origin, no sleep, no ritual.
* **No CORS.** `VITE_API_BASE=/api` is a path, not a host.
* **One deploy.** Frontend and API ship in the same commit, so they cannot drift.

`scripts/11_warm_ping.py` and `make warm` still work against any URL and still re-validate
a served payload against [`schema.md`](schema.md) — useful as a contract check even
without a Space to keep awake.

---

## How it fits together

| file | job |
|---|---|
| [`api/index.py`](../api/index.py) | mounts `backend.app` at `/api`. Vercel serves it as an ASGI function |
| [`api/requirements.txt`](../api/requirements.txt) | `fastapi` only — the served paths need nothing else |
| [`vercel.json`](../vercel.json) | builds `frontend/`, bundles `backend/ scripts/ data/` into the function |

The `includeFiles` glob in `vercel.json` is load-bearing. `backend/fixtures.py` resolves
paths relative to its own location and imports the schema validator out of `scripts/`, so
dropping either from the bundle breaks boot. Fixture validation still runs at import —
a schema violation fails the deploy instead of reaching a client.

## First-time project setup

Both are one-time, and both need the account owner.

**1.** Vercel project → Settings → Build & Deployment → **Root Directory** must be the
repo root, not `frontend/`. `vercel.json` handles the frontend build from there. If it is
set to `frontend`, the `api/` directory and `data/` sit outside the root and never get
deployed.

**2.** Settings → Environment Variables, Production **and** Preview:

| name | value |
|---|---|
| `VITE_API_BASE` | `/api` |
| `VITE_LIVE_API_BASE` | *optional* — origin of a host that carries the models, e.g. `https://<user>-<space>.hf.space` |

Vite inlines env vars at build time, so an existing deployment will not pick this up —
redeploy after adding it.

### Why `Upload Audio` reads `Upload (local only)` in production

Not a flag anyone forgot. Scoring an upload loads torch, `whisper-base.en` and the
audeering SER model — about **1.2 GB**. A Vercel function is capped at **250 MB
unzipped**, so `api/` ships the web layer only and `/analyze` can nothing but `503`
there. No amount of configuration changes that; the models have to live elsewhere.

`VITE_LIVE_API_BASE` is that elsewhere. Set it and only `POST /analyze` is redirected —
every read-only route still comes from `VITE_API_BASE`, so the fast static path is
untouched. Leave it unset and the control keeps saying `Upload (local only)`, which is
the truth rather than a click that always fails.

To stand one up, deploy this repo's image to any host without a 250 MB ceiling.
The Dockerfile is already written for a **Hugging Face Space, Docker SDK** — port 7860,
uid 1000 — so that is the shortest path:

1. Create a Space: **Docker** SDK, blank template. CPU basic works; it is slow but it
   answers.
2. Give that Space's `README.md` the frontmatter HF requires, or it will not boot:

   ```yaml
   ---
   title: Silent Co-Driver API
   sdk: docker
   app_port: 7860
   ---
   ```

3. Push this repo to the Space remote, and set **`PREFETCH_MODELS=1`** as a build arg
   plus **`ENABLE_LIVE=1`** in Settings → Variables. Without the build arg the weights
   are not baked in and the first upload downloads ~1.5 GB inside the request.
4. Confirm `live_inference_enabled: true` on that Space's `/version`, then set
   `VITE_LIVE_API_BASE` to its origin on Vercel and redeploy.

Expect the first build to take 20-30 minutes; the image carries torch and ~1.5 GB of
weights. Locally the same image is:

```bash
docker build --build-arg PREFETCH_MODELS=1 --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t scd .
```

Set `ENABLE_LIVE=1` in that host's environment, confirm `live_inference_enabled: true`
on its `/version`, then put its origin in `VITE_LIVE_API_BASE` and redeploy Vercel.
Cross-origin is already handled: `backend/app.py` mounts `CORSMiddleware` with
`allow_origins=["*"]`, which is why that host can serve a browser on the Vercel domain
even though `/api`'s same-origin argument does not extend to it.

## Verify a deploy

```bash
curl -s https://goodmaxgram.vercel.app/api/version
```

Want `schema_version 1.0.0`, `fixture_source precomputed`, and an empty `schema_warnings`.
Then load the page: the banner should say it is reading live data, not bundled fixtures.

---

## Docker build flags — for a non-Vercel host

Unused by the Vercel deploy. Kept working for Render, Fly, or a PRO Space.

The default image is **fixtures-only**: no torch, no model weights, builds in minutes.
That is deliberate — every demo path reads precomputed JSON from disk, so the demo does
not depend on model weights being present.

```bash
docker build --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t scd .
```

To enable the live `/analyze` path (adds ~1.2 GB and most of the build time):

```bash
docker build --build-arg PREFETCH_MODELS=1 --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t scd .
```

and set `ENABLE_LIVE=1` in that host's environment. `/analyze` returns a clear `503` until
both are done, and `501` until issue #6's ASR work lands.

---

## Before a demo

Vercel functions do not sleep, so there is no warming ritual any more. What is still
worth doing, once, an hour before:

```bash
make warm URL=https://goodmaxgram.vercel.app/api
```

Ctrl-C after the first cycle. It re-validates a served payload against
[`schema.md`](schema.md), so contract drift surfaces there rather than on stage.

---

## Checking what is deployed

`GET /version` answers it without reading a build log:

| field | meaning |
|---|---|
| `git_sha` | which commit is running |
| `fixture_source` | `mock` = fusion layer (#7) has not landed yet · `precomputed` = real output |
| `clips_loaded` | how many fixtures booted |
| `schema_warnings` | soft contract warnings, empty is good |

---

## Two rules

**Never call OpenF1 during a demo.** It is rate-limited (3 req/s, 30 req/min), unofficial,
and every response we need is already cached in `data/context/`. The backend has no
network path to it by design.

**A fixture that violates the schema kills boot.** That is intentional. On Vercel it fails
the deploy; in Docker it kills the container. Either way it is a visible problem, which a
process quietly serving a malformed payload is not.

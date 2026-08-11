# Deploying

Two targets, deployed separately: the **frontend** on Vercel and the **API** on a Hugging
Face Space.

| | where | status |
|---|---|---|
| Frontend | [goodmaxgram.vercel.app](https://goodmaxgram.vercel.app) | live, git-linked to `main`, auto-deploys on push |
| API | HF Space, Docker SDK | **needs a human to create it** — see below |

---

## The Space — needs your account

An agent cannot create this. It needs your Hugging Face login.

**1.** [huggingface.co/new-space](https://huggingface.co/new-space)

| field | value |
|---|---|
| Owner | your account |
| Space name | `silent-co-driver` (anything; it becomes the URL) |
| License | `cc-by-4.0` |
| SDK | **Docker** → **Blank** |
| Hardware | CPU basic (free) |
| Visibility | Public |

**2.** The Space is its own git repo. Push this repo into it:

```bash
git remote add space https://huggingface.co/spaces/<user>/silent-co-driver
```

```bash
git push space main
```

**3.** The Space needs a `README.md` with YAML frontmatter at its root, which is
different from this repo's README. [`docs/space-README.md`](space-README.md) is that file,
ready to use — copy it to `README.md` in the Space repo before pushing, or push and then
edit it in the Space's web UI.

Without that frontmatter the Space will not know to use Docker or port 7860.

**4.** Wait for the build. **15–25 minutes.** There is no Docker on the dev machine, so
the Dockerfile has never been built locally — the first build is the first real test.

**5.** Verify:

```bash
python scripts/11_warm_ping.py https://<user>-silent-co-driver.hf.space --once
```

Expect `health ok`, `schema 1.0.0`, and `served payload validates against docs/schema.md`.

**6.** Wire the frontend to it — Vercel project → Settings → Environment Variables:

| name | value |
|---|---|
| `VITE_API_BASE` | `https://<user>-silent-co-driver.hf.space` |

Then redeploy. The scaffold page will flip from "VITE_API_BASE is not set" to
"reachable".

---

## Build flags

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

and set `ENABLE_LIVE=1` in the Space's variables. `/analyze` returns a clear `503` until
both are done, and `501` until issue #6's ASR work lands.

---

## Before a demo

Free Spaces sleep on inactivity, and a cold start is a full container boot. Start this
about ten minutes before:

```bash
make warm URL=https://<user>-silent-co-driver.hf.space
```

It pings every four minutes *and* re-validates a served payload against
[`schema.md`](schema.md) each cycle, so contract drift surfaces there rather than on
stage.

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

**A fixture that violates the schema kills the container on boot.** That is intentional. A
dead container is a visible problem; one quietly serving a malformed payload is not.

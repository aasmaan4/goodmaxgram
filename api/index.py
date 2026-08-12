"""Vercel Python entrypoint for the API.

Hugging Face moved Docker Spaces behind PRO mid-build, so the API is served from the
same Vercel project as the frontend instead. Nothing about the backend changed: this is
a thin adapter, and `Dockerfile` still works for any host that builds it.

Two consequences worth knowing:

  * The API lives under `/api` on the frontend's own origin, so `VITE_API_BASE=/api`.
    Same origin means no CORS and no sleeping free tier to warm before a demo.
  * Vercel imports `app` from this file and serves it as an ASGI function. There is no
    uvicorn process, so `PORT` and the `if __name__` path in `backend/app.py` are unused
    here.

`backend.fixtures` resolves paths from its own location, so `data/` and `scripts/` must
be bundled with the function — see `includeFiles` in `vercel.json`. Fixture validation
still runs at import, so a schema violation fails the deployment rather than reaching a
client.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI  # noqa: E402 — must follow the sys.path insert

from backend.app import app as backend_app  # noqa: E402

app = FastAPI(title="The Silent Co-Driver API (Vercel)")
app.mount("/api", backend_app)

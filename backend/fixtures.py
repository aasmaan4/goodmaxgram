"""Fixture loading and self-validation.

Every demo path reads from disk. Nothing is computed at request time, nothing calls
OpenF1, nothing loads a model. That is a deliberate constraint from PLAN.md Part 6: the
demo must not be able to fail because a rate-limited unofficial API had a bad minute.

Fixtures are validated against docs/schema.md AT STARTUP, not lazily. A contract
violation should crash the container on boot, where we see it, rather than surface as a
broken panel in front of a judge.

Until the fusion layer (issue #7) produces real per-clip output, the fixture set falls
back to data/mock_response.json and data/mock_session.json. `/version` reports which
source is live, so "is this real?" is answerable from the API rather than by reading the
deploy log.
"""

from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO / "data" / "fixtures"
MOCK_CLIP = REPO / "data" / "mock_response.json"
MOCK_SESSION = REPO / "data" / "mock_session.json"

sys.path.insert(0, str(REPO / "scripts"))
from importlib import import_module

_validator = import_module("03_validate_schema")
validate_clip = _validator.validate_clip
validate_session = _validator.validate_session
SchemaError = _validator.SchemaError


class FixtureStore:
    def __init__(self) -> None:
        self.clips: dict[str, dict] = {}
        self.sessions: dict[str, dict] = {}
        self.source: str = "none"
        self.warnings: list[str] = []

    # -- loading ------------------------------------------------------------

    def load(self) -> "FixtureStore":
        real = sorted(FIXTURES_DIR.glob("clip__*.json")) if FIXTURES_DIR.exists() else []
        if real:
            self.source = "precomputed"
            for path in real:
                self._add_clip(json.loads(path.read_text()), path.name)
            for path in sorted(FIXTURES_DIR.glob("session__*.json")):
                self._add_session(json.loads(path.read_text()), path.name)
        else:
            # No real fixtures yet — serve the mocks so the frontend has a live,
            # schema-valid endpoint to build against. Flagged, not disguised.
            self.source = "mock"
            if MOCK_CLIP.exists():
                self._add_clip(json.loads(MOCK_CLIP.read_text()), MOCK_CLIP.name)
            if MOCK_SESSION.exists():
                self._add_session(json.loads(MOCK_SESSION.read_text()), MOCK_SESSION.name)
        return self

    def reload(self) -> "FixtureStore":
        """Re-read the fixtures directory after something on disk changed.

        C1 writes a new driver-weekend while the API is up, and `load()` cannot be called
        twice: it appends, so the warnings list would grow a duplicate set on every call
        and a fixture deleted on disk would linger in the dicts.

        A fresh store is built first and its state swapped in only once it has loaded, so a
        request that lands mid-reload sees the old fixtures or the new ones, never a
        half-populated index. Every attribute assignment here is a single bytecode store,
        which under the GIL is as atomic as this needs to be — there is one writer, and it
        is the ingest worker.
        """
        fresh = FixtureStore().load()
        self.clips = fresh.clips
        self.sessions = fresh.sessions
        self.source = fresh.source
        self.warnings = fresh.warnings
        return self

    def _add_clip(self, payload: dict, origin: str) -> None:
        try:
            self.warnings += [f"{origin}: {w}" for w in validate_clip(payload, origin)]
        except SchemaError as exc:
            raise RuntimeError(f"fixture {origin} violates docs/schema.md: {exc}") from exc
        self.clips[payload["identity"]["clip_id"]] = payload

    def _add_session(self, payload: dict, origin: str) -> None:
        try:
            self.warnings += [f"{origin}: {w}" for w in validate_session(payload, origin)]
        except SchemaError as exc:
            raise RuntimeError(f"fixture {origin} violates docs/schema.md: {exc}") from exc
        ident = payload["identity"]
        self.sessions[self._key(ident["session_key"], ident["driver_number"])] = payload

    @staticmethod
    def _key(session_key: int, driver_number: int) -> str:
        return f"{session_key}/{driver_number}"

    # -- reads --------------------------------------------------------------

    def clip(self, clip_id: str) -> dict | None:
        return self.clips.get(clip_id)

    def session(self, session_key: int, driver_number: int) -> dict | None:
        return self.sessions.get(self._key(session_key, driver_number))

    # Keep in step with the catalog builder in frontend/scripts/sync-fixtures.mjs. These
    # are the same listing seen through two doors: `/clips` when a backend is configured,
    # `catalog.json` when it is not, and api.js swaps one for the other without telling
    # anything downstream. They must therefore agree on SHAPE, not merely on content.
    INDEX_IDENTITY = (
        "clip_id", "driver_id", "driver_number", "driver_acronym", "driver_full_name",
        "team_name", "headshot_url", "grand_prix", "race_id", "session_key",
        "session_date", "message_timestamp_utc", "lap_number",
    )

    def index(self) -> list[dict]:
        """The /clips listing: one clip-shaped summary per clip.

        Thin on purpose — no waveform, no contributions, no per-lap arrays; those arrive
        with the one session on screen. But CLIP-SHAPED, with the real `identity` /
        `fusion` / `context` paths, because that is what every corpus-wide view reads.

        It used to return flat rows (`clip_id`, `label`, `duration_s`, ...). That was fine
        while the client fetched every full fixture up front and only used this to know
        what existed. Once the corpus reached 977 clips that fan-out died with
        ERR_INSUFFICIENT_RESOURCES, and the client switched to reading summaries directly
        — at which point a flat row meant `c.identity` was undefined, `sessionKeyOf` threw
        on the first one, and the dashboard showed its error state for every visitor with
        a backend configured. The offline path survived only because `catalog.json` had
        been built clip-shaped from the start.
        """
        rows = []
        for payload in self.clips.values():
            ident = payload["identity"]
            fusion = payload["fusion"]
            rows.append({
                "identity": {k: ident.get(k) for k in self.INDEX_IDENTITY},
                "fusion": {
                    "label": fusion.get("label"),
                    "arousal": fusion.get("arousal"),
                    "valence": fusion.get("valence"),
                    "confidence": fusion.get("confidence"),
                },
                "context": {"track_position": (payload.get("context") or {}).get("track_position")},
            })
        return sorted(
            rows,
            key=lambda r: (r["identity"]["lap_number"] is None, r["identity"]["lap_number"] or 0),
        )

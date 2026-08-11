"""Keep the HF Space awake, and prove the deployed contract still holds.

Free Spaces sleep on inactivity. A cold start is a container boot, not a warm cache —
long enough that a judge clicking during a demo sees a spinner and assumes it is broken.
Run this in the background from roughly ten minutes before a demo.

It is not only a ping. Every cycle it re-validates a served payload against
docs/schema.md, so drift between the deployed image and the frozen contract surfaces
here rather than in front of an audience.

    python scripts/11_warm_ping.py https://<user>-<space>.hf.space
    python scripts/11_warm_ping.py https://... --interval 240 --once
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from importlib import import_module

_validator = import_module("03_validate_schema")


def get(base: str, path: str, timeout: float) -> tuple[int, dict | None, float]:
    started = time.time()
    url = base.rstrip("/") + path
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read()), time.time() - started
    except urllib.error.HTTPError as exc:
        return exc.code, None, time.time() - started
    except Exception:  # noqa: BLE001 — a sleeping Space refuses the connection outright
        return 0, None, time.time() - started


def cycle(base: str, timeout: float) -> bool:
    status, body, elapsed = get(base, "/health", timeout)
    stamp = time.strftime("%H:%M:%S")
    if status != 200:
        print(f"[{stamp}] health {status or 'no response'} after {elapsed:.1f}s — waking or down")
        return False

    # A cold start shows up as a slow first response, which is exactly the thing this
    # script exists to absorb before it matters.
    note = "  (COLD — this is the latency a judge would have seen)" if elapsed > 5 else ""
    print(f"[{stamp}] health ok in {elapsed:.2f}s{note}")

    status, version, _ = get(base, "/version", timeout)
    if status == 200 and version:
        print(f"           schema {version.get('schema_version')} · "
              f"sha {version.get('git_sha')} · fixtures {version.get('fixture_source')} · "
              f"{version.get('clips_loaded')} clips")
        if version.get("fixture_source") == "mock":
            print("           NOTE: serving MOCK fixtures — the fusion layer (#7) has not landed")
        for warning in version.get("schema_warnings") or []:
            print(f"           schema warning: {warning}")

    # Contract check against a real served payload.
    status, index, _ = get(base, "/clips", timeout)
    if status == 200 and index:
        status, clip, _ = get(base, f"/clips/{index[0]['clip_id']}", timeout)
        if status == 200 and clip:
            try:
                for warning in _validator.validate_clip(clip, "deployed"):
                    print(f"           warning: {warning}")
                print(f"           served payload validates against docs/schema.md")
            except _validator.SchemaError as exc:
                print(f"           CONTRACT VIOLATION: {exc}")
                return False
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("base_url", help="e.g. https://user-space.hf.space")
    ap.add_argument("--interval", type=float, default=240.0, help="seconds between pings")
    ap.add_argument("--timeout", type=float, default=90.0, help="a cold boot is slow; be patient")
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()

    print(f"warming {args.base_url} every {args.interval:.0f}s (ctrl-c to stop)")
    if args.once:
        sys.exit(0 if cycle(args.base_url, args.timeout) else 1)
    try:
        while True:
            cycle(args.base_url, args.timeout)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()

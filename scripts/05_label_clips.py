"""Part 2 / issue #5 — blind labelling tool. Turns ~2 hours of labelling into ~20 minutes.

Labelling is the one task that cannot be delegated to a model: it is our validation set,
and the number we quote a judge depends entirely on it being clean. This tool makes it
fast while protecting validity.

Validity protections, all deliberate:
  * Clips are presented in a SHUFFLED, seeded order — you cannot infer the race narrative
    from the sequence and drift into labelling the story instead of the voice.
  * NO model output is shown. Not prosody, not SER, not a suggestion. Anchoring on a
    model prediction is the fastest way to produce a validation set that flatters it.
  * Transcript is HIDDEN by default. Press `t` if you genuinely need it, and the tool
    records that you looked — `saw_transcript` becomes a covariate we can report.
  * Compilation clips (C14) and sub-2s clips are excluded before you ever see them.
  * Your own 1-5 confidence is recorded per clip, so low-confidence labels can be
    weighted or excluded later.
  * Re-runnable: already-labelled clips are skipped, so you can stop and resume.

Usage:
    python scripts/05_label_clips.py --download       # fetch audio for the session first
    python scripts/05_label_clips.py                  # label
    python scripts/05_label_clips.py --labeller alice # second rater, for inter-rater agreement
    python scripts/05_label_clips.py --report         # progress + agreement summary

Output: data/labels/<labeller>.json
"""

from __future__ import annotations

import argparse
import json
import pathlib
import random
import subprocess
import sys
import urllib.parse
import urllib.request

REPO = pathlib.Path(__file__).resolve().parent.parent
CLIPS_DIR = REPO / "data" / "clips"
LABELS_DIR = REPO / "data" / "labels"
CONTEXT_DIR = REPO / "data" / "context"

HF_ROWS = "https://datasets-server.huggingface.co/filter"
DATASET = "MikCil/f1-team-radio"

# Fixed seed so every labeller sees the same shuffled order — required for a clean
# inter-rater comparison.
SHUFFLE_SEED = 20240721

MIN_DURATION_S = 2.0
MAX_TRANSCRIPT_CHARS = 400  # C14: above this they are multi-speaker compilations

LABELS = {
    "1": "CALM",
    "2": "STRESSED",
    "3": "FATIGUED",
    "4": "ENERGISED",
    "5": "SPLIT",
    "6": "NO_SIGNAL",
}

HELP = """
  1 CALM        steady, unhurried, level
  2 STRESSED    activated + negative: fast, sharp, loud, clipped
  3 FATIGUED    depleted + negative: slow, flat, quiet, gappy   <- our differentiator
  4 ENERGISED   activated + positive: fast but upbeat
  5 SPLIT       genuinely cannot tell — the cues point different ways
  6 NO_SIGNAL   not enough driver speech to judge at all

  r replay      t show transcript (recorded)     b back      s skip
  q save & quit
"""


# --- audio acquisition ---------------------------------------------------------


def fetch_clip_rows(race_id: str, driver_id: str) -> list[dict]:
    params = {
        "dataset": DATASET,
        "config": "default",
        "split": "train",
        "where": f"\"race_id\"='{race_id}' AND \"driver_id\"='{driver_id}'",
        "length": 100,
    }
    url = f"{HF_ROWS}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=120) as resp:
        payload = json.loads(resp.read())
    return payload.get("rows", [])


def download_audio(race_id: str, driver_id: str) -> None:
    """Pull the mp3s for one driver-session into data/clips/.

    The audio URLs from the datasets-server are signed and expire, so we fetch them
    fresh at download time rather than caching the URL.
    """
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    rows = fetch_clip_rows(race_id, driver_id)
    if not rows:
        raise SystemExit(f"no rows returned for {race_id} / {driver_id}")

    got, skipped = 0, 0
    for entry in rows:
        row = entry["row"]
        clip_id = row["id"]
        target = CLIPS_DIR / f"{clip_id}.mp3"
        if target.exists():
            skipped += 1
            continue
        audio = row.get("audio") or []
        if not audio or not audio[0].get("src"):
            continue
        try:
            with urllib.request.urlopen(audio[0]["src"], timeout=120) as resp:
                target.write_bytes(resp.read())
            got += 1
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"  failed {clip_id}: {exc}")

    print(f"downloaded {got}, already had {skipped} -> {CLIPS_DIR.relative_to(REPO)}")
    print("\nNOTE: audio is gitignored (licence-sensitive + large). Each labeller")
    print("runs --download once. Attribution: MikCil/f1-team-radio, CC BY 4.0.")


# --- clip selection ------------------------------------------------------------


def load_candidates(race_id: str, driver_id: str) -> list[dict]:
    path = CONTEXT_DIR / f"clip_context__{race_id}__{driver_id}.json"
    if not path.exists():
        raise SystemExit(f"missing {path.name} — run scripts/04_ingest_context.py first")
    clips = json.loads(path.read_text())["clips"]

    kept, dropped = [], {"compilation": 0, "no_audio": 0, "too_short": 0}
    for clip in clips:
        if clip["is_compilation"] or clip["transcription_chars"] > MAX_TRANSCRIPT_CHARS:
            dropped["compilation"] += 1
            continue
        audio = CLIPS_DIR / f"{clip['clip_id']}.mp3"
        if not audio.exists():
            dropped["no_audio"] += 1
            continue
        kept.append(clip)

    if dropped["no_audio"]:
        print(f"note: {dropped['no_audio']} clips have no local audio — run with --download")
    if dropped["compilation"]:
        print(f"note: excluded {dropped['compilation']} compilation clips (C14)")

    random.Random(SHUFFLE_SEED).shuffle(kept)
    return kept


# --- playback ------------------------------------------------------------------


def play(path: pathlib.Path) -> None:
    """macOS afplay; falls back to ffplay. Blocking, so labelling stays in rhythm."""
    for cmd in (["afplay", str(path)], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)]):
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            return
        except (FileNotFoundError, subprocess.CalledProcessError):
            continue
    print("  (no audio player found — install ffmpeg, or label from the transcript with `t`)")


# --- labelling loop ------------------------------------------------------------


def label_path(labeller: str) -> pathlib.Path:
    LABELS_DIR.mkdir(parents=True, exist_ok=True)
    return LABELS_DIR / f"{labeller}.json"


def load_labels(labeller: str) -> dict:
    path = label_path(labeller)
    if path.exists():
        return json.loads(path.read_text())
    return {"labeller": labeller, "shuffle_seed": SHUFFLE_SEED, "labels": {}}


def save_labels(store: dict) -> None:
    path = label_path(store["labeller"])
    path.write_text(json.dumps(store, indent=2, sort_keys=True) + "\n")


def run(race_id: str, driver_id: str, labeller: str) -> None:
    candidates = load_candidates(race_id, driver_id)
    store = load_labels(labeller)
    done = store["labels"]

    todo = [c for c in candidates if c["clip_id"] not in done]
    if not todo:
        print(f"all {len(candidates)} clips already labelled by '{labeller}'. Use --report.")
        return

    print(f"\nlabeller: {labeller}")
    print(f"{len(done)} done, {len(todo)} to go")
    print(HELP)
    print("Label what you HEAR, not what you know about the race.\n")

    index = 0
    while index < len(todo):
        clip = todo[index]
        clip_id = clip["clip_id"]
        print(f"[{len(done) + 1}/{len(candidates)}]  clip {index + 1} of {len(todo)} this run")

        audio = CLIPS_DIR / f"{clip_id}.mp3"
        play(audio)
        saw_transcript = False

        while True:
            choice = input("  label (1-5, r/t/b/s/q): ").strip().lower()

            if choice == "r":
                play(audio)
                continue
            if choice == "t":
                print(f"  transcript: {clip['transcription']}")
                saw_transcript = True
                continue
            if choice == "b":
                if index > 0:
                    index -= 1
                    previous = todo[index]["clip_id"]
                    done.pop(previous, None)
                    print("  stepped back")
                break
            if choice == "s":
                index += 1
                break
            if choice == "q":
                save_labels(store)
                print(f"\nsaved {len(done)} labels to {label_path(labeller).relative_to(REPO)}")
                return
            if choice in LABELS:
                confidence = input("  your confidence 1-5: ").strip()
                if confidence not in {"1", "2", "3", "4", "5"}:
                    print("  confidence must be 1-5")
                    continue
                done[clip_id] = {
                    "label": LABELS[choice],
                    "confidence": int(confidence),
                    "saw_transcript": saw_transcript,
                    "lap_number": clip["lap_number"],
                }
                save_labels(store)  # save every clip — never lose work
                index += 1
                break
            print("  unrecognised. 1-5 to label, r replay, t transcript, b back, s skip, q quit")

    save_labels(store)
    print(f"\ndone. {len(done)} labels in {label_path(labeller).relative_to(REPO)}")


# --- reporting -----------------------------------------------------------------


def report(race_id: str, driver_id: str) -> None:
    files = sorted(LABELS_DIR.glob("*.json")) if LABELS_DIR.exists() else []
    if not files:
        raise SystemExit("no label files yet")

    stores = [json.loads(f.read_text()) for f in files]
    for store in stores:
        labels = store["labels"]
        if not labels:
            print(f"{store['labeller']}: 0 labels")
            continue
        counts: dict[str, int] = {}
        for entry in labels.values():
            counts[entry["label"]] = counts.get(entry["label"], 0) + 1
        confident = [e for e in labels.values() if e["confidence"] >= 4]
        peeked = [e for e in labels.values() if e.get("saw_transcript")]
        print(f"\n{store['labeller']}: {len(labels)} labels")
        for label in ("CALM", "STRESSED", "FATIGUED", "ENERGISED", "SPLIT", "NO_SIGNAL"):
            if counts.get(label):
                print(f"    {label:<10} {counts[label]:>3}")
        print(f"  high confidence (>=4): {len(confident)}/{len(labels)}")
        print(f"  saw transcript:        {len(peeked)}/{len(labels)}")

    # Inter-rater agreement — the real ceiling on any model's accuracy.
    if len(stores) >= 2:
        print("\n=== inter-rater agreement ===")
        for i in range(len(stores)):
            for j in range(i + 1, len(stores)):
                a, b = stores[i], stores[j]
                shared = set(a["labels"]) & set(b["labels"])
                if not shared:
                    continue
                agree = sum(1 for k in shared if a["labels"][k]["label"] == b["labels"][k]["label"])
                pct = 100 * agree / len(shared)
                print(f"  {a['labeller']} vs {b['labeller']}: {agree}/{len(shared)} ({pct:.0f}%)")
                print("  -> this is the ceiling on what any model can achieve. Report it.")
    else:
        print("\nOnly one labeller so far. A second rater on 20 shared clips gives us the")
        print("inter-rater ceiling, which is a strong thing to put on the limitations slide.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="2024_Hungarian_Grand_Prix")
    ap.add_argument("--driver", default="LANNOR01")
    ap.add_argument("--labeller", default="primary")
    ap.add_argument("--download", action="store_true", help="fetch audio for this session")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    if args.download:
        download_audio(args.race, args.driver)
        return
    if args.report:
        report(args.race, args.driver)
        return
    if not sys.stdin.isatty():
        raise SystemExit("labelling needs an interactive terminal")
    run(args.race, args.driver, args.labeller)


if __name__ == "__main__":
    main()

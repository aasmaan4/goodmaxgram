"""Measure our own ASR instead of asserting it, and write the agreement back.

WHY THIS EXISTS. `docs/HANDOVER.md` §8 listed "we transcribe the audio" under things this
project must never claim, because the transcripts on screen are the dataset's shipped text
and our own ASR was never built. That is the honest position while nothing has been
measured — but the dataset ships a `transcription` column, and that column is a free
reference. Running Whisper and scoring against it turns an open task into a number.

WHAT THE NUMBER IS, EXACTLY. The dataset's transcripts were produced by Cohere, not by a
human. So this is **agreement with the dataset transcript**, not word error rate against
ground truth, and it must be described that way: two machines can agree and both be wrong.
What it does establish is that our ASR is in the same place as the text the interface has
been showing all along — and, more usefully, where it is not.

WHISPER HALLUCINATES ON RADIO, AND THE DEFAULT SETTINGS INVITE IT. Team radio is short,
band-limited, noisy and full of dead air, which is exactly the condition that sends an
autoregressive decoder into a loop: it emits a plausible phrase and then repeats it until
the length cap. Three settings and one detector, all cheap:

    no_repeat_ngram_size    a 3-gram may appear once, so the loop cannot start
    condition_on_prev_tokens=False   no carry-over between segments to reinforce a loop
    an F1 vocabulary prompt so "box", "DRS", "undercut" are in the decoder's mouth
    a degenerate-output detector that flags anything the settings did not catch

The detector matters more than the settings. Blocking repeats stops the *obvious* failure
and leaves the subtle one — a confident, fluent sentence about nothing — so output far
longer than the clip can carry, or dominated by one repeated phrase, is flagged rather
than trusted.

    python eval/wer.py                     # every scored weekend
    python eval/wer.py --race ... --driver ...
    python eval/wer.py --model openai/whisper-base.en --limit 8
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time
import warnings

import numpy as np

warnings.filterwarnings("ignore")

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
from importlib import import_module  # noqa: E402

_features = import_module("07_extract_features")

CLIPS_DIR = REPO / "data" / "clips"
FEATURES_DIR = REPO / "data" / "features"
REPORT = REPO / "eval" / "asr.md"

DEFAULT_MODEL = "openai/whisper-small.en"

# Finder and iCloud leave "name 2.json" copies beside the originals. They are byte-identical
# duplicates, and globbing them doubles a driver-weekend in every report that discovers
# sessions from disk — the ASR sweep counted 196 clips where the corpus holds 157, and two
# weekends appeared twice in the table with identical numbers. Skip them everywhere a glob
# feeds a measurement.
_COPY_SUFFIX = re.compile(r" \d+$")


def is_copy(path) -> bool:
    return bool(_COPY_SUFFIX.search(path.stem))


# Race radio is a closed vocabulary and Whisper has never heard most of it. Seeding the
# decoder costs nothing and stops "box box" becoming "box, box" or "Bosch".
F1_PROMPT = (
    " Box this lap. DRS enabled. Undercut. Overcut. Delta positive. Tyre deg. "
    "Front left graining. Safety car. Virtual safety car. Yellow flag sector two. "
    "Push now. Lift and coast. Engine mode. Plan B. Pit confirm. Understeer, oversteer."
)

# A 3-gram may appear once. Two identical 3-grams in a ten-second radio call is a loop,
# not speech.
NO_REPEAT_NGRAM = 3

# Speech tops out around 5 words/second, and radio is slower. Anything beyond this per
# second of audio is the decoder writing rather than listening.
MAX_WORDS_PER_SECOND = 5.0

# If one 3-gram accounts for this share of the output, the output is a loop that slipped
# past the n-gram block.
LOOP_SHARE = 0.30


def normalise(text: str) -> list[str]:
    """Lowercase, strip punctuation, collapse whitespace. No stemming, no number words.

    Deliberately plain. A normaliser that rewrites numerals, expands contractions and maps
    synonyms can move a WER by ten points, and every one of those rules is a decision that
    flatters whichever side it was written against.
    """
    text = (text or "").lower()
    text = re.sub(r"[^\w\s']", " ", text)
    return text.split()


def edit_distance(a: list[str], b: list[str]) -> int:
    """Levenshtein over words. Two rows, because the corpus is small but the clips are not."""
    if not a:
        return len(b)
    previous = list(range(len(a) + 1))
    for j, bw in enumerate(b, start=1):
        current = [j]
        for i, aw in enumerate(a, start=1):
            current.append(min(previous[i] + 1, current[i - 1] + 1,
                               previous[i - 1] + (aw != bw)))
        previous = current
    return previous[-1]


def degenerate(text: str, duration_s: float) -> str | None:
    """Why this output should not be trusted, or None.

    Runs even when the decode settings were applied, because they only stop the failure
    mode they were written for.
    """
    words = normalise(text)
    if not words:
        return None
    if duration_s > 0 and len(words) / duration_s > MAX_WORDS_PER_SECOND:
        return f"{len(words)} words in {duration_s:.1f}s — faster than speech"
    if len(words) >= 9:
        grams = [tuple(words[i:i + 3]) for i in range(len(words) - 2)]
        top = max(set(grams), key=grams.count)
        if grams.count(top) / len(grams) > LOOP_SHARE:
            return f"the phrase {' '.join(top)!r} is {grams.count(top)} of {len(grams)} 3-grams"
    return None


def load_asr(model_name: str):
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    processor = WhisperProcessor.from_pretrained(model_name)
    model = WhisperForConditionalGeneration.from_pretrained(model_name).eval()
    prompt_ids = processor.get_prompt_ids(F1_PROMPT.strip(), return_tensors="pt")

    def run(audio: np.ndarray, sr: int) -> str:
        inputs = processor(audio, sampling_rate=sr, return_tensors="pt")
        with torch.inference_mode():
            tokens = model.generate(
                inputs.input_features,
                prompt_ids=prompt_ids,
                # The three anti-loop settings. `condition_on_prev_tokens` off means a
                # hallucinated phrase in one window cannot seed the next.
                no_repeat_ngram_size=NO_REPEAT_NGRAM,
                condition_on_prev_tokens=False,
                num_beams=1,
                max_new_tokens=180,
            )
        text = processor.batch_decode(tokens, skip_special_tokens=True)[0]
        # The prompt is echoed back at the front of the decode; strip it rather than
        # scoring ourselves on our own vocabulary list.
        head = F1_PROMPT.strip()
        return text.replace(head, "").strip()

    return run


def sessions(args) -> list[tuple[str, str]]:
    if args.race and args.driver:
        return [(args.race, args.driver)]
    found = []
    for path in sorted(FEATURES_DIR.glob("segments__*.json")):
        if is_copy(path):
            continue
        race, _, driver = path.stem.replace("segments__", "").rpartition("__")
        found.append((race, driver))
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--race")
    ap.add_argument("--driver")
    ap.add_argument("--limit", type=int, default=0, help="clips per session (0 = all)")
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args()

    targets = sessions(args)
    if not targets:
        raise SystemExit("no segments files — run scripts/09_segment_speakers.py first")

    print(f"loading {args.model} ...")
    started = time.time()
    transcribe = load_asr(args.model)
    print(f"  loaded in {time.time() - started:.1f}s")

    rows, per_session = [], []
    for race, driver in targets:
        path = FEATURES_DIR / f"segments__{race}__{driver}.json"
        clips = json.loads(path.read_text())["clips"]
        if args.limit:
            clips = clips[: args.limit]

        session_rows = []
        for index, record in enumerate(clips, start=1):
            reference = (record.get("transcription") or "").strip()
            source = CLIPS_DIR / f"{record['clip_id']}.mp3"
            if not reference or not source.exists():
                continue
            audio, sr = _features.load_16k_mono(source)
            hypothesis = transcribe(audio, sr)
            ref_words, hyp_words = normalise(reference), normalise(hypothesis)
            if not ref_words:
                continue
            errors = edit_distance(ref_words, hyp_words)
            row = {
                "clip_id": record["clip_id"],
                "race": race,
                "driver": driver,
                "duration_s": round(audio.size / sr, 2),
                "reference": reference,
                "hypothesis": hypothesis,
                "ref_words": len(ref_words),
                "errors": errors,
                "wer": errors / len(ref_words),
                # 1 - WER, floored at 0. This is what `transcript.asr_agreement` in the
                # payload has been carrying as null since the schema was frozen.
                "agreement": max(0.0, 1.0 - errors / len(ref_words)),
                "degenerate": degenerate(hypothesis, audio.size / sr),
            }
            rows.append(row)
            session_rows.append(row)
            print(f"  [{index}/{len(clips)}] {record['clip_id'][-15:]}  "
                  f"WER {row['wer']:.2f}{'  DEGENERATE' if row['degenerate'] else ''}")

        if session_rows:
            # Corpus WER is total errors over total reference words, NOT the mean of the
            # per-clip rates. A four-word clip with one error is 25%; averaging rates lets
            # the shortest clips dominate a number that is supposed to describe the whole.
            total_err = sum(r["errors"] for r in session_rows)
            total_ref = sum(r["ref_words"] for r in session_rows)
            per_session.append({
                "race": race, "driver": driver, "clips": len(session_rows),
                "ref_words": total_ref, "wer": total_err / total_ref,
                "degenerate": sum(1 for r in session_rows if r["degenerate"]),
            })
            sidecar = FEATURES_DIR / f"asr__{race}__{driver}.json"
            sidecar.write_text(json.dumps({
                "model": args.model,
                "clips": {r["clip_id"]: {
                    "hypothesis": r["hypothesis"],
                    "wer": round(r["wer"], 4),
                    "agreement": round(r["agreement"], 4),
                    "degenerate": r["degenerate"],
                } for r in session_rows},
            }, indent=2) + "\n")

    if not rows:
        raise SystemExit("no clips with both audio and a reference transcript")

    report = render(rows, per_session, args)
    print("\n" + report)
    if not args.no_report:
        REPORT.write_text(report)
        print(f"written to {REPORT.relative_to(REPO)}")


def render(rows: list[dict], per_session: list[dict], args) -> str:
    total_err = sum(r["errors"] for r in rows)
    total_ref = sum(r["ref_words"] for r in rows)
    corpus_wer = total_err / total_ref
    flagged = [r for r in rows if r["degenerate"]]

    lines = [
        "# ASR agreement with the dataset transcripts",
        "",
        f"`python eval/wer.py --model {args.model}` over **{len(rows)} clips** and "
        f"**{total_ref} reference words**.",
        "",
        "**This is not a word error rate against ground truth.** The reference is the "
        "dataset's shipped Cohere transcription, which is itself machine output — two "
        "models can agree and both be wrong. What it measures is whether our own ASR lands "
        "in the same place as the text the interface has been displaying, and where it "
        "does not.",
        "",
        f"| | |",
        f"|---|---|",
        f"| Model | `{args.model}` |",
        f"| Corpus WER | **{corpus_wer:.1%}** |",
        f"| Reference words | {total_ref} |",
        f"| Clips | {len(rows)} |",
        f"| Flagged degenerate | {len(flagged)} |",
        "",
        "Corpus WER is total errors over total reference words, not the mean of per-clip "
        "rates: a four-word clip with one error scores 25%, and averaging rates lets the "
        "shortest clips dominate the figure.",
        "",
        "## By driver-weekend",
        "",
        "| Weekend | Clips | Ref words | WER | Degenerate |",
        "|---|---|---|---|---|",
    ]
    for s in sorted(per_session, key=lambda s: s["wer"]):
        lines.append(
            f"| {s['race'].replace('_', ' ')} / {s['driver']} | {s['clips']} | "
            f"{s['ref_words']} | {s['wer']:.1%} | {s['degenerate']} |"
        )

    lines += [
        "",
        "## Decode settings, and why each one is there",
        "",
        f"- `no_repeat_ngram_size={NO_REPEAT_NGRAM}` — a 3-gram may appear once. This is "
        "the block on the classic radio failure, where a short clip decodes as one phrase "
        "repeated to the length cap.",
        "- `condition_on_prev_tokens=False` — no carry-over, so a hallucination in one "
        "window cannot seed the next.",
        "- An F1 vocabulary prompt, stripped from the output before scoring.",
        f"- A degenerate-output detector: more than {MAX_WORDS_PER_SECOND} words per second "
        f"of audio, or a single 3-gram accounting for more than {LOOP_SHARE:.0%} of the "
        "output. It runs regardless of the settings above, because those only stop the "
        "failure they were written for and leave the subtle one — a fluent sentence about "
        "nothing.",
        "",
    ]

    if flagged:
        lines += ["## Flagged outputs", "",
                  "Shown rather than dropped. These are the ones the interface must not "
                  "present as transcripts.", ""]
        for r in flagged[:6]:
            lines += [f"- **{r['clip_id'][-15:]}** ({r['degenerate']})",
                      f"  - reference: {r['reference'][:110]}",
                      f"  - decoded: {r['hypothesis'][:110]}"]
        lines.append("")

    worst = sorted(rows, key=lambda r: -r["wer"])[:3]
    lines += ["## The three worst clips", "",
              "Where a WER number comes from matters more than the number.", ""]
    for r in worst:
        lines += [f"- **{r['clip_id'][-15:]}** — WER {r['wer']:.0%} over {r['ref_words']} words",
                  f"  - reference: {r['reference'][:110]}",
                  f"  - decoded: {r['hypothesis'][:110]}"]

    lines += [
        "",
        "## What this does not settle",
        "",
        "The transcripts in the interface are still the dataset's. This measurement says "
        "our decode path is comparable to them; it does not say either is correct, and it "
        "does not make the text a human reference. A real WER needs a human transcript of "
        "the same clips, which is the same missing ingredient as everywhere else in this "
        "repo — see `docs/labelling.md`.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()

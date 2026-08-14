"""Tests for the comms layer. Plain asserts, no framework.

The first block is the one that matters. `backend/advisor.py` can only ever hurt an
engineer by RESTRICTING comms, so every weak reading must degrade toward OPEN. That is a
safety property, and a safety property gets a test rather than a comment — a later change
that makes `speaker_suspect` fall through to CLOSED would break nothing visible and would
be exactly wrong.

    python eval/test_advisor.py
"""

from __future__ import annotations

import itertools
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from backend import advisor

PASSED, FAILED = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASSED if condition else FAILED).append(name)
    mark = "ok  " if condition else "FAIL"
    print(f"  {mark} {name}" + (f"  — {detail}" if detail and not condition else ""))


def clip(label="STRESSED", confidence=0.9, strain=1.2, effort="strained",
         text="the rear is gone through six", **flags):
    """A scored clip with a state strong enough to close the window, unless a flag says no."""
    return {
        "fusion": {"label": label, "confidence": confidence, "arousal": 1.4,
                   "valence": -0.5, "strain": strain, "effort_quality": effort},
        "flags": {"insufficient_speech": False, "baseline_unstable": False,
                  "speaker_suspect": False, "low_snr": False, **flags},
        "transcript": {"text": text},
    }


# --- the safety property --------------------------------------------------------

print("\nfail-safe: every weak reading degrades to OPEN")

# The control. Without this the rest of the block proves nothing: if the baseline case did
# not close, "it opened" would be true for uninteresting reasons.
check("a strong STRESSED reading does close the window",
      advisor.advise(clip())["radio_window"] == "CLOSED")

DEGRADERS = {
    "insufficient_speech": {"insufficient_speech": True},
    "baseline_unstable": {"baseline_unstable": True},
    "speaker_suspect": {"speaker_suspect": True},
}
for name, flag in DEGRADERS.items():
    out = advisor.advise(clip(**flag))
    check(f"{name} forces OPEN",
          out["radio_window"] == "OPEN" and "degraded" in out["overrides"],
          out["radio_window"])

out = advisor.advise(clip(label="UNCERTAIN"))
check("an UNCERTAIN label forces OPEN", out["radio_window"] == "OPEN", out["radio_window"])

out = advisor.advise(clip(confidence=0.2))
check("confidence below the floor forces OPEN", out["radio_window"] == "OPEN",
      out["radio_window"])

# The combinatorial version. Any subset of degraders, in any combination with any label,
# must never restrict — this is what catches a future branch added above the guard.
worst = []
for label in ("STRESSED", "ENERGISED", "FATIGUED", "CALM", "UNCERTAIN"):
    for r in range(1, len(DEGRADERS) + 1):
        for combo in itertools.combinations(DEGRADERS.values(), r):
            merged = {k: v for flag in combo for k, v in flag.items()}
            got = advisor.advise(clip(label=label, **merged))["radio_window"]
            if got != "OPEN":
                worst.append((label, merged, got))
check("no combination of degraded flags can restrict comms", not worst, str(worst[:3]))

# Every OPEN-by-degradation must say why. A refusal with no reason is a shrug, and the
# engineer has no way to weigh it.
check("a degraded window states its reasons",
      len(advisor.advise(clip(baseline_unstable=True))["window_reason"]) > 40)


# --- A6: the hazard override ----------------------------------------------------

print("\nhazard override")

out = advisor.advise(clip(text="box box, I have no brakes"))
check("a hazard term opens a window the state would have closed",
      out["radio_window"] == "OPEN" and out["overrides"] == ["hazard"], out["radio_window"])
check("the hazard term that fired is reported",
      "no brakes" in out["hazard_terms"], str(out["hazard_terms"]))
check("hazard outranks intent", advisor.classify_intent("I have no brakes") == "hazard")

# Substring matches are the classic way a term list embarrasses itself. "offer" is not
# "off", and a driver saying it must not trip the safety path.
check("hazard matching is on whole words, not substrings",
      not advisor.hazard_terms_in("that offer of a different strategy"),
      str(advisor.hazard_terms_in("that offer of a different strategy")))

# Real transcripts from the corpus. The first hazard list fired on 10 clips and all 10
# were false positives — 7 on the bare word `off`. These are the exact lines that did it,
# kept as a regression set: an over-eager override is one an engineer stops reading, and
# then it is not there when it counts.
FALSE_POSITIVES = [
    "Okay, so you can just drive people off the track then.",
    "I'm going to strike right off the left gearbox here.",
    "Plenty of back off or what? No, it's just the crashes at times.",
    "Let me know when you're ready for me to hit the bridge a bit harder.",
    "Yeah, he committed to the outside, so he knew he would run off.",
    "I got forced off. I was ahead and he just opened the wheel.",
    "I don't know if he went off or not, hard to see from my side.",
    "That is P8. Unfortunately, with the contact with Tsunoda, but good team points.",
]
fired = [line for line in FALSE_POSITIVES if advisor.hazard_terms_in(line)]
check("ordinary narration does not trip the hazard override", not fired, str(fired[:2]))

# The other half of the trade. Cutting the list must not cut the cases it exists for.
TRUE_POSITIVES = [
    "Box box, I have no brakes",
    "There's debris on the exit of turn four",
    "Red flag, red flag",
    "I'm stopping, I'm stopping on track",
    "Safety car, safety car this lap",
    "I've got a puncture, rear left",
]
missed = [line for line in TRUE_POSITIVES if not advisor.hazard_terms_in(line)]
check("real hazard calls still fire", not missed, str(missed))


# --- the ordinary path ----------------------------------------------------------

print("\nwindow by state")

check("STRESSED closes", advisor.advise(clip(text="the balance is bad"))["radio_window"] == "CLOSED")
check("high effort with a strained voice closes",
      advisor.advise(clip(label="ENERGISED", effort="strained", text="pushing now"))
      ["radio_window"] == "CLOSED")
check("high effort with a clean voice does not close",
      advisor.advise(clip(label="ENERGISED", effort="clean", strain=-0.4, text="pushing now"))
      ["radio_window"] == "CAUTION")
check("FATIGUED cautions",
      advisor.advise(clip(label="FATIGUED", effort=None, text="okay"))["radio_window"] == "CAUTION")
check("CALM opens",
      advisor.advise(clip(label="CALM", effort=None, strain=0.1, text="all good"))
      ["radio_window"] == "OPEN")

# The case the strain axis was added for: a composed voice whose voice quality has moved a
# long way from that driver's own normal. Arousal alone cannot see this.
# Neutral words on purpose: a downplay phrase here would raise `under_reporting` instead,
# which is a different (stronger) finding tested further down.
composed = advisor.advise(clip(label="CALM", effort=None, strain=1.9, text="copy that"))
check("strain without arousal still cautions",
      composed["radio_window"] == "CAUTION"
      and "strain_without_arousal" in composed["overrides"], composed["radio_window"])

check("the budget follows the window",
      advisor.advise(clip())["word_budget"] == advisor.WORD_BUDGET["CLOSED"])


# --- B4: tone/content mismatch --------------------------------------------------

print("\nunder-reporting: the words and the voice disagree")

fine = advisor.advise(clip(label="CALM", effort=None, strain=1.8, text="Yeah I'm fine, no problem"))
check("a downplay phrase over a strained voice raises under_reporting",
      "under_reporting" in fine["overrides"] and fine["radio_window"] == "CAUTION",
      str(fine["overrides"]))
check("the phrase that fired is quoted back",
      "i'm fine" in fine["downplay_terms"], str(fine["downplay_terms"]))

# Both halves are needed. The same words over an unstrained voice are just words, and a
# strained voice with no reassurance in it is a different (already-covered) case.
calm_words = advisor.advise(clip(label="CALM", effort=None, strain=0.1, text="Yeah I'm fine"))
check("the same words over an unstrained voice do not fire",
      "under_reporting" not in calm_words["overrides"], str(calm_words["overrides"]))

# The fail-safe outranks it: this is still a reading, and a weak reading restricts nothing.
weak = advisor.advise(clip(label="CALM", effort=None, strain=1.8, text="Yeah I'm fine",
                           speaker_suspect=True))
check("under-reporting still degrades to OPEN on a weak reading",
      weak["radio_window"] == "OPEN", weak["radio_window"])

check("overlapping downplay phrases are not double-reported",
      advisor.downplay_terms_in("I'm fine") == ["i'm fine"],
      str(advisor.downplay_terms_in("I'm fine")))
check("downplay matching is on whole phrases",
      not advisor.downplay_terms_in("the refine setting on the diff"),
      str(advisor.downplay_terms_in("the refine setting on the diff")))


# --- message compression --------------------------------------------------------

print("\nmessage compression")

LONG = ("Okay so I think at this point we're looking at plan B on the hard tyre, and we "
        "want you to box on lap 32 because the degradation is worse than we modelled and "
        "if you could just hold position until then that would be good.")

full = advisor.compress(LONG, 26)
check("a long message is cut to the budget", full["words"] <= 26, str(full["words"]))
check("the compression reports its stages", len(full["stages"]) >= 1)

tight = advisor.compress(LONG, 6)
check("a tighter budget cuts further", tight["words"] <= 6, str(tight["words"]))
check("the number survives the cut", "32" in tight["compressed"], tight["compressed"])
check("the imperative survives the cut", "box" in tight["compressed"].lower(),
      tight["compressed"])

short = advisor.compress("Box this lap.", 26)
check("a message that already fits is untouched",
      short["compressed"] == "Box this lap." and short["fits"] and not short["stages"])
check("an empty message is handled", advisor.compress("", 12)["compressed"] == "")

# Prose with nothing to keep must not come back as a scattering of words out of order.
prose = advisor.compress("The car has felt strange since the very first lap of this stint", 6)
check("prose with no imperative falls back to a head truncation",
      prose["compressed"].startswith("The car has"), prose["compressed"])


# --- summary --------------------------------------------------------------------

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    for name in FAILED:
        print(f"  FAILED: {name}")
    sys.exit(1)

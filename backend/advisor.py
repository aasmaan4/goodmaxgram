"""The comms layer: whether to press the talk button, and how many words fit if you do.

WHY THIS EXISTS, AND WHERE THE BOUNDARY IS. Everything else in this repo stops at "this
moment deserves a human listen". That is honest but it is not yet a decision, and the
engineer still has to make one. This layer makes exactly one: how much radio traffic the
driver can absorb right now. It is about the CHANNEL, not about the driver's quality —
there is no score here, and there will not be one. `PRODUCT.md` draws that line and this
module stays behind it.

The window has three states and a word budget because that is how radio brevity already
works on a pit wall: a full briefing, one instruction with a number, or the instruction
alone. The rules below are keyed on our own axes.

FAIL-SAFE DIRECTION — THE ONE PROPERTY THAT MATTERS. The only power this layer has over an
engineer is to RESTRICT comms. So every uncertainty degrades toward OPEN, never toward
CLOSED: an unstable baseline, a suspect speaker, a refusal, or low confidence all return
the window to how the team already works, and say why. Restricting a call on a reading we
have already admitted is weak is the single failure that could do harm, and
`eval/test_advisor.py` pins it.

This layer is a pure function of a scored clip. It runs no model, touches no audio, and
changes no number in `fusion`. If it is wrong, it is wrong in a file you can delete.
"""

from __future__ import annotations

import re

from backend import fusion

# Radio brevity. A full strategy briefing is about 26 words; 12 is one instruction with a
# number attached; 6 is the instruction alone. These are conventions rather than measured
# quantities and the interface says so.
WORD_BUDGET = {"OPEN": 26, "CAUTION": 12, "CLOSED": 6}


# --- A6: the hazard override ----------------------------------------------------
#
# Safety detection is a literal term match, checked BEFORE anything else and never routed
# through a probabilistic classifier. A model that is 96% accurate on intent is 4% wrong
# about a fire, and the cost of those two errors is not remotely symmetric.
#
# MEASURED, AND THE FIRST VERSION WAS WRONG. The list started with the obvious single
# words — `off`, `hit`, `contact`, `stopped`, `flag`, `damage` — on the reasoning that a
# false hazard only OPENS the radio, which is the safe direction. Run over the corpus it
# fired on 10 clips and **all 10 were false positives**, 7 of them on the word `off`
# alone: "you can just drive people off the track", "plenty of back off", "I got forced
# off", "I don't know if he went off". `hit` caught "ready for me to hit the bridge a bit
# harder"; `contact` caught a post-race debrief.
#
# Safe direction is not the only thing that matters. An override that fires on ordinary
# narration is one an engineer stops reading, and then it is not there when it counts. So
# the list now holds only terms that are unambiguous in race radio: multi-word phrases, or
# single words with no idiomatic use. Bare `off`, `hit`, `contact`, `stopped`, `damage`,
# `oil`, `marshal` and `spun` are deliberately gone — every one of them is ordinary speech.
HAZARD_TERMS = (
    "fire", "smoke", "red flag", "red flagged", "yellow flag", "double yellow",
    "debris", "puncture", "tyre gone", "tire gone", "brakes gone", "no brakes",
    "safety car", "virtual safety car", "i'm stopping", "im stopping", "i've stopped",
    "ive stopped", "stopped on track", "stopped on the track", "car stopped",
    "crash", "crashed", "big one", "is he okay", "is he ok", "water on track",
    "something on track", "car in the wall", "in the wall",
)

# Intent, as a keyword table. Deliberately not a model: this project's claim is that
# nothing here is a black box, and a zero-shot classifier would be the one component
# nobody could audit. Order matters — the first match wins, so the more consequential
# intents are listed first.
INTENT_TERMS = (
    ("physical_strain", ("tired", "exhausted", "cramp", "drink", "hot", "heat",
                         "dehydrated", "neck", "hydration", "can't breathe")),
    ("car_problem", ("understeer", "oversteer", "grip", "balance", "brake", "engine",
                     "gearbox", "vibration", "temperature", "battery", "deploy", "wing",
                     "floor", "bouncing", "tyre", "tire", "degradation", "deg")),
    ("self_blame", ("my fault", "sorry", "i lost it", "my mistake", "i messed",
                    "i screwed", "on me")),
    ("team_friction", ("told you", "why did", "you said", "listen to me", "i said",
                       "that was wrong", "come on guys", "unbelievable")),
    ("information_request", ("what's the", "what is the", "how far", "where am i",
                             "what's my", "gap", "how many", "tell me", "?")),
)


# B4. Phrases that say "nothing to see here". Paired with a strained voice they are the
# most useful disagreement the system can find: drivers downplay problems, and the larynx
# does not. This is only checkable because `strain` is an independent measurement — it
# comes from voice quality, and the words come from the transcript, so the two are not two
# views of the same number.
DOWNPLAY = (
    "i'm fine", "im fine", "i am fine", "it's fine", "its fine", "all good", "all fine",
    "no problem", "no issue", "it's okay", "its okay", "i'm okay", "im okay", "i'm good",
    "nothing wrong", "don't worry", "dont worry", "it's alright", "no worries", "fine",
)


def downplay_terms_in(text: str | None) -> list[str]:
    """Phrases in which the driver says there is no problem. Whole-phrase matches only."""
    if not text:
        return []
    low = text.lower()
    found = [term for term in DOWNPLAY if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", low)]
    # "fine" is a substring of "i'm fine" and would double-report. Keep the longest match
    # that covers each region rather than every match that fires.
    return [t for t in found if not any(t != other and t in other for other in found)]


def hazard_terms_in(text: str | None) -> list[str]:
    """Every hazard term literally present. Returned rather than a bool so the UI can
    show WHICH word opened the radio — an override the engineer cannot inspect is one
    they will learn to distrust."""
    if not text:
        return []
    low = text.lower()
    return [term for term in HAZARD_TERMS if re.search(rf"\b{re.escape(term)}\b", low)]


def classify_intent(text: str | None) -> str:
    """The radio call's subject, from literal terms. `unknown` when nothing matches."""
    if not text:
        return "unknown"
    if hazard_terms_in(text):
        return "hazard"
    low = text.lower()
    for intent, terms in INTENT_TERMS:
        if any(term in low for term in terms):
            return intent
    return "unknown"


# --- the window -----------------------------------------------------------------


def _degrade_reasons(fused: dict, flags: dict) -> list[str]:
    """Every reason this reading is too weak to restrict comms on.

    Each of these is something the project already admits elsewhere. Admitting it in the
    docs and then quietly acting on it anyway would be worse than not admitting it.
    """
    reasons = []
    if flags.get("insufficient_speech"):
        reasons.append("there was not enough readable speech in this transmission")
    if not fusion.is_readable(fused.get("label")):
        reasons.append("the state reading was refused, not produced")
    if (fused.get("confidence") or 0.0) < fusion.CONFIDENCE_FLOOR:
        reasons.append(
            f"confidence {fused.get('confidence')} is below the {fusion.CONFIDENCE_FLOOR} floor"
        )
    if flags.get("baseline_unstable"):
        reasons.append("this driver's baseline is provisional, so the deviation is not reliable")
    if flags.get("speaker_suspect"):
        reasons.append("this segment may not be the driver (C33)")
    return reasons


def radio_window(fused: dict, flags: dict, text: str | None) -> tuple[str, str, list[str]]:
    """OPEN / CAUTION / CLOSED, the reason, and any override that produced it."""
    hazards = hazard_terms_in(text)
    if hazards:
        return "OPEN", (
            f"Safety-critical traffic goes through whatever the driver load. Opened on the "
            f"literal term{'s' if len(hazards) > 1 else ''} "
            f"{', '.join(repr(h) for h in hazards)} — a term match, not a classifier."
        ), ["hazard"]

    weak = _degrade_reasons(fused, flags)
    if weak:
        return "OPEN", (
            "No restriction from this reading: " + "; ".join(weak) + ". Comms stay open "
            "deliberately — restricting a call on a reading this project has already called "
            "weak is the one failure that could do harm."
        ), ["degraded"]

    label = fused.get("label")
    quality = fused.get("effort_quality")
    strain = fused.get("strain") or 0.0

    if label == "STRESSED":
        return "CLOSED", (
            "High activation with negative valence. A non-critical call now competes with "
            "whatever the driver is already dealing with."
        ), []
    if label == "ENERGISED" and quality == "strained":
        return "CLOSED", (
            "High effort and the voice quality is degrading with it. The effort is being "
            "paid for, even though the driver does not sound unhappy about it."
        ), []
    if label == "ENERGISED":
        return "CAUTION", (
            "High effort with a clean voice — this reads as performance, not distress. "
            "Nothing here justifies withholding a call, but keep it short."
        ), []
    if label == "FATIGUED":
        return "CAUTION", (
            "Low activation with negative valence. Keep it short and concrete: a tired "
            "driver's decoding gets worse before their driving does."
        ), []
    downplay = downplay_terms_in(text)
    if strain > fusion.STRAIN_THRESHOLD and downplay:
        return "CAUTION", (
            f"The driver says {', '.join(repr(d) for d in downplay)} while voice quality "
            f"sits {strain:+.2f} above their own normal. The words and the voice disagree, "
            f"and the voice is the channel nobody chooses. Worth a listen before you load "
            f"them with anything."
        ), ["under_reporting"]
    if strain > fusion.STRAIN_THRESHOLD:
        return "CAUTION", (
            "The voice reads composed, but voice quality is well above this driver's own "
            "normal. Drivers downplay load; the larynx does not."
        ), ["strain_without_arousal"]
    return "OPEN", "Close to this driver's normal. Good window for a full briefing.", []


# --- what to say ----------------------------------------------------------------
#
# Keyed on (label, intent). Ordinary race-engineering practice, written as a table so it
# can be argued with rather than buried in branches. Every entry says WHY, because an
# instruction without a reason is one an engineer either follows blindly or ignores.

ACTIONS = {
    ("STRESSED", "car_problem"): (
        "Confirm you have seen it, give one number, then stop.",
        "Acknowledgement removes the driver's need to keep reporting it, and repeating a "
        "report is itself load.",
    ),
    ("STRESSED", "self_blame"): (
        "No data. One short acknowledgement, then leave them alone.",
        "A driver already correcting themselves does not need the correction restated.",
    ),
    ("STRESSED", "team_friction"): (
        "Acknowledge once. Do not defend the call now.",
        "Arguing a strategy call mid-stint spends the driver's attention on the argument.",
    ),
    ("STRESSED", "unknown"): (
        "Hold non-critical traffic until the next clean lap.",
        "The state is elevated and the subject is unclear — the safe default is silence.",
    ),
    ("FATIGUED", "physical_strain"): (
        "Take it at face value: check stint length, hydration and cockpit temperature.",
        "A first-hand report of physical strain needs no vocal corroboration to be acted on.",
    ),
    ("FATIGUED", "car_problem"): (
        "Act on the report as given. Do not ask for more detail.",
        "Asking a fatigued driver to elaborate costs more attention than the detail returns.",
    ),
    ("FATIGUED", "unknown"): (
        "Simplify every remaining call. One instruction at a time.",
        "Fatigue degrades decoding before it degrades driving.",
    ),
    ("ENERGISED", "information_request"): (
        "Answer with the number. No context around it.",
        "They asked, so answer — but at this effort level give data, not conversation.",
    ),
    ("ENERGISED", "unknown"): (
        "Nothing needed. Let them work.",
        "High effort with a clean voice is the state you do not interrupt.",
    ),
    ("CALM", "car_problem"): (
        "Good window to debrief the issue properly and agree a plan.",
        "Spare capacity is when a complicated conversation is cheapest.",
    ),
    ("CALM", "unknown"): (
        "Normal comms.",
        "Nothing in this transmission changes how you would already be working.",
    ),
}

HAZARD_ACTION = (
    "Send the safety call now, in the fewest words that carry it.",
    "Safety overrides load management. The message still has to fit the driver's capacity, "
    "so send the instruction and leave the explanation for later.",
)

DEGRADED_ACTION = (
    "No reading to act on. If you need to know, ask — one closed question.",
    "The tool surfaced this moment and declined to draw a conclusion from it, which is the "
    "honest outcome and not a failure. But \"no reading\" is not the same as \"nothing to "
    "do\": the cheapest way to find out is a question the driver can answer in one word "
    "while driving — \"tyres okay?\", \"happy with balance?\" — and then listen to the "
    "answer rather than the words. The audio and the transcript are on screen for that.",
)


UNDER_REPORTING_ACTION = (
    "Do not take the reassurance at face value. Ask one closed question, then listen.",
    "The driver has said there is no problem in a voice that is working harder than their "
    "own normal. Drivers who stay articulate under load are the ones whose problems get "
    "missed — that is the whole reason this tool exists.",
)


def action_for(label: str, intent: str, overrides: list[str]) -> dict:
    if "hazard" in overrides:
        headline, rationale = HAZARD_ACTION
    elif "degraded" in overrides:
        headline, rationale = DEGRADED_ACTION
    elif "under_reporting" in overrides:
        headline, rationale = UNDER_REPORTING_ACTION
    else:
        headline, rationale = ACTIONS.get(
            (label, intent),
            ACTIONS.get((label, "unknown"), ("Normal comms.", "No specific rule applies here.")),
        )
    return {"headline": headline, "rationale": rationale}


# --- fitting the message to the budget ------------------------------------------

FILLER = [
    r"\b(okay|ok|so|right|alright|now then|well)\b[,\s]*",
    r"\bjust (to let you know|so you know|wanted to say)\b[,\s]*",
    r"\bwe(?:'re| are) (?:looking at|thinking about|going to see|seeing)\b",
    r"\bif you (?:can|could|would)\b",
    r"\bi (?:think|mean|guess|reckon)\b",
    r"\bat this (?:point|stage|moment)\b",
    r"\bas (?:you know|we discussed|it stands)\b",
    r"\b(kind of|sort of|a little bit|a bit of a)\b",
    r"\bplease\b",
]

# Radio brevity: when a message will not fit, the justification goes and the instruction
# stays. These words introduce the part that can be dropped.
SUBORDINATE = r"\b(because|since|which|so that|that's why|as it|while|when|although|though)\b"

# Kept when the message still will not fit: what to do, and the numbers to do it with.
IMPERATIVES = (
    "box", "push", "hold", "stay", "watch", "target", "lift", "save", "attack", "defend",
    "pit", "confirm", "copy", "manage", "charge", "deploy", "check", "switch", "go",
)


def compress(message: str, budget: int) -> dict:
    """Cut `message` to `budget` words, dropping the least load-bearing parts first.

    Three passes, in the order a race engineer would do it by instinct: filler, then
    justification, then everything that is not an instruction or a number. Regex only —
    there is no model here, so the output is inspectable and identical every run.

    Returns the text at each stage so the interface can show what was dropped rather than
    only what survived. An engineer who cannot see the cut will not trust the cutter.
    """
    original = " ".join((message or "").split())
    if not original:
        return {"original": "", "compressed": "", "words": 0, "budget": budget,
                "stages": [], "fits": True}

    stages = []
    text = original
    if len(text.split()) > budget:
        for pattern in FILLER:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE)
        text = " ".join(text.split()).strip(" ,;")
        stages.append({"stage": "filler removed", "text": text})

    if len(text.split()) > budget:
        # Keep everything up to the first subordinate marker: the instruction comes first
        # in radio speech and the reason follows it.
        cut = re.split(SUBORDINATE, text, maxsplit=1, flags=re.IGNORECASE)[0]
        cut = " ".join(cut.split()).strip(" ,;")
        if cut:
            text = cut
            stages.append({"stage": "justification removed", "text": text})

    if len(text.split()) > budget:
        words = text.split()
        kept = [w for w in words
                if w.lower().strip(".,!?") in IMPERATIVES or any(c.isdigit() for c in w)]
        # Falling back to a plain head-truncation is deliberate: a message with no
        # imperative and no number is prose, and the first N words of prose beat a
        # scattering of keywords pulled out of order.
        text = " ".join(kept[:budget]) if len(kept) >= 2 else " ".join(words[:budget])
        stages.append({"stage": "trimmed to instruction", "text": text})

    text = text.strip(" ,;")
    return {
        "original": original,
        "compressed": text,
        "words": len(text.split()),
        "budget": budget,
        "stages": stages,
        "fits": len(original.split()) <= budget,
    }


# --- the entry point ------------------------------------------------------------


def advise(payload: dict) -> dict:
    """The comms block for one scored clip. Pure function of the fixture."""
    fused = payload.get("fusion") or {}
    flags = payload.get("flags") or {}
    text = (payload.get("transcript") or {}).get("text")

    window, reason, overrides = radio_window(fused, flags, text)
    intent = classify_intent(text)

    return {
        "radio_window": window,
        "window_reason": reason,
        "word_budget": WORD_BUDGET[window],
        "intent": intent,
        "hazard_terms": hazard_terms_in(text),
        "downplay_terms": downplay_terms_in(text),
        "overrides": overrides,
        "action": action_for(fused.get("label"), intent, overrides),
        # Named so nobody has to read this file to know what it is not.
        "disclaimer": "A comms-capacity call, not a driver assessment. The engineer decides.",
    }

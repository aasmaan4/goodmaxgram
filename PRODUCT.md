# PRODUCT.md

## Register

**Product.** Design serves the task. This is an instrument someone reads under time pressure,
not a page someone browses.

One qualification: its first audience is a hackathon judge watching a three-minute demo,
often on a projector across a room. So it carries a **demo mode** — the same instrument,
scaled up and narrowed to the moment that matters. Density is the default; legibility is a
toggle.

## What it is

An attention-routing dashboard over real F1 team radio. It surfaces the few moments in a
session where someone should have listened to *how the driver sounds*.

**It is a triage tool, not an emotion classifier.** It does not claim accurate emotion
detection. It claims to route attention and to show its reasoning. Every design decision
follows from that sentence — most importantly, the interface must always be able to say
"I don't know", and must show its evidence next to every claim.

## Users

| | |
|---|---|
| **Primary, real** | A race engineer or performance engineer. Already watching six numbers. Has no spare attention. Needs to know *where to look*, in one glance, with enough evidence to decide whether to act. |
| **Primary, immediate** | A hackathon judge, 3 minutes, possibly on a projector. Needs to grasp what it does, see it work on real data, and find the reason to trust it — fast. |
| **Never** | A team principal using it to evaluate a driver. The output is framed as "someone should listen to this", never as a score, and never as grounds for a disciplinary or contractual decision. This is a hard product boundary, not a disclaimer. |

## The one recommendation it makes

Everything above stops at *"this moment deserves a human listen"*, which is honest and is
also not yet a decision — the engineer still has to make one. So there is exactly one
recommendation in the product, and it is about the **radio channel**, not about the driver:
how much traffic they can absorb right now (`backend/advisor.py`).

This stays inside the boundary above, and the distinction is not a technicality. A comms
window says *"a long call is expensive at this moment"*. A driver score says *"this driver
is worse than that one"*. The first is a property of the channel and can be wrong without
following anyone into a contract negotiation. The second is the thing this project refuses
to build, and adding a 0–100 risk number would be exactly that thing wearing a different
name.

Two rules keep it there:

1. **Every uncertainty degrades toward OPEN, never toward CLOSED.** The only power this
   layer has over an engineer is to *restrict* comms, so restricting on a reading the
   project has already called weak — provisional baseline, suspect speaker, refused
   state, low confidence — is the single failure that could do harm. It is a safety
   property, and `eval/test_advisor.py` pins it rather than trusting a comment.
2. **Safety traffic is a literal term match, never a classifier.** A model that is 96%
   right about intent is 4% wrong about a fire, and those two errors do not cost the same.

## The job

1. Show me the moments worth listening to, ranked, out of a whole session.
2. Show me *why* you flagged each one — the exact contribution of each feature.
3. Tell me when you are not sure, and tell me what would have confounded the reading.
4. Let me hear it myself.
5. Tell me whether this is a moment to be on the radio at all — and let me disagree.

Interpretability is not a feature here, it is the product. The fusion layer is linear
specifically so a contribution *is* `weight × z` — an exact attribution, not an
approximation. The UI's job is to make that exactness visible.

## Personality

**Broadcast-grade. Instrumented. Candid.**

- **Broadcast-grade** — the visual language of live F1 timing graphics: angular, high-contrast,
  colour that carries meaning, numbers that read at distance. Confident, not decorative.
- **Instrumented** — everything on screen is a measurement. If a pixel isn't carrying data or
  making data readable, it should not be there.
- **Candid** — the interface volunteers its own weaknesses. Small n, unstable baseline,
  confounded lap, insufficient speech: these are displayed with the same weight as the
  findings, not buried in a footnote. An instrument that hides its error bars is a toy.

## References

| Reference | The specific thing we want |
|---|---|
| F1 live timing / TV broadcast graphics | Colour as protocol — purple/green/yellow sectors, compound colours. Nobody explains them; they are read instantly. Angular skewed panels, condensed numerals legible at distance. |
| Aircraft primary flight display | Every value has a normal band drawn around it. You see deviation, not just magnitude. |
| Bloomberg Terminal | Density without apology. Assumes an expert. Never pads. |

## Anti-references

- **A generic dark SaaS dashboard.** Rounded cards in a 3×2 grid, one purple accent, a big
  number with a small label under it. If this reads as "analytics product", it has failed.
- **A "mood" or wellness app.** No soft gradients, no rounded pastel emotion bubbles, no
  emoji faces. This measures a person under load; it must not look like it is judging them.
- **A fake-telemetry aesthetic.** No decorative HUD chrome, no scanlines, no fictional
  readouts. Every element on screen maps to a real value in the payload. The interface may
  look like a broadcast; it may never *pretend* to data it does not have.

## Strategic design principles

1. **Never show a label alone.** A quadrant label always appears with its confidence and its
   flags. `docs/schema.md` rule 4 is a UI requirement, not a data note.
2. **Null renders as "—", never as 0.** Prosody legitimately fails on 0.4s of static. A
   missing value that renders as zero is a lie.
3. **Uncertainty is styled, not hidden.** `SPLIT` and `NO_SIGNAL` each get a real visual treatment — as
   considered as the other four, so declining to answer reads as maturity rather than failure.
4. **Evidence is adjacent to every claim.** Contribution bars sit beside the label they
   explain. Confound badges sit on the alert they undermine.
5. **Colour is protocol.** A hue means one thing everywhere: quadrant, compound, flag,
   sector. Never decoration.
6. **The demo must not be able to fail.** Everything is precomputed and served from disk; the
   UI never blocks on inference and never calls a rate-limited API. It works with the backend
   unreachable.

## Accessibility

- WCAG AA: body ≥4.5:1, large text ≥3:1. Verified, not assumed.
- **Colour is never the only channel.** Quadrant carries hue *and* label text *and* position
  on the arousal×valence plane. Compound carries hue *and* letter. This matters doubly here
  because deuteranopia collapses the red/green distinction that F1 graphics lean on.
- Full keyboard operation. Visible focus rings, never `outline: none`.
- `prefers-reduced-motion` honoured on every animation — and this design has a lot of them.
- The waveform is not the only route to the content: transcript text is always present.
<!-- docs-note: wording pass for requirement clarity -->


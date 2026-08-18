# DESIGN.md

Visual system for the dashboard. Strategy and users are in [PRODUCT.md](PRODUCT.md).

## Theme

**Dark. Committed, not restrained.**

The scene that forces it: a pit wall at Hungaroring, 16:00 local, screens under a canopy in
hard sun; and a hackathon room with the lights down and a projector. Both are dark-surround.
A light UI would glare in one and wash out in the other.

Committed rather than restrained because **colour here is protocol, not decoration** — the
same reason F1 timing graphics are saturated. A hue means one thing everywhere.

Committed is now spent rather than merely declared. The ramp below was fully specified long
before any of it reached more than a 3px sliver, and the page read as a grey tool that
happened to be about racing. The quadrant hue carries panel chrome (§Layout), the broadcast
sector ramp carries the lap chart, and the compound markings are filled. No hue was added;
the ones that already meant something are simply visible now.

## Color

OKLCH. The base is a near-black carrying a faint blue tint (broadcast video black, not
neutral grey), which makes the saturated hues sit on it without vibrating.

### Surfaces

| Token | OKLCH | Role |
|---|---|---|
| `--bg` | `oklch(0.145 0.012 250)` | page |
| `--well` | `oklch(0.165 0.012 250)` | inset — transcript, tower rows, tracks, evidence band |
| `--surface` | `oklch(0.185 0.014 250)` | panels |
| `--surface-2` | `oklch(0.225 0.016 250)` | raised, headers |
| `--line` | `oklch(0.38 0.02 250)` | borders — 1.86:1 on `--surface` |
| `--line-bright` | `oklch(0.50 0.022 250)` | active borders — 3.10:1 on `--surface` |

Both line tokens were raised (from `0.30` / `0.42`) for the screenshare case. At `0.30` a 1px
border measures **1.37:1** against `--surface`; a video encoder spends no bits on a
one-pixel edge at that contrast and deletes it, so the panels merge into one grey field.
A projector never showed this, because a projector does not re-encode.

### Ink

| Token | OKLCH | Contrast on `--bg` |
|---|---|---|
| `--ink` | `oklch(0.97 0.005 250)` | 18.1:1 |
| `--ink-2` | `oklch(0.80 0.008 250)` | 10.6:1 |
| `--ink-3` | `oklch(0.70 0.010 250)` | 7.4:1 — floor for body |

`--ink-3` is the muted floor. Nothing dimmer carries text. Placeholders use `--ink-3`, not a
lighter grey. It was raised from `0.64` (5.90:1): the old floor sat just above the 4.5:1
minimum, and a compressed stream needs headroom above the minimum rather than exactly it.

Ratios are WCAG 2.x, measured by rasterising each token and its background through the
browser's own OKLCH pipeline rather than computed from the `L` channel — the two disagree,
and what reaches the encoder is what the browser paints.

### Quadrant — the core semantic ramp

Each state gets a hue that appears nowhere else. Chosen so the four remain distinguishable
under deuteranopia by lightness and hue-angle spread, and backed by label text and by
position on the scatter, so colour is never the only channel.

| State | Token | OKLCH | Reading |
|---|---|---|---|
| STRESSED | `--q-stressed` | `oklch(0.62 0.24 25)` | hot red — activated, negative |
| ENERGISED | `--q-energised` | `oklch(0.76 0.19 62)` | papaya — activated, positive |
| CALM | `--q-calm` | `oklch(0.74 0.14 190)` | cyan — settled |
| FATIGUED | `--q-fatigued` | `oklch(0.58 0.19 295)` | violet — depleted, negative |
| SPLIT | `--q-split` | `oklch(0.62 0.02 250)` | neutral grey — deliberately styled, not absent |
| NO_SIGNAL | `--q-no-signal` | `oklch(0.52 0.01 250)` | dimmer still: nothing was read, so it must not carry a reading's weight |

FATIGUED gets violet rather than a blue-grey on purpose: it is the state the project exists
to surface, and it must not read as "nothing happening".

`--well` was ten literal copies of the same OKLCH value before it was a token. It is a real
rung of the elevation ramp — `--bg` → `--well` → `--surface` → `--surface-2` — not an
incidental shade.

### Quadrant in chrome

Three derived tokens carry the live reading into panel chrome:

| Token | Mix | Role |
|---|---|---|
| `--q-tint` | `--q` 12% into `--surface` | reserved for tinted bodies |
| `--q-tint-2` | `--q` 22% into `--surface-2` | tier-1 panel header |
| `--q-edge` | `--q` 62% into `--line` | tier-1 panel border |

Two things about these are load-bearing and were both found by measurement, not by reading
the CSS:

1. **They are declared on `.shell`, not on `:root`.** A custom property's `var()` references
   are substituted on the element that *declares* it, not on the element that uses it. `--q`
   is an inline style on `.shell`, so a `:root` declaration froze on its fallback and every
   panel wore the neutral refusal grey permanently — silently, because it still rendered.
2. **They mix in `oklab`, not `oklch`.** oklch interpolates the hue *angle* along the shorter
   arc. The surfaces sit at hue 250; mixing 22% papaya (hue 62) into that travels backwards
   through 300 and lands at 288 — violet. The ENERGISED header rendered in FATIGUED's hue, on
   the one panel whose job is to say which state this is. oklab has no angle to take the
   wrong way round.

Also `--f1-red-ink` (`oklch(0.72 0.19 27)`): the brand red measures 4.0:1 on the panel
surfaces, which is fine for a 2px rule or a 2.25rem figure and under the floor for the 12px
caveat beside the CREMA-D number. That caveat is the most important sentence in the evidence
band, so it gets a lightened red rather than a demotion to grey.

### Pace, in broadcast colours

The lap trace is neutral `--ink-3`, with the session-best segment in `--sector-purple` and
each personal-best-when-set segment in `--sector-green`, drawn over the top so the line keeps
its single draw-in. Slower laps are **not** painted `--sector-yellow`, even though that is
the broadcast convention: yellow already means a yellow flag on this same chart, and one hue
may only mean one thing. A key names both colours in words.

### Brand + protocol

| Token | Value | Role |
|---|---|---|
| `--f1-red` | `oklch(0.58 0.235 27)` | brand accent, alert severity `attention` |
| `--papaya` | `oklch(0.76 0.19 62)` | driver identity (McLaren) |
| `--sector-purple` | `oklch(0.62 0.24 305)` | fastest — broadcast convention |
| `--sector-green` | `oklch(0.76 0.20 150)` | personal best |
| `--sector-yellow` | `oklch(0.85 0.17 92)` | slower |

Compound colours follow the real convention (soft red / medium yellow / hard white /
intermediate green / wet blue) and always carry their letter alongside.

## Typography

Contrast axis: **condensed grotesque display + monospace data**. Not two similar sans.

| Role | Token | Family | Notes |
|---|---|---|---|
| Display, headings, panel titles, quadrant labels | `--display` | **Archivo** 600/700 | Broadcast-legible at distance |
| Prose, labels, captions, notes, controls | `--ui` | **Archivo** 400/500 | |
| Numbers, codes, transcripts, timings | `--data` | **JetBrains Mono** 400/500/700 | Tabular by default |

`--ui` and `--display` are one family at different weights, which is a legitimate pairing;
two similar grotesques would not be.

**Mono is scoped to data now.** `body` used to be `--mono`, so a 12px explanatory sentence
arrived with the same typographic weight as a timing readout, and the whole page competed
with itself. The contrast axis still exists — it now falls where the *data* is, which is
where it means something. `.num` / `.tabular` / `code` / `kbd` pin `--data` regardless of
container, which is the mechanism that made the swap safe: every numeric span in the app
already carried `.num`, so prose changed family and not one digit moved.

**Uppercase is rationed.** Twenty-seven rules applied `text-transform: uppercase` with
tracking. When every label shouts, nothing leads. Six keep it, and they are the ones where
capitals carry rank or protocol: `.panel__title`, `.label`, `.comms__window`,
`.evidence__label`, `.constant__label`, `.result__table thead th`. The rest are sentence
case in Archivo 500 at the same size — no words removed, only the shouting. Controls that
lost their capitals took `font-weight: 500` so they still read as controls.

Fixed rem scale, not fluid — product register. Ratio 1.2.

`0.75 · 0.8125 · 0.875 · 0.9375 · 1 · 1.125 · 1.375 · 1.75 · 2.25 · 3rem`

The small end starts one notch higher than it did (`0.6875 · 0.75 · 0.8125 · 0.875`). **12px
is the floor**, in SVG chart labels as well as in text. Sixty-nine rules carried real content
at the old 11px floor, and chart ticks sat at 9px; at screenshare bitrates mono glyph
interiors close up there and `8`/`6`/`5` stop being separable.

Demo mode multiplies the root scale by 1.25, and scales `--s-3`/`--s-4`/`--s-5` by the same
factor. It does not change the ratio or the layout. Spacing used to stay fixed while the type
grew, which made panels denser exactly when they were being asked to be more legible.

**The root font-size does not transition.** `html` carried `transition: font-size`, which
left a transition permanently in flight on the root: every rem resolves against that value,
so each interpolated frame invalidated the layout that fed it and the transition never
reached its end. Demo mode's 1.25× therefore never applied at all — `--s-3/4/5` moved,
because they are px, while the type stayed at 16px, which is the exact inversion of what
demo mode is for. Measured: with the transition, computed root font-size stays 16px
indefinitely under `data-demo="on"`; without it, 20px immediately. Instant is also correct
for the same reason the Story Mode scroll is instant — a 420ms reflow of the whole page is a
full-frame smear on a screenshare, and the toggle is a presenter action.

- All numeric readouts: `font-variant-numeric: tabular-nums`. Non-negotiable — digits must
  not jitter as values update in Replay Mode.
- Display letter-spacing floor `-0.03em`.
- Transcripts cap at 68ch.

## Layout

12-column grid, 16px gutters, max 1600px.

```
┌─ TIMING BAR ───────────────────────────────────────────────┐
├─ waveform + transcript (7 cols) ─┬─ state + confidence (5) ─┤
│                                   ├─ contribution bars ─────┤
├─ arousal x valence scatter (5) ──┼─ alerts (7) ─────────────┤
├─ lap chart + context strip (12) ─────────────────────────────┤
└─ attribution footer ─────────────────────────────────────────┘
```

Below 1100px: single column, waveform first. Responsive behaviour is **structural** —
panels stack and the lap chart scrolls horizontally. Type does not fluidly shrink.

Panels are angular, not rounded: 2px radius, and the header of each panel is a skewed
parallelogram (`clip-path`). **Cards are not nested.**

Grid gap is a rhythm, not a number: `--s-5` between major rows, `--s-3` within a column's
stack. At a uniform 16px nothing grouped, which is most of why a dense page read as busy.

### Panel tiers

Ten panels carried identical chrome, so *Driver state* — the verdict this product exists to
deliver — ranked exactly with *Race context*, and the eye had nowhere to start.

| Tier | Panels | Chrome |
|---|---|---|
| 1 | Driver state, Alerts, Comms | 3px `--q` top edge, `--q-tint-2` header, `--s-5` body, `--t-xs` title |
| 2 | everything else | as before |
| 3 | caveats, notes, attribution, disclaimers | no frame: indent rule, `--t-3xs`, `--ink-3` |

Tier 1 recolours with the reading — stepping down the tower from ENERGISED to FATIGUED
visibly changes the instrument, before a word is read. The accent is a **top** edge, never a
leading stripe.

Two exceptions, both deliberate:

- **Comms takes tier 1's size but not its colour.** Wearing the quadrant hue would say the
  comms window *is* the driver state, which is the one inference this panel exists to refuse
  — a STRESSED reading on a provisional baseline *opens* the window. It keeps the flag-track
  ramp.
- **`.panel__meta` is `--ink-2` at tier 1.** The `.tower__clock` case one surface over:
  `--ink-3` clears 4.5:1 on the plain header and measures 4.39–4.41 on the tinted one under
  papaya and cyan. Two states out of five would have failed silently.

Tier 3 keeps every word. Only the frame goes — a boxed footnote ranks with the data it
qualifies.

## Motion

Broadcast energy lives here rather than in gratuitous colour.

| Motion | Duration | Curve |
|---|---|---|
| State transitions, hovers | 160ms | `cubic-bezier(0.16, 1, 0.3, 1)` |
| Panel header sweep on data change | 420ms | ease-out-expo |
| Contribution bars growing | 520ms, staggered 40ms | ease-out-quart |
| Scatter point settle | 600ms | ease-out-expo |
| Replay Mode playhead | linear, driven by time |

**Tier-1 chrome does not crossfade, deliberately.** Those colours are `color-mix()` over a
custom property that changes with the selection, and a transition on that pins the property
at its interpolated value — measured, every state after the first rendered the same frozen
colour. The panel header sweep already marks the change, so the crossfade was never
load-bearing, and a panel showing the wrong quadrant is a correctness bug in an instrument
whose entire claim is that one hue means one thing.

Rules:
- Only `transform`, `opacity`, `clip-path`, `filter`. Never animate layout properties.
- No bounce, no elastic.
- **Content is visible by default.** Reveals enhance an already-rendered element; visibility
  is never gated on a transition that a headless renderer or a background tab will not fire.
- `prefers-reduced-motion: reduce` → all of the above become instant or a 100ms crossfade.
  The playhead still moves; it is information, not decoration.

## Components

Every interactive element ships default / hover / focus-visible / active / disabled.

- **Focus**: 2px `--papaya` ring at 2px offset. Never removed.
- **Loading**: skeletons matching the panel's real shape. No centred spinners.
- **Empty**: teaches the interface — says what would appear and how to make it appear.
- **Error**: states what failed, whether it is retryable, and what still works. The backend
  being unreachable is a designed state, not a crash: the UI falls back to bundled fixtures
  and says so.

## The kerb

The racing gesture used to be a 1px diagonal rake tiled across the whole viewport: constant
low-amplitude noise behind every chart, and bits a screenshare encoder spends on a grid it
can never resolve. It is spent twice now, concentrated — a 6px red/white rumble strip along
the top of the session bar and the methodology bar, and once more above the attribution
footer, closing the page. 22px blocks, because an encoder keeps an edge that wide and kept
nothing at 1px. `--kerb` in `tokens.css`; hidden in print.

## Z-index scale

`base 0 · raised 10 · sticky 100 · overlay 200 · modal 300 · toast 400 · tooltip 500`
<!-- docs-note: design constraints wording reviewed -->


# DESIGN.md

Visual system for the dashboard. Strategy and users are in [PRODUCT.md](PRODUCT.md).

## Theme

**Dark. Committed, not restrained.**

The scene that forces it: a pit wall at Hungaroring, 16:00 local, screens under a canopy in
hard sun; and a hackathon room with the lights down and a projector. Both are dark-surround.
A light UI would glare in one and wash out in the other.

Committed rather than restrained because **colour here is protocol, not decoration** — the
same reason F1 timing graphics are saturated. A hue means one thing everywhere.

## Color

OKLCH. The base is a near-black carrying a faint blue tint (broadcast video black, not
neutral grey), which makes the saturated hues sit on it without vibrating.

### Surfaces

| Token | OKLCH | Role |
|---|---|---|
| `--bg` | `oklch(0.145 0.012 250)` | page |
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
| UNCERTAIN | `--q-uncertain` | `oklch(0.62 0.02 250)` | neutral grey — deliberately styled, not absent |

FATIGUED gets violet rather than a blue-grey on purpose: it is the state the project exists
to surface, and it must not read as "nothing happening".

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

| Role | Family | Notes |
|---|---|---|
| Display, headings, timing numerals | **Archivo** (600/700, `font-stretch` condensed where available) | Broadcast-legible at distance |
| Data, labels, transcripts, code | **JetBrains Mono** (400/500/700) | Pinned by PLAN.md. Tabular by default |

Fixed rem scale, not fluid — product register. Ratio 1.2.

`0.75 · 0.8125 · 0.875 · 0.9375 · 1 · 1.125 · 1.375 · 1.75 · 2.25 · 3rem`

The small end starts one notch higher than it did (`0.6875 · 0.75 · 0.8125 · 0.875`). **12px
is the floor**, in SVG chart labels as well as in text. Sixty-nine rules carried real content
at the old 11px floor, and chart ticks sat at 9px; at screenshare bitrates mono glyph
interiors close up there and `8`/`6`/`5` stop being separable.

Demo mode multiplies the root scale by 1.25, and scales `--s-3`/`--s-4`/`--s-5` by the same
factor. It does not change the ratio or the layout. Spacing used to stay fixed while the type
grew, which made panels denser exactly when they were being asked to be more legible.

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
parallelogram (`clip-path`), the one borrowed broadcast gesture. **Cards are not nested.**

## Motion

Broadcast energy lives here rather than in gratuitous colour.

| Motion | Duration | Curve |
|---|---|---|
| State transitions, hovers | 160ms | `cubic-bezier(0.16, 1, 0.3, 1)` |
| Panel header sweep on data change | 420ms | ease-out-expo |
| Contribution bars growing | 520ms, staggered 40ms | ease-out-quart |
| Scatter point settle | 600ms | ease-out-expo |
| Replay Mode playhead | linear, driven by time |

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

## Z-index scale

`base 0 · raised 10 · sticky 100 · overlay 200 · modal 300 · toast 400 · tooltip 500`
<!-- docs-note: design constraints wording reviewed -->


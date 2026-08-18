# UI & Features Roadmap (Problem Statement 1)

> **Status:** Living document. Last updated 2026-08-18.
> **Audience:** Frontend contributors, designers, and project managers.
> **Context:** Based on the requirements outlined in the "Problem Statement 1" brief.

---

## Overview

This roadmap translates the requirements from the Problem Statement 1 brief into actionable frontend and data engineering tasks. The primary goals are to make the dashboard more immersive, improve the legibility of telemetry visualisations, and scale the application to support all drivers across multiple races.

The improvements are broken down into four major epics:

---

## 1. Immersive Driver Selection (The "Character Select" Screen)

**The Challenge:** The current method of choosing a driver and race via a standard dropdown menu feels utilitarian and breaks the immersion of a premium, data-rich dashboard.

**The Solution:** Replace the dropdowns with a highly visual, video-game-style "Character Selection" overlay.

**Implementation Plan:**
* **Full-Screen Initial State:** When the user loads the app, they should be greeted by a full-screen overlay rather than the immediate dashboard.
* **Mac Dock Hover Physics:** The driver cards (showing their helmet/profile) should sit in a row. When the user hovers over them, implement a magnification effect identical to the macOS Dock (e.g., using `framer-motion` or CSS `transform: scale` with adjacent sibling scaling).
* **Race Context:** The race selection should be integrated into this screen visually (e.g., a sleek carousel above or below the drivers).
* **Exit Animation:** Upon clicking a driver, trigger a "cool animation" (e.g., the selected driver's card expands, the others fade out, and the overlay smoothly slides up or fades to zero opacity) to reveal the main dashboard underneath.

> [!NOTE]
> *Mockup of the Character Select screen goes here (Pending image generation)*

---

## 2. Track Map Visual Enhancements ("Where on Track")

**The Challenge:** The current minimap that shows where a radio call took place is difficult to read. The track itself isn't distinct enough, and the exact call locations lack visual emphasis.

**The Solution:** Overhaul the CSS and SVG rendering of the track map for high contrast and immediate readability.

**Implementation Plan:**
* **Dotted Grey Track:** Update the SVG path styling for the circuit. Change the solid line to a thick, full grey, dotted/dashed line (`stroke-dasharray`). This visually separates the "track" from the "data points".
* **Call Emphasis:** The markers indicating where a call occurred must pop. Increase their radius, add a high-contrast stroke, or apply a subtle pulse animation (CSS `@keyframes`) when that specific clip is active.
* **Playback Sync:** When the user clicks the "Play" button on a clip in the attention list, the corresponding dot on the map must immediately highlight to show exactly where the car was at that timestamp.

![Enhanced Track Map](C:\Users\ishaa\.gemini\antigravity-ide\brain\e374369c-d3dc-4222-8798-b7cbc09c25b9\enhanced_track_map_1787007313782.jpg)

---

## 3. "Race Mode" (Replay) Dashboard Integration

**The Challenge:** The detailed "Race Mode" (which scrubs through a timeline and shows all cars moving around the circuit) feels separated from the main dashboard experience.

**The Solution:** Integrate the full timeline scrubber and live track map directly into the main dashboard view.

**Implementation Plan:**
* **Component Integration:** Embed the Replay component (which uses the `906 OpenF1 position samples`) seamlessly into the main dashboard layout, likely replacing or expanding the static "Where on Track" panel.
* **Global State Sync:** Ensure that clicking a clip in the sidebar automatically scrubs the Race Mode timeline to that exact timestamp.
* **Multi-Car Rendering:** Ensure the frontend efficiently renders dots for all cars in the session (not just the selected driver), allowing the user to see the exact track position and traffic conditions when the radio call was made.

![Race Mode Dashboard](C:\Users\ishaa\.gemini\antigravity-ide\brain\e374369c-d3dc-4222-8798-b7cbc09c25b9\race_mode_dashboard_1787007874568.jpg)

---

## 4. Dataset Expansion (All Drivers, Multiple Races)

**The Challenge:** The current dashboard only showcases a limited subset of drivers (e.g., Norris, Verstappen) for a single race (Hungarian GP). The requirement is to support *every* driver in the race, and eventually multiple races.

**The Solution:** Run the backend processing pipeline for the rest of the available dataset.

**Action Plan:**
* **The Data Exists:** As detailed in `docs/improving-the-model.md`, we already have the raw audio and context for **6,144 clips across 68 races and 28 drivers** sitting in our HuggingFace dataset.
* **Immediate Next Step:** Run the ingestion pipeline (`fetch` -> `verify` -> `features` -> `segments` -> `score`) for all 20 drivers in the 2024 Hungarian Grand Prix.
* **Secondary Step:** Expand to other high-value races (e.g., 2024 British GP, 2024 Miami GP) following the priority list established in the model improvement roadmap.
* **Frontend Requirement:** Ensure the new "Character Select" UI dynamically generates its list of drivers and races based on the `session__*.json` fixtures available in the `data/fixtures/` directory, rather than hardcoding them.

---

## Execution Priority

1. **Track Map CSS Fixes:** The fastest win. Update the SVG styling for the dotted grey line and call emphasis today.
2. **Dataset Processing:** Run the backend scripts to generate fixtures for the rest of the Hungarian GP grid. This unblocks the frontend from needing to use mock data.
3. **Character Select Overlay:** Build the new landing experience. This is a purely frontend React/CSS task that significantly elevates the "wow" factor of the app.
4. **Race Mode Integration:** The most complex frontend task, requiring careful state management between the audio player, the timeline scrubber, and the D3/Canvas map rendering.

# 5-Minute Demo Script — Slipstream

Word-for-word, with stage directions. ~750 spoken words plus ~25s of clip audio and pauses.
**[BRACKETS]** = do, don't say.

**Before you stand up:** tick "share sound" · share the browser window, not the desktop · press `D`
if the room is big · load https://goodmaxgram.vercel.app on the Hungarian GP session · have
`#/methodology` open in a second tab for Q&A.

**Two shortcuts worth having in your fingers:** `⌘K` opens the palette — every session, moment and
mode by name, which is how you recover if a question sends you somewhere unplanned. The rail on the
left holds the ranked queue and stays on screen while the stage beside it changes; you never lose
the queue by navigating.

---

## 0:00 — The problem (35s)

> A race engineer on the pit wall is already watching six numbers. Lap deltas, tyre age, weather,
> track status, strategy, gaps.
>
> There's a seventh signal, and nobody has an instrument for it. Team radio doesn't just carry
> *what* a driver says — it carries *how they sound*. And in a busy session that gets noticed in
> hindsight, or it doesn't get noticed at all.
>
> This is Slipstream. It turns real F1 team radio into a ranked queue of the few moments in a race
> where someone should stop reading numbers and listen.
>
> One thing before I show you anything: this is a **triage tool**, not an emotion classifier, and
> never a driver score. It says "this moment deserves a human listen." That's a product boundary,
> not a disclaimer, and I'll come back to it.

---

## 0:35 — Set the scene (20s)

**[Screen on. Dashboard, Hungarian GP. The rail is on the left.]**

> Real data. 2024 Hungarian Grand Prix, Lando Norris, thirty-two radio calls across seventy laps.
> Everything here is precomputed and served from disk — no live inference, no rate-limited API. The
> pipeline is real and reproducible; we just don't run it while you're watching.
>
> That column on the left is the product: the ranked queue, five of eight moments flagged. It stays
> there whatever else I do.

**[Press `S`.]**

---

## 0:55 — Corroboration (35s)

**[Story mode beat 2. Lap 2. The Witnesses panel is on screen.]**

> Lap two, and here's the strongest evidence in this demo.
>
> Nine point six seconds before this call, race control logged: *turn one incident involving car
> one, Verstappen.*
>
> That's a channel that has never heard the audio. Same for the brake and throttle variance
> alongside it — that's car telemetry, it never touches a microphone. A microphone agreeing with a
> timing feed is not circular the way two audio features agreeing would be.
>
> And note what it's measured against: not a global scale, but *his own* baseline from *this*
> weekend. Not "he's loud" — "he's loud for him, today."

**[Press `→` three times to reach beat 5 — or click the last beat directly.]**

---

## 1:30 — Beat 5, the payoff (55s)

**[Beat 5. Lap 70.]**

> Last lap of the race. The words are: *"well done, good load of points, congrats."*
>
> The voice reads **FATIGUED**.

**[Press `P`. Let it play. Say nothing over it.]**

> Text sentiment calls that positive. A categorical emotion model doesn't even have a fatigue class
> to produce that reading. And lap time couldn't have surfaced it, because lap seventy has no
> comparable pace at all.
>
> That's the moment this project exists for.

---

## 2:25 — Why (30s)

**[Point at the contribution bars in the Why panel.]**

> And you can check it. These bars are the reason it read that way — pitch, pitch variability,
> articulation rate, loudness, and the emotion model's own arousal estimate.
>
> The fusion is deliberately **linear**. Each bar is literally weight times z-score, and the bars
> **sum to the number** on the left. This isn't SHAP approximating a black box after the fact — the
> attribution *is* the computation. An engineer has to be able to disagree with one specific term,
> and here they can.

---

## 2:55 — Break it (45s)

**[Scroll to the "Break it" panel, directly under Why. Hand the laptop over if the room allows —
this beat is much stronger performed by the skeptic than by you.]**

> Every project at this event will tell you it's robust. Here's the version you can test.
>
> Four sliders. Added noise, clipping, codec bitrate, truncation. Drag one.

**[Drag truncation to the last stop.]**

> That's a tenth of the transmission left. Watch the confidence — and watch the label go
> **NO SIGNAL**. It stopped answering before it started guessing.
>
> These readings are precomputed, not live: twenty scored variants per clip, built offline, because
> a model load on conference wifi is exactly the kind of thing that fails on stage. And the audio
> the button plays is the *spliced driver audio the scorer actually measured* — you're hearing the
> model's input, not a re-enactment of it.
>
> One at a time, by the way. We swept each perturbation alone and the panel says so, because we
> didn't compute the combinations and won't show you a reading we don't have.

---

## 3:40 — The whole grid (35s)

**[Press `⌘K`, type "race", enter. Or click Race in the rail.]**

> One more view, because the map was the thing that looked most like decoration and isn't.
>
> Twenty cars, real OpenF1 position data, on a circuit traced from the samples themselves — not a
> stored graphic. The radio arrives when it actually did.

**[Let it run five seconds.]**

> Now look at the colours. A call we've scored lights its car in the quadrant colour. Every other
> call lights it **grey** and says *not analysed*. Hungary had a hundred and forty-four radio calls
> and we can read twenty-nine of them.
>
> We could have hidden that ratio. Showing it is the same argument the rest of the instrument
> makes: cars with no position data disappear rather than being interpolated across the pit lane,
> because a guessed car is a lie and a missing one isn't.

---

## 4:15 — The blind pit wall (30s)

**[Press `⌘K` → Dashboard, or click Dashboard in the rail. Then press `B`.]**

> Last thing: what does all of this buy you that a timing screen doesn't?
>
> This is the same session with every voice-derived panel switched off — a conventional pit wall.
>
> **Two of the five flagged moments are not visible here.** Including the one you heard.

**[Pause two seconds. Press `B` again.]**

---

## 4:45 — Close (15s)

> It routes attention, it shows its whole reasoning, it lets you break it on purpose, and it refuses
> to score a human being.
>
> Every uncertainty opens the radio channel rather than closing it — because restricting a call on a
> reading we've already called weak is the one failure that could actually hurt someone. That's a
> tested property, not a comment in the code.
>
> Happy to take questions.

---

## The accuracy question, when it comes

It will, and "Break it" has already done most of the work. Short version:

> For this product there isn't an accuracy number, and that's deliberate — there are no hand labels
> on this corpus, so quoting one would mean inventing a ground truth.
>
> What we validated instead is the instrument. Ninety-four of a hundred and four known-answer tests
> hold: raise the speaker's pitch and the pitch feature must rise, halve the gain and *nothing* may
> change, hand it pure static and it must refuse. The same frozen weights score **ninety percent**
> on the weekend we developed against and **ninety-one** across the six we didn't — held-out level
> with tuned, so nothing is fitted to this demo.
>
> The one real accuracy figure we have is on somebody else's corpus: 73.7% arousal accuracy on
> CREMA-D, and that's actors reading sentences, not drivers on a compressed channel. It's in
> `#/methodology` with everything else.

---

## If you're running long

Cut in this order:
1. The linear-model explanation at 2:25 — shorten to *"the bars sum to the number; the attribution
   is the computation."*
2. The candour paragraph at the end of the race-mode beat. The grey cars make the point without it.
3. The "one at a time" paragraph in Break it.

**Never cut:** the boundary statement at 0:00, beat 5 with the audio, the blind pit wall, and the
`NO SIGNAL` on the truncation slider.

## If you're running short

Add one of these, in this order:
1. **Beat 1, the dispute.** Lap one, a contested position, reads **STRESSED** — the setup that
   makes beat 2's corroboration land harder.
2. **The strain axis.** *"One axis collapses a driver attacking and a driver drowning — both read
   high arousal. So there's a second axis from voice quality: jitter, shimmer, harmonics-to-noise.
   Two clips here both read ENERGISED; strain is what tells them apart."*
3. **A weakness, volunteered.** *"Our speaker separation is letting a second voice through on
   thirteen of sixty-eight clips. We found it by checking, we flag it on screen rather than hiding
   it, and we tested every comfortable explanation before accepting it."*
4. **Any-session mode.** Open the session picker and scroll to the bottom: *"and if you want to know
   whether this works on a weekend we didn't pick — with the API running, that's a race id and a
   driver id, and the pipeline runs end to end. The fixture format is the contract, so a new
   session needs no frontend change at all."* On the bundled demo build the control is visibly
   disabled and says `demo build — precomputed only`, which is the honest state and worth showing
   as one.

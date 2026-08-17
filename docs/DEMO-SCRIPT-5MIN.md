# 5-Minute Demo Script — Slipstream

Word-for-word, with stage directions. ~750 spoken words plus ~25s of clip audio and pauses.
**[BRACKETS]** = do, don't say.

**Before you stand up:** tick "share sound" · share the browser window, not the desktop · press `D`
if the room is big · load https://goodmaxgram.vercel.app on the Hungarian GP session · have
`#/methodology` open in a second tab for Q&A.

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

**[Screen on. Dashboard, Hungarian GP.]**

> Real data. 2024 Hungarian Grand Prix, Lando Norris, thirty-two radio calls across seventy laps.
> Everything here is precomputed and served from disk — no live inference, no rate-limited API. The
> pipeline is real and reproducible; we just don't run it while you're watching.
>
> Left is the product: the ranked queue. Let me take you through three moments.

**[Press `S`.]**

---

## 0:55 — Beat 1, the dispute (25s)

**[Story mode beat 1. Lap 1.]**

> Lap one. A position is contested, and the driver reads **STRESSED** — high activation, negative
> valence.
>
> Note what it's measured against: not a global scale, but *his own* baseline from *this* weekend.
> Every feature is z-scored against that driver's other clips. So this isn't "he's loud" — it's
> "he's loud for him, today."

**[Press `→`.]**

---

## 1:20 — Beat 2, corroboration (35s)

**[Beat 2. Lap 2. The Witnesses panel is on screen.]**

> Lap two. And here's the strongest evidence in this demo.
>
> Nine point six seconds before this call, race control logged: *turn one incident involving car
> one, Verstappen.*
>
> That's a channel that has never heard the audio. Same for the brake and throttle variance
> alongside it — that's car telemetry, it never touches a microphone. A microphone agreeing with a
> timing feed is not circular the way two audio features agreeing would be.

**[Press `→` three times to reach beat 5 — or click the last beat directly.]**

---

## 1:55 — Beat 5, the payoff (55s)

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

## 2:50 — Why (35s)

**[Point at the contribution bars in the Why panel.]**

> And you can check it. These bars are the reason it read that way — pitch, pitch variability,
> articulation rate, loudness, and the emotion model's own arousal estimate.
>
> The fusion is deliberately **linear**. That means each bar is literally weight times z-score, and
> the bars **sum to the number** on the left. This isn't SHAP approximating a black box after the
> fact — the attribution *is* the computation. An engineer has to be able to disagree with one
> specific term, and here they can.

---

## 3:25 — The blind pit wall (35s)

> So what does that buy you that a timing screen doesn't?

**[Press `B`.]**

> This is the same session with every voice-derived panel switched off. This is what a conventional
> pit wall shows you.
>
> **Two of the five flagged moments are not visible here.** Including the one you just heard.

**[Pause two seconds. Press `B` again.]**

---

## 4:00 — Honesty (40s)

> Last thing, because it's the question you're about to ask. **What's our accuracy?**
>
> For this product, there isn't one — and that's deliberate. There are no hand labels on this
> corpus, so quoting an accuracy figure would mean inventing a ground truth.
>
> What we did instead is validate the instrument. Ninety-four of a hundred and four known-answer
> tests hold: raise the speaker's pitch and the pitch feature must rise, flatten their intonation
> and the variability must fall, halve the gain and *nothing* may change, hand it pure static and it
> must refuse to answer.
>
> And the same frozen weights score **ninety percent** on the weekend we developed against, **ninety-one
> percent** across the six we didn't. Held-out level with tuned — nothing here is fitted to this demo.

---

## 4:40 — Close (20s)

> It routes attention, it shows its whole reasoning, and it refuses to score a human being.
>
> Every uncertainty opens the radio channel rather than closing it — because restricting a call on a
> reading we've already called weak is the one failure that could actually hurt someone. That's a
> tested property, not a comment in the code.
>
> Happy to take questions.

---

## If you're running long

Cut in this order:
1. The linear-model explanation at 2:50 — shorten to *"the bars sum to the number; the attribution
   is the computation."*
2. Beat 1. Go straight from the scene-setter to the race-control corroboration.
3. The generalisation figure at 4:00. Keep 94/104.

**Never cut:** the boundary statement at 0:00, beat 5 with the audio, the blind pit wall.

## If you're running short

Add one of these, in this order:
1. **The strain axis.** *"One axis collapses a driver attacking and a driver drowning — both read
   high arousal. So there's a second axis from voice quality: jitter, shimmer, harmonics-to-noise.
   Two clips here both read ENERGISED; strain is what tells them apart."*
2. **A weakness, volunteered.** *"Our speaker separation is letting a second voice through on
   thirteen of sixty-eight clips. We found it by checking, we flag it on screen rather than hiding
   it, and we tested every comfortable explanation before accepting it."*
3. **The comms window.** Click into the Comms panel and type a message — it compresses live to the
   word budget.

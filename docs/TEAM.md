# How we work

Read this before your first commit. It takes two minutes and saves the 4am integration crisis.

**Short version: coordinate in the repo, not in chat.** Chat scrolls away, and at hour 18 nobody
remembers what was agreed at hour 4. Anything that another person needs to know goes in a file or an
Issue.

---

## 1. The coordination surface

We use GitHub only. No extra tool.

| What | Where | Why |
|---|---|---|
| **The plan** | [`PLAN.md`](../PLAN.md) | single source of truth. Tick your checkboxes as you go — that *is* the status report |
| **The contract** | [`docs/schema.md`](schema.md) | frozen. Frontend and backend both build against it |
| **Decisions** | Decision log at the bottom of `PLAN.md` | fill it in the moment you decide, not later |
| **Who's on what** | GitHub Issues, one per part, assigned | prevents two people writing the same file |
| **Blockers** | Issue comment, tagged `blocked` | visible without asking anyone |
| **Progress** | The commit log | that's the point — see rule 3 |

**Why not Slack/Discord/Notion for the substance:** by hour 20 you will be tired and you will trust
whatever is written down. Make sure what's written down is right. Use chat for "I'm pushing in 5
min", use the repo for everything that has consequences.

## 2. Claim work before you start it

**The Issues already exist — one per part of `PLAN.md`.** Assign yourself before you write a line.
If an Issue is already assigned, pick a different one or comment on it.

| # | Issue | Lane |
|---|---|---|
| [#1](../../issues/1) | D1 — confirm the time budget | decision, **blocks scoping** |
| [#2](../../issues/2) | D3 — SER model bake-off | ml |
| [#3](../../issues/3) | D4 — serve audio or peaks only | decision |
| [#4](../../issues/4) | Part 1 — skeleton, mock JSON, deploy hello-world | backend |
| [#5](../../issues/5) | Part 2 — ingest, curation, hand-labelling | data + story |
| [#6](../../issues/6) | Part 3 — inference core | ml |
| [#7](../../issues/7) | Part 4 — fusion + eval | ml |
| [#8](../../issues/8) | Part 5 — correlation + confound control | data |
| [#9](../../issues/9) | Part 6 — FastAPI, fixtures, Docker | backend |
| [#10](../../issues/10) | Part 7 — frontend dashboard | frontend |
| [#11](../../issues/11) | Part 8 — Replay Mode | frontend |
| [#12](../../issues/12) | Part 10 — video, deck, rehearsal | story |

**Start here:** #4 (`data/mock_response.json`) unblocks the entire frontend lane, so it is the highest
priority item in the repo right now. #1 changes how much we attempt, so answer it early.

Suggested ownership split — the parts are deliberately low-overlap:

| Lane | Owns | Parts |
|---|---|---|
| **ML** | inference, prosody, fusion, eval | 3, 4 |
| **Data** | dataset filtering, OpenF1 ingest, joins, correlation | 2, 5 |
| **Backend** | FastAPI, fixtures, Docker, HF Space | 6, 9 |
| **Frontend** | the whole UI, alone | 7, 8 |
| **Story** | clip curation, hand-labelling, deck, video, rehearsal | 2, 10 |

The **Story** lane is the one teams skip and it costs roughly a third of the score. It is not
optional and it is not "whoever has time at the end".

## 3. Branches and commits

- Never commit directly to `main`. Branch, PR, merge.
- Branch names: `part3/whisper-vad`, `part7/waveform`, `docs/schema-tweak`.
- **Push at least once an hour, even if unfinished.** Progress is monitored, and an unpushed branch
  is invisible work. A WIP commit that says `wip: prosody, f0 works, jitter not yet` is worth more
  than a perfect commit that arrives at hour 20.
- Conventional prefixes: `feat:` `fix:` `docs:` `chore:` `wip:` `data:`.
- PRs can be merged by the author. Self-merge is fine at hackathon pace — the PR exists so others
  can *see* the change, not to gate it. Do not sit waiting for a review.
- Exception: **any PR touching `docs/schema.md` needs one other person to look at it**, because it
  breaks other people's work. Say so in the PR title: `BREAKING: schema —`.

## 4. Don't block on each other

The whole plan is designed so nobody waits:

- Frontend builds against [`data/mock_response.json`](../data/mock_response.json) from hour 1 and
  does not need a running backend until Part 9.
- Backend serves precomputed fixtures, so it does not need working models to return valid payloads.
- ML writes results to `data/results/*.json` on disk, so the API layer does not need to import ML code.

If you find yourself waiting on someone, you are working on the wrong part. Go read the cut list in
`PLAN.md` Part 12 and pick something off the critical path.

## 5. Never break these

1. **`main` always runs.** If your merge breaks `main`, fix it or revert it immediately.
2. **No secrets in git.** Tokens go in `.env` (gitignored). `.env.example` documents the keys with
   dummy values. If you commit a token by accident, say so straight away and rotate it — a rewritten
   history with a live token still leaks.
3. **No raw audio in git.** Large and licence-sensitive. See `.gitignore`.
4. **Cache every API response to disk on first fetch.** OpenF1 is rate-limited (3 req/s, 30 req/min)
   and unofficial. It must never be called during the demo.
5. **Never delete someone's file to fix a conflict.** Ask.

## 6. Environment

**Python 3.11 or 3.12. Not 3.14** — torch has no wheels for it and `pip install` will fail
confusingly.

```bash
uv venv --python 3.11 && source .venv/bin/activate
```

Commit `requirements.txt` with pinned versions. If you add a dependency, pin it and say so in the PR
body — an unpinned dep that resolves differently on the Space than on your laptop costs a 20-minute
rebuild to discover.

## 7. Daily rhythm

- **Every hour:** push something.
- **Every ~4 hours:** 5-minute sync. Each person says what's done, what's next, what's blocked.
  Tick the `PLAN.md` boxes together. Nothing else.
- **At the checkpoint hours in `PLAN.md`:** decide out loud whether to cut anything (Part 12).
  Cutting early is cheap. Cutting at hour 22 is not.

## 8. If you are stuck for more than 20 minutes

Say so in the Issue. Someone else has probably hit it. Twenty minutes is the limit — at hackathon
pace, silent struggling is the single most expensive thing anyone does.

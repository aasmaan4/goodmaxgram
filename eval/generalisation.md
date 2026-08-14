# Generalisation across driver-weekends

The label-free answer to *"did you tune the weights to one race?"*

`fusion.AROUSAL_WEIGHTS` and every threshold are frozen and identical for all rows below — the `meta.weights_hash` in each fixture is the receipt. The 2024 Hungarian weekend is the one the project was developed against; every other row is a weekend the thresholds have never seen. If the known-answer response holds on those, the behaviour is a property of the method rather than of the demo session.

| Driver-weekend | Tuned on | Clips | Predictions held | Rate |
|---|---|---|---|---|
| 2023 Mexico City Grand Prix / OSCPIA01 | **no** | 5 | 25/35 | 71% |
| 2023 Miami Grand Prix / MAXVER01 | **no** | 10 | 49/68 | 72% |
| 2023 Monaco Grand Prix / GEORUS01 | **no** | 10 | 63/70 | 90% |
| 2023 United States Grand Prix / LANNOR01 | **no** | 14 | 90/98 | 92% |
| 2024 Hungarian Grand Prix / GEORUS01 | **no** | 3 | 6/21 | 29% ‡ |
| 2024 Hungarian Grand Prix / LANNOR01 | yes | 8 | 46/56 | 82% |
| 2024 Hungarian Grand Prix / LEWHAM01 | **no** | 8 | 47/56 | 84% |
| 2024 Hungarian Grand Prix / MAXVER01 | **no** | 10 | 61/70 | 87% |

‡ Fewer than 4 clips: leave-one-out leaves fewer values than the robust baseline needs, so most features drop out and the row measures the sample size rather than the pipeline. Shown for completeness, excluded from the totals.

**Tuned weekend: 82%. Held-out weekends: 84%** across 6 weekend(s) and 57 clips.

The held-out rate is at or above the tuned one, which at this n says the thresholds are not finely tuned to the demo session rather than that the method is strong.

### Rows that must never regress

Gain invariance and the refusal path held on every weekend.

Same caveat as everywhere else in this repo: this validates the instrument, not the construct. It says the pipeline responds correctly to known inputs on races it was not tuned against. It does not say the arousal axis measures stress.

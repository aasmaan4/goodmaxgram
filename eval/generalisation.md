# Generalisation across driver-weekends

The label-free answer to *"did you tune the weights to one race?"*

`fusion.AROUSAL_WEIGHTS` and every threshold are frozen and identical for all rows below — the `meta.weights_hash` in each fixture is the receipt. The 2024 Hungarian weekend is the one the project was developed against; every other row is a weekend the thresholds have never seen. If the known-answer response holds on those, the behaviour is a property of the method rather than of the demo session.

| Driver-weekend | Tuned on | Clips | Predictions held | Rate |
|---|---|---|---|---|
| 2023 Mexico City Grand Prix / OSCPIA01 | **no** | 5 | 54/65 | 83% |
| 2023 Miami Grand Prix / MAXVER01 | **no** | 10 | 109/128 | 85% |
| 2023 Monaco Grand Prix / GEORUS01 | **no** | 10 | 122/130 | 94% |
| 2023 United States Grand Prix / LANNOR01 | **no** | 14 | 174/182 | 96% |
| 2024 Hungarian Grand Prix / GEORUS01 | **no** | 3 | 24/39 | 62% ‡ |
| 2024 Hungarian Grand Prix / LANNOR01 | yes | 8 | 94/104 | 90% |
| 2024 Hungarian Grand Prix / LEWHAM01 | **no** | 8 | 94/104 | 90% |
| 2024 Hungarian Grand Prix / MAXVER01 | **no** | 10 | 120/130 | 92% |

‡ Fewer than 4 clips: leave-one-out leaves fewer values than the robust baseline needs, so most features drop out and the row measures the sample size rather than the pipeline. Shown for completeness, excluded from the totals.

**Tuned weekend: 90%. Held-out weekends: 91%** across 6 weekend(s) and 57 clips.

The held-out rate is at or above the tuned one, which at this n says the thresholds are not finely tuned to the demo session rather than that the method is strong.

### Rows that must never regress

Gain invariance and the refusal path held on every weekend.

Same caveat as everywhere else in this repo: this validates the instrument, not the construct. It says the pipeline responds correctly to known inputs on races it was not tuned against. It does not say the arousal axis measures stress.

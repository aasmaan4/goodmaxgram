# ASR agreement with the dataset transcripts

`python eval/wer.py --model openai/whisper-base.en` over **157 clips** and **2703 reference words**.

**This is not a word error rate against ground truth.** The reference is the dataset's shipped Cohere transcription, which is itself machine output — two models can agree and both be wrong. What it measures is whether our own ASR lands in the same place as the text the interface has been displaying, and where it does not.

| | |
|---|---|
| Model | `openai/whisper-base.en` |
| Corpus WER | **33.6%** |
| Reference words | 2703 |
| Clips | 157 |
| Flagged degenerate | 0 |

Corpus WER is total errors over total reference words, not the mean of per-clip rates: a four-word clip with one error scores 25%, and averaging rates lets the shortest clips dominate the figure.

## By driver-weekend

| Weekend | Clips | Ref words | WER | Degenerate |
|---|---|---|---|---|
| 2023 Mexico City Grand Prix / OSCPIA01 | 22 | 370 | 19.7% | 0 |
| 2024 Hungarian Grand Prix / LANNOR01 | 31 | 598 | 22.6% | 0 |
| 2023 Miami Grand Prix / MAXVER01 | 20 | 292 | 29.8% | 0 |
| 2023 United States Grand Prix / LANNOR01 | 23 | 490 | 36.9% | 0 |
| 2023 Monaco Grand Prix / GEORUS01 | 22 | 297 | 40.7% | 0 |
| 2024 Hungarian Grand Prix / LEWHAM01 | 14 | 230 | 43.5% | 0 |
| 2024 Hungarian Grand Prix / GEORUS01 | 12 | 115 | 48.7% | 0 |
| 2024 Hungarian Grand Prix / MAXVER01 | 13 | 311 | 50.2% | 0 |

## Decode settings, and why each one is there

- `no_repeat_ngram_size=3` — a 3-gram may appear once. This is the block on the classic radio failure, where a short clip decodes as one phrase repeated to the length cap.
- `condition_on_prev_tokens=False` — no carry-over, so a hallucination in one window cannot seed the next.
- An F1 vocabulary prompt, stripped from the output before scoring.
- A degenerate-output detector: more than 5.0 words per second of audio, or a single 3-gram accounting for more than 30% of the output. It runs regardless of the settings above, because those only stop the failure they were written for and leave the subtle one — a fluent sentence about nothing.

## The three worst clips

Where a WER number comes from matters more than the number.

- **20240721_154855** — WER 250% over 6 words
  - reference: Just feedback on tires, please, George.
  - decoded: Feedback on tyres please, George. Nothing. No, it's time to pace. The slimer, take back for a friendly.
- **20230507_215230** — WER 114% over 7 words
  - reference: Don't move between the width, Fred Weiss.
  - decoded: Got to move the drill with, right by us.
- **20230528_140705** — WER 100% over 4 words
  - reference: How are bright temps?
  - decoded: Power brightups.

## What this does not settle

The transcripts in the interface are still the dataset's. This measurement says our decode path is comparable to them; it does not say either is correct, and it does not make the text a human reference. A real WER needs a human transcript of the same clips, which is the same missing ingredient as everywhere else in this repo — see `docs/labelling.md`.

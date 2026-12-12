# Round 3: model size ceiling and confidence-based suggestion length

Branch `gityeop/r3-structural` (from golden-set). New flag `--confidence-cut P` (off by default). App defaults otherwise.
Times in the summaries come from a shared Mac and are not comparable; the latency section was measured back to back at low load.

## 1. Bigger base models, public dev, app defaults

```
name                       saved first useful hit3 |   chat   work  agent   form midlin axhint
r3-base                     31.3  22.9  41.9  30.0 |   26.2   34.1   25.0   35.4   16.1   39.8
m-kanana15-8b               35.3  23.5  45.9  34.7 |   34.3   35.3   25.0   41.7   22.6   43.0
m-kanana15-8b-q8            35.3  20.6  47.1  32.4 |   34.2   35.9   25.5   38.5   23.1   43.0
m-qwen3-8b                  31.9  20.0  43.9  28.8 |   26.6   34.0   22.2   40.6   24.2   39.3
m-exaone4-1.2b              11.6   5.3  14.7   7.6 |    4.3   14.3    8.3    9.4    8.1   20.1
```

EXAONE 4.0 has no base model (1.2B is instruct; 32B does not fit the memory gate), so it is not a fair ceiling.
Kanana 1.5 8B is the only one near the goal; Q8_0 adds nothing over Q4_K_M.

### Hold-out and kakao (run once, Kanana 1.5 8B Q4_K_M)

```
name                       saved first useful hit3 |   chat   work  agent   form midlin axhint
baseline                    36.3  17.6  45.0  23.0 |   35.2   37.4   16.1   43.4   33.7   42.7
zz-q8-holdout               37.4  20.3  46.2  27.0 |   34.9   40.7   19.4   43.4   31.5   43.1
m8b-all                     39.4  25.7  50.2  32.4 |   40.1   40.7   18.3   44.7   31.5   46.0
```

| | public dev | public holdout | kakao dev | kakao holdout |
|---|---|---|---|---|
| baseline 2.1B Q4_K_M | 31.3 | 36.3 | 3.0 | 4.1 |
| 2.1B Q8_0 | 33.1 | 37.4 | 2.9 | 3.5 |
| 8B Q4_K_M | 35.3 (+4.0) | 39.4 (+3.1) | 4.2 | 4.2 |

The 8B gain holds on hold-out and kakao (unlike the round 1–2 prompt and decoding changes), and is spread over chat, form,
midline and axhint; agent does not move. It is still short of +5 on both splits.

### Latency (2026-12-12 09:48, load about 4, back to back)

| | 2.1B Q4_K_M | 8B Q4_K_M |
|---|---|---|
| one 6-beam step (decode curve, p50) | 14.6 ms | 42.3 ms |
| 2–8 tokens in one batch | 15–17 ms | 41–45 ms |
| typing p50 / p95, first 40 dev rows | 106 / 245 ms | 350 / 705 ms |
| file | 1.3 GB | 4.9 GB |

Speculative decoding with the 2.1B as draft, estimated: the 8B verify batch costs about the same as one 8B step (memory
bound, 41–45 ms for up to 8 tokens; 6 beams × (k+1) tokens is more and could not be measured, assume about 55 ms). With k = 3
draft tokens (3 × 15 ms) and acceptance 0.7 per token, a round yields about 2.5 tokens for about 100 ms, so 40 ms a token
against 42 ms plain 8B and 15 ms for the 2.1B. Even at acceptance 0.8 and k = 4 it is about 36 ms a token. Typing p50 would
land near 250–350 ms, far above the 150 ms goal: the draft model is not cheap enough relative to the 8B on this GPU, and beam
search multiplies the verify batch.

## 2. Confidence-based suggestion length (`--confidence-cut P`, with `--max-words`)

Cut each end-of-line candidate after its last whole word whose running probability stays at or above P. In the eval a
correct shorter suggestion takes one Tab instead of one per word, so a good cut should save keys; a longer limit lets a sure
candidate run on.

```
name                       saved first useful hit3 |   chat   work  agent   form midlin axhint
r3-base                     31.3  22.9  41.9  30.0 |   26.2   34.1   25.0   35.4   16.1   39.8
cc-0.1-w4                   31.6  22.9  41.4  30.0 |   25.3   35.4   24.5   34.9   16.1   41.0
cc-0.2-w4                   30.9  22.9  41.5  30.0 |   25.3   34.2   24.5   35.4   16.1   39.3
cc-0.3-w4                   30.0  22.9  41.9  30.0 |   24.1   34.3   24.5   34.4   16.1   36.3
cc-0.45-w4                  29.6  22.9  42.2  30.0 |   23.9   34.2   24.5   30.7   16.1   36.1
cc-0.6-w4                   29.5  22.9  42.3  30.0 |   23.8   34.3   24.5   29.7   16.1   36.1
cc-0.1-w6                   31.4  24.1  41.2  29.4 |   24.8   35.2   24.1   34.9   14.5   41.6
cc-none-w6                  31.8  24.1  41.8  29.4 |   26.6   34.2   23.6   35.4   14.5   43.2
cc-0.1-w8                   31.2  24.1  41.0  28.8 |   24.8   34.7   24.1   34.9   14.5   41.2
cc-none-w8                  31.5  24.1  41.8  28.2 |   26.6   34.1   23.6   35.4   14.5   41.8

name                A     B    all |  agent axhint   chat   form midlin   work
r3-base             34.1  28.1  31.3 |   25.0   39.8   26.2   35.4   16.1   34.1
cc-0.1-w4           33.8  29.2  31.6 |   24.5   41.0   25.3   34.9   16.1   35.4
cc-0.2-w4           33.3  28.3  30.9 |   24.5   39.3   25.3   35.4   16.1   34.2
cc-0.3-w4           33.0  26.6  30.0 |   24.5   36.3   24.1   34.4   16.1   34.3
cc-0.45-w4          32.5  26.4  29.6 |   24.5   36.1   23.9   30.7   16.1   34.2
cc-0.6-w4           32.5  26.2  29.5 |   24.5   36.1   23.8   29.7   16.1   34.3
cc-0.1-w6           33.2  29.4  31.4 |   24.1   41.6   24.8   34.9   14.5   35.2
cc-none-w6          34.8  28.5  31.8 |   23.6   43.2   26.6   35.4   14.5   34.2
cc-0.1-w8           32.7  29.4  31.2 |   24.1   41.2   24.8   34.9   14.5   34.7
cc-none-w8          34.3  28.4  31.5 |   23.6   41.8   26.6   35.4   14.5   34.1
pick on A -> cc-none-w6, pick on B -> cc-0.1-w6; CV held-out saved 31.0 vs r3-base 31.3
```

2-fold cross-validation inside dev (halves split per bundle by id hash; pick on one half, score the other): held-out 31.0
against 31.3 for the defaults. Cutting at 0.2 or more loses keys everywhere (chat, form, axhint): the cut throws away words
that were right more often than it saves Tabs. Longer limits change the first word on some rows and do not hold across halves.
Not worth a hold-out run. (Grid for w6/w8 at 0.2–0.6 was stopped once w4 showed the trend.)

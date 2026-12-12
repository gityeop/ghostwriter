# Round 5: Kanana 1.5 8B inside the typing budget

Branch `gityeop/r5-light-8b` (from r3-structural). Goal: typing p50 at or under 150 ms with the 8B's quality.
App defaults are unchanged; everything here is a gw-eval flag. Model: `kanana-1.5-8b-base.Q4_K_M.gguf` (round 3).

Result: the 8B meets the budget with flags the engine already had. `--narrow-after 1` (one wide beam step, then a
single beam that stops when unsure) gives typing p50 about 100 ms at the 8B's saved keystrokes. Stronger
quantization does not make the 8B faster on this GPU, and dropping layers needs training.

## 1. Where the 350 ms went

Per request, typing the first 40 dev rows (`--typing --json` now records the split per request):

| | 2.1B Q4_K_M | 8B Q4_K_M |
|---|---|---|
| request p50 | 86 ms | 289 ms |
| tokenize, mean | 0.1 ms | 0.1 ms |
| prompt decode, p50 (new tokens) | 11 ms (3) | 31 ms (3) |
| beam search, p50 (steps) | 61 ms (5) | 175 ms (5) |
| one beam step, mean | 12.2 ms | 33.6 ms |
| everything else, mean | 0.5 ms | 0.5 ms |
| first request of a row (empty cache), p50 | 158 ms | 492 ms |

The prompt cache already reuses the common prefix: a request while typing decodes 1 to 3 new prompt tokens. The time
is the number of decodes (one for the prompt, one per beam step) times the cost of a decode. For the 8B that cost
depends on the batch, in steps (`--decode-curve`): 1 token 22 ms, 2 to 8 tokens 33 to 35 ms, 9 to 16 tokens 57 to
61 ms. So a 6-beam step costs 34 ms, a single-beam step 22 ms, and scoring 30 tokens in one batch over 100 ms.

## 2. Fewer and cheaper decodes (dev, typing run, back to back)

`saved` is deterministic. Times include the first request of each row, which starts with an empty cache.

| setting | saved | p50 | p90 | steps |
|---|---|---|---|---|
| 2.1B defaults | 31.3 | 91 | 173 | 5.4 |
| 2.1B `--narrow-after 1` | 31.7 | 37 | 107 | 3.0 |
| 8B defaults | 35.3 | 322 | 625 | 5.5 |
| 8B `--max-words 2` | 36.4 | 218 | 502 | 4.1 |
| 8B `--max-words 3` | 36.6 | 281 | 557 | 4.9 |
| 8B `--beams 3 --max-words 3` | 36.7 | 254 | 532 | 4.9 |
| 8B `--narrow-after 3` | 35.9 | 179 | 478 | 4.2 |
| 8B `--narrow-after 2` | 35.5 | 142 | 438 | 3.7 |
| 8B `--narrow-after 2 --max-words 2` | 35.5 | 133 | 402 | 3.3 |
| **8B `--narrow-after 2 --max-words 3`** | 36.2 | 140 | 423 | 3.6 |
| 8B `--narrow-after 2 --beams 8` | 35.4 | 145 | 442 | 3.7 |
| 8B `--narrow-after 2 --narrow-stop 0.2` | 35.4 | 156 | 446 | 4.1 |
| 8B `--narrow-after 2 --narrow-stop 0.45` | 34.1 | 129 | 386 | 3.3 |
| **8B `--narrow-after 1`** | 35.6 | 106 | 377 | 3.1 |
| 8B `--narrow-after 1 --max-words 3` | 36.0 | 100 | 356 | 3.0 |
| 8B `--narrow-after 1 --beams 8` | 35.6 | 104 | 366 | 3.1 |
| 8B `--narrow-after 1 --narrow-stop 0.2` | 35.3 | 120 | 407 | 3.7 |
| 8B `--narrow-after 1 --narrow-stop 0.45` | 33.2 | 89 | 318 | 2.6 |
| 8B `--narrow-after 0` (greedy) | 34.7 | 84 | 334 | 2.9 |

Narrowing keeps the saved keystrokes and cuts both the steps and their cost. It costs alternatives: with one beam
after the first step, hit@3 falls (30.0 to 24.7 on dev for `--narrow-after 1`) and the first word is a little less
often right (23.5 to 21.2). `--narrow-after 2 --max-words 3` keeps both (23.5, 28.8) at 140 ms.

## 3. Stronger quantization: no speed, less quality

Quantized from Q8_0 with an importance matrix from public Korean text only (500 app-shaped prompts of round 4's
`ctx12k` and 1,500 lines of round 2's `plainopen40k`; 160 chunks of 512 tokens). First 40 dev rows:

| 8B file | size | saved | one beam step |
|---|---|---|---|
| Q8_0 | 8.5 GB | 36.4 | 41.1 ms |
| Q4_K_M | 4.9 GB | 37.0 | 33.6 ms |
| Q3_K_M | 4.0 GB | 37.0 | 37.6 ms |
| IQ3_M | 3.8 GB | 36.1 | 34.0 ms |
| Q3_K_S | 3.7 GB | 33.2 | 37.8 ms |
| IQ3_XS | 3.5 GB | 34.9 | 32.9 ms |
| Q2_K | 3.2 GB | 32.6 | 33.9 ms |
| IQ2_M | 2.9 GB | 31.1 | 33.9 ms |

A decode is bound by GPU arithmetic, not by memory traffic: a file 40% smaller is no faster. Q3_K_M holds the
quality (full dev 36.1 against 35.3) and saves 0.9 GB of memory; below it the saved keystrokes fall to the 2.1B's.

## 4. Dropping layers: needs training

`eval/light8b/drop_layers.py` copies a GGUF without some blocks. Without recovery training, first 40 dev rows (Q8_0):

| blocks | saved | one beam step |
|---|---|---|
| 32 (all) | 36.4 | 41.1 ms |
| 28 (without 24 to 27) | 19.5 | 35.4 ms |
| 24 (without 20 to 27) | 6.5 | 29.6 ms |

The time falls with the block count as expected, the quality collapses. Not pursued: narrowing already meets the
budget without touching the weights.

## 5. Speculative decoding: the 2.1B drafts, the 8B checks

New flags `--verify-model <gguf>` and `--verify-tokens N`: the 2.1B runs its beam search, then the 8B scores its
candidates in one decode and reorders them (end of line only, `complete` only). The decode holds the prompt tokens the
8B has not cached and the candidates' tokens, each shared prefix once (a token may belong to several sequences).
With a token cap, the tokens nearest the prompt go first and the rest keep the 2.1B's probability.

| setting (full dev) | saved | p50 | p90 |
|---|---|---|---|
| 2.1B alone | 31.3 | 91 | 173 |
| 8B picks the first token only | 31.6 | 108 | 428 |
| 8B scores the best 2 / 3 candidates in full, own decode | 32.2 / 32.7 | 151 / 203 | |
| 8B scores all candidates, one decode (10 tokens p50) | 33.8 | 164 | 562 |
| 8B scores up to 16 tokens | 33.4 | 153 | 538 |
| **8B scores up to 8 tokens** | 33.9 | 123 | 481 |
| the same with the Q3_K_M 8B | 34.3 | 137 | 570 |
| the same, 8 draft beams | 34.0 | 143 | 569 |
| the same, mixing in the 2.1B's probability (weight 0.5 / 1) | 33.0 / 32.5 | | |

The first-token, own-decode and mixing variants were measured and then removed from the code. The rest works
(about 2.6 of the 8B's 4.0 points, one 35 ms decode), but the narrowed 8B alone is better and simpler, and
this needs both models in memory. The p90 is the 8B reading a whole new prompt on the first request of a row.

## 6. Hold-out and kakao (run once, the two bold 8B settings)

| | public dev | public holdout | kakao dev | kakao holdout | typing p50 dev / holdout |
|---|---|---|---|---|---|
| baseline 2.1B | 31.3 | 36.3 | 3.0 | 4.1 | 166 / 156 (older run) |
| 8B defaults (round 3) | 35.3 | 39.4 | 4.2 | 4.2 | 464 / 326 (older run) |
| 8B `--narrow-after 1` | 35.6 | 41.2 | 3.7 | 4.5 | 96 / 102 |
| 8B `--narrow-after 2 --max-words 3` | 36.2 | 39.2 | 4.0 | 4.3 | 140 / 138 |

```
name                       saved first useful hit3 | typing p50 / p95
dev
baseline                    31.3  22.9  41.9  30.0 | 166 / 398
m-kanana15-8b               35.3  23.5  45.9  34.7 | 464 / 1021
r5-8b-na1                   35.6  21.2  41.6  24.7 |  96 / 439
r5-8b-na2w3                 36.2  23.5  41.5  28.8 | 140 / 534
holdout
baseline                    36.3  17.6  45.0  23.0 | 156 / 350
m8b-all                     39.4  25.7  50.2  32.4 | 326 / 761
r5-8b-na1-holdout           41.2  23.0  40.6  27.0 | 102 / 451
r5-8b-na2w3-holdout         39.2  25.7  42.3  32.4 | 138 / 493
```

Final timing with nothing else of this work running (dev typing run, 2026-12-12 18:36, load 4 to 9 from other apps):

| | p50 | p90 | requests after the first of a row, p50 |
|---|---|---|---|
| 2.1B defaults | 94 | 177 | 77 |
| 8B `--narrow-after 1` | 103 | 362 | 91 |
| 8B `--narrow-after 2 --max-words 3` | 138 | 421 | 128 |

Both hold on hold-out and kakao. The p90 is the first request of each row, which reads the whole prompt into an
empty cache (about 430 ms for the 8B, 160 ms for the 2.1B); the app stages the prompt of the focused field before
typing starts, the typing run does not. `useful` drops against the 8B's defaults because suggestions are shorter and
asked for more often.

## Next

- Narrow when the first word is complete instead of after a fixed step, and keep the beams dropped at narrowing as
  alternatives, to win back first word and hit@3.
- Measure narrowing in the continuous engine (`--engine continuous`, beam reuse and parking), which the app uses.
- The 2.1B with `--narrow-after 1` is 2.5 times faster at the same dev score; worth its own hold-out run.
- Layer dropping with recovery training on round 4's public data, only if the 8B must get below 100 ms.

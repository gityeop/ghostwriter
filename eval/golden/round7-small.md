# Round 7: candidates for an app of about 1 GB

Branch `gityeop/r7-small` (from r5-light-8b). Goal: resident memory near 1 GB (1.5 GB at most) with the dev score
as close as possible to the Kanana 1.5 2.1B Q4_K_M default. App defaults are unchanged. New: `EngineConfig.cacheType`
(`f16` by default, `q8_0`, `q4_0`) and the gw-eval flags `--kv-type` and `--micro-batch`.

Each candidate, one at a time on an M3 Max, 2026-12-13 01:00 to 03:00 (other work was running, times are for
reference): public dev with `golden.py`, then `--typing --engine continuous --typing-speed 6` on dev under
`/usr/bin/time -l`, then `--first-request --warm-up --staged`.
`resident` is the maximum resident set size, `footprint` the peak memory footprint (what Activity Monitor shows; it
leaves out the model file mapped from disk). `first` is the first request after a load with the prompt staged.

| candidate | file | saved | first word | hit@3 | resident | footprint | wait p50 | late | first |
|---|---|---|---|---|---|---|---|---|---|
| Kanana 2.1B Q4_K_M, defaults (baseline) | 1.39 GB | 31.3 | 22.9 | 30.0 | 2.17 GB | 0.87 GB | 32 | 7.3% | 70 to 97 |
| Kanana 2.1B IQ4_XS | 1.21 | 30.3 | 21.8 | 28.2 | 1.97 | 0.87 | 35 | 5.1% | 61 |
| Kanana 2.1B Q3_K_M | 1.15 | 31.0 | 17.6 | 26.5 | 1.91 | 0.87 | 49 | 6.7% | 79 |
| Kanana 2.1B IQ4_XS, KV q8_0, context 2304 | 1.21 | 30.1 | 21.2 | 28.2 | 1.62 | 0.50 | 43 | 5.5% | 80 |
| Kanana 2.1B IQ4_XS, KV q4_0, context 2304 | 1.21 | 30.3 | 20.6 | 28.8 | 1.54 | 0.43 | 45 | 6.0% | 69 |
| Kanana 2.1B i1-IQ4_XS, KV q4_0, context 2304 | 1.20 | 30.7 | 18.8 | 27.7 | 1.52 | 0.43 | 38 | 6.2% | 76 |
| **Kanana 2.1B i1-IQ3_M, KV q4_0, context 4096** | 1.09 | 31.2 | 18.8 | 25.9 | 1.49 | 0.49 | 38 | 6.8% | |
| Kanana 2.1B i1-IQ3_M, KV q4_0, context 2304 | 1.09 | 31.2 | 18.8 | 25.9 | 1.42 | 0.43 | 44 | 6.7% | 84 |
| Kanana 2.1B i1-IQ3_XS, KV q4_0, context 2304 | 1.01 | 30.3 | 18.8 | 24.1 | 1.35 | 0.43 | 34 | 6.4% | 50 |
| Kanana 2.1B i1-IQ3_XXS, KV q4_0, context 2304 | 0.95 | 29.4 | 19.4 | 26.5 | 1.28 | 0.42 | 45 | 6.2% | |
| Kanana 2.1B i1-IQ2_M, KV q4_0, context 2304 | 0.90 | 27.3 | 14.7 | 23.5 | 1.23 | 0.43 | 35 | 5.8% | |
| Qwen3 1.7B Base IQ4_XS, KV q4_0, context 2304 | 1.02 | 23.3 | 11.8 | 16.5 | 1.32 | 0.41 | 39 | 4.9% | 230 |
| Qwen3 0.6B Base Q4_K_M | 0.40 | 25.2 | 12.3 | 17.1 | 1.10 | 0.80 | 16 | 3.9% | 39 |
| **Qwen3 0.6B Base Q4_K_M, KV q8_0, context 2304** | 0.40 | 25.6 | 13.5 | 18.2 | 0.76 | 0.47 | 24 | 3.8% | |
| Qwen3 0.6B Base Q8_0, KV q4_0, context 2304 | 0.64 | 14.6 | 4.7 | 7.6 | 0.94 | 0.40 | 22 | 3.2% | 114 |
| HyperCLOVA X SEED 0.5B instruct Q4_K_M | 0.37 | 25.7 | 12.3 | 16.5 | 0.97 | 0.68 | 12 | 2.7% | 33 |
| HyperCLOVA X SEED 0.5B, KV q8_0, context 2304 | 0.37 | 25.7 | 12.3 | 16.5 | 0.68 | 0.40 | 15 | 2.7% | |
| HyperCLOVA X SEED 0.5B, KV q4_0, context 2304 | 0.37 | 25.1 | 11.8 | 17.6 | 0.63 | 0.36 | 14 | 3.9% | |
| Tri 0.5B Base Q4_K_M | 0.38 | 20.7 | 11.8 | 17.1 | 0.93 | 0.64 | 9 | 3.9% | 13 |
| Gemma 3 270M Q4_K_M | 0.25 | 20.2 | 13.5 | 14.7 | 0.55 | 0.38 | 12 | 6.2% | 20 |

Files: mradermacher's GGUF repositories (`i1-` are the importance-matrix ones), Gemma from hugginllam.

## What the numbers say

- No model under 1 GB comes near the baseline. The best are Qwen3 0.6B Base and HyperCLOVA X SEED 0.5B at 25 to 26
  saved (6 points under), with half the right first words (12 to 13% against 23%). Tri 0.5B and Gemma 270M are at 20.
- The Kanana 2.1B itself fits in 1.5 GB at the same dev score: an IQ3_M file with a q4_0 KV cache, 31.2 saved against
  31.3, resident 1.49 GB with the context still 4096 (1.42 GB at 2304). The first word is less often right (18.8
  against 22.9) and hit@3 falls from 30.0 to 25.9. Below IQ3_M the score falls: 30.3 at 1.35 GB, 29.4 at 1.28 GB,
  27.3 at 1.23 GB. At equal memory the squeezed Kanana beats every smaller model (Qwen3 1.7B at 1.32 GB: 23.3).
- KV cache quantization works with Flash Attention on Metal. For Kanana q8_0 and q4_0 change the dev score by
  0.2 at most and save 0.25 and 0.37 GB at context 4096. q4_0 breaks the Qwen models (0.6B Q8_0 14.6, 1.7B 23.3
  against 28.8 with F16 in round 3); q8_0 does not (25.6). With q4_0 the context matters little: 4096 costs 0.07 GB
  more than 2304, so the context can stay at 4096 and the two-prompt cache keeps working.
- Speed: quantized KV and IQ3 files make a GPU pass 5 to 25% slower (unit p50 12.7 to 13.5 to 16 ms between runs);
  wait p50 stays at 38 to 45 ms and the late share at 6 to 7%, as the baseline. No more tokens, beams or calls.
- About 0.35 GB of the footprint is there whatever the model (Gemma 270M: 0.38 GB): Metal, the vocabulary tables,
  allocations of the process. `--micro-batch` 128 or 64 does not change it. And about 0.3 GB of `resident` is system
  libraries shared with other processes, so the true cost of the IQ3_M setting is near 1.1 GB of file plus 0.5 GB.

## Hold-out and kakao (run once, the two bold settings)

| | public dev | public holdout | kakao dev | kakao holdout | resident |
|---|---|---|---|---|---|
| Kanana 2.1B Q4_K_M, defaults | 31.3 | 36.3 | 3.0 | 4.1 | 2.17 GB |
| Kanana 2.1B i1-IQ3_M, KV q4_0 | 31.2 | 34.1 | 3.2 | 3.8 | 1.49 GB |
| Qwen3 0.6B Base, KV q8_0, context 2304 | 25.6 | 27.8 | 1.4 | 2.0 | 0.76 GB |

```
name                          split    saved first hit3 useful | typing p50
r7-k21-i1iq3m-kvq4-all        dev       31.2  18.8  25.9  41.3 | 112
r7-k21-i1iq3m-kvq4-all        holdout   34.1  14.9  25.7  42.1 | 111
r7-qwen06-kvq8-c2304-all      dev       25.6  13.5  18.2  27.5 |  45
r7-qwen06-kvq8-c2304-all      holdout   27.8  14.9  17.6  29.9 |  44
```

The IQ3_M setting holds on dev and kakao dev, and loses 2.2 points on the public hold-out and 0.3 on kakao hold-out
(60 rows, about one row). The 0.6B loses 6 to 8 points on public text and half of the little there is on kakao.

## Recommendation

Kanana 1.5 2.1B i1-IQ3_M with a q4_0 KV cache and the context at 4096: 0.7 GB less resident memory (2.17 to
1.49 GB), the same dev score, 2 points less on hold-out, the same speed class, Apache 2.0, no new model to support.
If the hold-out loss is too much, IQ4_XS with KV q4_0 is the step before it (1.5 to 1.6 GB, hold-out not run).
A 1 GB app means Qwen3 0.6B Base (Apache 2.0) and a quarter fewer saved keystrokes. HyperCLOVA X SEED 0.5B scores
the same there, but its licence has conditions (notice, use policy, a separate permission above 10 million monthly
users or for competing services) and only the instruct weights are public.

## Next

- The app side: a setting for `cacheType`, and the IQ3_M file in the catalog, then one quiet timing run.
- Our own IQ3_M / IQ4_XS with an importance matrix from app-shaped Korean prompts (round 5 did this for the 8B)
  to win back the first word and the hold-out points.
- Fine-tune Qwen3 0.6B Base on round 4's public data: the only way a 1 GB model gets closer.
- Find the fixed 0.35 GB (Metal buffers, vocabulary tables); unloading while idle already exists for the rest.

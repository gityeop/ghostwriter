# Approach 4: other models, quantization levels, MLX

Golden set `8e29d1ca50ed`, app defaults (6 beams), one change at a time: only the GGUF file changes (`golden.py run <name> --model <gguf>`).
No code changed. Times below are from a Mac shared with other eval workers (load 30 to 150), so the typing p50 in the
summaries is not comparable between runs. Quality metrics are deterministic and comparable.

## Public dev (170 rows)

| run | model | size | license (ship in app) | saved | first word | useful | hit@3 |
|---|---|---|---|---|---|---|---|
| baseline | Kanana 1.5 2.1B base Q4_K_M | 1.3 GB | Apache-2.0, yes | 31.3% | 22.9% | 41.9% | 30.0% |
| a4-kanana15-Q5_K_M | same, Q5_K_M | 1.6 GB | yes | 31.9% | 21.8% | 43.1% | 27.7% |
| a4-kanana15-Q6_K | same, Q6_K | 1.8 GB | yes | 32.7% | 22.4% | 42.5% | 28.8% |
| **a4-kanana15-Q8_0** | same, Q8_0 | 2.2 GB | yes | **33.1%** | 22.4% | 43.6% | 29.4% |
| a4-kanana15-f16 | same, f16 | 4.2 GB | yes | 33.0% | 21.8% | 43.0% | 28.8% |
| a4-mlx-4bit | MLX 4-bit g64, dequantized to GGUF | (1.1 GB MLX) | yes | 30.9% | 20.6% | 39.4% | 25.9% |
| a4-mlx-mixed46 | MLX mixed 4/6-bit, dequantized | (1.2 GB MLX) | yes | 31.4% | 18.2% | 40.5% | 25.9% |
| a4-mlx-8bit | MLX 8-bit g64, dequantized | (2.1 GB MLX) | yes | 32.9% | 21.8% | 43.6% | 29.4% |
| a4-kanana15-tuned | Kanana 1.5 KakaoTalk LoRA, Q4_K_M | 1.3 GB | yes | 30.8% | 15.9% | 40.4% | 22.9% |
| a4-kanana2-3b | Kanana 2 3B base Q4_K_M | 2.0 GB | Kanana Open License (contract) | 32.5% | 19.4% | 40.5% | 28.2% |
| a4-konan-ond | Konan-LLM-OND 4B (Qwen3-4B + Korean CPT + SFT) Q4_K_M | 2.5 GB | Apache-2.0, yes | 32.7% | 22.9% | 39.3% | 30.0% |
| a4-gemma4-e2b | Gemma 4 E2B base Q4_K_M | 3.4 GB | Apache-2.0, yes | 31.5% | 17.6% | 38.1% | 22.9% |
| a4-qwen3-4b | Qwen3 4B Base Q4_K_M | 2.5 GB | Apache-2.0, yes | 30.4% | 19.4% | 41.3% | 27.7% |
| a4-midm2-mini | KT Mi:dm 2.0 Mini (instruct) Q4_K_M | 1.4 GB | MIT, yes | 30.4% | 20.6% | 38.2% | 30.6% |
| a4-qwen3-1.7b | Qwen3 1.7B Base Q4_K_M | 1.1 GB | Apache-2.0, yes | 28.8% | 17.6% | 37.5% | 23.5% |
| a4-gemma3-1b | Gemma 3 1B pt Q4_K_M | 0.8 GB | Gemma Terms, yes with notice | 25.1% | 16.5% | 31.6% | 20.0% |
| a4-hcx-seed-1.5b | HyperCLOVA X SEED 1.5B (instruct) Q4_K_M | 1.0 GB | NAVER license, conditions | 23.9% | 16.5% | 30.4% | 23.5% |

Not runnable in the engine: Qwen3.5 (hybrid linear attention, the prompt cache cannot be trimmed), HyperCLOVA X SEED 3B
(vision model), Kanana 2 1.3B (architecture not in llama.cpp). EXAONE 4.0 1.2B is non-commercial.

Kanana 1.5 tops out near 33% at any precision (Q8_0 and f16 agree), so a better quantization is worth about +1.8 points,
not the +5 the goal needs. No other model under 4B beats Kanana 1.5 at Q8_0.

## Best variant: Kanana 1.5 Q8_0

| set | baseline | Q8_0 |
|---|---|---|
| public dev saved | 31.3% | 33.1% |
| public holdout saved | 36.3% | 37.4% |
| kakao dev saved | 3.0% | 2.9% |
| kakao holdout saved | 4.1% | 3.5% |

Cost: 1.7x the file (2.2 GB vs 1.3 GB). Decode of a 6-beam step 12.6 ms vs 11.6 ms; prefill 1078 vs 1461 tokens/s (llama-bench pp1000).

## MLX

- **oMLX** (OpenAI-compatible server): `top_logprobs` is capped at 20, there is no beam search or constrained first token,
  and each beam step would be an HTTP round trip. It cannot serve Ghostwriter's decoder.
- **In-app MLX (mlx-swift / mlx-swift-lm)**: possible. Its `KVCache` has `trim`, `copy` and per-row batch offsets, and
  the model returns full-vocabulary logits, so a `DecodeContext` backed by MLX (keeping the llama.cpp vocabulary loaded
  vocab-only for tokenizing) could run the same beam search. Costs: SwiftPM on the command line cannot build MLX's Metal
  shaders (gw-eval would need xcodebuild or a shipped metallib), and the beams' shared prompt would need its own attention
  path; with a plain dense batch cache every beam reorder copies the prompt's KV.
- **Quality**: MLX quantization dequantized back to f16 GGUF and scored in the same engine: 4-bit 30.9%, mixed 4/6 31.4%,
  8-bit 32.9%. MLX 4-bit is slightly worse than Q4_K_M; 8-bit matches Q8_0.
- **Latency** (`eval/scripts/mlx_bench.py` vs `gw-eval --decode-curve` and `llama-bench`, 2026-12-12 01:02 to 01:03,
  run back to back, other workers on the Mac at load about 30):

| | llama.cpp Q4_K_M | MLX 4-bit | llama.cpp Q8_0 | MLX 8-bit |
|---|---|---|---|---|
| 6-beam step, ms | 11.6 | 11.7 | 12.6 | 14.8 |
| beam reorder per step, ms | 0 (shared cells) | 7.6 (KV copy) | 0 | 7.6 |
| prefill 1000 tokens, ms | 684 | 536 | 928 | 588 |

MLX prefills faster (about 20 to 35%) and decodes at the same speed, but naive beam bookkeeping adds 7.6 ms a step.
Typing requests are mostly decode, so MLX would not bring typing p50 down by itself; it would help cold requests.

# Distilling Kanana 1.5 8B into 2.1B

Round 3 found that Kanana 1.5 8B base gains on every split (public dev 35.3, holdout 39.4, kakao 4.2 / 4.2) but types at
350 ms p50. This tries to move that quality into the 2.1B with a LoRA trained on the 8B's outputs.

```sh
# 1. App-shaped prompts from public text (end-of-line, mid-line and window-hint shapes; golden overlaps dropped)
python eval/distill/make_contexts.py ~/gw-ft/raw ~/gw-ft/distill/ctx12k.jsonl --count 12000
# 2. 8B labels through llama-server: greedy continuation up to the first newline, top-20 log probs per token
bash eval/distill/run_teacher.sh ~/gw-ft/distill/ctx12k.jsonl ~/gw-ft/distill/teach12k.jsonl
# 3. LoRA on the labels (kd: top-k soft targets; seq: the greedy tokens; mix), then fuse and GGUF
QUANTS="Q4_K_M Q8_0" bash eval/distill/run_kd.sh ~/gw-ft/distill/teach12k.jsonl kd1 --mode kd --iters 800 --lr 1e-5
# 4. Golden set
bash eval/finetune/eval.sh ft-kd1 ~/gw-ft/models/kd1-Q4_K_M.gguf --public-only
```

Both models share one tokenizer (128,256 pieces, same hash), so teacher token ids are used as they are. Every heavy step
waits for 25% free memory and stops below 10%; teacher labeling and training never run at the same time. The loss is
computed only at the teacher-token positions (hidden states gathered before the output layer), so the 128k-wide logits
exist for at most 12 positions a row.

## Results (2026-12-12, M3 Max, saved %)

Teacher data: 12,000 app-shaped prompts (8,580 end-of-line, 2,016 window hint, 1,404 mid-line) from the public sources
in eval/finetune/README.md plus casual FineWeb-2 paragraphs; spam and golden overlaps dropped. Labeling with the 8B
Q4_K_M (llama-server, 4 slots) took about 2.6 h (1.3 rows/s); 1,028 targets echoed a prompt line (mostly at the start of
an empty message) and 33 were empty, leaving 10,615 rows (mean 11.5 teacher tokens). Lowest free memory while labeling 32% (second part; the first part's reading was lost when that job hit a time limit and was resumed).

Training: rank 8 (16 in one run), scale 20, 16 layers, batch 4, gradient checkpointing, MLX capped at 11 GB; peak 5.6–6.0 GB,
lowest free memory 34–55%, 30–51 min a run. "agree" is the share of validation positions where the student's top token
is the 8B's (0.695 before training).

| Run | Loss | LR · steps | agree | chat | work | agent | form | midline | axhint | dev |
|---|---|---|---|---|---|---|---|---|---|---|
| base 2.1B Q4_K_M | – | – | 0.695 | 26.2 | 34.1 | 25.0 | 35.4 | 16.1 | 39.8 | 31.3 |
| kd-lr2e5 | top-20 KD | 2e-5 · 1500 | 0.718 | 27.8 | 32.6 | 24.5 | 34.4 | 21.0 | 39.1 | 31.3 |
| kd-lr1e5 | top-20 KD | 1e-5 · 1500 | 0.729 | 27.8 | 34.1 | 24.5 | 34.4 | 18.8 | 39.3 | **31.6** |
| kd-r16-lr6e5 | top-20 KD, rank 16 | 6e-5 · 2500 | 0.648 | 19.2 | 26.2 | 20.8 | 29.2 | 15.0 | 36.1 | 25.4 |
| seq-lr2e5 | 8B greedy tokens | 2e-5 · 1500 | 0.728 | 17.2 | 31.7 | 25.9 | 28.1 | 12.4 | 38.5 | 27.3 |
| kd-lr2e5 Q8_0 | | | | 26.7 | 32.7 | 24.5 | 33.9 | 15.0 | 38.5 | 30.5 |
| kd-lr1e5 Q8_0 | | | | 25.6 | 33.3 | 26.9 | 34.4 | 17.2 | 41.2 | 31.3 |
| base 2.1B Q8_0 (round 1) | – | – | | 30.0 | 34.9 | 25.0 | 35.4 | 17.2 | 42.4 | 33.1 |
| 8B Q4_K_M (round 3) | – | – | | 34.3 | 35.3 | 25.0 | 41.7 | 22.6 | 43.0 | 35.3 |

All splits, run once:

| | public dev | public holdout | kakao dev | kakao holdout |
|---|---|---|---|---|
| base 2.1B Q4_K_M | 31.3 | 36.3 | 3.0 | 4.1 |
| kd-lr1e5 Q4_K_M | 31.6 | 36.6 | 4.1 | 3.9 |
| kd-lr2e5 Q4_K_M | 31.3 | 37.4 | 3.7 | 3.7 |
| 8B Q4_K_M | 35.3 | 39.4 | 4.2 | 4.2 |

Soft top-k targets at a low learning rate are the only tuning so far that does not lose on hold-out or kakao, but the
gain is within noise and far from the 8B. Hard 8B tokens (seq) repeat the early sentence ends seen with public text, and
a stronger KD run overfits the 10.6k rows (agreement falls). Closing the gap would need far more teacher data than
2.6 h of labeling gives (12k rows, about 120k target tokens).

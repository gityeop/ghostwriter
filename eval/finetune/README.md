# LoRA tuning of Kanana 1.5 2.1B base on public Korean text

An experiment: does a light LoRA on public Korean text raise the golden set's scores? It doesn't (see Results). The scripts
stay so the run can be repeated or extended with better data.

```sh
# 1. Training examples (CPU, ~30 s)
python3 eval/finetune/build_data.py <raw dir> ~/gw-ft/data/plainopen20k --format plain --mix natural \
  --no-end-newline --open-end --size 20000
# 2. LoRA with mlx-lm, fuse, GGUF Q4_K_M (Apple silicon; waits for 25% free memory, MLX capped at 11 GB)
ITERS=500 LR=1e-5 bash eval/finetune/train.sh ~/gw-ft/data/plainopen20k plainopen
# 3. Another quantization of the same run
bash eval/finetune/export.sh plainopen Q8_0
# 4. Golden set (waits for 25% free memory, stops under 10%)
bash eval/finetune/eval.sh ft-plainopen ~/gw-ft/models/plainopen-Q4_K_M.gguf --public-only
```

`train.sh` needs a venv with `mlx-lm<0.32`, `transformers==4.57.6`, `gguf`, `sentencepiece`, the Hugging Face checkout of
`kakaocorp/kanana-1.5-2.1b-base` and a llama.cpp checkout (paths at the top of the script).

## mlx-lm 0.29 loss bug

`mlx_lm.tuner.trainer.default_loss` masks `steps <= length`, so every example also trains its first padding token, id 0.
In Kanana's (Llama 3) vocabulary id 0 is `!`, so a tuned model ends phrases with `!` and repeats it (p ≈ 0.9 after a
phrase). `masked_loss.py` counts `steps < length` only, and `train.sh` installs it. Models tuned with the stock loss (the
earlier kanana-tuned-kakao, made the same way) carry this bias.

`python eval/finetune/check_loss.py ~/gw-ft/train-hf` checks it on a tiny batch built by mlx-lm's own dataset and batcher:
prompt and padding targets are counted 0 times, every completion target once, and the loss does not move when the
padding id changes (stock: 52.70 → 70.98 summed loss; fixed: 40.10 → 40.10).

## Data

All public. Texts sharing any 10-character run (spaces removed) with `eval/golden/golden.jsonl` (window snapshots
included) or `korean-heldout.jsonl` are dropped. No private (kakao) text is read.

| File | Source | License | Used as |
|---|---|---|---|
| chatbot.csv | github.com/songys/Chatbot_data | MIT | casual chat (questions; answers in `default` mix) |
| klue/wos | huggingface.co/datasets/klue/klue (wos) | CC BY-SA 4.0 | polite chat turns, earlier turns on screen |
| nsmc_train.txt | github.com/e9t/nsmc | CC0 1.0 | reviews in a web form |
| nlpai-lab__kullm-v2 | huggingface.co/datasets/nlpai-lab/kullm-v2 | Apache-2.0 | instructions (AI prompts), answers (documents) |
| jojo0217__korean_safe_conversation | huggingface.co/datasets/jojo0217/korean_safe_conversation | Apache-2.0 | AI prompts |
| heegyu__korean-petitions | huggingface.co/datasets/heegyu/korean-petitions | MIT | mail and documents |
| fw2_ko_test.parquet | huggingface.co/datasets/HuggingFaceFW/fineweb-2 (kor_Hang test shard) | ODC-By 1.0 | web text, earlier paragraphs on screen |

Options: `--format app` wraps each example in the app's prompt (preamble, environment lines, screen text, language and
date lines, "What I am writing:"; 1 in 10 mid-line); `--format plain` is the bare text. `--open-end` keeps every
completion at least one word short of the text's end, so the model does not learn to close messages early.

## Results (2026-12-12, M3 Max, public dev split, saved %)

Base Q4_K_M is `baseline`; every tuned model is Q4_K_M unless named. Rank 8, scale 20, 16 layers, batch 4 × 2
accumulation, gradient checkpointing; peak MLX memory 5.7–6.7 GB. Runs 1–3 used the stock (buggy) loss.

| Run | Data | LR · steps | chat | work | agent | form | midline | axhint | dev |
|---|---|---|---|---|---|---|---|---|---|
| baseline | – | – | 26.2 | 34.1 | 25.0 | 35.4 | 16.1 | 39.8 | 31.3 |
| 1 app20k (bug) | app, default mix, newline at end | 5e-5 · 1000 | 22.1 | 29.3 | 19.9 | 27.6 | 19.4 | 36.5 | 27.3 |
| 2 appnat (bug) | app, natural mix | 2e-5 · 600 | 15.2 | 30.9 | 18.1 | 25.5 | 12.4 | 35.7 | 25.1 |
| 3 appnatL (bug) | app, natural, long completions | 2e-5 · 600 | 13.0 | 31.5 | 13.4 | 27.1 | 6.5 | 36.9 | 24.3 |
| 4 appnatL | same, loss fixed | 2e-5 · 600 | 16.0 | 31.6 | 13.4 | 31.8 | 9.1 | 37.7 | 25.7 |
| 5 appopen | app, natural, open end | 1e-5 · 500 | 22.8 | **35.6** | 23.6 | 34.4 | 13.4 | 39.6 | 30.5 |
| 6 plainopen | plain, natural, open end | 1e-5 · 500 | 25.5 | 33.5 | 20.8 | 33.9 | **18.3** | **40.4** | **30.7** |
| 7 apptext | app, running text only, open end | 1e-5 · 500 | 25.2 | 35.3 | 20.4 | 27.6 | 10.8 | 36.5 | 29.4 |
| 6 as Q8_0 | | | 24.5 | 33.1 | 24.5 | 36.5 | 17.2 | 40.4 | 30.8 (base Q8_0: 33.1) |
| 8 plainopen40k | plain, natural, open end, 30k examples (2 cuts per text) | 1e-5 · 1000 | 26.1 | 32.8 | 25.0 | 32.8 | 17.7 | 40.0 | 30.8 |
| 9 plaincasual | plain, `--mix casual` (casual FineWeb-2 paragraphs, chat questions, reviews), open end, 60% chat without final punctuation | 1e-5 · 700 | 24.5 | 34.4 | 24.1 | 33.9 | 15.6 | 38.9 | 30.6 |
| 10 apphint | app, `--mix hint`: half mid-line (gap + text after), half window hint (cut where the next word is on screen, distractor lines) | 1e-5 · 700 | 21.4 | 33.8 | 24.1 | 29.2 | 11.3 | 38.7 | 28.9 |

Run 6 on every split: public dev 30.7, holdout 34.2 (base 36.3); private kakao dev 3.4 (base 3.0), holdout 3.3 (base 4.1).
Run 8 on every split: public dev 30.8, holdout 33.3; private kakao dev 3.3, holdout 2.8.

Casual text needs `fw2_ko_train0.parquet` (FineWeb-2 kor_Hang train shard 000_00000, ODC-By); 0.3% of its paragraphs pass
the casual filter. Mid-line has 19 dev rows of a few characters each, so one row moves the group by several points.

No run beats the base model. The public sources are shorter and more formal than what people type in a messenger:
the tuned models close sentences early (`썼어.`, `받았습니다.`) and drift to polite endings in casual chat, and the
English rows lose too. Mid-line and window-hint rows gain a little with plain-text tuning. Better data (long, casual,
unpunctuated messages, real thread-reply pairs) would be needed before LoRA pays off.

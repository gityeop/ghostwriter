#!/usr/bin/env python3
"""Check on a tiny batch that only completion tokens carry loss.

    python eval/finetune/check_loss.py <training model dir, e.g. ~/gw-ft/train-hf>

Builds a batch of two made-up examples of different lengths through mlx-lm's own CompletionsDataset and
iterate_batches, then shows for every target position whether it is prompt, completion or padding and whether the
stock mask and masked_loss count it. Then it changes the padding id: the masked loss must not move, the stock loss
does. Exits 1 if any prompt or padding target is counted by masked_loss or a completion target is not.
"""

import sys
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import masked_loss  # noqa: E402
from mlx_lm import load  # noqa: E402
from mlx_lm.tuner.datasets import CompletionsDataset  # noqa: E402
from mlx_lm.tuner.trainer import default_loss, iterate_batches  # noqa: E402

mx.set_memory_limit(8 * 2**30)
model, tokenizer = load(sys.argv[1])
data = [
    {"prompt": "What I am writing:\n\n내일 회사 끝나고", "completion": " 같이 저녁 먹을래"},
    {"prompt": "What I am writing:\n\n회의 자료는", "completion": " 오늘 오후까지 정리해서 공유드리겠습니다"},
]
dataset = CompletionsDataset(data, tokenizer, "prompt", "completion", mask_prompt=True)
items = [dataset.process(d) for d in data]
batch, lengths = next(iterate_batches([*items], batch_size=2, max_seq_length=640))
width = batch.shape[1] - 1
fixed = masked_loss.completion_mask(lengths, width)
stock = masked_loss.stock_mask(lengths, width)

bad = 0
for row in range(batch.shape[0]):
    offset, length = lengths[row].tolist()
    print(f"row {row}: offset {offset} length {length} width {batch.shape[1]}")
    for step in range(1, width + 1):
        target = batch[row, step].item()
        kind = "prompt" if step < offset else ("completion" if step < length else "padding")
        f, s = bool(fixed[row, step - 1].item()), bool(stock[row, step - 1].item())
        if step >= offset - 1 and step <= length + 1:
            print(f"  step {step:3d} target {target:6d} {tokenizer.decode([target])!r:10} {kind:10} stock={int(s)} fixed={int(f)}")
        if f != (kind == "completion"):
            bad += 1

def total(loss_fn, b):
    value, ntoks = loss_fn(model, b, lengths)
    return value.item() * ntoks.item(), ntoks.item()

padded = mx.where(mx.arange(batch.shape[1])[None, :] >= lengths[:, 1:], 777, batch)
for name, fn in (("stock", default_loss), ("fixed", masked_loss.loss)):
    a, n = total(fn, batch)
    b, _ = total(fn, padded)
    print(f"{name}: counted targets {n}, summed loss {a:.4f}, with padding id 777 instead of 0: {b:.4f}")
print("prompt/padding targets counted by fixed mask, or completion targets missed:", bad)
sys.exit(1 if bad else 0)

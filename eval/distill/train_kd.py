#!/usr/bin/env python3
"""LoRA-train Kanana 1.5 2.1B on Kanana 1.5 8B labels (teacher.py output).

    python eval/distill/train_kd.py <teacher.jsonl> <run dir> --model ~/gw-ft/train-hf --mode kd|seq|mix
        [--iters 800] [--lr 1e-5] [--batch 4] [--rank 8] [--scale 20] [--layers 16] [--alpha 0.5] [--mem-gb 11]

The input is the app-shaped prompt followed by the teacher's tokens; loss falls on the teacher tokens only.
- seq: cross entropy on the teacher's greedy tokens (sequence-level distillation).
- kd:  cross entropy against the teacher's top-k distribution at each of its tokens, renormalised over the top k
       (KL up to a constant). On rows asked again with newlines banned, newline and end tokens leave the first
       position's support.
- mix: alpha * kd + (1 - alpha) * seq.
Rows whose target echoes a prompt line ("I am ...", "What I am", "Text on my", "It is ") are dropped, as the engine's
stop strings would cut them. Writes <run dir>/adapters/{adapters.safetensors,adapter_config.json} for mlx_lm.fuse
and <run dir>/train.json (losses, time, peak memory).
"""

import argparse
import json
import math
import random
import re
import time
from pathlib import Path

ECHO = re.compile(r"I am |What I am|Text on my|Text that comes|It is |My name is|Passages I wrote")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("run")
    ap.add_argument("--model", required=True)
    ap.add_argument("--mode", choices=["kd", "seq", "mix"], default="kd")
    ap.add_argument("--iters", type=int, default=800)
    ap.add_argument("--lr", type=float, default=1e-5)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--rank", type=int, default=8)
    ap.add_argument("--scale", type=float, default=20.0)
    ap.add_argument("--layers", type=int, default=16)
    ap.add_argument("--alpha", type=float, default=0.5)
    ap.add_argument("--max-target", type=int, default=12)
    ap.add_argument("--mem-gb", type=float, default=11)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    import mlx.core as mx
    import mlx.nn as nn
    import mlx.optimizers as optim
    from mlx.utils import tree_flatten
    from mlx_lm import load
    from mlx_lm.tuner.trainer import grad_checkpoint
    from mlx_lm.tuner.utils import linear_to_lora_layers

    mx.set_memory_limit(int(args.mem_gb * 2**30))
    mx.set_cache_limit(2 * 2**30)
    mx.random.seed(args.seed)
    rng = random.Random(args.seed)
    model, tok = load(args.model)
    newline = {i for i in range(len(tok._tokenizer)) if tok.decode([i]).lstrip(" \t").startswith("\n")} | {tok.eos_token_id}

    rows = []
    for line in open(args.data, encoding="utf-8"):
        r = json.loads(line)
        if not r["ids"] or ECHO.search(r["target"]):
            continue
        prompt = [tok.bos_token_id] + tok.encode(r["prompt"], add_special_tokens=False)
        ids = r["ids"][: args.max_target]
        tops = []
        for k, top in enumerate(r["top"][: args.max_target]):
            pairs = [(i, lp) for i, lp in top if not (r.get("retried") and k == 0 and i in newline)]
            z = sum(math.exp(lp) for _, lp in pairs)
            tops.append([(i, math.exp(lp) / z) for i, lp in pairs])
        rows.append((prompt, ids, tops))
    rng.shuffle(rows)
    valid, train = rows[:300], rows[300:]
    K = max(len(t) for _, _, tops in rows for t in tops)

    T = args.max_target

    def batches(data, loop):
        """Tokens padded to a multiple of 32, plus for each row the T positions whose next token is a teacher token."""
        while True:
            order = list(range(len(data)))
            rng.shuffle(order)
            for s in range(0, len(order) - args.batch + 1, args.batch):
                chunk = [data[i] for i in order[s:s + args.batch]]
                width = max(len(p) + len(t) for p, t, _ in chunk)
                width = 32 * ((width + 31) // 32) + 1
                x = [[0] * width for _ in chunk]
                pos = [[0] * T for _ in chunk]
                tid = [[[0] * K for _ in range(T)] for _ in chunk]
                tp = [[[0.0] * K for _ in range(T)] for _ in chunk]
                hard = [[0] * T for _ in chunk]
                mask = [[0.0] * T for _ in chunk]
                for b, (p, t, tops) in enumerate(chunk):
                    seq = p + t
                    x[b][: len(seq)] = seq
                    for k in range(len(t)):
                        pos[b][k] = len(p) - 1 + k  # the hidden state here predicts t[k]
                        hard[b][k] = t[k]
                        mask[b][k] = 1.0
                        for j, (i, pr) in enumerate(tops[k]):
                            tid[b][k][j] = i
                            tp[b][k][j] = pr
                yield tuple(mx.array(v) for v in (x, pos, tid, tp, hard, mask))
            if not loop:
                return

    def loss_fn(model, x, pos, tid, tp, hard, mask):
        h = model.model(x[:, :-1])
        h = mx.take_along_axis(h, pos[..., None], axis=1)  # only the teacher-token positions
        logits = (model.model.embed_tokens.as_linear(h) if model.args.tie_word_embeddings else model.lm_head(h))
        logits = logits.astype(mx.float32)
        logp = logits - mx.logsumexp(logits, axis=-1, keepdims=True)
        seq = -mx.take_along_axis(logp, hard[..., None], axis=-1).squeeze(-1)
        kd = -(tp * mx.take_along_axis(logp, tid, axis=-1)).sum(-1)
        per = {"seq": seq, "kd": kd, "mix": args.alpha * kd + (1 - args.alpha) * seq}[args.mode]
        n = mask.sum()
        hit = (mx.argmax(logp, axis=-1) == hard).astype(mx.float32)
        return (per * mask).sum() / n, ((hit * mask).sum() / n, (kd * mask).sum() / n)

    def evaluate():
        tot, acc, kd, n = 0.0, 0.0, 0.0, 0
        for batch in batches(valid, loop=False):
            l, (a, k) = loss_fn(model, *batch)
            mx.eval(l, a, k)
            tot += l.item(); acc += a.item(); kd += k.item(); n += 1
        return {"loss": round(tot / n, 4), "teacher_top1_agree": round(acc / n, 4), "kd": round(kd / n, 4)}

    model.freeze()
    linear_to_lora_layers(model, args.layers, {"rank": args.rank, "scale": args.scale, "dropout": 0.0})
    grad_checkpoint(model.layers[0])
    model.train()
    opt = optim.Adam(learning_rate=args.lr)
    step_fn = nn.value_and_grad(model, lambda m, *b: loss_fn(m, *b)[0])

    log = {"args": vars(args), "rows": len(rows), "valid": {}, "train": []}
    log["valid"]["0"] = evaluate()
    print("valid 0", log["valid"]["0"], flush=True)
    start, running = time.time(), []
    for it, batch in zip(range(1, args.iters + 1), batches(train, loop=True)):
        loss, grads = step_fn(model, *batch)
        opt.update(model, grads)
        mx.eval(model.trainable_parameters(), opt.state, loss)
        running.append(loss.item())
        if it % 50 == 0:
            log["train"].append([it, round(sum(running) / len(running), 4)])
            print(f"iter {it} loss {sum(running) / len(running):.4f} {time.time() - start:.0f}s "
                  f"peak {mx.get_peak_memory() / 2**30:.2f} GB", flush=True)
            running = []
    log["valid"][str(args.iters)] = evaluate()
    print("valid", args.iters, log["valid"][str(args.iters)], flush=True)
    log["train_seconds"] = round(time.time() - start)
    log["peak_mem_gb"] = round(mx.get_peak_memory() / 2**30, 3)

    out = Path(args.run) / "adapters"
    out.mkdir(parents=True, exist_ok=True)
    mx.save_safetensors(str(out / "adapters.safetensors"), dict(tree_flatten(model.trainable_parameters())))
    json.dump({"fine_tune_type": "lora", "num_layers": args.layers,
               "lora_parameters": {"rank": args.rank, "scale": args.scale, "dropout": 0.0}},
              open(out / "adapter_config.json", "w"), indent=1)
    json.dump(log, open(Path(args.run) / "train.json", "w"), indent=1)


if __name__ == "__main__":
    main()

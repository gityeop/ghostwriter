"""MLX latency probe for Ghostwriter's decode shapes, to set beside `gw-eval --decode-curve` (llama.cpp).

Measures, for one model:
- cold prefill of a P-token prompt (logits of the last token to CPU)
- incremental prefill: trim the cache by 2 tokens, append 3 (a keystroke with the previous prompt cached)
- beam step: B sequences that share the prompt, one token each, full-vocabulary logits of all B rows to CPU
- beam reorder: gather the B rows' caches by parent index (what beam selection needs each step)
- a synthetic typing request: incremental prefill + beam search of B beams for D steps (with reorders)

    python mlx_bench.py <mlx model dir> [--prompt-tokens 1000] [--beams 6] [--depth 8]
"""
import argparse
import json
import statistics
import time

import mlx.core as mx
import numpy as np
from mlx_lm import load
from mlx_lm.models.cache import make_prompt_cache


def now():
    return time.perf_counter() * 1000


def p50(xs):
    return round(statistics.median(xs), 1)


def p90(xs):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(0.9 * (len(xs) - 1))))], 1)


def forward(model, tokens, cache):
    logits = model(mx.array(tokens)[None] if not isinstance(tokens, mx.array) else tokens, cache=cache)
    return logits


def to_cpu(logits):
    # Full-vocabulary rows as float32 on the CPU, like llama_get_logits_ith gives the Swift beam search.
    arr = np.array(logits.astype(mx.float32), copy=False)
    return arr


def expand_cache(cache, b):
    for c in cache:
        c.keys = mx.repeat(c.keys[..., : c.offset, :], b, axis=0)
        c.values = mx.repeat(c.values[..., : c.offset, :], b, axis=0)
    mx.eval([c.keys for c in cache] + [c.values for c in cache])


def reorder(cache, parents):
    idx = mx.array(parents)
    for c in cache:
        c.keys = c.keys[idx]
        c.values = c.values[idx]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--prompt-tokens", type=int, default=1000)
    ap.add_argument("--beams", type=int, default=6)
    ap.add_argument("--depth", type=int, default=8)
    ap.add_argument("--repeats", type=int, default=20)
    args = ap.parse_args()

    model, tokenizer = load(args.model)
    text = ("오늘 회의 내용 정리해서 공유드립니다. 다음 주까지 검토 부탁드려요. " * 200)
    prompt = tokenizer.encode(text)[: args.prompt_tokens]
    B, D = args.beams, args.depth
    rng = np.random.default_rng(0)

    # warm up
    cache = make_prompt_cache(model)
    to_cpu(forward(model, prompt[:64], cache)[:, -1])

    cold, incr, step, reord, request = [], [], [], [], []
    for _ in range(args.repeats):
        cache = make_prompt_cache(model)
        t = now()
        to_cpu(forward(model, prompt, cache)[:, -1])
        cold.append(now() - t)

        # keystroke: trim 2, append 3
        t = now()
        for c in cache:
            c.trim(2)
        to_cpu(forward(model, prompt[-2:] + prompt[5:6], cache)[:, -1])
        incr.append(now() - t)

        # synthetic typing request = incremental prefill (above) + beam search
        t0 = now()
        saved = [(c.keys, c.values, c.offset) for c in cache]
        expand_cache(cache, B)
        for d in range(D):
            toks = mx.array(rng.integers(1000, 30000, size=(B, 1)))
            t = now()
            rows = to_cpu(model(toks, cache=cache)[:, -1])
            step.append(now() - t)
            # Swift does top-k over the full rows on the CPU; approximate with numpy argpartition
            np.argpartition(-rows, 20, axis=-1)[:, :20]
            parents = sorted(rng.integers(0, B, size=B).tolist())
            t = now()
            reorder(cache, parents)
            mx.eval([c.keys for c in cache] + [c.values for c in cache])
            reord.append(now() - t)
        request.append(incr[-1] + now() - t0)
        for c, (k, v, o) in zip(cache, saved):
            c.keys, c.values, c.offset = k, v, o

    out = {
        "model": args.model.rstrip("/").split("/")[-1],
        "promptTokens": len(prompt), "beams": B, "depth": D, "repeats": args.repeats,
        "coldPrefill": {"p50": p50(cold), "p90": p90(cold)},
        "keystrokePrefill": {"p50": p50(incr), "p90": p90(incr)},
        "beamStep": {"p50": p50(step), "p90": p90(step)},
        "beamReorder": {"p50": p50(reord), "p90": p90(reord)},
        "typingRequest": {"p50": p50(request), "p90": p90(request)},
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    print(json.dumps(out))


if __name__ == "__main__":
    main()

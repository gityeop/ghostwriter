#!/usr/bin/env python3
"""Label app-shaped prompts with Kanana 1.5 8B through llama-server: its greedy continuation and top-k log probs.

    llama-server -m kanana-1.5-8b-base.Q4_K_M.gguf -c 4096 -np 4 -ngl 99 --port 8097 &
    python eval/distill/teacher.py <contexts.jsonl> <out.jsonl> --tokenizer ~/gw-ft/train-hf [--port 8097] [--top 20]

Each output line adds "target" (text), "ids" (teacher token ids) and "top" ([[id, logprob], ...] per token) to the input
line. The 8B and the 2.1B share one tokenizer (same 128,256 pieces), so ids carry over.

Inline suggestions end at a newline (BeamSearch), and a beam that ends before writing anything is dropped, so the
target is the greedy text up to the first newline; when the first token is a newline or end of text, the prompt is
asked again with those tokens banned. Up to 16 tokens.
Resumable: rows already in <out.jsonl> are skipped.
"""

import argparse
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def post(port, body):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/completion", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=300))


def label(row, port, top, banned):
    base = {"prompt": row["prompt"], "n_predict": 16, "temperature": 0, "n_probs": top, "cache_prompt": False,
            "return_tokens": True}
    r = post(port, base)
    probs = r.get("completion_probabilities") or []
    retried = False
    if not probs or "\n" in probs[0]["token"] or r.get("stop_type") == "eos" and not probs:
        r = post(port, dict(base, logit_bias=banned))
        probs = r.get("completion_probabilities") or []
        retried = True
    ids, tops, text = [], [], ""
    for p in probs:
        piece = p["token"]
        if "\n" in piece:
            break
        ids.append(p["id"])
        tops.append([[t["id"], round(t["logprob"], 4)] for t in p["top_logprobs"]])
        text += piece
    return dict(row, target=text, ids=ids, top=tops, retried=retried)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("contexts")
    ap.add_argument("out")
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--port", type=int, default=8097)
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(args.tokenizer)
    newline_ids = [i for i in range(len(tok)) if tok.decode([i]).lstrip(" \t").startswith("\n")]
    banned = [[i, False] for i in newline_ids] + [[tok.eos_token_id, False]]
    print(f"banned {len(banned)} newline/eos tokens on retry", file=sys.stderr)
    rows = [json.loads(line) for line in open(args.contexts, encoding="utf-8")]
    out = Path(args.out)
    done = sum(1 for _ in open(out, encoding="utf-8")) if out.exists() else 0
    todo = rows[done:]
    start = time.time()
    with open(out, "a", encoding="utf-8") as f, ThreadPoolExecutor(args.workers) as pool:
        for n, res in enumerate(pool.map(lambda r: label(r, args.port, args.top, banned), todo), 1):
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
            if n % 200 == 0:
                f.flush()
                rate = n / (time.time() - start)
                print(f"{done + n}/{len(rows)} {rate:.2f} rows/s", file=sys.stderr, flush=True)
    print(json.dumps({"rows": len(rows), "labeled_now": len(todo), "seconds": round(time.time() - start)}))


if __name__ == "__main__":
    main()

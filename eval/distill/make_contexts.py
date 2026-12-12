#!/usr/bin/env python3
"""Build app-shaped prompts from public Korean text for distilling Kanana 1.5 8B into 2.1B.

    python eval/distill/make_contexts.py <raw dir> <out.jsonl> [--count N] [--seed S]

Each line: {"prompt", "shape": end|midline|hint, "kind", "truth"}. The prompt is what the app sends (PromptBuilder shape,
see eval/finetune/build_data.py app_prompt), cut at a word boundary with no trailing space, as the engine sends it.
- end (65%): a random cut anywhere in the text, mid-sentence included.
- midline (15%): a gap of 1-5 words with the rest of the line in "Text that comes right after my cursor:".
- hint (20%): the cut sits where the next word is also on screen (earlier turns, the instruction's input, earlier
  paragraphs), with unrelated lines mixed into the screen.
`truth` is the source text's next words, kept only for checks; training uses the teacher's output.

Sources and the golden-set filter are build_data.py's (public data only, any 10-character overlap with the golden set
dropped, no private text read).
"""

import argparse
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "finetune"))
import build_data as bd  # noqa: E402

SPAM = re.compile(r"출장|안마|카지노|토토|대출|성인|바카라|오피|만남|도박|비아그라")
WEIGHTS = {"chatbot": 0.15, "wos": 0.15, "nsmc": 0.07, "kullm": 0.12, "safe_conv": 0.05, "petitions": 0.08,
           "fineweb": 0.18, "casual": 0.20}


def contexts(item, rng, pool):
    words = item["text"].split(" ")
    if len(words) < 2:
        return None
    r = rng.random()
    if r < 0.15 and len(words) >= 5:
        i = rng.randint(1, len(words) - 3)
        j = i + rng.randint(1, min(5, len(words) - i - 1))
        after = " ".join(words[j:])[:200]
        return {"prompt": bd.app_prompt(item, " ".join(words[:i]), after, rng), "shape": "midline",
                "truth": " " + " ".join(words[i:j])}
    if r < 0.35 and item.get("screen"):
        screen = list(item["screen"])
        for _ in range(rng.randint(1, 4)):
            screen.insert(rng.randint(0, len(screen)), rng.choice(pool))
        item = dict(item, screen=screen)
        seen = bd.norm(" ".join(screen))
        hits = [k for k in range(1, len(words)) if len(re.sub(r"\W", "", words[k])) >= 2
                and re.sub(r"\W", "", words[k]) in seen]
        i = rng.choice(hits) if hits else rng.randrange(len(words))
        shape = "hint"
    else:
        i = rng.randrange(len(words))
        shape = "end"
    return {"prompt": bd.app_prompt(item, " ".join(words[:i]), "", rng), "shape": shape,
            "truth": (" " if i else "") + " ".join(words[i:i + 8])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("out")
    ap.add_argument("--count", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    raw = Path(args.raw)
    bd.CHATBOT_ANSWERS = False
    bd.HINT = True
    loaders = {"chatbot": bd.chatbot, "wos": bd.wos, "nsmc": bd.nsmc, "kullm": bd.kullm, "safe_conv": bd.safe_conv,
               "petitions": bd.petitions, "fineweb": bd.fineweb, "casual": bd.casual}
    banned = bd.golden_shingles()
    picked, stats = [], {}
    for name, load in loaders.items():
        kept = []
        for it in load(raw, rng):
            t = bd.norm(it["text"]) + "\x00" + bd.norm(" ".join(it.get("screen", [])))
            if SPAM.search(t):
                continue
            if not any(t[k:k + bd.SHINGLE] in banned for k in range(len(t) - bd.SHINGLE + 1)):
                kept.append(it)
        rng.shuffle(kept)
        take = kept[: int(args.count * 1.1 * WEIGHTS[name])]
        stats[name] = len(take)
        picked += take
    rng.shuffle(picked)
    pool = [" ".join(it["text"].split(" ")[:rng.randint(1, 4)]) for it in rng.sample(picked, min(3000, len(picked)))]
    rows = []
    for it in picked:
        c = contexts(it, rng, pool)
        if c:
            rows.append(dict(c, kind=it["kind"]))
        if len(rows) >= args.count:
            break
    with open(args.out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    shapes = {}
    for r in rows:
        shapes[r["shape"]] = shapes.get(r["shape"], 0) + 1
    print(json.dumps({"rows": len(rows), "sources": stats, "shapes": shapes}, ensure_ascii=False))


if __name__ == "__main__":
    main()

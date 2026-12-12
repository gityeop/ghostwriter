#!/usr/bin/env python3
"""Build LoRA training data for Kanana 1.5 2.1B base from public Korean text.

    python3 eval/finetune/build_data.py <raw dir> <out dir> [--format app|plain] [--size N] [--mix default|chat]

Writes <out dir>/train.jsonl and valid.jsonl in mlx-lm's completions format ({"prompt", "completion"}) and
stats.json (counts only). The loss falls on the completion only (mlx_lm.lora --mask-prompt).

Each example is a piece of text cut at a word boundary: the prompt ends before the cut with no trailing space and
the completion starts with the space, as the engine sends it (TextRules.splitTrailingSpaces; a partly typed word
is removed and forced back by the grammar, so the prompt always ends at a word boundary). The completion runs up
to 8 words and ends with a newline when it reaches the end of the text.

`--format app` wraps the text in the app's prompt (PromptBuilder): the English preamble, the environment lines,
"Text on my screen:" with the thread or the page around the field, the language and date lines, and "What I am
writing:". About 1 in 10 examples is mid-line, with "Text that comes right after my cursor:". `--format plain`
gives the bare text only.

Sources, all public (see eval/finetune/README.md for licenses):
  chatbot.csv                       songys/Chatbot_data, MIT: casual chat question and answer pairs
  klue/wos/*.parquet                KLUE WoS (dialogue state tracking), CC BY-SA 4.0: polite task dialogues
  nsmc_train.txt                    NSMC movie reviews, CC0
  nlpai-lab__kullm-v2/              KULLM v2, Apache-2.0: instructions (AI prompts) and answers (documents)
  jojo0217__korean_safe_conversation  Apache-2.0: casual questions to an assistant
  heegyu__korean-petitions/         MIT: petitions, formal writing
  fw2_ko_test.parquet               FineWeb-2 kor_Hang test shard, ODC-By: web text

Any text sharing a 10-character run (spaces removed) with the golden set (eval/golden/golden.jsonl, its window
snapshots included, and korean-heldout.jsonl) is dropped, so no golden sentence or a near copy reaches training.
"""

import argparse
import csv
import glob
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = [ROOT / "eval/golden/golden.jsonl", ROOT / "eval/golden/korean-heldout.jsonl"]
SHINGLE = 10
END_NEWLINE = True
LONG = False
OPEN_END = False
HINT = False
CASUAL = re.compile(r"(ㅋㅋ|ㅎㅎ|ㅠㅠ|했어|거든|잖아|했음|ㄹㅇ|진짜|어때|할래|했지|같아|ㅇㅇ|는데|해야지|었어|았어|줘|할게)")
FORMAL = re.compile(r"(습니다|십시오|입니다|하였다|이다\.)")
STRIP_CHAT = 0.0
CHATBOT_ANSWERS = True
PREAMBLE = "I am typing on my Mac. My text comes last; before it is some context, which may or may not be relevant.\n\n"
KIND_LINE = {
    "email": "I am writing an email.", "chat": "I am writing a chat message.", "document": "I am writing a document.",
    "search": "I am typing a search query.", "terminal": "I am writing a prompt for an AI agent in a terminal.",
    "form": "I am filling in a form.", "aiPrompt": "I am writing a prompt for an AI assistant.",
}
APPS = {
    "chat": ["KakaoTalk", "KakaoTalk", "KakaoTalk", "Slack", "Messages", "Discord", "LINE"],
    "workchat": ["Slack", "Slack", "KakaoTalk", "Microsoft Teams", "Jandi"],
    "email": ["Mail", "Mail", "Gmail", "Outlook", "Naver Mail"],
    "document": ["Notes", "Pages", "Microsoft Word", "Notion", "Obsidian", "Hangul", "Google Docs"],
    "aiPrompt": ["ChatGPT", "Claude", "Gemini", "Perplexity"],
    "terminal": ["Terminal", "iTerm2", "Ghostty", "Warp"],
    "form": ["Safari", "Google Chrome", "Arc", "Whale"],
}
FORM_SITES = ["movie.naver.com", "www.cgv.co.kr", "watcha.com", "www.megabox.co.kr", "m.place.naver.com"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
HANGUL = re.compile(r"[가-힣]")
JUNK = re.compile(r"https?://|www\.|@|\{|\}|<|>|\||#|\t|©|ⓒ|▶|■|☞|★|\[\[")


def norm(text):
    return re.sub(r"\s+", "", text)


def golden_shingles():
    found = set()
    for path in GOLDEN:
        if not path.exists():
            continue
        for line in open(path, encoding="utf-8"):
            row = json.loads(line)
            texts = [row.get("before") or "", row.get("truth") or "", row.get("after") or "",
                     (row.get("before") or "") + (row.get("truth") or "")]
            texts += [e.get("text") or "" for e in (row.get("ax") or {}).get("elements", [])]
            texts += [row.get("prefix") or "", row.get("reference") or ""]
            for t in texts:
                t = norm(t)
                found.update(t[i:i + SHINGLE] for i in range(len(t) - SHINGLE + 1))
    return found


def clean(text):
    text = re.sub(r"[  ]+", " ", (text or "").replace("\r", "")).strip()
    return text


def ok(text, low=6, high=400):
    return low <= len(text) <= high and HANGUL.search(text) and not JUNK.search(text)


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?。])\s+|\n+", text) if s.strip()]


# Items: {"kind", "app", "text", "screen": [lines], "title"?, "domain"?}

def chatbot(raw, rng):
    out = []
    rows = list(csv.DictReader(open(raw / "chatbot.csv", encoding="utf-8")))
    for r in rows:
        q, a = clean(r["Q"]), clean(r["A"])
        if ok(q, 4):
            out.append({"kind": "chat", "app": rng.choice(APPS["chat"]), "text": q,
                        "screen": [clean(x["Q"]) for x in rng.sample(rows, rng.randint(0, 3))]})
        if CHATBOT_ANSWERS and ok(a, 4):
            out.append({"kind": "chat", "app": rng.choice(APPS["chat"]), "text": a, "screen": [q]})
    return out


def wos(raw, rng):
    import pyarrow.parquet as pq
    out = []
    for f in sorted(glob.glob(str(raw / "klue/wos/*.parquet"))):
        for d in pq.read_table(f, columns=["dialogue"]).column("dialogue").to_pylist():
            turns = [clean(t["text"]) for t in d]
            for i, t in enumerate(d):
                if not ok(turns[i], 4) or rng.random() < 0.6:
                    continue
                kind = "chat" if t["role"] == "user" else "workchat"
                out.append({"kind": "chat", "app": rng.choice(APPS[kind]), "text": turns[i],
                            "screen": turns[max(0, i - rng.randint(1, 4)):i]})
    return out


def nsmc(raw, rng):
    out = []
    for line in list(open(raw / "nsmc_train.txt", encoding="utf-8"))[1:]:
        parts = line.rstrip("\n").split("\t")
        if len(parts) != 3:
            continue
        text = clean(parts[1])
        if not ok(text, 12, 140):
            continue
        out.append({"kind": "form", "app": rng.choice(APPS["form"]), "domain": rng.choice(FORM_SITES), "text": text,
                    "screen": rng.choice([["관람평 작성", "평점", "등록"], ["리뷰 쓰기", "별점을 선택해 주세요"], []])})
    return out


def kullm(raw, rng):
    out = []
    for line in open(raw / "nlpai-lab__kullm-v2/kullm-v2.jsonl", encoding="utf-8"):
        r = json.loads(line)
        ins, inp, res = clean(r["instruction"]), clean(r.get("input", "")), clean(r["output"])
        if HINT and inp and ok(ins, 4, 300) and ok(res, 20, 2000) and len(inp) <= 1200:
            piece = " ".join(sentences(res)[:rng.randint(1, 3)])
            if ok(piece, 15):
                kind = rng.choice(["document", "email", "chat"])
                out.append({"kind": kind, "app": rng.choice(APPS[kind]), "text": piece, "screen": [ins, inp]})
            continue
        if ok(ins, 8, 300) and not inp:
            kind = "terminal" if rng.random() < 0.25 else "aiPrompt"
            out.append({"kind": kind, "app": rng.choice(APPS[kind]), "text": ins, "screen": []})
        if ok(res, 30, 2000) and rng.random() < 0.3:
            piece = " ".join(sentences(res)[:rng.randint(2, 4)])
            if ok(piece, 20):
                out.append({"kind": "document", "app": rng.choice(APPS["document"]), "text": piece,
                            "screen": [ins] if ok(ins, 4, 200) and rng.random() < 0.5 else []})
    return out


def safe_conv(raw, rng):
    out = []
    for line in open(raw / "jojo0217__korean_safe_conversation/train.jsonl", encoding="utf-8"):
        r = json.loads(line)
        ins = clean(r["instruction"])
        if ok(ins, 6, 300):
            kind = "terminal" if rng.random() < 0.15 else "aiPrompt"
            out.append({"kind": kind, "app": rng.choice(APPS[kind]), "text": ins, "screen": []})
    return out


def petitions(raw, rng, need=6000):
    out = []
    files = sorted(glob.glob(str(raw / "heegyu__korean-petitions/data/*.jsonl")))
    rng.shuffle(files)
    for f in files:
        for line in open(f, encoding="utf-8"):
            if rng.random() > 0.15:
                continue
            r = json.loads(line)
            ss = sentences(clean(r.get("content", "")))
            if len(ss) < 2:
                continue
            start = rng.randint(0, max(0, len(ss) - 3))
            piece = " ".join(ss[start:start + rng.randint(1, 3)])
            if ok(piece, 20, 400):
                kind = rng.choice(["email", "document"])
                out.append({"kind": kind, "app": rng.choice(APPS[kind]), "text": piece,
                            "screen": [clean(r.get("title", ""))] if r.get("title") else []})
            if len(out) >= need:
                return out
    return out


def fineweb(raw, rng):
    import pyarrow.parquet as pq
    out = []
    for doc in pq.read_table(raw / "fw2_ko_test.parquet", columns=["text"]).column("text").to_pylist():
        paras = [clean(p) for p in doc.split("\n") if ok(clean(p), 20, 500)]
        if not paras:
            continue
        i = rng.randrange(len(paras))
        para = paras[i]
        polite_end = re.search(r"(요|죠|다|까)[.!?~]*$", para)
        if not polite_end:
            continue
        kind = "document" if para.endswith(("다.", "다")) else rng.choice(["chat", "email", "document"])
        app = rng.choice(APPS[kind if kind != "chat" else "chat"])
        out.append({"kind": kind, "app": app, "text": para, "screen": paras[max(0, i - 2):i]})
    return out


def casual(raw, rng, need=40000):
    """Casual paragraphs (two or more informal markers, no formal endings) from a FineWeb-2 train shard."""
    import pyarrow.parquet as pq
    path = raw / "fw2_ko_train0.parquet"
    if not path.exists():
        return []
    out = []
    f = pq.ParquetFile(path)
    groups = list(range(f.num_row_groups))
    rng.shuffle(groups)
    for g in groups:
        for doc in f.read_row_group(g, columns=["text"]).column("text").to_pylist():
            paras = [clean(p) for p in doc.split("\n")]
            for k, para in enumerate(paras):
                if ok(para, 15, 300) and len(CASUAL.findall(para)) >= 2 and not FORMAL.search(para):
                    out.append({"kind": "chat", "app": rng.choice(APPS["chat"]), "text": para,
                                "screen": [q for q in paras[max(0, k - 2):k] if ok(q, 4, 300)]})
                    break
        if len(out) >= need:
            break
    return out


def hint_examples(item, rng, pool):
    """App-shaped examples for the mid-line and window-hint groups.

    Mid-line (half): a gap of 1-5 words with the rest of the line after the caret; the completion is the gap and the
    first words after it, which is what the engine scores (MidLine.swift: candidate + text after vs text after).
    Hint: the cut sits where the next word also appears on screen (an earlier turn, the instruction's input, an earlier
    paragraph), with a few unrelated lines mixed into the screen.
    """
    words = item["text"].split(" ")
    if len(words) < 4:
        return []
    screen = list(item.get("screen", []))
    for _ in range(rng.randint(1, 4)):
        screen.insert(rng.randint(0, len(screen)), rng.choice(pool))
    item = dict(item, screen=screen)
    if rng.random() < 0.5 and len(words) >= 5:
        i = rng.randint(1, len(words) - 3)
        j = i + rng.randint(1, min(5, len(words) - i - 1))
        after = " ".join(words[j:])
        completion = " " + " ".join(words[i:j]) + " " + " ".join(words[j:j + 6])
        return [{"prompt": app_prompt(item, " ".join(words[:i]), after[:200], rng), "completion": completion}]
    seen = norm(" ".join(item.get("screen", [])))
    hits = [i for i in range(1, len(words) - 1) if len(re.sub(r"\W", "", words[i])) >= 2
            and re.sub(r"\W", "", words[i]) in seen]
    i = rng.choice(hits) if hits else rng.randrange(len(words) - 2)
    j = min(len(words) - 1, i + rng.randint(3, 8))
    completion = (" " if i else "") + " ".join(words[i:j])
    return [{"prompt": app_prompt(item, " ".join(words[:i]), "", rng), "completion": completion}]


def date_line(rng):
    hour, minute = rng.randint(0, 23), rng.choice([0, 15, 30, 45])
    return (f"It is {rng.choice(WEEKDAYS)}, {rng.choice(MONTHS)} {rng.randint(1, 28)}, {rng.choice([2025, 2026])}, "
            f"around {hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}.")


def app_prompt(item, before, after, rng):
    lines = [f"I am typing in {item['app']}."]
    if item.get("domain"):
        lines.append(f"The website is {item['domain']}.")
    lines.append(KIND_LINE[item["kind"]])
    text = PREAMBLE + "\n".join(lines) + "\n\n"
    screen = [s for s in item.get("screen", []) if s][-6:]
    if screen and rng.random() < 0.85:
        text += "Text on my screen:\n" + "\n".join(screen)[-800:] + "\n\n"
    if after:
        text += "Text that comes right after my cursor:\n" + after + "\n\n"
    volatile = []
    if len(before) >= 12 or rng.random() < 0.3:
        volatile.append("I am writing in Korean.")
    if item["kind"] in ("chat", "email") or rng.random() < 0.1:
        volatile.append(date_line(rng))
    if volatile:
        text += "\n".join(volatile) + "\n\n"
    text += ("What I am writing, up to my cursor:\n\n" if after else "What I am writing:\n\n") + before
    return text


def examples(item, fmt, rng, cuts):
    text = item["text"]
    if item["kind"] == "chat" and rng.random() < STRIP_CHAT:
        text = re.sub(r"[.!?~]+$", "", text).rstrip() or text
    words = text.split(" ")
    out = []
    if OPEN_END and len(words) < 4:
        return out
    for _ in range(cuts):
        i = rng.randrange(len(words) - 2 if OPEN_END else len(words))
        midline = fmt == "app" and len(words) - i >= 4 and rng.random() < 0.1
        if midline:
            j = i + rng.randint(1, 3)
            completion_words, after = words[i:j], " ".join(words[j:])
        else:
            j = min(len(words) - 1 if OPEN_END else len(words), i + (30 if LONG else rng.randint(3, 8)))
            completion_words, after = words[i:j], ""
        before = " ".join(words[:i])
        completion = (" " if i else "") + " ".join(completion_words)
        if END_NEWLINE and not midline and j == len(words):
            completion += "\n"
        prompt = app_prompt(item, before, after, rng) if fmt == "app" else before
        if fmt == "plain" and not prompt:
            continue  # mlx-lm needs a prompt to mask
        out.append({"prompt": prompt, "completion": completion})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("out")
    ap.add_argument("--format", choices=["app", "plain"], default="app")
    ap.add_argument("--size", type=int, default=20000, help="training examples")
    ap.add_argument("--mix", choices=["default", "chat", "natural", "text", "casual", "hint"], default="default",
                    help="natural: fewer questions (no chatbot answers, fewer instructions), more running text")
    ap.add_argument("--open-end", action="store_true",
                    help="completions stop at least one word before the end of the text (no learning to close)")
    ap.add_argument("--long", action="store_true", help="completions run to the end of the text (up to 30 words)")
    ap.add_argument("--strip-chat", type=float, default=0.0, help="share of chat texts without final punctuation")
    ap.add_argument("--no-end-newline", action="store_true", help="never end a completion with a newline")
    ap.add_argument("--cuts", type=int, default=1, help="cuts per text")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    global END_NEWLINE, CHATBOT_ANSWERS, LONG, STRIP_CHAT
    LONG, STRIP_CHAT = args.long, args.strip_chat
    global OPEN_END, HINT
    OPEN_END = args.open_end
    HINT = args.mix == "hint"
    if args.mix in ("casual", "hint"):
        CHATBOT_ANSWERS = False
    END_NEWLINE = not args.no_end_newline
    CHATBOT_ANSWERS = args.mix != "natural"
    raw = Path(args.raw)

    weights = {"chatbot": 0.22, "wos": 0.18, "nsmc": 0.08, "kullm": 0.17, "safe_conv": 0.08, "petitions": 0.07,
               "fineweb": 0.20}
    if args.mix == "chat":
        weights = {"chatbot": 0.35, "wos": 0.25, "nsmc": 0.05, "kullm": 0.12, "safe_conv": 0.08, "petitions": 0.03,
                   "fineweb": 0.12}
    if args.mix == "natural":
        weights = {"chatbot": 0.12, "wos": 0.22, "nsmc": 0.08, "kullm": 0.15, "safe_conv": 0.03, "petitions": 0.12,
                   "fineweb": 0.28}
    if args.mix == "casual":  # messenger-like: casual web paragraphs, chat questions, reviews
        weights = {"chatbot": 0.25, "wos": 0.1, "nsmc": 0.15, "kullm": 0.05, "safe_conv": 0.0, "petitions": 0.0,
                   "fineweb": 0.0, "casual": 0.45}
    if args.mix == "hint":  # mid-line and window-hint examples (app format)
        weights = {"chatbot": 0.0, "wos": 0.35, "nsmc": 0.0, "kullm": 0.25, "safe_conv": 0.0, "petitions": 0.1,
                   "fineweb": 0.2, "casual": 0.1}
    if args.mix == "text":  # running text only: no dialogue turns or reviews
        weights = {"chatbot": 0.0, "wos": 0.0, "nsmc": 0.0, "kullm": 0.3, "safe_conv": 0.05, "petitions": 0.2,
                   "fineweb": 0.45}
    loaders = {"chatbot": chatbot, "wos": wos, "nsmc": nsmc, "kullm": kullm, "safe_conv": safe_conv,
               "petitions": petitions, "fineweb": fineweb, "casual": casual}
    banned = golden_shingles()
    stats = {"format": args.format, "mix": args.mix, "sources": {}}
    picked = []
    need = int((args.size * 1.05) / args.cuts) + 1
    for name, load in loaders.items():
        if not weights.get(name):
            continue
        items = load(raw, rng)
        kept = []
        for it in items:
            t = norm(it["text"]) + "\x00" + norm(" ".join(it.get("screen", [])))
            if any(t[k:k + SHINGLE] in banned for k in range(len(t) - SHINGLE + 1)):
                continue
            kept.append(it)
        rng.shuffle(kept)
        take = kept[: int(need * weights[name])]
        stats["sources"][name] = {"loaded": len(items), "after_golden_filter": len(kept), "used": len(take)}
        picked += take
    rng.shuffle(picked)
    if HINT:
        pool = [" ".join(it["text"].split(" ")[:rng.randint(1, 4)]) for it in rng.sample(picked, min(3000, len(picked)))]
        data = [ex for it in picked for _ in range(args.cuts) for ex in hint_examples(it, rng, pool)]
    else:
        data = [ex for it in picked for ex in examples(it, args.format, rng, args.cuts)]
    rng.shuffle(data)
    n_valid = max(200, len(data) // 40)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, part in (("valid", data[:n_valid]), ("train", data[n_valid:n_valid + args.size])):
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for ex in part:
                f.write(json.dumps(ex, ensure_ascii=False) + "\n")
        stats[name] = len(part)
    stats["kinds"] = {}
    for it in picked:
        stats["kinds"][it["kind"]] = stats["kinds"].get(it["kind"], 0) + 1
    (out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()

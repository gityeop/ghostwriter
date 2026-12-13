#!/usr/bin/env python3
"""Run gw-eval on the golden set (eval/golden/golden.jsonl) and keep one summary per setting.

    python3 eval/scripts/golden.py run baseline
    python3 eval/scripts/golden.py run tree-last -- --context-order nearest-last --context-distance tree
    python3 eval/scripts/golden.py table baseline tree-last

`run` builds gw-eval in release, runs it twice on the set (one suggestion per row, then typing each row's truth
and accepting matching suggestions), and writes eval/golden/results/<name>.json. Flags after `--` go to both runs.
The model defaults to Kanana 1.5 2.1B base in the app's model folder; `--model` changes it. Decoding is
deterministic, so the same setting gives the same scores; only the times change from run to run.

Metrics:
- saved: keystrokes saved when typing the truth (characters; Tab counts as one key, a choice further down the
  list one more key per place)
- first word: the suggestion's first word is the truth's first word
- useful: suggestions shown while typing that were taken at least in part
- cold p50/p95: time to the suggestion for a new prompt with an empty cache (Metal)
- typing p50/p95: time per request while typing, with the prompt of the previous keystroke cached
- hit@k: the truth's first word starts one of the first k distinct choices (`Choices.distinct`)
- distinct@3: distinct first words among the first 3 candidates, divided by the candidates there are (up to 3)

`--private <dir>` writes the results there instead, for sets built from personal writing, which must stay out
of git (for example ~/Documents/ChatGPT/한녕/korean-autocomplete/ghostwriter-golden/).
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "Packages/GhostwriterKit"
RESULTS = ROOT / "eval/golden/results"
DEFAULT_SET = ROOT / "eval/golden/golden.jsonl"
DEFAULT_PRIVATE = Path.home() / "Documents/ChatGPT/한녕/korean-autocomplete/ghostwriter-golden/private.jsonl"
DEFAULT_MODEL = Path.home() / "Library/Application Support/com.mshl.ghostwriter/Models/kanana-base-Q4_K_M.gguf"
WORD = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*")


def words(text):
    return [w.lower() for w in WORD.findall(text or "")]


def first_word(text):
    found = words(text)
    return found[0] if found else None


def build_env():
    env = dict(os.environ)
    xcode = Path("/Applications/Xcode-27.2.0.app/Contents/Developer")
    if "DEVELOPER_DIR" not in env and xcode.exists():
        env["DEVELOPER_DIR"] = str(xcode)
    return env


def gw_eval_binary():
    env = build_env()
    # swift build drops the app's pins from Package.resolved (see #58); put the file back as it was.
    resolved = PACKAGE / "Package.resolved"
    pins = resolved.read_bytes() if resolved.exists() else None
    try:
        subprocess.run(["swift", "build", "-c", "release", "--product", "gw-eval"], cwd=PACKAGE, env=env, check=True,
                       stdout=sys.stderr)
    finally:
        if pins is not None and resolved.read_bytes() != pins:
            resolved.write_bytes(pins)
    bin_path = subprocess.run(
        ["swift", "build", "-c", "release", "--show-bin-path"], cwd=PACKAGE, env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    return Path(bin_path) / "gw-eval"


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round((len(ordered) - 1) * fraction))]


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def hit(choices, truth, k):
    target = first_word(truth)
    return target is not None and any(first_word(c) == target for c in choices[:k])


def summarize(rows, evaluate, typing, k_values=(1, 2, 3)):
    """Metrics for each split, each bundle in each split, and each language in each split."""
    by_id = {r["id"]: r for r in rows}
    groups = {}
    for r in rows:
        for key in (r["split"], f"{r['bundle']}/{r['split']}", f"lang:{r.get('lang', '?')}/{r['split']}"):
            groups.setdefault(key, []).append(r["id"])
    ev = {r["id"]: r for r in evaluate["rows"]}
    ty = {r["id"]: r for r in typing}
    summary = {}
    for name, ids in sorted(groups.items()):
        e = [ev[i] for i in ids if i in ev]
        t = [ty[i] for i in ids if i in ty]
        characters = sum(r["characters"] for r in t)
        shown = sum(r["shown"] for r in t)
        distinct = []
        for r in e:
            top = [c for c in ([r["completion"]] + r["alternatives"])[:3] if first_word(c)]
            if top:
                distinct.append(len({first_word(c) for c in top}) / len(top))
        entry = {
            "rows": len(ids),
            "saved": (characters - sum(r["keystrokes"] for r in t)) / characters if characters else None,
            "firstWord": mean(1.0 if r.get("exactNextWord") else 0.0 for r in e),
            "useful": sum(r["used"] for r in t) / shown if shown else None,
            "coldP50": percentile([r["coldMilliseconds"] for r in e], 0.5),
            "coldP95": percentile([r["coldMilliseconds"] for r in e], 0.95),
            "typingP50": percentile([m for r in t for m in r["milliseconds"]], 0.5),
            "typingP95": percentile([m for r in t for m in r["milliseconds"]], 0.95),
            "distinct3": mean(distinct),
        }
        for k in k_values:
            entry[f"hit{k}"] = mean(1.0 if hit(r.get("choices") or [r["completion"]], by_id[r["id"]]["truth"], k) else 0.0 for r in e)
        summary[name] = {key: (round(value, 4) if isinstance(value, float) else value) for key, value in entry.items()}
    return summary


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]


def run_set(binary, set_path, args, extra, out_dir, label):
    rows = [json.loads(line) for line in Path(set_path).read_text().splitlines() if line.strip()]
    if any(row.get("source") == "local-only" for row in rows):
        raise SystemExit("Use expand --private with a local model and local judge for private reactions.")
    if args.split != "all":
        rows = [r for r in rows if r["split"] == args.split]
    if args.limit:
        rows = rows[: args.limit]
    scratch = out_dir / f".{args.name}-{label}"
    scratch.mkdir(parents=True, exist_ok=True)
    subset = scratch / "rows.jsonl"
    subset.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    extra_eval = extra if "--choices" in extra else extra + ["--choices", "3"]
    common = [str(binary), "--set", str(subset), "--model", str(args.model)]
    eval_json, typing_json = scratch / "evaluate.json", scratch / "typing.json"
    with (scratch / "log.txt").open("w") as log:
        for command in (common + extra_eval + ["--json", str(eval_json)], common + ["--typing"] + extra + ["--json", str(typing_json)]):
            print("$ gw-eval", " ".join(command[1:]), file=sys.stderr)
            subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT)
    evaluate = json.loads(eval_json.read_text())
    typing = json.loads(typing_json.read_text())
    saved = {t["id"]: t["characters"] - t["keystrokes"] for t in typing}
    detail = {
        "name": args.name, "set": Path(set_path).name, "golden": file_hash(set_path), "flags": extra,
        "summary": summarize(rows, evaluate, typing),
        "rows": [
            {"id": r["id"], "completion": r["completion"], "choices": r.get("choices", []), "firstWord": bool(r.get("exactNextWord")),
             "saved": saved.get(r["id"]), "coldMilliseconds": round(r["coldMilliseconds"], 1)}
            for r in evaluate["rows"]
        ],
    }
    (out_dir / f"{args.name}.json").write_text(json.dumps(detail, ensure_ascii=False, indent=1) + "\n")
    return detail


def git_state():
    def git(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {"branch": git("rev-parse", "--abbrev-ref", "HEAD"), "commit": git("rev-parse", "--short", "HEAD"), "dirty": bool(git("status", "--porcelain"))}


def run(args):
    started = time.monotonic()
    binary = gw_eval_binary()
    extra = list(args.extra)
    sets = [("public", Path(args.set), RESULTS)]
    private = Path(args.private_set).expanduser()
    if not args.public_only and private.exists():
        sets.append(("private", private, private.parent / "results"))
    line = {"name": args.name, "split": args.split, "flags": extra, "model": Path(args.model).name, "git": git_state(), "golden": {}, "metrics": {}}
    for label, path, out_dir in sets:
        out_dir.mkdir(parents=True, exist_ok=True)
        detail = run_set(binary, path, args, extra, out_dir, label)
        line["golden"][label] = detail["golden"]
        line["metrics"][label] = detail["summary"]
        print_table([detail], label)
    line["seconds"] = round(time.monotonic() - started)
    summary_line = json.dumps(line, ensure_ascii=False, sort_keys=True)
    # Scores of the private bundle stay with it, outside the repository; the copy here holds the public ones only.
    if "private" in line["metrics"]:
        (private.parent / "results" / f"{args.name}.summary.json").write_text(summary_line + "\n")
    public = {**line, "golden": {"public": line["golden"]["public"]}, "metrics": {"public": line["metrics"]["public"]}}
    (RESULTS / f"{args.name}.summary.json").write_text(json.dumps(public, ensure_ascii=False, sort_keys=True) + "\n")
    print(summary_line)


def fmt(value, kind):
    if value is None:
        return "-"
    if kind == "pct":
        return f"{value * 100:.1f}%"
    if kind == "ms":
        return f"{value:.0f}"
    return f"{value:.2f}"


COLUMNS = [
    ("saved", "saved", "pct"), ("first word", "firstWord", "pct"), ("useful", "useful", "pct"),
    ("hit@1", "hit1", "pct"), ("hit@3", "hit3", "pct"), ("distinct@3", "distinct3", "num"),
    ("cold p50", "coldP50", "ms"), ("cold p95", "coldP95", "ms"), ("typing p50", "typingP50", "ms"), ("typing p95", "typingP95", "ms"),
]


def print_table(results, label=""):
    for result in results:
        print(f"\n{label} {result['name']} (golden {result['golden']})", file=sys.stderr)
        print("| group | rows | " + " | ".join(c[0] for c in COLUMNS) + " |", file=sys.stderr)
        print("|---|---|" + "---|" * len(COLUMNS), file=sys.stderr)
        for group, entry in result["summary"].items():
            if group.startswith("lang:"):
                continue
            print(f"| {group} | {entry['rows']} | " + " | ".join(fmt(entry.get(key), kind) for _, key, kind in COLUMNS) + " |", file=sys.stderr)


def table(args):
    """Compare summary lines: one row per run, for one group."""
    print(f"| run | {args.group} rows | " + " | ".join(c[0] for c in COLUMNS) + " |")
    print("|---|---|" + "---|" * len(COLUMNS))
    folder = Path(DEFAULT_PRIVATE).parent / "results" if args.set == "private" else RESULTS
    for name in args.names:
        line = json.loads((folder / f"{name}.summary.json").read_text())
        entry = line["metrics"].get(args.set, {}).get(args.group)
        if entry:
            print(f"| {name} | {entry['rows']} | " + " | ".join(fmt(entry.get(key), kind) for _, key, kind in COLUMNS) + " |")


def main():
    import expansion

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    expansion.add_parser(sub)
    r = sub.add_parser("run")
    r.add_argument("name")
    r.add_argument("--split", choices=["dev", "holdout", "all"], default="dev")
    r.add_argument("--set", default=str(DEFAULT_SET))
    r.add_argument("--private-set", default=str(DEFAULT_PRIVATE))
    r.add_argument("--public-only", action="store_true")
    r.add_argument("--model", default=str(DEFAULT_MODEL))
    r.add_argument("--limit", type=int, help="first N rows of each set, for a quick check (not comparable)")
    t = sub.add_parser("table")
    t.add_argument("names", nargs="+")
    t.add_argument("--set", default="public", choices=["public", "private"])
    t.add_argument("--group", default="dev")
    argv = sys.argv[1:]
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    args = parser.parse_args(argv[: argv.index("--")] if "--" in argv else argv)
    args.extra = extra
    if args.command == "expand":
        expansion.run(args, sys.modules[__name__])
    else:
        {"run": run, "table": table}[args.command](args)


if __name__ == "__main__":
    main()

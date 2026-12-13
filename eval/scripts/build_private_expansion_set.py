#!/usr/bin/env python3
"""Opt-in, local only. Extract anonymized IDs, AX snapshots and reply-derived cues. Never print content."""
import json
import os
from pathlib import Path
import re

from build_golden_set import agent_window, snapshot

HOME = Path.home()
PRIVATE = HOME / "gw-ft/expand/private"
KAKAO = HOME / "Documents/ChatGPT/한녕/korean-autocomplete/ghostwriter-golden/private.jsonl"
# Only conversation JSONL, never configuration, credentials, tool output or system messages.
EXCLUDE = re.compile(r"https?://|@\w|/Users/|[0-9]{5}|[a-zA-Z0-9_-]{24,}|password|token|auth\.json|api.?key|비밀번호|인증번호", re.I)


def conversation(path, codex):
    last = None
    with path.open() as stream:
        for line in stream:
            entry = json.loads(line)
            if codex:
                if entry.get("type") != "response_item":
                    continue
                message = entry["payload"]
                if message.get("type") != "message":
                    continue
            else:
                if entry.get("type") not in ("user", "assistant") or entry.get("isMeta"):
                    continue
                message = entry["message"]
            role = message.get("role")
            if role not in ("user", "assistant"):
                continue
            content = message["content"]
            if isinstance(content, list):
                content = "\n".join(part["text"] for part in content
                                    if part["type"] in ("text", "input_text", "output_text"))
            if not content:
                continue
            if role == "assistant":
                last = content.strip()
            else:
                if last:
                    yield last[-600:], content.strip()
                last = None


def cue(reply, agent):
    if not 12 <= len(reply) <= 90 or "\n" in reply or EXCLUDE.search(reply) or not re.search("[가-힣]", reply):
        return None
    parts = reply.split()
    if len(parts) < 4 or reply.startswith(("<", "[", "#", "/")):
        return None
    # Preserve a task verb for agent prompts. Messenger turns usually start with the reaction.
    phrase = " ".join(parts[-2:] if agent else parts[:2])
    if 2 <= len(phrase) <= min(12, len(reply) // 2):
        return phrase


def agent_rows(limit):
    seen = set()
    for folder, pattern, app in [(HOME / ".codex/sessions", "*/*/*/rollout-*.jsonl", "Codex"),
                                 (HOME / ".claude/projects", "*/*.jsonl", "Claude Code")]:
        for path in sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True):
            if path.is_symlink():
                continue
            for answer, reply in conversation(path, app == "Codex"):
                reaction = cue(reply, True)
                if not reaction or len(answer) < 45 or EXCLUDE.search(answer) or reply in seen:
                    continue
                seen.add(reply)
                window = agent_window([], "", [(app, answer)])
                yield dict(app=app, kind="aiPrompt", before=reaction, truth=reply, bundle="ai-agent",
                           ax=snapshot(window, 9 * len(reaction)))
                if len(seen) == limit:
                    return


def messenger_rows(limit):
    count = 0
    with KAKAO.open() as stream:
        for line in stream:
            row = json.loads(line)
            reply = row["before"] + row["truth"]
            reaction = cue(reply, False)
            elements = row["ax"]["elements"]
            if not reaction or not elements or EXCLUDE.search(" ".join(e["text"] for e in elements)):
                continue
            # The existing Kakao layout puts a clock after each incoming bubble only.
            if not re.fullmatch(r"오후 \d:\d\d", elements[-1]["text"]):
                continue
            yield dict(app="KakaoTalk", kind="chat", before=reaction, truth=reply, bundle="messenger", ax=row["ax"])
            count += 1
            if count == limit:
                return


if __name__ == "__main__":
    os.umask(0o077)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    if PRIVATE.is_symlink() or PRIVATE.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        raise SystemExit("Private directory must be local and outside the checkout")
    rows = [*agent_rows(20), *messenger_rows(20)]
    if {row["bundle"] for row in rows} != {"ai-agent", "messenger"}:
        raise SystemExit("Missing local conversation source")
    with (PRIVATE / "cases.jsonl").open("x") as f:
        for i, row in enumerate(rows):
            row.update(id=f"local-{i}", after="", source="local-only", lang="ko", split="private")
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

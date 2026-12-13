#!/usr/bin/env python3
"""Render the same preselected 20 public dev cases from two public comparison runs."""
import argparse
import json
import re

from build_expansion_set import OUT, public_rows
from golden import RESULTS, file_hash

# Fixed before the final comparison. Covers each AI reaction and all four bundles.
REVIEW = (3, 5, 7, 8, 10, 12, 18, 24, 39, 40, 41, 43, 45, 54, 57, 58, 63, 65, 75, 80)


def read(name):
    if not re.fullmatch("[a-zA-Z0-9_-]+", name):
        raise ValueError("Use the name of a public result.")
    folder = RESULTS / "expand"
    summary = json.loads((folder / f"{name}.summary.json").read_text())
    if summary["split"] != "dev" or summary["golden"] != file_hash(OUT):
        raise ValueError("Human review is restricted to matching public dev data.")
    return {row["id"]: row for row in json.loads((folder / f"{name}.json").read_text())}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("local")
    parser.add_argument("cloud")
    args = parser.parse_args()
    local, cloud = read(args.local), read(args.cloud)
    rows = public_rows()
    lines = ["# 풀어쓰기 예문 20개", "", "공개 dev에서 미리 고른 AI 10개, 메신저 4개, 메일 4개, 기타 2개입니다.",
             "반대 의미, 맥락 누락, 어색한 말투, 지어낸 사실이 있는지 비교해 주세요. 점수는 자동 판정 결과입니다.", "",
             f"로컬 실험은 \x60{args.local}\x60, 클라우드 실험은 \x60{args.cloud}\x60입니다.", ""]
    for index in REVIEW:
        row = rows[index - 1]
        key = row["id"]
        if row["split"] != "dev":
            raise ValueError("Sample outside public dev.")
        a, b = local[key], cloud[key]
        if a["message"] != b["message"]:
            raise ValueError("Runs used different message context.")
        lines.extend([f'## {index:02} · {row["app"]} · {row["before"]}', "",
                      "> " + a["message"].replace("\n", "\n> "), "", f'- **기준**　{row["truth"]}'])
        for label, record in [("로컬", a), ("클라우드", b)]:
            flag = " · 반대 의미" if record["opposite"] else ""
            lines.append(f'- **{label} {record["score"]:.1f}점{flag}**　{record["completion"] or "미리보기 없음"}')
        lines.extend(["- [ ] 검토 완료", ""])
    (OUT.parent / "expand-review.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()

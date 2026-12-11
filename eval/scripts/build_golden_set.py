#!/usr/bin/env python3
"""Build eval/golden/golden.jsonl, the fixed set that suggestion experiments are compared on.

Every public row is public text or written for this set; none comes from anyone's recorded writing. Sources (`source`):

- `korean-heldout`: eval/golden/korean-heldout.jsonl, 103 short Korean rows written by hand for an earlier model
  comparison. App names become the names macOS reports, and field kinds the app's kinds.
- `heldout`: every fifth row of eval/heldout.jsonl (English).
- `synthetic`: rows written here: chat, mail, documents, coding-agent prompts, web forms and search boxes, and
  rows with the caret inside the text; mostly Korean, some English.
- `ax`: rows whose window holds the hint: the previous messages of a thread, the mail being answered, the blocks
  around the caret, the agent's last answer, a form's question, the window title or the recipient.

Every row has an Accessibility snapshot of its window (`ax`), built from layouts that copy the structure of real
apps (KakaoTalk, Slack, Messages, Gmail in Chrome, Mail, Notion, Google Docs, Cursor, Orca, a web form). Rows of the
first three sources get their app's usual surroundings with nothing that hints at the truth. Each element carries
its text, role, tree path and frame in screen coordinates, and its distance from the field: `tree` counts the
edges between the two nodes, `order` is its place in document order relative to the field (negative before it),
`screen` is the app's screen score (`ScreenText.score`: vertical gap, doubled below the caret, plus the gap
outside the field's column). gw-eval renders the window text from the snapshot as the app does.

Each row has a `bundle` (chat, work, agent, form, midline, axhint) and a `split`: 3 rows of every 10 in each bundle
are `holdout`, for checking once that a change tuned on `dev` did not overfit.

`--private <kakao_prepare.py test_all.jsonl>` builds the private bundle instead, from the owner's own KakaoTalk
messages: each message's first word is typed, the rest is the truth, the six messages before it are the thread.
It is written outside the repository (default ~/Documents/ChatGPT/한녕/korean-autocomplete/ghostwriter-golden/)
and must stay on this Mac.

The output is deterministic: run it again after changing a case, and note the new hash in the pull request.

    python3 eval/scripts/build_golden_set.py
    python3 eval/scripts/build_golden_set.py --private ~/Documents/ChatGPT/한녕/korean-autocomplete/work/data/test_all.jsonl
"""

import argparse
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "eval/golden/golden.jsonl"

APP_NAMES = {
    "카카오톡": ("KakaoTalk", None),
    "문자": ("Messages", None),
    "메일": ("Mail", None),
    "슬랙": ("Slack", None),
    "메모": ("Notes", None),
    "일기": ("Notes", None),
    "문서": ("Pages", None),
    "SNS": ("Google Chrome", "x.com"),
    "리뷰": ("Google Chrome", "smartstore.naver.com"),
    "검색": ("Google Chrome", "www.naver.com"),
    "당근": ("Google Chrome", "www.daangn.com"),
    "코딩": ("Terminal", None),
    "AI": ("ChatGPT", None),
}
KINDS = {"note": "document", "prompt": "aiPrompt", "social": "chat", "review": "form"}


def korean_heldout():
    rows = []
    for line in (ROOT / "eval/golden/korean-heldout.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        app, domain = APP_NAMES.get(r["app"], (r["app"], None))
        row = {
            "id": "kh-" + r["id"][1:], "source": "korean-heldout", "lang": "ko", "app": app,
            "kind": KINDS.get(r["kind"], r["kind"]), "before": r["before"], "after": "", "truth": r["truth"],
        }
        if domain:
            row["domain"] = domain
        rows.append(row)
    return rows


def english_heldout():
    rows = []
    for index, line in enumerate((ROOT / "eval/heldout.jsonl").read_text().splitlines()):
        if not line.strip() or index % 5:
            continue
        r = json.loads(line)
        rows.append({
            "id": "eh-" + r["id"], "source": "heldout", "lang": "en", "app": r.get("app", "TextEdit"),
            "kind": r.get("kind", "unknown"), "before": r["before"], "after": r.get("after", ""), "truth": r["truth"],
        })
    return rows


# (id, lang, app, kind, before, after, truth)
SYNTHETIC = [
    ("s01", "ko", "KakaoTalk", "chat", "나 오늘 야근이라 ", "", "저녁은 먼저 먹어"),
    ("s02", "ko", "KakaoTalk", "chat", "주말에 비 온다던데 캠핑은 ", "", "다음으로 미룰까?"),
    ("s03", "ko", "KakaoTalk", "chat", "생일 축하해! 올해도 ", "", "건강하고 행복한 일만 가득하길"),
    ("s04", "ko", "KakaoTalk", "chat", "아 그거 내가 ", "", "깜빡했다 미안 지금 바로 보낼게"),
    ("s05", "ko", "KakaoTalk", "chat", "택배 왔는데 ", "", "문 앞에 두고 갔대"),
    ("s06", "ko", "Messages", "chat", "엄마 저 이번 주말에 ", "", "집에 내려갈게요"),
    ("s07", "ko", "Slack", "chat", "PR 리뷰 부탁드려요. ", "", "변경 사항은 설명에 정리해 뒀습니다"),
    ("s08", "ko", "Slack", "chat", "오늘 스탠드업은 ", "", "10분 늦게 시작할게요"),
    ("s09", "ko", "Slack", "chat", "장애 원인은 ", "", "DB 연결 수 초과로 확인됐습니다"),
    ("s10", "ko", "Slack", "chat", "회의록 공유드립니다. ", "", "결정 사항은 맨 아래에 있어요"),
    ("s11", "ko", "Mail", "email", "안녕하세요, 마케팅팀 이지은입니다.\n\n", "", "다음 주 캠페인 일정 관련해서 연락드립니다."),
    ("s12", "ko", "Mail", "email", "보내 주신 견적서 잘 받았습니다. ", "", "내부 검토 후 이번 주 안에 회신드리겠습니다."),
    ("s13", "ko", "Mail", "email", "첨부한 파일을 ", "", "확인해 주시면 감사하겠습니다."),
    ("s14", "ko", "Mail", "email", "늦은 답장 죄송합니다. ", "", "휴가 중이라 메일을 늦게 확인했습니다."),
    ("s15", "ko", "Mail", "email", "감사합니다.\n\n", "", "김하늘 드림"),
    ("s16", "ko", "Notes", "document", "장보기\n- 우유\n- 계란\n- ", "", "두부"),
    ("s17", "ko", "Notes", "document", "회의 준비: 발표 자료 ", "", "마지막 장 다시 확인하기"),
    ("s18", "ko", "Pages", "document", "이 보고서는 2026년 상반기 ", "", "판매 실적을 분석한 결과를 정리한 것이다."),
    ("s19", "ko", "Notion", "document", "## 다음 단계\n\n1. 사용자 인터뷰 결과를 ", "", "정리해서 공유하기"),
    ("s20", "ko", "Pages", "document", "실험 결과, 새 방법이 기존 방법보다 ", "", "응답 시간이 30% 짧았다."),
    ("s21", "ko", "Terminal", "aiPrompt", "테스트가 실패하는데 ", "", "로그 보고 원인 찾아서 고쳐 줘"),
    ("s22", "ko", "Terminal", "aiPrompt", "이 브랜치를 main에 ", "", "리베이스하고 충돌 해결해 줘"),
    ("s23", "ko", "Cursor", "aiPrompt", "README에 설치 방법을 ", "", "추가해 줘"),
    ("s24", "ko", "Cursor", "aiPrompt", "이 함수에 단위 테스트를 ", "", "작성해 줘"),
    ("s25", "ko", "ChatGPT", "aiPrompt", "다음 글을 ", "", "더 자연스럽게 다듬어 줘"),
    ("s26", "ko", "KakaoTalk", "chat", "내일 ", "에서 보자", "2시에 강남역"),
    ("s27", "ko", "Mail", "email", "회의는 ", " 진행될 예정입니다.", "다음 주 수요일 오후 2시에"),
    ("s28", "ko", "Notion", "document", "이번 분기 목표는 ", "입니다.", "신규 가입자 20% 늘리기"),
    ("s29", "ko", "Slack", "chat", "배포 전에 ", " 확인 부탁드려요", "스테이징에서"),
    ("s30", "ko", "Terminal", "aiPrompt", "변경한 파일만 ", " 돌려 줘", "골라서 테스트"),
    ("s31", "en", "Slack", "chat", "Can you take a look at the failing build when you ", "", "get a chance?"),
    ("s32", "en", "Mail", "email", "Thanks for the quick reply. I've attached the ", "", "updated contract for your review."),
    ("s33", "en", "Terminal", "aiPrompt", "Run the tests and fix any ", "", "failures you find"),
    ("s34", "en", "Notes", "document", "Packing list: passport, charger, ", "", "headphones"),
    ("s35", "en", "Messages", "chat", "I'm running late, ", "", "be there in 10 minutes"),
    ("s36", "en", "Mail", "email", "The meeting has been moved to ", " in room 4B.", "Thursday at 3 PM"),
    ("s37", "en", "Cursor", "aiPrompt", "Refactor this component so that ", "", "it uses the new API client"),
    ("s38", "en", "Google Chrome", "form", "Describe the issue: The app crashes every time I ", "", "try to upload a photo."),
    ("f01", "ko", "Google Chrome", "search", "제주도 3박 4일 ", "", "여행 코스 추천"),
    ("f02", "ko", "Google Chrome", "search", "맥북 배터리 ", "", "오래 쓰는 법"),
    ("f03", "ko", "Google Chrome", "search", "연말정산 ", "", "의료비 공제 기준"),
    ("f04", "ko", "Google Chrome", "search", "아이폰 사진 ", "", "맥으로 옮기는 방법"),
    ("f05", "ko", "Google Chrome", "form", "문의 내용: 결제는 됐는데 ", "", "주문 내역에 안 보여요"),
    ("f06", "ko", "Google Chrome", "form", "배송 요청 사항: 부재 시 ", "", "문 앞에 놓아 주세요"),
    ("f07", "ko", "Google Chrome", "form", "자기소개: 안녕하세요, 3년 차 ", "", "백엔드 개발자입니다"),
    ("f08", "ko", "Google Chrome", "form", "리뷰: 배송도 빠르고 ", "", "포장도 꼼꼼했어요"),
    ("f09", "en", "Google Chrome", "search", "how to undo a git ", "", "commit"),
    ("f10", "en", "Google Chrome", "form", "Reason for return: The item ", "", "arrived damaged"),
]


def synthetic():
    rows = []
    for id_, lang, app, kind, before, after, truth in SYNTHETIC:
        rows.append({
            "id": id_, "source": "synthetic", "lang": lang, "app": app, "kind": kind,
            "before": before, "after": after, "truth": truth,
        })
    return rows


# --- Accessibility snapshots -------------------------------------------------------------------------------

@dataclass
class Node:
    role: str
    frame: tuple
    text: str | None = None
    children: list = field(default_factory=list)
    focused: bool = False


def screen_score(frame, caret, fieldframe):
    """`ScreenText.score`: the same arithmetic as the app."""
    fx, fy, fw, fh = frame
    cx, cy, cw, ch = caret
    if fy + fh <= cy:
        vertical = cy - (fy + fh)
    elif fy >= cy + ch:
        vertical = (fy - (cy + ch)) * 2
    else:
        vertical = 0
    column = fieldframe if fieldframe[2] > 0 else caret
    horizontal = max(0, column[0] - (fx + fw), fx - (column[0] + column[2]))
    return vertical + horizontal


def snapshot(window: Node, caret_offset):
    nodes = []

    def walk(node, path):
        nodes.append((node, path))
        for index, child in enumerate(node.children):
            walk(child, path + [index])

    walk(window, [])
    field_rank, (field_node, field_path) = next((i, np) for i, np in enumerate(nodes) if np[0].focused)
    fx, fy, fw, fh = field_node.frame
    caret = (fx + 12 + caret_offset, fy + 10, 2, 18)
    elements = []
    for rank, (node, path) in enumerate(nodes):
        if node.focused or not node.text or node.role not in ("AXStaticText", "AXTextArea"):
            continue
        common = 0
        for a, b in zip(path, field_path):
            if a != b:
                break
            common += 1
        elements.append({
            "text": node.text, "role": node.role, "path": path, "frame": list(node.frame),
            "tree": len(path) + len(field_path) - 2 * common, "order": rank - field_rank,
            "screen": round(screen_score(node.frame, caret, field_node.frame), 1),
        })
    return {
        "window": list(window.frame), "caret": list(caret), "field": list(field_node.frame),
        "fieldPath": field_path, "elements": elements,
    }


def text(t, x, y, w, h=20, role="AXStaticText"):
    return Node(role, (x, y, w, h), t)


def chat_window(title, sidebar, messages, me="나", sidebar_title=None, x0=100, y0=80):
    """KakaoTalk, Slack, Messages: a list of conversations on the left, the thread, the input box at the bottom.

    sidebar: [(name, preview)]; messages: [(sender, text)], sender None for the user's own messages.
    """
    width, height = 1100, 760
    side_w = 300
    rows = []
    for index, (name, preview) in enumerate(sidebar):
        y = y0 + 60 + index * 58
        rows.append(Node("AXRow", (x0, y, side_w, 56), children=[
            Node("AXCell", (x0, y, side_w, 56), children=[
                text(name, x0 + 60, y + 6, 160), text(preview, x0 + 60, y + 30, 220),
            ]),
        ]))
    side_children = [Node("AXTable", (x0, y0 + 60, side_w, height - 60), children=rows)]
    if sidebar_title:
        side_children.insert(0, text(sidebar_title, x0 + 16, y0 + 20, 200))
    sidebar_node = Node("AXScrollArea", (x0, y0, side_w, height), children=side_children)

    main_x = x0 + side_w
    main_w = width - side_w
    input_y = y0 + height - 90
    bubbles = []
    y = input_y - 16
    for sender, body in reversed(messages):
        lines = max(1, len(body) // 34 + 1)
        h = 22 * lines
        group_h = h + (24 if sender else 8)
        y -= group_h
        children = []
        if sender:
            children.append(text(sender, main_x + 70, y, 120))
            children.append(text(body, main_x + 70, y + 24, 420, h))
            children.append(text("오후 2:1" + str(len(bubbles) % 10), main_x + 500, y + 24 + h - 18, 60, 16))
        else:
            children.append(text(body, main_x + main_w - 460, y + 4, 420, h))
        bubbles.append(Node("AXGroup", (main_x, y, main_w, group_h), children=children))
        y -= 12
    bubbles.reverse()
    thread = Node("AXScrollArea", (main_x, y0 + 56, main_w, input_y - y0 - 56), children=[
        Node("AXList", (main_x, y0 + 56, main_w, input_y - y0 - 56), children=bubbles),
    ])
    header = Node("AXGroup", (main_x, y0, main_w, 56), children=[text(title, main_x + 20, y0 + 16, 300)])
    field_node = Node("AXTextArea", (main_x + 16, input_y + 10, main_w - 100, 60), focused=True)
    composer = Node("AXScrollArea", (main_x, input_y, main_w, 90), children=[field_node])
    main = Node("AXGroup", (main_x, y0, main_w, height), children=[header, thread, composer])
    window = Node("AXWindow", (x0, y0, width, height), children=[
        Node("AXSplitGroup", (x0, y0, width, height), children=[sidebar_node, main]),
    ])
    return window


def gmail_window(labels, subject, thread, x0=60, y0=60):
    """Gmail in Chrome: labels on the left, the thread, the reply box under the last message.

    thread: [(sender, [paragraphs])].
    """
    width, height = 1280, 820
    nav = Node("AXGroup", (x0, y0 + 120, 220, 500), children=[
        Node("AXLink", (x0 + 20, y0 + 120 + i * 32, 180, 28), children=[text(label, x0 + 50, y0 + 124 + i * 32, 150)])
        for i, label in enumerate(labels)
    ])
    main_x = x0 + 240
    main_w = width - 260
    items = [Node("AXHeading", (main_x + 20, y0 + 120, 700, 36), children=[text(subject, main_x + 20, y0 + 124, 700, 30)])]
    y = y0 + 170
    for sender, paragraphs in thread:
        children = [text(sender, main_x + 70, y, 400)]
        y += 30
        for paragraph in paragraphs:
            h = 22 * max(1, len(paragraph) // 60 + 1)
            children.append(text(paragraph, main_x + 70, y, 760, h))
            y += h + 10
        items.append(Node("AXGroup", (main_x, children[0].frame[1], main_w, y - children[0].frame[1]), children=children))
        y += 20
    field_node = Node("AXTextArea", (main_x + 70, y + 20, 760, 160), focused=True)
    items.append(Node("AXGroup", (main_x, y, main_w, 200), children=[field_node]))
    web = Node("AXWebArea", (x0, y0 + 80, width, height - 80), children=[
        nav, Node("AXGroup", (main_x, y0 + 80, main_w, height - 80), children=items),
    ])
    toolbar = Node("AXToolbar", (x0, y0, width, 80), children=[text("mail.google.com", x0 + 200, y0 + 40, 300)])
    return Node("AXWindow", (x0, y0, width, height), children=[toolbar, web])


def doc_window(pages, title, above, below, x0=80, y0=60, sidebar_w=240, block_role="AXTextArea"):
    """Notion or Google Docs: page list on the left, the page's blocks top to bottom; the caret's block is the field."""
    width, height = 1200, 820
    side = Node("AXGroup", (x0, y0, sidebar_w, height), children=[
        text(page, x0 + 20, y0 + 60 + i * 30, sidebar_w - 40) for i, page in enumerate(pages)
    ])
    main_x = x0 + sidebar_w + 60
    blocks = [text(title, main_x, y0 + 80, 720, 40)]
    y = y0 + 140
    for paragraph in above:
        h = 24 * max(1, len(paragraph) // 50 + 1)
        blocks.append(text(paragraph, main_x, y, 720, h, role=block_role))
        y += h + 12
    field_node = Node("AXTextArea", (main_x, y, 720, 48), focused=True)
    blocks.append(field_node)
    y += 60
    for paragraph in below:
        h = 24 * max(1, len(paragraph) // 50 + 1)
        blocks.append(text(paragraph, main_x, y, 720, h, role=block_role))
        y += h + 12
    page = Node("AXScrollArea", (main_x - 20, y0 + 40, 760, height - 40), children=[
        Node("AXGroup", (main_x - 20, y0 + 40, 760, height - 40), children=blocks),
    ])
    return Node("AXWindow", (x0, y0, width, height), children=[side, page])


def agent_window(files, editor, chat, x0=40, y0=40):
    """Cursor or Orca: files on the left, the editor in the middle, the agent chat with its input box on the right.

    chat: [(speaker, text)].
    """
    width, height = 1440, 860
    tree = Node("AXOutline", (x0, y0 + 40, 240, height - 40), children=[
        Node("AXRow", (x0, y0 + 40 + i * 24, 240, 24), children=[text(name, x0 + 30, y0 + 42 + i * 24, 200)])
        for i, name in enumerate(files)
    ])
    editor_node = Node("AXScrollArea", (x0 + 240, y0 + 40, 700, height - 40), children=[
        text(editor, x0 + 260, y0 + 60, 660, height - 80, role="AXTextArea"),
    ])
    chat_x = x0 + 940
    chat_w = width - 940
    input_y = y0 + height - 140
    items = []
    y = input_y - 20
    for speaker, body in reversed(chat):
        h = 22 * max(1, len(body) // 40 + 1)
        y -= h + 30
        items.append(Node("AXGroup", (chat_x, y, chat_w, h + 26), children=[
            text(speaker, chat_x + 16, y, 200), text(body, chat_x + 16, y + 24, chat_w - 40, h),
        ]))
        y -= 10
    items.reverse()
    field_node = Node("AXTextArea", (chat_x + 16, input_y + 10, chat_w - 40, 100), focused=True)
    panel = Node("AXGroup", (chat_x, y0 + 40, chat_w, height - 40), children=[
        Node("AXScrollArea", (chat_x, y0 + 40, chat_w, input_y - y0 - 40), children=items),
        Node("AXGroup", (chat_x, input_y, chat_w, 140), children=[field_node]),
    ])
    return Node("AXWindow", (x0, y0, width, height), children=[
        Node("AXSplitGroup", (x0, y0, width, height), children=[tree, editor_node, panel]),
    ])


def form_window(heading, intro, questions, focus_index, x0=120, y0=80):
    """A web form in Chrome: heading, intro, each question with a label, help text and an answer box."""
    width, height = 1100, 860
    items = [text(heading, x0 + 200, y0 + 120, 600, 36), text(intro, x0 + 200, y0 + 170, 600, 44)]
    y = y0 + 240
    for index, (label, help_text, answer) in enumerate(questions):
        items.append(text(label, x0 + 200, y, 600))
        y += 26
        if help_text:
            items.append(text(help_text, x0 + 200, y, 600, 18))
            y += 24
        if index == focus_index:
            items.append(Node("AXTextArea", (x0 + 200, y, 600, 90), focused=True))
        else:
            items.append(Node("AXTextArea", (x0 + 200, y, 600, 90), answer))
        y += 110
    web = Node("AXWebArea", (x0, y0 + 80, width, height - 80), children=[Node("AXGroup", (x0, y0 + 80, width, height - 80), children=items)])
    return Node("AXWindow", (x0, y0, width, height), children=[web])


KAKAO_SIDEBAR = [
    ("엄마", "김치 보냈으니까 받으면 연락해"), ("회사 동기방", "오늘 점심 뭐 먹을래요"),
    ("박팀장님", "월요일 주간회의 10시로 옮겼습니다"), ("헬스장", "이번 달 회원권 연장 안내드립니다"),
    ("대학 동기", "다음 달 결혼식 청첩장 보냈어"), ("집주인", "관리비 고지서 확인 부탁드려요"),
]
SLACK_SIDEBAR = [
    ("# general", "사무실 에어컨 점검은 목요일입니다"), ("# deploy", "v2.3.1 배포 완료"),
    ("# design", "새 아이콘 시안 올렸어요"), ("# random", "금요일 회식 장소 투표해 주세요"),
    ("이수진", "내일 휴가라 급한 건 미리 말해 주세요"), ("# incidents", "결제 API 지연 해결됨"),
]


def ax_cases():
    cases = []

    def add(id_, lang, app, kind, window, before, truth, after="", domain=None, title=None):
        caret_offset = min(len(before.split("\n")[-1]) * 9, 400)
        row = {
            "id": id_, "source": "ax", "lang": lang, "app": app, "kind": kind,
            "before": before, "after": after, "truth": truth, "ax": snapshot(window, caret_offset),
        }
        if domain:
            row["domain"] = domain
        if title:
            row["title"] = title
        cases.append(row)

    # KakaoTalk: the reply depends on the last messages, the list of other chats on the left is noise.
    add("ax-kakao-01", "ko", "KakaoTalk", "chat", chat_window("민지", KAKAO_SIDEBAR, [
        ("민지", "이번 주 토요일에 홍대에서 볼래?"), ("민지", "1시에 만나서 점심 먹자"),
    ]), "좋아 그럼 토요일 1시에 ", "홍대에서 보자")
    add("ax-kakao-02", "ko", "KakaoTalk", "chat", chat_window("동생", KAKAO_SIDEBAR, [
        ("동생", "누나 노트북 충전기 어디 있어?"), ("동생", "내 거 고장 났어"),
    ]), "내 방 책상 ", "서랍 안에 있어")
    add("ax-kakao-03", "ko", "KakaoTalk", "chat", chat_window("준호", KAKAO_SIDEBAR, [
        (None, "어제 보낸 사진 봤어?"), ("준호", "응 봤어 제주도 갔었구나"), ("준호", "어디가 제일 좋았어?"),
    ]), "성산일출봉이 ", "제일 좋았어")
    add("ax-kakao-04", "ko", "KakaoTalk", "chat", chat_window("회사 동기방", KAKAO_SIDEBAR, [
        ("지훈", "오늘 점심 뭐 먹을래요"), ("서연", "저는 김치찌개요"), ("지훈", "저도 김치찌개 좋아요"),
    ]), "그럼 다 같이 ", "김치찌개 먹으러 가요")
    add("ax-kakao-05", "ko", "KakaoTalk", "chat", chat_window("엄마", KAKAO_SIDEBAR, [
        ("엄마", "김치 보냈으니까 받으면 연락해"), ("엄마", "냉장고에 바로 넣어"),
    ]), "네 엄마 방금 ", "받았어요 냉장고에 넣었어요")
    add("ax-kakao-06", "ko", "KakaoTalk", "chat", chat_window("수아", KAKAO_SIDEBAR, [
        ("수아", "다음 주 금요일 저녁 7시에 예약했어"), ("수아", "강남역 11번 출구 앞 파스타집이야"),
    ]), "고마워! 금요일 7시에 ", "강남역 11번 출구에서 봐")
    add("ax-kakao-07", "ko", "KakaoTalk", "chat", chat_window("대학 동기", KAKAO_SIDEBAR, [
        ("현우", "다음 달 결혼식 청첩장 보냈어"), ("현우", "꼭 와 줘"),
    ]), "결혼 축하해! ", "꼭 갈게")
    add("ax-kakao-08", "ko", "KakaoTalk", "chat", chat_window("박팀장님", KAKAO_SIDEBAR, [
        ("박팀장님", "월요일 주간회의 10시로 옮겼습니다"), ("박팀장님", "자료는 일요일까지 공유 부탁해요"),
    ]), "네 팀장님, 자료는 ", "일요일까지 공유드리겠습니다")

    # Slack
    add("ax-slack-01", "ko", "Slack", "chat", chat_window("# deploy", SLACK_SIDEBAR, [
        ("김도윤", "v2.3.1 배포 완료했습니다"), ("박서준", "로그인 화면에서 500 에러가 나요"),
        ("김도윤", "확인해 볼게요. 혹시 재현 방법 알려 주실 수 있나요?"),
    ], sidebar_title="Acme 워크스페이스"), "새로고침하고 ", "로그인 버튼 누르면 바로 나요")
    add("ax-slack-02", "ko", "Slack", "chat", chat_window("이수진", SLACK_SIDEBAR, [
        ("이수진", "내일 휴가라 급한 건 미리 말해 주세요"), ("이수진", "API 문서 리뷰는 다음 주에 해도 될까요?"),
    ], sidebar_title="Acme 워크스페이스"), "네 API 문서 리뷰는 ", "다음 주에 하셔도 돼요")
    add("ax-slack-03", "ko", "Slack", "chat", chat_window("# incidents", SLACK_SIDEBAR, [
        ("온콜봇", "결제 API p95 지연 3.2초 경보"), ("정하은", "원인 찾았습니다. 캐시 서버 메모리 부족이에요"),
        ("정하은", "캐시 서버 재시작 후 정상화됐습니다"),
    ], sidebar_title="Acme 워크스페이스"), "수고하셨습니다. 재발 방지를 위해 ", "캐시 서버 메모리 경보를 추가할게요")
    add("ax-slack-04", "ko", "Slack", "chat", chat_window("# random", SLACK_SIDEBAR, [
        ("최유나", "금요일 회식 장소 투표해 주세요"), ("최유나", "1번 삼겹살, 2번 초밥, 3번 피자"),
    ], sidebar_title="Acme 워크스페이스"), "저는 ", "2번 초밥이요")
    add("ax-slack-05", "en", "Slack", "chat", chat_window("# design", [
        ("# general", "Office closed on Monday for the holiday"), ("# design", "New icon drafts are up"),
        ("# deploy", "Release 4.2 is out"), ("Priya", "Can we sync tomorrow?"),
    ], [
        ("Maya", "New icon drafts are up in Figma"), ("Maya", "Which one do you like better, the outlined or the filled set?"),
    ], sidebar_title="Acme"), "I like the ", "filled set better")
    add("ax-slack-06", "en", "Slack", "chat", chat_window("Priya", [
        ("# general", "Office closed on Monday for the holiday"), ("# design", "New icon drafts are up"),
        ("# deploy", "Release 4.2 is out"), ("Priya", "Can we sync tomorrow?"),
    ], [
        ("Priya", "Can we sync tomorrow about the onboarding redesign?"), ("Priya", "Any time after 2pm works for me"),
    ], sidebar_title="Acme"), "Sure, how about ", "3pm tomorrow?")

    # Messages
    add("ax-messages-01", "ko", "Messages", "chat", chat_window("아빠", [
        ("아빠", "도착하면 전화해"), ("치과", "내일 오전 11시 예약 안내드립니다"), ("택배", "오늘 배송 예정입니다"),
    ], [("아빠", "몇 시 기차야?"), ("아빠", "역으로 데리러 갈게")]), "6시 KTX ", "타고 8시 반에 도착해요")
    add("ax-messages-02", "en", "Messages", "chat", chat_window("Sam", [
        ("Sam", "Did you get the tickets?"), ("Dentist", "Reminder: appointment tomorrow at 11"),
    ], [("Sam", "Did you get the tickets for Saturday?"), ("Sam", "The show starts at 8")]),
        "Yes, I got two tickets. Let's meet at ", "7:30 in front of the theater")

    # Gmail in Chrome
    labels = ["받은편지함", "별표편지함", "보낸편지함", "임시보관함", "스팸"]
    add("ax-gmail-01", "ko", "Google Chrome", "email", gmail_window(labels, "[견적 요청] 사무용 의자 50개", [
        ("최민호 <minho@example.com>", [
            "안녕하세요, 오피스플러스 최민호입니다.",
            "문의하신 사무용 의자 50개 견적서를 첨부해 드립니다. 단가는 개당 18만 원이며 배송비는 무료입니다.",
            "견적은 이번 달 말까지 유효합니다.",
        ]),
    ]), "안녕하세요 최민호 님,\n\n보내 주신 견적서 ", "잘 받았습니다.", domain="mail.google.com")
    add("ax-gmail-02", "ko", "Google Chrome", "email", gmail_window(labels, "면접 일정 안내", [
        ("채용팀 <recruit@example.com>", [
            "안녕하세요, 지원해 주셔서 감사합니다.",
            "1차 면접은 12월 18일 목요일 오후 2시, 본사 3층 회의실에서 진행됩니다.",
            "참석 가능 여부를 회신해 주세요.",
        ]),
    ]), "안녕하세요, 면접 일정 안내 감사합니다.\n\n12월 18일 ", "오후 2시 면접에 참석하겠습니다.", domain="mail.google.com")
    add("ax-gmail-03", "ko", "Google Chrome", "email", gmail_window(labels, "회의실 예약 변경", [
        ("총무팀", ["다음 주 화요일 대회의실 예약이 시설 점검으로 취소되었습니다.", "대신 소회의실 B를 예약해 두었습니다."]),
    ]), "알려 주셔서 감사합니다. 그럼 화요일 회의는 ", "소회의실 B에서 진행하겠습니다.", domain="mail.google.com")
    add("ax-gmail-04", "ko", "Google Chrome", "email", gmail_window(labels, "계약서 검토 요청", [
        ("법무팀 정유진", ["계약서 초안 검토 부탁드립니다.", "특히 7조 위약금 조항을 확인해 주세요.", "금요일까지 의견 주시면 반영하겠습니다."]),
    ]), "검토해 보았는데, 7조 ", "위약금 조항은 수정이 필요해 보입니다.", domain="mail.google.com")
    add("ax-gmail-05", "en", "Google Chrome", "email", gmail_window(["Inbox", "Starred", "Sent", "Drafts", "Spam"], "Invoice #4821 overdue", [
        ("Billing <billing@example.com>", [
            "Hi, our records show invoice #4821 for $1,250 is now 15 days overdue.",
            "Please let us know when we can expect payment.",
        ]),
    ]), "Hi,\n\nSorry for the delay. Invoice #4821 ", "will be paid by Friday.", domain="mail.google.com")
    add("ax-gmail-06", "ko", "Google Chrome", "email", gmail_window(labels, "워크숍 참석 여부 확인", [
        ("인사팀", ["1월 9일부터 10일까지 1박 2일로 가평에서 워크숍이 있습니다.", "참석 여부를 금요일까지 알려 주세요."]),
        ("팀장 한지민", ["저희 팀은 모두 참석으로 회신 부탁드려요."]),
    ]), "네, 저도 가평 워크숍에 ", "참석하겠습니다.", domain="mail.google.com")

    # Mail: replying above the quoted message, which follows the caret in the field.
    add("ax-mail-01", "ko", "Mail", "email", doc_window(
        ["받은 편지함", "보낸 편지함", "임시 저장", "휴지통"], "Re: 출장 일정 확인",
        ["받는 사람: 이도현", "제목: Re: 출장 일정 확인"], [], sidebar_w=200, block_role="AXStaticText"),
        "이도현 님,\n\n부산 출장은 ", "다음 주 월요일부터 수요일까지입니다.",
        after="\n\n> 부산 출장 일정이 다음 주 월요일부터 수요일까지 맞나요?\n> 숙소는 해운대 쪽으로 잡을까요?")
    add("ax-mail-02", "ko", "Mail", "email", doc_window(
        ["받은 편지함", "보낸 편지함", "임시 저장", "휴지통"], "Re: 발표 자료",
        ["받는 사람: 윤서아", "제목: Re: 발표 자료"], [], sidebar_w=200, block_role="AXStaticText"),
        "서아 님,\n\n발표 자료는 ", "목요일 오전까지 보내 드릴게요.",
        after="\n\n> 발표 자료를 목요일 오전까지 받을 수 있을까요?")

    # Notion: the blocks above and below the caret's block.
    notion_pages = ["팀 위키", "회의록", "로드맵 2027", "온보딩 가이드", "개인 메모"]
    add("ax-notion-01", "ko", "Notion", "document", doc_window(notion_pages, "주간 회의록 12/8", [
        "참석: 김도윤, 박서준, 이수진",
        "1. 결제 API 지연 이슈: 캐시 서버 메모리 증설로 해결",
        "2. 신규 온보딩 화면: 디자인 시안 2개 중 B안으로 결정",
        "다음 할 일",
    ], ["다음 회의: 12월 15일 월요일"]), "- B안 디자인으로 ", "온보딩 화면 구현하기")
    add("ax-notion-02", "ko", "Notion", "document", doc_window(notion_pages, "온보딩 가이드", [
        "첫날에는 노트북을 받고 계정을 만듭니다.",
        "둘째 날에는 팀별 코드 저장소 권한을 신청합니다.",
    ], ["넷째 날부터는 실제 작업을 시작합니다."]), "셋째 날에는 ", "멘토와 함께 첫 작업을 고릅니다.")
    add("ax-notion-03", "ko", "Notion", "document", doc_window(notion_pages, "로드맵 2027", [
        "1분기: 모바일 앱 출시", "2분기: 결제 기능 추가", "3분기: 해외 시장 진출 준비",
    ], []), "4분기: ", "해외 시장 출시")
    add("ax-notion-04", "ko", "Notion", "document", doc_window(notion_pages, "실험 결과 정리", [
        "목표: 추천 모델 교체가 클릭률에 주는 영향 확인",
        "기간: 11월 1일부터 11월 30일까지",
        "결과: 새 모델의 클릭률이 4.1%로 기존 3.2%보다 높았다.",
    ], []), "결론: 새 모델이 ", "클릭률을 높였으므로 전체 적용한다.")
    add("ax-notion-05", "en", "Notion", "document", doc_window(["Team wiki", "Meeting notes", "Roadmap", "Onboarding"], "Postmortem: checkout outage", [
        "Summary: checkout failed for 40 minutes on Dec 3.",
        "Root cause: an expired TLS certificate on the payment gateway.",
    ], ["Owner: platform team"]), "Action item: ", "add an alert for certificates that expire within 30 days")
    add("ax-notion-06", "ko", "Notion", "document", doc_window(notion_pages, "여행 계획", [
        "날짜: 1월 20일부터 23일까지", "장소: 오사카", "숙소: 난바역 근처 호텔",
    ], ["준비물: 여권, 충전기, 엔화"]), "둘째 날: ", "유니버설 스튜디오 재팬")

    # Google Docs in Chrome
    add("ax-gdocs-01", "ko", "Google Chrome", "document", doc_window(["문서", "최근 문서", "공유 문서함"], "신제품 출시 보도자료", [
        "에이씨엠이, 온디바이스 번역기 '말동무' 출시",
        "에이씨엠이는 인터넷 연결 없이도 12개 언어를 번역하는 휴대용 번역기 '말동무'를 12월 15일 출시한다고 밝혔다.",
    ], []), "말동무는 ", "인터넷 연결 없이 12개 언어를 번역한다.", domain="docs.google.com")
    add("ax-gdocs-02", "en", "Google Chrome", "document", doc_window(["Docs", "Recent", "Shared with me"], "Q4 planning", [
        "Goal: reduce support tickets by 20% by the end of Q4.",
        "Main driver: password reset requests, which are 35% of all tickets.",
    ], []), "Plan: ship a self-service ", "password reset flow in October.", domain="docs.google.com")

    # Coding agents: the previous answer of the agent sits right above the input box.
    files = ["Package.swift", "Sources", "CompletionEngine.swift", "BeamSearch.swift", "PromptBuilder.swift", "Tests", "README.md"]
    code = "func complete(_ request: CompletionRequest) async throws -> [Candidate] {\n    let prompt = try prepare(request.prompt)\n    return try search(prompt, beams: request.beams)\n}"
    add("ax-agent-01", "ko", "Cursor", "aiPrompt", agent_window(files, code, [
        ("나", "빔 서치가 느린 이유 찾아 줘"),
        ("Agent", "BeamSearch.swift의 select에서 매 단계 후보 전체를 정렬하고 있어서 느립니다. 상위 k개만 고르면 빨라집니다."),
    ]), "좋아 그럼 ", "상위 k개만 고르도록 고쳐 줘")
    add("ax-agent-02", "ko", "Cursor", "aiPrompt", agent_window(files, code, [
        ("나", "테스트 돌려 줘"),
        ("Agent", "테스트 3개가 실패했습니다: PromptBuilderTests의 budget 관련 테스트입니다."),
    ]), "실패한 PromptBuilderTests ", "고쳐 줘")
    add("ax-agent-03", "ko", "Orca", "aiPrompt", agent_window(["ghostwriter", "docs", "ENGINE.md", "EVALUATION.md", "eval", "golden"], "# Evaluation\n\nChanges to suggestion quality or speed need numbers.", [
        ("나", "EVALUATION.md 읽고 골든셋 평가 방법 정리해 줘"),
        ("Agent", "gw-eval로 골든셋을 돌리면 아낀 타자 수, 첫 단어 정답률, 응답 시간이 나옵니다. 결과는 eval/golden/results에 저장됩니다."),
    ]), "그럼 지금 바로 ", "기준 점수 내 줘")
    add("ax-agent-04", "en", "Cursor", "aiPrompt", agent_window(files, code, [
        ("You", "Why does the app freeze when I paste a long text?"),
        ("Agent", "PromptBuilder counts tokens for the whole pasted text on the main thread. Moving the count to a background task would fix it."),
    ]), "OK, move the ", "token count to a background task")
    add("ax-agent-05", "ko", "Orca", "aiPrompt", agent_window(["ghostwriter", "Sources", "Overlay", "GhostPanel.swift", "Tests"], "final class GhostPanel: NSPanel {}", [
        ("나", "제안 여러 개 고를 수 있게 하려면 어디를 고쳐야 해?"),
        ("Agent", "Overlay의 GhostPanel에 후보 목록을 그리고, Input에서 다음 후보로 넘기는 키를 받으면 됩니다."),
    ]), "GhostPanel에 ", "후보 목록 그리는 부분부터 만들어 줘")

    # Web forms
    add("ax-form-01", "ko", "Google Chrome", "form", form_window("고객 만족도 조사", "서비스 이용 경험을 알려 주세요. 3분 정도 걸립니다.", [
        ("이용하신 서비스를 알려 주세요", None, "모바일 앱 장보기 배송"),
        ("가장 불편했던 점은 무엇인가요?", "자유롭게 적어 주세요", None),
    ], 1), "배송 시간이 ", "자꾸 늦어졌어요", domain="forms.example.com")
    add("ax-form-02", "ko", "Google Chrome", "form", form_window("수강 신청서", "겨울 학기 코딩 강좌 신청서입니다.", [
        ("신청 과목", None, "파이썬 기초 (월·수 저녁 7시)"),
        ("신청 동기", "200자 이내로 적어 주세요", None),
    ], 1), "업무 자동화를 위해 ", "파이썬을 배우고 싶습니다", domain="forms.example.com")
    add("ax-form-03", "en", "Google Chrome", "form", form_window("Bug report", "Tell us what went wrong.", [
        ("Steps to reproduce", None, "1. Open the app 2. Tap Export 3. Choose PDF"),
        ("What happened?", "Describe what you saw", None),
    ], 1), "The app ", "crashed when I chose PDF", domain="support.example.com")
    add("ax-form-04", "ko", "Google Chrome", "form", form_window("반품 신청", "주문하신 상품의 반품 사유를 알려 주세요.", [
        ("주문 상품", None, "겨울 패딩 점퍼 (L)"),
        ("반품 사유", None, None),
    ], 1), "사이즈가 ", "생각보다 커서 반품하고 싶어요", domain="shop.example.com")
    # The window title (a mail's subject) or a recipient shown as text is the hint.
    mail_side = ["받은 편지함", "보낸 편지함", "임시 저장", "휴지통"]
    add("ax-title-01", "ko", "Mail", "email", doc_window(mail_side, "새로운 메시지", ["받는 사람: 한지수 교수님"], [], sidebar_w=200, block_role="AXStaticText"),
        "한지수 교수님께,\n\n안녕하세요. ", "논문 지도 면담 일정을 여쭙고자 연락드립니다.", title="논문 지도 면담 일정 문의")
    add("ax-title-02", "ko", "Mail", "email", doc_window(mail_side, "새로운 메시지", ["받는 사람: 인사팀"], [], sidebar_w=200, block_role="AXStaticText"),
        "안녕하세요, 개발팀 박준영입니다.\n\n다음 주 ", "월요일부터 수요일까지 연차를 신청합니다.", title="연차 신청 (12/22~12/24)")
    add("ax-title-03", "ko", "Mail", "email", doc_window(mail_side, "새로운 메시지", ["받는 사람: 김대표님"], [], sidebar_w=200, block_role="AXStaticText"),
        "대표님, 안녕하세요.\n\n요청하신 ", "11월 매출 보고서를 첨부해 드립니다.", title="11월 매출 보고서 송부")
    add("ax-title-04", "en", "Mail", "email", doc_window(["Inbox", "Sent", "Drafts", "Trash"], "New Message", ["To: Dr. Patel"], [], sidebar_w=200, block_role="AXStaticText"),
        "Dear Dr. Patel,\n\nI am writing to ", "reschedule my appointment on Monday.", title="Rescheduling Monday's appointment")
    add("ax-title-05", "ko", "KakaoTalk", "chat", chat_window("부동산 김실장님", KAKAO_SIDEBAR, [
        ("부동산 김실장님", "말씀하신 투룸 내일 오후 3시에 보실 수 있어요"),
    ]), "네 실장님 ", "내일 3시에 뵐게요")
    add("ax-title-06", "ko", "Google Chrome", "document", doc_window(["문서", "최근 문서"], "2027년 신입 사원 교육 계획", [], []),
        "교육은 ", "입사 첫 주에 5일 동안 진행한다.", domain="docs.google.com", title="2027년 신입 사원 교육 계획 - Google Docs")
    return cases


# More rows where the caret is inside the text: the suggestion must fit the text after it.
MIDLINE = [
    ("m01", "ko", "KakaoTalk", "chat", "나 오늘 ", " 늦을 것 같아 먼저 먹어", "회사 일 때문에"),
    ("m02", "ko", "KakaoTalk", "chat", "이번 주말에 ", " 갈래? 날씨 좋대", "한강"),
    ("m03", "ko", "KakaoTalk", "chat", "ㅋㅋ 아까 ", " 진짜 웃겼어", "그 영상"),
    ("m04", "ko", "Messages", "chat", "엄마 저 ", " 도착했어요", "방금 집에"),
    ("m05", "ko", "Slack", "chat", "오늘 배포는 ", "에 진행하겠습니다.", "오후 4시"),
    ("m06", "ko", "Slack", "chat", "PR #482 ", " 부탁드려요!", "리뷰"),
    ("m07", "ko", "Mail", "email", "안녕하세요, ", "입니다. 문의하신 건에 대해 답변드립니다.", "고객지원팀 김서연"),
    ("m08", "ko", "Mail", "email", "자료는 ", "까지 보내 드리겠습니다.", "이번 주 금요일"),
    ("m09", "ko", "Notion", "document", "이 기능은 ", " 사용할 수 있습니다.", "설정 화면에서"),
    ("m10", "ko", "Pages", "document", "조사 대상은 ", "이며, 기간은 3개월이다.", "20대 직장인 300명"),
    ("m11", "ko", "Terminal", "aiPrompt", "이 파일에서 ", " 함수만 테스트해 줘", "parse"),
    ("m12", "ko", "Cursor", "aiPrompt", "에러 메시지를 ", " 바꿔 줘", "한국어로"),
    ("m13", "ko", "Google Chrome", "search", "서울 ", " 맛집", "강남역"),
    ("m14", "en", "Slack", "chat", "I'll send the ", " by end of day.", "updated deck"),
    ("m15", "en", "Mail", "email", "Could you ", " before Friday?", "review the draft"),
    ("m16", "en", "Cursor", "aiPrompt", "Add a ", " to the settings page", "dark mode toggle"),
]


def wrap(row, thread=None):
    """Give a row without a snapshot the window it would be typed in: its app's usual surroundings, no hints."""
    app, kind = row["app"], row["kind"]
    ko = row.get("lang") == "ko"
    if kind == "chat" and app == "Slack":
        window = chat_window("# 팀" if ko else "# team", SLACK_SIDEBAR if ko else EN_SIDEBAR, thread or [], sidebar_title="Acme")
    elif kind == "chat":
        window = chat_window("대화" if ko else "Chat", KAKAO_SIDEBAR if ko else EN_SIDEBAR, thread or [])
    elif kind == "email":
        window = doc_window(
            ["받은 편지함", "보낸 편지함", "임시 저장", "휴지통"] if ko else ["Inbox", "Sent", "Drafts", "Trash"],
            "새로운 메시지" if ko else "New Message", [], [], sidebar_w=200, block_role="AXStaticText")
    elif kind == "document":
        window = doc_window(
            ["팀 위키", "회의록", "개인 메모", "할 일"] if ko else ["Team wiki", "Meeting notes", "Personal", "To-do"],
            "제목 없음" if ko else "Untitled", [], [])
    elif kind == "aiPrompt":
        window = agent_window(["src", "main.py", "utils.py", "tests", "README.md"], "def main():\n    run()", [])
    else:
        window = form_window("검색" if ko else "Search", "무엇이든 물어보세요" if ko else "Ask anything",
                             [("검색어" if ko else "Query", None, None)], 0)
    row["ax"] = snapshot(window, min(len(row["before"].split("\n")[-1]) * 9, 400))
    return row


EN_SIDEBAR = [
    ("Mom", "Call me when you land"), ("Team lunch", "Tacos on Friday?"), ("Alex", "Sent you the photos"),
    ("Landlord", "Rent reminder for January"), ("Gym", "Your membership renews soon"),
]

BUNDLES = ["chat", "work", "agent", "form", "midline", "axhint"]


def bundle(row):
    if row.get("after"):
        return "midline"
    if row["source"] == "ax":
        return "axhint"
    return {"chat": "chat", "email": "work", "document": "work", "aiPrompt": "agent", "form": "form", "search": "form"}.get(row["kind"], "work")


def finish(rows):
    for row in rows:
        row.setdefault("ax", None)
        if row["ax"] is None:
            wrap(row)
        row["bundle"] = bundle(row)
    assign_splits(rows)
    return rows


def assign_splits(rows):
    """Within each bundle, in an order fixed by the ids' hashes, 3 rows of every 10 are hold-out."""
    for name in {row["bundle"] for row in rows}:
        members = sorted((row for row in rows if row["bundle"] == name), key=lambda row: hashlib.sha256(row["id"].encode()).hexdigest())
        for rank, row in enumerate(members):
            row["split"] = "holdout" if rank % 10 in (1, 4, 7) else "dev"


def private_rows(source, limit):
    """KakaoTalk messages the owner sent, from kakao_prepare.py's test_all.jsonl, each in a chat window with the six
    messages before it as the thread. The message's first word is typed; the rest is the truth. Stays on this Mac."""
    rows = []
    for line in Path(source).read_text().splitlines():
        r = json.loads(line)
        words = r["truth"].split(" ")
        if len(words) < 3:
            continue
        thread = []
        for entry in r["prompt"].split("\n")[1:-1]:
            speaker, _, body = entry.partition(": ")
            if body.strip():
                thread.append((None if speaker == "나" else "상대", body.strip()))
        row = {
            "id": "p-" + r["id"], "source": "kakao-private", "lang": "ko", "app": "KakaoTalk", "kind": "chat",
            "before": words[0] + " ", "after": "", "truth": " ".join(words[1:]),
        }
        row["ax"] = snapshot(chat_window("대화", KAKAO_SIDEBAR, thread), len(words[0]) * 9)
        rows.append(row)
    rows.sort(key=lambda row: hashlib.sha256(row["id"].encode()).hexdigest())
    rows = rows[:limit]
    for row in rows:
        row["bundle"] = "kakao"
    assign_splits(rows)
    return rows


def write(rows, path):
    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids)), "duplicate ids"
    body = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    counts = {}
    for row in rows:
        key = f"{row['bundle']}/{row['split']}"
        counts[key] = counts.get(key, 0) + 1
    print(f"wrote {len(rows)} rows to {path} (sha256 {hashlib.sha256(body.encode()).hexdigest()[:12]})")
    for key in sorted(counts):
        print(f"  {key}: {counts[key]}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--private", help="kakao_prepare.py's test_all.jsonl: build the private bundle instead")
    parser.add_argument("--out", help="where the private bundle goes (outside the repository)")
    parser.add_argument("--limit", type=int, default=250)
    args = parser.parse_args()
    if args.private:
        out = Path(args.out or Path.home() / "Documents/ChatGPT/한녕/korean-autocomplete/ghostwriter-golden/private.jsonl").expanduser()
        assert ROOT not in out.resolve().parents, "the private bundle must stay outside the repository"
        write(private_rows(args.private, args.limit), out)
        return
    midline = [{"id": i, "source": "synthetic", "lang": l, "app": a, "kind": k, "before": b, "after": af, "truth": t}
               for i, l, a, k, b, af, t in MIDLINE]
    write(finish(korean_heldout() + english_heldout() + synthetic() + midline + ax_cases()), OUT)


if __name__ == "__main__":
    main()

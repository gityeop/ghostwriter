# Golden set

A fixed set for comparing changes to suggestions: prompts, window text, beam search, models. Build it with
`eval/scripts/build_golden_set.py` and run it with `eval/scripts/golden.py`.

```sh
# Dev split, public and private bundles (the private one only where it exists on this Mac)
python3 eval/scripts/golden.py run <name> [-- <gw-eval flags>]

# Once, before merging: the hold-out split
python3 eval/scripts/golden.py run <name>-holdout --split holdout [-- <gw-eval flags>]

# Compare runs
python3 eval/scripts/golden.py table baseline <name> --group dev
```

`run` builds gw-eval in release, runs each set twice (one suggestion per row; typing each row's truth and
accepting matching suggestions) and prints one JSON line on stdout: every metric for every split, bundle and
language, the hash of each set, the git commit and the time taken. Its public part goes to
`results/<name>.summary.json` and per-row results to `results/<name>.json`. Everything from the private bundle,
its scores included, goes to the private bundle's `results/` folder, never here. `table --set private` reads it. Flags after `--` go to both gw-eval runs, for example `--beams 4` or `--model x.gguf`.

## Bundles

| Bundle | Rows | What |
|---|---|---|
| chat | 69 | Messenger chat, mostly casual Korean |
| work | 60 | Work mail, documents, notes |
| agent | 21 | Prompts to coding agents and chat assistants |
| form | 21 | Web forms, reviews, search boxes |
| midline | 28 | The caret inside the text: the suggestion must fit what follows |
| axhint | 45 | The window holds the hint: the thread, the mail answered, nearby blocks, the window title |
| kakao (private) | 200 | The owner's own KakaoTalk messages with their thread; on this Mac only |

3 rows of every 10 in each bundle are `holdout`. Tune on `dev`; run `holdout` once at the end.

Every row has an Accessibility snapshot of its window (`ax`): the text elements, their tree paths and frames,
and their distance from the field (`tree`, `order`, `screen`). gw-eval renders the window text from it with the
app's own code (`renderWindowText`), so a change to how window text is picked or ordered shows in the scores.

## Metrics

| Metric | Meaning |
|---|---|
| saved | Keystrokes saved when typing the truth, in characters; Tab counts one key |
| firstWord | The first suggestion's first word is the truth's first word |
| useful | Share of suggestions shown while typing that were taken at least in part |
| hit1, hit2, hit3 | The truth's first word starts one of the first k distinct choices (candidates with different first words) |
| distinct3 | Distinct first words among the first 3 candidates, over the number of candidates (up to 3) |
| coldP50, coldP95 | Time to a suggestion for a new prompt with an empty cache, ms (Metal) |
| typingP50, typingP95 | Time per request while typing, with the previous keystroke's prompt cached, ms |

Decoding is deterministic: the same code, model and flags give the same quality metrics. Times change from run to
run and with what else runs on the Mac; compare them only between runs made one after the other on the same Mac.

## Baseline

Kanana 1.5 2.1B base Q4_K_M, the app's defaults, Apple M3 Max with 36 GB of memory: `results/baseline.summary.json`.

| Split | Rows | saved | first word | useful | hit@1 | hit@3 | cold p50 / p95 | typing p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| dev | 170 | 31.3% | 22.9% | 41.9% | 22.9% | 30.0% | 271 / 468 ms | 166 / 398 ms |
| holdout | 74 | 36.3% | 17.6% | 45.0% | 17.6% | 23.0% | 262 / 411 ms | 156 / 350 ms |

Mid-line rows get almost no suggestion (first word 0%): the engine keeps a mid-line candidate only when it
scores better than inserting nothing. A full run of both sets and both splits took 13 minutes; the public dev
split alone takes about 4.

## 풀어쓰기 골든셋

[모델 비교 결과](expand-report.md)와 [사람이 검토할 공개 예문 20건](expand-review.md)을 함께 볼 수 있습니다.

`python3 eval/scripts/build_expansion_set.py`로 공개 합성 사례를 다시 만듭니다.
`expand.jsonl`은 기존 AX 화면 생성기와 ID 해시 분할 규칙을 씁니다. `before`는 사용자가 쓴 짧은 반응이며
`truth`와 선택 사항인 `reference`는 입력 전체를 대신할 문장입니다. 이 두 필드는 생성 모델에 전달하지 않습니다.
AI 대화에는 코드 편집기, 폐기된 제안, 긴 조사 기록과 인용된 지시를 넣었습니다. 메신저와 메일에는 다른 대화나 앞선 발신 내용이 섞여 있습니다.

| 묶음 | dev | holdout | 확인할 동작 |
|---|---:|---:|---|
| ai-agent | 28 | 12 | 동의·진행·O·X·다른 방향·자유 입력을 사용자의 지시문으로 변환 |
| messenger | 11 | 5 | 직전 질문에 맞는 대화체 답장 |
| mail | 10 | 4 | 조건과 수신 상대가 맞는 정중한 회신 |
| other | 7 | 3 | 게시판·문서 댓글·문의 답장 |
| 합계 | 56 | 24 | dev에서 조정하고 선정된 후보만 holdout에서 한 번 평가 |

### 채점 기준

판정 모델에는 화면에서 추린 직전 메시지, 앱, 반응, 기준 문장과 후보 한 개만 제공합니다.
각 항목은 통과 1점, 실패 0점입니다. 같은 뜻의 다른 표현도 통과할 수 있습니다.

| 항목 | 통과 | 실패 |
|---|---|---|
| 의도 | 긍정·거절·대안·순서·범위가 일치함 | 선택지를 바꾸거나 ‘먼저’와 ‘만’을 무시함 |
| 맥락 | 직전 제안의 대상이나 작업을 정확히 짚음 | 아무 대화에나 쓸 수 있거나 다른 메시지를 인용함 |
| 길이·말투 | 간결한 한두 문장으로 AI에는 지시하고 사람에게는 적절한 높임말이나 반말로 답함 | 역할이 바뀌거나 해설·목록이 섞임 |
| 사실성 | 반응과 해당 대화가 뒷받침하는 내용만 포함 | 새 일정·수치·작업·이유를 지어내거나 완료됐다고 단정함 |

기준 문장과 후보에서 공백과 구두점을 지운 뒤 인접 두 글자들의 중복 횟수를 고려한 Dice 유사도 중 가장 높은 값을 씁니다.
최종 점수는 의도 35점, 맥락 25점, 길이·말투 15점, 사실성 15점, 기준 문장 유사도 10점의 합입니다.
**반대 의미**(거절을 승인으로, 승인을 거절로, 명시적 금지를 실행 지시로 바꾸는 등)는 따로 판정하고 해당 행을 0점 처리합니다.
빈 결과도 0점입니다. 반대 의미 오류율과 미리보기 제공률의 분모는 전체 사례 수입니다.

### 비공개 처리

`python3 eval/scripts/build_private_expansion_set.py`는 이 Mac에 있는 대화 JSONL과 기존 카카오톡 비공개 세트만 읽습니다.
직전 응답이 있는 실제 작성 문장에서 짧은 단서를 추출해 원문을 기준으로 삼습니다. 직접 짧은 반응을 기록한 데이터와 차이가 있고
입력에 담기지 않은 의도를 복원하기 어려울 수 있습니다. 공개 세트와 따로 해석합니다.
파일은 저장소 밖 `~/gw-ft/expand/private/`에만 두며 이미 있으면 덮어쓰지 않습니다.
생성과 판정 모두 로컬 GGUF만 사용하고, 출력은 집계 점수로 제한합니다. 공개용 파일이나 사람 검토용 샘플에는 포함하지 않습니다.
실제 AX 스냅숏에 쓸 수 있는 직전 메시지가 없으면 앱처럼 생성을 건너뛰며 해당 행은 미표시 0점으로 분모에 남습니다.
스냅숏 자체가 없거나 공개 합성 예문에서 직전 메시지가 사라진 경우에는 입력 오류로 평가를 중단합니다.

### 재현 방법

프로젝트 루트에서 한 번에 한 실험만 실행합니다. 시작 전 `memory_pressure` 여유가 25% 이상인지 확인하고
실행 중 10% 아래로 내려가면 일시 정지합니다. [모델 파일 목록](results/expand/models.json)에 다운로드 버전과 SHA-256이 있습니다.

```sh
# 공개 dev. 로컬 생성과 클라우드 판정을 분리할 수도 있습니다.
python3 eval/scripts/golden.py expand dev-local --model ~/gw-ft/expand/q4.gguf --stage generate
python3 eval/scripts/golden.py expand dev-local --model ~/gw-ft/expand/q4.gguf --stage grade --judge-codex gpt-6.3-astra
python3 eval/scripts/golden.py expand dev-cloud --codex gpt-6-luna --judge-codex gpt-6.3-astra
python3 eval/scripts/golden.py expand dev-haiku --claude claude-haiku-5-5 --judge-codex gpt-6.3-astra

# 공개 dev의 고정된 20건을 두 모델의 출력과 함께 expand-review.md에 씁니다.
python3 eval/scripts/expansion_review.py dev-local dev-cloud

# 비공개. 두 모델은 같은 프로세스에서 하나씩 로드합니다. 생성문과 원문은 출력하지 않습니다.
python3 eval/scripts/golden.py expand personal --private --model ~/gw-ft/expand/q4.gguf --judge-model ~/gw-ft/expand/q8.gguf
```

공개 모델을 정한 뒤에만 새 실험 이름에 `--split holdout`을 지정해 한 번 실행합니다.
`--limit`은 dev에서만 사용합니다. `--stage grade`는 생성 결과를 다시 쓰지 않고 같은 이름의 저장된 예측을 채점합니다.
공개 실행은 합성 생성기로 재현되는 데이터만 입력받습니다. 클라우드 생성기는 해당 앱·반응에 맞춘 시스템 지침과 추린 화면 맥락만 받습니다.
판정기는 최대 8건씩 받아 각 항목과 반대 의미 여부를 독립적으로 판정합니다.
비공개 판정기는 같은 기준을 질문별로 나눠 각 답의 1과 0 토큰 중 확률이 높은 값을 택합니다.
의도·맥락·말투·사실성은 1이 통과입니다. 반대 의미는 기준 문장과 후보만 따로 비교하며 0은 양립할 수 없는 결정입니다.
빈 후보는 반대 의미 오류에 포함하지 않습니다. 판정기가 달라 공개와 비공개 점수를 직접 비교하기 어렵습니다.

로컬 판정기의 승인·거절·선택지 검사는 공개 예문만 씁니다. GGUF 경로를 지정한 경우에만 모델을 로드합니다.

```sh
GW_EXPANSION_JUDGE="$HOME/gw-ft/expand/q8.gguf" swift test --package-path Packages/GhostwriterKit --filter localJudgeDistinguishesApprovalAndRejection
```

판정 문구는 공개 dev의 AI·메신저 예문 14건으로 조정했습니다. 나머지 25건에서 Qwen3 8B Q4_K_M은 기준 문장과 같은 결정을 25/25건,
직접 반대로 바꾼 결정을 25/25건 구별했습니다. 같은 25개 입력에 대한 여러 모델의 실제 출력 145건에서는 공개 판정기와 129건에서 일치했습니다.
특히 공개 판정기가 반대로 본 12건 중 8건만 로컬 판정기도 반대로 봤습니다. 두 판정기 모두 사람 검토가 필요합니다.

공개 결과는 `results/expand/<이름>.summary.json`과 `<이름>.json`에 저장됩니다.
미리보기 지연은 입력 후 대기 450ms에 저장된 AX 요소 선별, 프롬프트 작성, 문장 생성 시간을 더한 값입니다.
화면을 직접 읽는 시간과 그리는 시간은 포함하지 않습니다. p50과 p90은 표시된 건만 사용합니다.
첫 요청은 모델 로드 직후 첫 행이고 로드 시간은 `loadMilliseconds`로 따로 기록합니다.
클라우드 지연에는 매번 새 Codex 또는 Claude CLI를 시작하는 비용과 네트워크 시간이 들어갑니다.

### 설치한 포크의 직접 API 응답 시간

포크의 풀어쓰기에서 OpenAI 기본 주소와 `gpt-6-luna`를 선택하고 API 키를 저장한 뒤 포크를 종료합니다.
아래 옵션으로 실행할 때만 공개 dev 예문 008, 010, 045, 059, 076을 차례대로 요청합니다. **API 요금이 발생할 수 있습니다.**
검사에는 앱에 고정한 예문만 쓰고 첫 요청 오류에서 멈춥니다. 일반 실행에는 이 검사가 없습니다.

```sh
open "/Applications/Ghostwriter Fork.app" --args --check-public-expansion
/usr/bin/log show --last 2m --style compact --predicate 'subsystem == "com.mshl.ghostwriter.fork" AND category == "Expansion"'
```

`stage=public_check`의 `p50_ms`는 키체인 조회부터 네트워크 요청과 응답 해석까지 걸린 시간의 중앙값입니다.
입력 대기, 화면 읽기, 미리보기 그리기는 제외됩니다. `previews`는 한 문장 미리보기 검사에 통과한 수입니다.
일반 사용 중에는 같은 로그에서 입력칸 판별, 짧은 반응 감지, 맥락 확보, 요청, HTTP 상태, 미리보기 표시 여부를 확인합니다.
입력 내용과 화면 글, 키, 서버 응답 본문은 기록하지 않습니다.

### 앱 상주 메모리

`python3 eval/expand-probe/build.py`는 원래 앱의 진입점을 제외하고 별도 번들 ID로 Release 측정용 타깃을 빌드합니다.
마지막 줄에 나온 실행 파일에 GGUF 경로를 인자로 넘깁니다. 설정·앱 상태·숨겨진 오버레이와 모델을 유지한 채
공개 예문 하나를 생성한 후 프로세스 RSS를 읽습니다. `--cloud-client`는 요청이나 키체인 조회 없이 대기 중인 클라이언트만 잽니다.
이 검사는 원본 앱을 실행하거나 사용자 입력을 보내지 않습니다. `gw-eval`의 RSS 및 외부 CLI의 최대 RSS와 구분합니다.

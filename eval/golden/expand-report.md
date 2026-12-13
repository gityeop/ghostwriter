# 짧은 반응 풀어쓰기

**기본값은 기존 자동완성입니다.** 설정의 Suggestions에서 풀어쓰기를 켜면 한 줄 16자 이내 입력 후 450ms를 기다립니다.
macOS 손쉬운 사용(AX)으로 읽은 직전 메시지 영역이나 에이전트 터미널 기록에서 끝쪽 640자까지 사용합니다.
AI 대화에서는 작업 지시문, 메신저와 메일에서는 답장 하나를 회색으로 보여 줍니다. Tab은 입력 전체를 교체하고 추가 입력과 Esc는 미리보기를 닫습니다.

- **로컬은 Qwen3-4B-Instruct-2507 Q4_K_M**을 권합니다. dev에서 Kanana보다 약 1GB 더 쓰고 중앙값이 0.22초 길었지만 10.0점 높았습니다. 8B보다 가볍고 빨랐고 점수도 높았습니다.
- **클라우드는 [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)**를 권합니다. OpenAI Chat Completions에서 `gpt-6-luna`와 낮은 추론 강도를 씁니다. 공개 dev 56건에서 모두 표시됐습니다. [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/overview)는 8건이 표시되지 않았습니다. 키는 키체인에서 읽습니다. 이 모드는 **Tab을 누르기 전에** 입력과 화면 문구를 외부로 전송합니다.

## 공개 세트 결과

합성 80건 중 AI 40건, 메신저 16건, 메일 14건, 기타 10건입니다. 첫 9행은 조정용 dev 56건, 마지막 두 행은 후보를 확정한 뒤 한 번씩만 평가한 holdout 24건입니다.
[채점표](README.md#채점-기준)에 따라 의도 35점, 맥락 25점, 길이·말투 15점, 사실성 15점, 기준 문장과의 글자쌍 유사도 10점을 합산했습니다.
공개 판정은 [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra)가 맡았습니다. 반대 의미와 미표시는 0점입니다.

| 모델 | 종합 | AI | 메신저 | 메일 | 기타 | 반대 의미 | 표시 | p50 / p90 / 첫 요청(초) | 앱 RSS(GB) | 파일(GB) | 라이선스·약관 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Qwen3 0.6B Q4 | 27.5 | 17.0 | 43.5 | 44.1 | 20.2 | 0.0% (0건) | 29/56 | 0.53 / 0.63 / 미표시 | 0.73 | 0.40 | [Apache 2.0](https://huggingface.co/Qwen/Qwen3-0.6B) |
| EXAONE 4.0 1.2B Q4 | 39.0 | 36.6 | 30.7 | 47.9 | 48.4 | 16.1% (9건) | 53/56 | 0.59 / 0.67 / 0.72 | 1.06 | 0.81 | [1.2 NC](https://huggingface.co/LGAI-EXAONE/EXAONE-4.0-1.2B/blob/main/LICENSE) |
| Qwen3 1.7B Q4 | 43.7 | 34.8 | 33.6 | 59.8 | 72.4 | 16.1% (9건) | 54/56 | 0.71 / 0.98 / 0.98 | 1.45 | 1.11 | [Apache 2.0](https://huggingface.co/Qwen/Qwen3-1.7B) |
| Kanana 1.5 2.1B Q4 | 70.0 | 68.3 | 73.5 | 63.0 | 80.8 | 1.8% (1건) | 55/56 | 0.82 / 1.06 / 1.43 | 1.91 | 1.52 | [Apache 2.0](https://huggingface.co/kakaocorp/kanana-1.5-2.1b-instruct-2505) |
| Qwen3 4B Instruct Q3 | 74.9 | 72.2 | 78.4 | 78.9 | 74.2 | 7.1% (4건) | 56/56 | 1.24 / 1.77 / 1.72 | 2.46 | 2.08 | [Apache 2.0](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) |
| Qwen3 4B Instruct Q4 | 80.0 | 78.8 | 75.8 | 84.2 | 85.2 | 0.0% (0건) | 55/56 | 1.04 / 1.48 / 1.39 | 2.88 | 2.50 | [Apache 2.0](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) |
| Qwen3 8B Q4 | 74.4 | 75.7 | 63.2 | 77.2 | 82.8 | 3.6% (2건) | 56/56 | 1.43 / 2.15 / 2.35 | 5.35 | 5.03 | [Apache 2.0](https://huggingface.co/Qwen/Qwen3-8B) |
| Claude Haiku 5.5 | 77.8 | 78.2 | 87.2 | 55.9 | 92.9 | 0.0% (0건) | 48/56 | 3.29 / 3.97 / 3.29 | 0.035 | 비공개 | [Anthropic 약관](https://www.anthropic.com/legal/commercial-terms) |
| GPT-6 Luna | 92.3 | 90.6 | 96.1 | 95.6 | 88.3 | 0.0% (0건) | 56/56 | 6.03 / 6.63 / 5.74 | 0.035 | 비공개 | [OpenAI 약관](https://openai.com/policies/services-agreement/) |
| **최종 · Qwen3 4B Instruct Q4** | 72.6 | 69.6 | 84.0 | 57.8 | 85.3 | 4.2% (1건) | 24/24 | 0.91 / 1.35 / 1.35 | 2.88 | 2.50 | [Apache 2.0](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) |
| **최종 · GPT-6 Luna** | 93.9 | 92.4 | 93.7 | 97.0 | 96.0 | 0.0% (0건) | 24/24 | 5.68 / 6.51 / 5.56 | 0.035 | 비공개 | [OpenAI 약관](https://openai.com/policies/services-agreement/) |

### 직접 확인할 사례

로컬은 holdout에서 24건 중 1건을 반대로 풀었습니다. 달력의 요일 헤더만 고치자는 제안에 `O`를 입력했는데 달력 전체를 다시 만들라는 지시도 넣었습니다.
Luna는 이 사례에서 헤더 변경과 두 종류의 테스트만 지시했습니다.
측정 건수가 적어 반대 의미 0건인 경우도 실제 오류율이 0이라고 볼 수 없습니다. [공개 예문 20건](expand-review.md)에서 지시 범위와 답장의 화자를 먼저 확인해 주세요.

## 측정 조건

- M3 Max 36GB, macOS 27.3에서 한 번에 한 모델씩 측정했습니다. 로컬은 llama.cpp Metal, 문맥 2,048토큰, Q8_0 KV, 최대 96토큰입니다. Q3·Q4는 각각 K_M 양자화입니다. [정확한 버전과 해시](results/expand/models.json)를 기록했습니다. EXAONE은 비상업 연구 조건입니다.
- 지연은 대기 0.45초와 저장된 AX 요소 선별·문장 생성의 합입니다. p50과 p90은 표시된 건에서만 계산했습니다. 첫 요청은 모델 준비 직후의 첫 행입니다. 로컬 4B Q4의 dev 모델 로드는 따로 1.63초가 걸렸습니다. 실제 AX 통신과 화면 그리기는 제외했습니다.
- API 키 없이 로그인된 Codex CLI 0.177.3과 Claude Code 2.1.332로 공개 예문만 평가했습니다. 지연에 매번 시작한 CLI와 네트워크가 포함됩니다. 앱의 직접 API 호출 속도는 확인하지 않았습니다.
- 앱 상주 메모리(RSS)는 별도 측정용 Release 빌드에서 예문 생성 뒤 잰 [3회 중앙값](results/expand/app-rss.json)입니다. 8B는 2.81~5.42GB로 변동이 컸습니다. 클라우드는 요청 전 앱만 측정했습니다. 별도 CLI의 최대 RSS는 Luna 0.27GB, Haiku 0.36GB였습니다.

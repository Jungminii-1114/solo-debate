# solo-debate · 솔로 토론 아레나

친구가 없어도 3:3 팀 토론을 할 수 있는 서비스입니다. 사용자는 한 팀의 토론자 한 명이 되고, 나머지 토론자 5명과 사회자 1명은 각각 별도의 AI 에이전트가 맡습니다.

- **MCP 서버** `debate-arena`: 토론 엔진을 도구 7개와 리소스 2개로 노출합니다. Claude Desktop에서 대화만으로 한 판을 판정까지 진행할 수 있습니다.
- **Skill** `debate-judge`: 사회자가 판정할 때 쓰는 루브릭입니다. 논리·근거·반박·전달 4개 항목을 1~5점으로 채점하고, 사용자에게 피드백 3줄을 줍니다.
- **A/B 비교**: MCP 엔진과 Skill을 적용하기 전(프롬프트 한 줄)과 후를 같은 모델·같은 주제로 비교합니다.

## 동작 방식

- 발언 순서는 엔진이 정합니다: 사회자 오프닝 → 입론 → 반론 → 재반론 → 최종 발언 → 판정 (3:3 기준 10칸).
- AI 발언은 500자에서 문장 단위로 자릅니다. 같은 팀끼리만 보는 팀 메모는 화면과 상대 팀에 보이지 않습니다.
- 사용자는 한 번에 120초 안에 500자 이하로 발언합니다. 시간이 지나면 같은 팀 AI가 대신 발언합니다.
- **끼어들기:** 상대 팀 AI가 말한 직후, 다음 AI 발언이 시작되기 전에만 끼어들 수 있습니다. 한 판에 2번, 200자 이하입니다. 발언 순서는 바뀌지 않고, 다음 AI와 사회자의 판정이 끼어든 말을 봅니다.
- 점수 합계와 승패는 LLM이 아니라 Python이 계산합니다. 동점이면 반박 점수로 가리고, 그래도 같으면 무승부입니다.

## 설치

Python 3.13과 [uv](https://docs.astral.sh/uv/)가 필요합니다.

```bash
uv sync
```

저장소 루트에 `.env` 파일을 만듭니다. 이 파일은 `.gitignore`에 들어 있어 커밋되지 않습니다.

```
GEMINI_API_KEY=여기에_키
GEMINI_MODEL=gemini-3.5-flash-lite
```

무료 티어에서 호출 한도에 걸리면 `MIN_CALL_INTERVAL_S=5`를 추가해 호출 간격을 벌립니다.

## 실행

### 웹 (Streamlit)

```bash
uv run --env-file .env streamlit run app.py
```

주제·팀·자리를 고르고 시작합니다. AI 발언은 하나씩 나오고, 다음 발언까지 읽을 시간(글자 수 기준 5~15초)을 둡니다. "바로 다음"으로 기다림을 건너뛸 수 있습니다. 마지막 발언이 끝나면 사회자가 판정합니다.

### MCP (Claude Desktop)

`~/Library/Application Support/Claude/claude_desktop_config.json`의 `mcpServers`에 추가하고 Claude Desktop을 다시 시작합니다. 경로는 본인 환경에 맞게 바꿉니다.

```json
"debate-arena": {
  "command": "/절대경로/uv",
  "args": ["run", "--directory", "/절대경로/debate-arena",
           "--env-file", "/절대경로/debate-arena/.env",
           "python", "mcp_server.py"]
}
```

| 도구 | 하는 일 |
|---|---|
| `create_debate` | 판 생성 (`user_seat`를 비우면 AI끼리 진행) |
| `get_state` | 현재 차례, 남은 칸, 마감 시각 |
| `run_agent_turn` | AI 발언 하나 생성 |
| `submit_speech` | 사용자 발언 제출 |
| `interject` | 상대 발언 직후 끼어들기 (200자, 한 판 2번) |
| `get_evidence` | 주제의 찬성/반대 근거 카드 |
| `judge_debate` | `debate-judge` 루브릭으로 판정 |

리소스: `debate://topics`, `debate://{debate_id}/transcript`

예: "debate-arena로 주제 1번 토론을 AI끼리 진행하고 판정해줘."

### A/B 비교

```bash
uv run --env-file .env python scripts/ab_compare.py --runs 5 --topic 1
```

A 5회 → B 5회 → 같은 발언 기록으로 재판정 A 5회 → 재판정 B 5회 순서로 실행합니다. 결과는 `results/ab_result.md`에 씁니다. 실패한 회차는 `--only A`, `--only B`, `--only rejudge`로 해당 단계만 다시 돌리면 새 기록으로 덮어씁니다.

## A/B 결과 (gemini-3.5-flash-lite, 주제 1, 변형당 5회)

| 지표 | A (적용 전) | B (적용 후) |
|---|---|---|
| 발언 순서 준수율 | 100% | 100% |
| 500자 초과 발언 (회당) | 0.0 | 0.0 (엔진이 잘라낸 초과 1.4) |
| 판정 형식 완비율 | 100% | 100% |
| 재판정 점수 편차 | 0.0 | 0.5 → 0.4 (temperature 0 고정 후) |
| 재판정 승패 일치율 | 100% | 80% → 100% (temperature 0 고정 후) |

- 이 모델은 프롬프트 한 줄만으로도 순서·길이·형식을 지켰습니다.
- B에서는 AI가 쓴 원문이 회당 평균 1.4번 500자를 넘었고, 엔진이 잘라서 최종 위반은 0이 됐습니다.
- 첫 실행에서 B의 판정 일관성이 A보다 낮았습니다(점수 편차 0.5, 승패 일치율 80%). 판정 호출을 temperature 0으로 고정한 뒤 같은 기록을 다시 판정하자 편차 0.4, 승패 일치율 100%가 됐습니다. 첫 실행 결과는 [results/ab_result_v1.md](results/ab_result_v1.md)에 그대로 남겨 두었습니다.
- 변형당 5회라 통계적 결론이 아니라 차이의 방향을 보여줍니다. 전체 표와 조건 차이는 [results/ab_result.md](results/ab_result.md)에 있습니다.

## 구조

```
app.py                  Streamlit 화면
mcp_server.py           MCP 서버
scripts/ab_compare.py   A/B 비교 CLI
skills/debate-judge/    판정 Skill (SKILL.md)
src/solo_debate/
  workflows/            T-01 판 생성 · T-02 발언 · T-03 판정 · T-04 A/B
  nodes/                N-01 ~ N-15
  llm.py store.py       Gemini 어댑터 · 토론 저장소
  data/                 주제 · 페르소나 · 금칙어
docs/                   PRD, 설계, Big/Small Node 문서
```

화면과 MCP는 같은 워크플로를 부릅니다. 토론 상태는 `runs/debates/`의 JSON 스냅샷에 저장됩니다.

## 테스트

```bash
uv run pytest
```

가짜 LLM(`FakeAdapter`)으로 돌아가며 API를 호출하지 않습니다.

## 한계

- 플레이 가능한 주제는 1번과 5번 두 개입니다.
- 사용자 남은 시간 표시는 새로고침할 때만 갱신됩니다. 실제 시간 판정은 제출할 때 서버 시각으로 합니다.
- 4:4는 엔진만 지원하고 웹 화면에서는 고를 수 없습니다.

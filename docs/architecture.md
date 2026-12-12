# solo-debate — 아키텍처

> **상태:** MVP 구조 확정 (2026-12-13). 근거는 [PRD 결정 기록](PRD.md) 7·8번.
>
> 관련 문서: [목차](README.md) · [명칭 기준](naming-conventions.md) · [Big Node](big-nodes/README.md) · [Small Node](small-nodes/README.md)

## 1. 계층과 호출 방향

```mermaid
flowchart TD
  subgraph S["Surface: 업무 로직 없음"]
    WEB["app.py<br/>Streamlit, 엔진 직접 import, 스트리밍"]
    MCP["mcp_server.py<br/>FastMCP stdio, Claude Desktop"]
    CLI["scripts/ab_compare.py<br/>A/B 비교 실행"]
  end
  subgraph W["Big Node: workflows/"]
    T01["T-01 Debate Setup"]
    T02["T-02 Turn Cycle"]
    T03["T-03 Judging"]
    T04["T-04 A/B Compare"]
  end
  subgraph N["Small Node: nodes/"]
    N01["N-01~N-02 설정"]
    N03["N-03~N-08 차례 진행"]
    N09["N-09~N-11 판정"]
    N12["N-12~N-15 비교"]
  end
  subgraph H["Harness"]
    H01["H-01 llm/adapter.py"]
    H02["H-02 store.py"]
    H03["H-03 config.py"]
  end
  WEB --> T01 & T02 & T03
  MCP --> T01 & T02 & T03
  CLI --> T04
  T01 --> N01
  T02 --> N03
  T03 --> N09
  T04 --> N12
  T04 -. "B 변형 실행" .-> T01 & T02 & T03
  N03 & N09 & N12 --> H01
  W --> H02
  H01 & H02 --> H03
```

**호출 규칙**

- Surface는 Big Node만 부른다. Small Node를 직접 부르지 않는다. 예외: `get_evidence` MCP 도구는 읽기 전용이라 H-02의 주제 데이터를 바로 읽는다.
- Big Node는 Small Node를 정해진 순서로 부르고, 각 `NodeResult`의 `status`·`outcome`을 보고 다음 노드를 고른다.
- Small Node는 H-xx만 쓴다. 다른 Small Node를 import해 부르지 않는다.
- 상태 변경(발언 기록 추가, 단계 진행)은 **N-08 `commit_turn`과 T-03의 판정 저장 두 곳에서만** 일어난다. 나머지 노드는 순수 함수이거나 LLM 호출만 한다.

## 2. 저장소 구조 (solo-debate)

```
solo-debate/
├── pyproject.toml              # 의존성: mcp[cli], streamlit, google-genai, pydantic, pytest
├── .env.example                # GEMINI_API_KEY=, GEMINI_MODEL=, MIN_CALL_INTERVAL_S=0
├── .gitignore                  # .env, runs/, results/*.jsonl, .streamlit/secrets.toml
├── app.py                      # Surface: Streamlit
├── mcp_server.py               # Surface: FastMCP
├── scripts/ab_compare.py       # Surface: A/B 비교 CLI
├── skills/debate-judge/SKILL.md
├── src/solo_debate/
│   ├── contracts.py            # NodeResult, StepDiagnostic, 모든 데이터 타입 (pydantic)
│   ├── order.py                # ORDER_3V3, ORDER_4V4 (발언 순서표 정본)
│   ├── config.py               # H-03
│   ├── store.py                # H-02
│   ├── llm/adapter.py          # H-01: LLMAdapter, GeminiAdapter, FakeAdapter
│   ├── data/topics.json        # 주제 5개, 근거 카드(1·5번), 단계별 예비 발언
│   ├── data/personas.json      # 성향 4종 설명, 좌석별 이름 풀
│   ├── data/safety_terms.txt   # 금칙어 목록 (한 줄에 하나)
│   ├── prompts/                # debater_turn.md, moderator_opening.md, baseline_a.md, judge_a.md
│   ├── nodes/                  # n01_validate_setup.py ~ n15_render_ab_report.py
│   └── workflows/              # t01_setup.py, t02_turn_cycle.py, t03_judging.py, t04_ab_compare.py
├── tests/                      # test_n01.py ~, test_t02.py ~ (FakeAdapter 사용, API 호출 없음)
├── runs/debates/               # {debate_id}.json 스냅샷, {debate_id}.events.jsonl
└── results/                    # ab_runs.jsonl, ab_result.md
```

## 3. Surface ↔ Big Node 매핑

### 3.1 MCP 도구 (mcp_server.py)

| MCP Tool | 호출하는 것 | 입력 | 출력 (요약) |
|---|---|---|---|
| `create_debate` | T-01 | `topic_id: int`, `team_size: 3\|4 = 3`, `user_side: "PRO"\|"CON" = "PRO"`, `user_seat: int \| None = 1` | `debate_id`, `roster`, `order`, `next_turn` |
| `get_state` | H-02 스냅샷 + N-03 (읽기 전용) | `debate_id` | `stage`, `cursor`, `next_turn`, `remaining_slots`, `deadline_at` |
| `run_agent_turn` | T-02 (agent 분기) | `debate_id` | `seat`, `stage`, `text`, `truncated`, `next_turn` |
| `submit_speech` | T-02 (user 분기) | `debate_id`, `seat`, `text` | `accepted`, `timed_out`, `proxy_text?`, `next_turn` |
| `get_evidence` | H-02 주제 데이터 읽기 | `topic_id`, `side` | 근거 카드 3~5개 |
| `judge_debate` | T-03 | `debate_id` | `team_scores`, `totals`, `winner`, `user_feedback`, `summary` |

| Resource | 내용 |
|---|---|
| `debate://topics` | 주제 5개, 플레이 가능 여부, 근거 카드 |
| `debate://{debate_id}/transcript` | 공개 발언 기록 전체 (팀 메모 제외) |

| Prompt | 내용 |
|---|---|
| `moderator_opening` | 사회자 오프닝 템플릿 (주제·규칙·순서) |
| `debater_turn` | 토론자 시스템 프롬프트 템플릿 (좌석·성향·단계 인자) |

**MCP 오류 전달 규칙.** Big Node가 `status=error`를 돌려주면 MCP 도구는 예외를 던지지 않고 `{"ok": false, "error_code": ..., "message": ...}`를 반환한다. Claude Desktop의 모델이 오류를 읽고 사용자에게 설명할 수 있게 하기 위해서다. API 키·스택 트레이스는 넣지 않는다.

### 3.2 Streamlit (app.py)

| 화면 | 호출 | 비고 |
|---|---|---|
| 랜딩 | `debate://topics`와 같은 데이터를 H-02에서 직접 읽음 | 2~4번 주제는 "준비 중" 비활성 |
| 시작 버튼 | T-01 | `st.session_state["debate_id"]` 저장 |
| 대기실 | T-01 결과의 `roster` | 이름·성향 카드 |
| 토론 화면 | `next_turn`이 `agent_turn`이면 T-02 (스트리밍) 자동 호출, `user_turn`이면 입력창 | 아래 3.3 |
| 판정 | T-03 | 점수표·승패·피드백 3줄 |

### 3.3 Streamlit 실행 루프 (결정)

- Streamlit은 버튼·입력마다 스크립트를 위에서부터 다시 실행한다. 그래서 **진행 상태는 `st.session_state`가 아니라 H-02 스냅샷이 정본**이다. `session_state`에는 `debate_id`만 둔다.
- AI 차례가 연속이면 한 번의 실행 안에서 `while next_turn.kind == "agent_turn"` 루프로 T-02를 차례로 부르고, 각 발언을 `st.write_stream`으로 출력한다. 사용자 차례가 오면 루프를 멈추고 입력창을 그린다.
- 120초 타이머: 화면 카운트다운은 `deadline_at`으로 계산한 **표시용**이다. 실제 판정은 제출 시 N-07이 서버 시각으로 한다. 사용자가 아무것도 안 하고 있으면 "시간 초과 처리" 버튼(또는 페이지 재실행 시 자동 검사)이 빈 제출을 보내 대신 발언으로 넘어간다.

## 4. 하네스 (H-xx)

### H-01 · LLM 어댑터 (`llm/adapter.py`)

| 항목 | 내용 |
|---|---|
| 인터페이스 | `complete(system: str, user: str, *, json_mode: bool=False) -> LLMReply` / `stream(system, user) -> Iterator[str]` |
| `LLMReply` | `text`, `latency_ms`, `model`, `attempts` |
| 구현체 | `GeminiAdapter` (google-genai SDK), `FakeAdapter` (테스트용: 미리 넣은 응답을 순서대로 반환, 호출 기록 보관) |
| 재시도 | 429·5xx·타임아웃만 최대 2회, 대기 2초 → 4초. 그 외 오류는 바로 실패 |
| 호출 간격 | `MIN_CALL_INTERVAL_S` (기본 0). 무료 티어 한도에 걸리면 올린다. 정확한 한도는 당일 AI Studio에서 확인 |
| 타임아웃 | 호출당 30초 |
| 오류 코드 | `LLM_RATE_LIMITED`, `LLM_TIMEOUT`, `LLM_SERVER_ERROR`, `LLM_BAD_REQUEST`, `LLM_EMPTY` |
| 비밀값 | 키는 H-03에서만 읽는다. 오류 메시지에 키·요청 본문을 넣지 않는다 |
| 모델 | `GEMINI_MODEL` 환경변수 하나. 사회자·토론자 모두 같은 Flash 모델 ([PRD 결정 3](PRD.md)) |

### H-02 · 토론 저장소 (`store.py`)

| 항목 | 내용 |
|---|---|
| 스냅샷 | `runs/debates/{debate_id}.json`. `DebateSession` 전체. 쓰기는 임시 파일에 쓴 뒤 `os.replace`로 교체 (중간에 죽어도 파일이 깨지지 않게) |
| 이벤트 로그 | `runs/debates/{debate_id}.events.jsonl`. 한 줄에 이벤트 하나: `debate_created`, `turn_committed`, `user_timeout`, `judged`, `node_error` |
| 함수 | `create(session)`, `load(debate_id) -> DebateSession \| None`, `save(session, *, expected_version)`, `append_event(debate_id, event)` |
| 동시성 | `save`는 `version` 필드를 비교한다. 다르면 `STALE_STATE` 오류 (Streamlit 두 탭에서 동시에 진행하는 경우 대비) |
| 주제 데이터 | `load_topics()`, `get_evidence(topic_id, side)`는 `data/topics.json` 읽기 전용 |
| 프로세스 | 웹과 MCP는 서로 다른 프로세스지만 같은 `runs/` 폴더를 쓰면 같은 판을 이어서 볼 수 있다. MVP는 이를 시연에 쓰지 않는다 |

### H-03 · 설정·비밀값 (`config.py`)

| 키 | 기본값 | 출처 |
|---|---|---|
| `GEMINI_API_KEY` | 없음 (필수) | 환경변수 → `.env` → `st.secrets` 순서 |
| `GEMINI_MODEL` | 없음 (필수) | 같음. 당일 AI Studio의 현재 Flash 모델 ID를 넣는다 |
| `MIN_CALL_INTERVAL_S` | `0` | 같음 |
| `SPEECH_MAX_CHARS` | `500` | 코드 상수 |
| `USER_TURN_SECONDS` | `120` | 코드 상수 |
| `USER_TURN_GRACE_SECONDS` | `5` | 코드 상수 (네트워크 지연 여유) |
| `RUNS_DIR` | `runs/` | 환경변수로 바꿀 수 있음 (테스트는 임시 폴더) |

키가 없으면 앱 시작 시 바로 `CONFIG_MISSING` 오류로 멈춘다. 토론 도중에 실패하지 않게 하기 위해서다.

## 5. 배포 형태 (MVP)

| 구성 | 실행 방법 |
|---|---|
| 웹 | `streamlit run app.py` (로컬). 필요하면 Streamlit Community Cloud에 올리고 키는 secrets에 넣는다 |
| MCP | Claude Desktop 설정 파일 `claude_desktop_config.json`의 `mcpServers`에 `{"command": "<venv의 python 절대경로>", "args": ["<저장소 절대경로>/mcp_server.py"], "env": {"GEMINI_API_KEY": "...", "GEMINI_MODEL": "..."}}` 형태로 등록. stdio 방식 |
| Skill | `skills/debate-judge/SKILL.md`. 엔진(N-09)이 직접 읽고, Claude Desktop에는 같은 파일을 Skill로 등록. 등록 방법은 당일 Claude Desktop 설정 화면에서 확인 |
| A/B | `python scripts/ab_compare.py --runs 5` |

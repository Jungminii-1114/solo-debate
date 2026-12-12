# solo-debate — MVP 명칭 통일 기준

> **상태:** 확정 (2026-12-13). 코드·문서·로그·MCP 도구 인자에서 같은 이름을 쓴다.
>
> 관련 문서: [목차](README.md) · [아키텍처](architecture.md) · [공통 반환 계약](small-nodes/common-result-contract.md)

## 1. 핵심 계층

| 계층 | 접두어 | 정의 | 예 |
|---|---|---|---|
| Surface (입출구) | 없음 | 사용자나 외부 클라이언트가 들어오는 곳. 업무 로직을 갖지 않고 Big Node만 부른다 | `app.py`, `mcp_server.py`, `scripts/ab_compare.py` |
| Big Node | `T-xx` | 하나의 업무 목적을 끝내는 고정 워크플로. Small Node 호출 순서와 조건부 분기를 소유한다 | T-02 Turn Cycle |
| Small Node | `N-xx` | 단일 책임 단위. 다른 Small Node를 직접 부르지 않고 `NodeResult[T]`를 반환한다 | N-05 `generate_speech` |
| Harness | `H-xx` | 모든 노드가 쓰는 기반 기능. 업무 판단을 하지 않는다 | H-01 LLM 어댑터 |

**규칙.** Small Node가 다음 노드를 직접 부르지 않는다. 다음 노드를 고르는 것은 Big Node의 분기뿐이다. Tiny Node 계층은 두지 않는다 (Small Node 내부 함수는 그냥 Python 함수).

## 2. 팀·좌석·단계

| 개념 | 코드 값 | 설명 |
|---|---|---|
| 팀 | `PRO` / `CON` | 찬성 / 반대. 찬성 = 논제에 "예" |
| 사회자 좌석 | `MOD` | 사회자 에이전트 |
| 토론자 좌석 | `PRO-1` ~ `PRO-4`, `CON-1` ~ `CON-4` | 3:3이면 `-1`~`-3`만 쓴다. `-4`는 `team_size=4`에서만 |
| 단계(stage) | `opening` | 사회자 오프닝 |
|  | `constructive` | 입론 (각 팀 1번) |
|  | `rebuttal` | 반론 (각 팀 2번, 4:4는 4번도) |
|  | `rerebuttal` | 재반론 (각 팀 3번) |
|  | `closing` | 최종 발언 (각 팀 1번이 대표) |
|  | `judgment` | 사회자 판정 |
| 슬롯 | `TurnSlot(index, seat, stage)` | 발언 순서표의 한 칸. `index`는 0부터 |
| 성향(trait) | `logic` / `case` / `value` / `attack` | 논리형 / 사례형 / 가치형 / 공격형 |
| 루브릭 항목 | `logic` / `evidence` / `rebuttal` / `delivery` | 논리성 / 근거 / 반박 / 전달력 |
| 실행 모드 | `interactive` / `auto` | `auto`는 사용자 좌석도 AI가 발언 (A/B 비교용, `user_seat=None`) |
| 변형 | `A` / `B` | A = 적용 전(일반 LLM 프롬프트 한 줄), B = 적용 후(엔진 + Skill) |

**주의.** 성향 `logic`과 루브릭 항목 `logic`은 이름이 같지만 다른 필드(`trait`, `rubric_item`)에 들어가므로 섞이지 않는다.

## 3. 발언 순서표 (정본)

**3:3 (10슬롯)**

| index | seat | stage |
|---|---|---|
| 0 | `MOD` | `opening` |
| 1 | `PRO-1` | `constructive` |
| 2 | `CON-1` | `constructive` |
| 3 | `PRO-2` | `rebuttal` |
| 4 | `CON-2` | `rebuttal` |
| 5 | `PRO-3` | `rerebuttal` |
| 6 | `CON-3` | `rerebuttal` |
| 7 | `CON-1` | `closing` |
| 8 | `PRO-1` | `closing` |
| 9 | `MOD` | `judgment` |

**4:4 (12슬롯):** 3:3의 index 4 뒤에 `PRO-4 rebuttal`, `CON-4 rebuttal`을 넣는다. 나머지 순서는 같다.

이 표는 코드에서 `ORDER_3V3`, `ORDER_4V4` 상수 하나로만 정의하고, 문서·프롬프트·A/B 파서가 모두 이 상수에서 읽는다.

## 4. 주요 산출물 이름

| 산출물 | 만드는 노드 | 설명 |
|---|---|---|
| `SetupRequest` | Surface | `create_debate` 입력 |
| `Roster` | N-02 | 좌석별 이름·성향·담당(사람/AI) |
| `DebateSession` | T-01 | 토론 한 판의 전체 상태 (스냅샷 저장 단위) |
| `NextTurn` | N-03 | 다음에 할 일 (`agent_turn`, `user_turn`, `judge_ready`, `finished`) |
| `TurnContext` | N-04 | 에이전트 한 명이 볼 수 있는 정보만 담은 입력 |
| `SpeechDraft` | N-05 | LLM이 만든 발언 원문 + 팀 메모 |
| `CheckedSpeech` | N-06 / N-07 | 규칙 검사를 통과한 발언 (잘림·안전 표시 포함) |
| `TranscriptEntry` | N-08 | 공개 발언 기록 한 줄 |
| `JudgeRubric` | N-09 | SKILL.md에서 읽은 루브릭 |
| `RawJudgment` | N-10 | LLM 판정 JSON |
| `Judgment` | N-11 | 검증·계산이 끝난 최종 판정 |
| `BaselineRun` | N-12 / N-13 | A 변형 실행 결과 |
| `ABMetrics` | N-14 | 지표 4개 계산 결과 |

## 5. 표기 규칙

| 대상 | 표기 | 예 |
|---|---|---|
| 필드명 | 영어 `snake_case` | `debate_id`, `user_seat`, `deadline_at` |
| 타입명 | `PascalCase` | `DebateSession`, `NodeResult[Judgment]` |
| 상태·결과 코드 | 영어 소문자 `snake_case` | `timed_out`, `judgment_invalid` |
| 오류 코드 | 영어 `UPPER_SNAKE_CASE` | `NOT_YOUR_TURN`, `LLM_RATE_LIMITED` |
| 시간 | ISO 8601 UTC 문자열 | `2026-12-13T04:12:09Z` |
| ID | `debate_id` = `dbt_` + 12자리 hex | `dbt_3f9a01c2b7e4` |
| 파일 | 노드 번호 접두 | `nodes/n05_generate_speech.py`, `workflows/t02_turn_cycle.py` |

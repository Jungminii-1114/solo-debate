# solo-debate — 구현 계획

> **상태:** 확정 (2026-12-13). 마감 2026-12-13 15:00. 근거: [PRD 일정](PRD.md), [Big Node](big-nodes/README.md), [Small Node](small-nodes/README.md).

## 1. 의존 관계 (먼저 만들어야 하는 것)

```mermaid
flowchart LR
  C["contracts.py · order.py"] --> H03["H-03 config"] --> H01["H-01 adapter (+Fake)"]
  C --> H02["H-02 store"]
  C --> N01 & N02 & N03 & N06 & N07 & N11 & N13 & N14
  H02 --> N08
  N01 & N02 --> T01
  N03 & N04 & N05 & N06 & N07 & N08 --> T02
  H01 --> N05 & N10 & N12
  N09 & N10 & N11 --> T03
  T01 & T02 & T03 & N12 & N13 & N14 & N15 --> T04
  T01 & T02 & T03 --> MCP["mcp_server.py"] & WEB["app.py"]
  DATA["topics.json · personas.json · SKILL.md · 프롬프트"] --> N04 & N09 & N12
```

**핵심 경로:** `contracts` → H-02 → N-03·N-08 → T-02 → `app.py`. 이 줄이 늦으면 성공 기준 1번(한 판 완주)이 무너진다.

## 2. 시간표 (노드 단위)

| 시간 | 만들 것 | 테스트 | 끝났다는 증거 |
|---|---|---|---|
| **전날 밤** | Gemini 키 발급, `GEMINI_MODEL` 값 확인, `topics.json`(주제 5개 메타 + 1·5번 근거 카드 찬반 각 3~5장 + 1·5번 예비 발언 10문장씩), `personas.json`(성향 4개 설명, 이름 10개+), GitHub 저장소에 뼈대 push | | `python -c "import json; json.load(open(...))"` 통과 |
| 09:00~09:30 | `pyproject.toml`, `contracts.py`(NodeResult, 모든 타입), `order.py`, H-03, H-02 | `test_store.py`: 저장·불러오기·버전 충돌 | `pytest` 초록 |
| 09:30~10:30 | N-01, N-02, N-03, N-07, N-08, **T-01**, H-01 `FakeAdapter` | `test_n01~03`, `test_n07~08`, `test_t01` | FakeAdapter 없이도 판 생성·사용자 제출·커서 이동 |
| 10:30~11:15 | N-04 + 프롬프트 템플릿, N-05, N-06, H-01 `GeminiAdapter`, **T-02** | `test_n04~06`, `test_t02` (Fake로 한 판 끝까지) | `cursor == 9`까지 진행 |
| 11:15~11:30 | 실제 Gemini로 AI 1칸 생성 | 수동 | 생성 시간 기록, 8초 안팎인지 |
| 11:30~12:15 | `SKILL.md` 내용, N-09, N-10, N-11, **T-03** | `test_n09~11`, `test_t03` | Fake로 보정 경로까지 통과 |
| 12:15~12:45 | `app.py` (랜딩 → 대기실 → 토론 루프 + 스트리밍 → 판정) | 수동 1판 (사용자 PRO-1) | 판정 화면까지 도달 |
| 12:45~13:00 | `mcp_server.py` (도구 6개, 리소스 2개, 프롬프트 2개), Claude Desktop 등록 | Claude Desktop에서 `create_debate` → `judge_debate` | 대화로 한 판 판정까지 |
| 13:00~13:45 | `judge_a.md`, `baseline_a.md`, N-12~N-15, **T-04**, `scripts/ab_compare.py` → 실제 `--runs 5` 실행 | `test_n13~15`, `test_t04` (Fake, runs 2) | `results/ab_result.md` 생성 |
| 13:45~14:30 | 웹에서 직접 한 판 플레이, 버그 수정, 시간 초과 경로 한 번 일부러 발생 | 수동 | 대신 발언 표시 확인 |
| 14:30~15:00 | 결과 표를 발표 자료로, README 실행 방법, 최종 push | | 저장소에 결과 파일 포함 |

## 3. 늦어질 때 자르는 순서 (미리 정함)

| 지연 | 자르는 것 | 남는 것 |
|---|---|---|
| 11:30에 T-02 미완료 | N-04의 근거 카드 넣기, 4:4 순서표 테스트 | 3:3 진행 |
| 12:15에 T-03 미완료 | N-11의 `partial`(피드백만 실패) 분기 → 전부 `error`+보정으로 처리 | 판정 |
| 12:45에 웹 미완료 | 스트리밍 → 완료형 출력, 카운트다운 표시 → 남은 초 텍스트 | 한 판 완주 |
| 13:00에 MCP 미완료 | 리소스·프롬프트 → 도구 6개만 | MCP 필수 요건 |
| 13:30에 T-04 미완료 | 재판정 편차 지표 → 지표 3개로 보고 | A/B 비교 |

**자르지 않는 것:** N-06의 500자 강제, N-11의 Python 합계·승패, NodeResult 4필드. 이것들이 A/B 차이의 근거다.

## 4. 테스트 전략

| 층 | 방법 | API 호출 |
|---|---|---|
| Small Node | `tests/test_nXX.py`. 각 노드 문서의 "최소 테스트" 항목을 그대로 테스트 함수로 옮긴다 | 0 (FakeAdapter) |
| Big Node | `tests/test_tXX.py`. 문서의 "완료 기준" 체크박스 | 0 (FakeAdapter) |
| 통합 | 실제 Gemini로 한 판 (11:15, 12:15, 13:45) | 판당 약 10 |
| 공통 | 모든 노드 반환이 `NodeResult` 스키마 통과, 진단에 키·원문 없음 ([공통 체크리스트](small-nodes/common-result-contract.md#6-공통-테스트-체크리스트-모든-노드)) | 0 |

`FakeAdapter` 사용법: `FakeAdapter(replies=["발언\n---MEMO---\n메모", LLMError("LLM_RATE_LIMITED"), …])`. 호출 순서대로 꺼내 쓰고, `fake.calls`에 받은 `system`·`user`를 남긴다 (가시성 테스트에 사용).

## 5. 커밋 단위

| 커밋 | 포함 |
|---|---|
| 1 | 뼈대: pyproject, contracts, order, config, store + 테스트 |
| 2 | T-01 + N-01·N-02 |
| 3 | T-02 + N-03~N-08 + 어댑터 |
| 4 | T-03 + N-09~N-11 + SKILL.md |
| 5 | app.py |
| 6 | mcp_server.py + Claude Desktop 설정 예시 |
| 7 | T-04 + N-12~N-15 + 결과 파일 |

## 6. 당일 확인해야 하는 외부 사실 (추측 금지)

- 현재 Gemini Flash 모델 ID와 무료 티어 분당 호출 한도 (Google AI Studio).
- google-genai SDK의 스트리밍 함수 이름과 JSON 응답 모드 설정 방법.
- Claude Desktop에 Skill을 등록하는 현재 방법.
- FastMCP의 리소스 템플릿(`debate://{debate_id}/transcript`) 데코레이터 문법 (MCP Python SDK 문서).

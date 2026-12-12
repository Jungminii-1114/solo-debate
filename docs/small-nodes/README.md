# Small Node — 개별 계약 문서 목록

> **정본:** 각 Small Node의 단일 책임·내부 함수·입출력·실패 상태·테스트를 관리한다. Big Node별 호출 순서와 조건부 엣지는 [Big Node 문서](../big-nodes/README.md)에서만 관리한다.
>
> **공통 반환:** 모든 노드는 [NodeResult\[T\]](common-result-contract.md) (`status`, `data`, `diagnostics`, `outcome`)를 반환한다.
>
> **현재:** N-01 ~ N-15 MVP 개념 계약 작성 완료 (2026-12-13). 코드·테스트 미착수.

| Small Node | 함수 | 역할 | LLM 호출 | 쓰는 Big Node |
|---|---|---|---|---|
| [N-01](N-01.md) | `validate_setup` | 판 생성 입력 검증 | 0 | T-01 |
| [N-02](N-02.md) | `assign_roster` | 좌석·이름·성향 배정 | 0 | T-01 |
| [N-03](N-03.md) | `resolve_next_turn` | 순서표 기준 다음 할 일 결정 | 0 | T-02, Surface `get_state` |
| [N-04](N-04.md) | `build_turn_context` | 에이전트별로 볼 수 있는 정보만 모아 프롬프트 입력 구성 | 0 | T-02 |
| [N-05](N-05.md) | `generate_speech` | LLM으로 발언 + 팀 메모 생성 (스트리밍 지원) | 1 (+재시도 2) | T-02 |
| [N-06](N-06.md) | `enforce_speech_rules` | AI 발언 길이·금칙어·빈 발언 검사 | 0 | T-02 |
| [N-07](N-07.md) | `accept_user_speech` | 사용자 발언 차례·시간·길이·금칙어 검사 | 0 | T-02 |
| [N-08](N-08.md) | `commit_turn` | 발언 기록 추가·팀 메모 갱신·커서 이동·저장 | 0 | T-02 |
| [N-09](N-09.md) | `load_judge_rubric` | `debate-judge` SKILL.md 읽기·검증 | 0 | T-03 |
| [N-10](N-10.md) | `request_judgment` | LLM으로 판정 JSON 생성 | 1 (+재시도 2) | T-03, T-04 |
| [N-11](N-11.md) | `validate_judgment` | 판정 스키마 검증, 합계·승패 Python 계산, 감점 적용 | 0 | T-03 |
| [N-12](N-12.md) | `run_baseline` | A 변형: 프롬프트 한 줄로 토론 전체 생성 | 1 (+재시도 2) | T-04 |
| [N-13](N-13.md) | `parse_baseline` | A 출력에서 머리말 기준으로 발언·판정 분리 | 0 | T-04 |
| [N-14](N-14.md) | `compute_ab_metrics` | 지표 4개 계산 | 0 | T-04 |
| [N-15](N-15.md) | `render_ab_report` | 결과 표 Markdown 생성 | 0 | T-04 |

**LLM을 부르는 노드는 N-05, N-10, N-12 세 개뿐이다.** 나머지는 순수 Python이라 FakeAdapter 없이도 테스트된다.

## Small Node로 분리하지 않는 것

| 기능 | 어디서 처리 | 이유 |
|---|---|---|
| 사회자 오프닝 | N-04가 템플릿으로 문장을 만들고 T-02가 N-08로 바로 기록 (LLM 0회) | 주제·규칙·순서 안내는 고정 문장이면 충분하다. 호출 1회와 지연을 아낀다 ([T-02](../big-nodes/T-02.md) 결정) |
| 근거 카드 조회 | H-02 `get_evidence` | 파일 읽기뿐이다 |
| 대신 발언 | N-04(`proxy` 모드) → N-05 → N-06 → N-08 재사용 | 새 노드 없이 같은 노드를 다른 입력으로 부른다 |
| 판정 결과 저장 | T-03이 H-02 `save` 호출 | 상태 변경은 Big Node 책임 |
| 사용자 화면 문구 | Surface (`app.py`, `mcp_server.py`) | 노드는 코드와 데이터만 돌려준다 |

[목차](../README.md) · [Big Node 목록](../big-nodes/README.md) · [명칭 기준](../naming-conventions.md)

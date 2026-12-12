# Big Node — 업무별 워크플로 문서 목록

> **정본:** 업무 목적별로 **Small Node 사용 관계·실행 순서·조건부 엣지·결과 정책**을 관리한다. Small Node의 함수와 세부 입출력 계약은 [Small Node 문서](../small-nodes/README.md)를 참고한다.
>
> **호출 방식:** Big Node는 Surface(Streamlit, MCP, A/B CLI)가 부르는 Python 함수(`workflows/t0x_*.py`)다. LangGraph는 쓰지 않는다: 순서가 고정이고 분기가 몇 개뿐이라 `if` 분기로 충분하다. 각 Big Node는 `WorkflowResult`(= `NodeResult`와 같은 4필드)를 돌려준다.

| Big Node | 목적 | 쓰는 Small Node | 부르는 Surface | LLM 호출 |
|---|---|---|---|---|
| [T-01 · Debate Setup](T-01.md) | 판 생성 | N-01 → N-02 | `create_debate`, 웹 시작 버튼, T-04 | 0 |
| [T-02 · Turn Cycle](T-02.md) | 발언 한 칸 진행 | N-03 → (N-04 → N-05 → N-06 \| N-07) → N-08 | `run_agent_turn`, `submit_speech`, 웹 토론 화면, T-04 | 0~1 |
| [T-03 · Judging](T-03.md) | 최종 판정 | N-09 → N-10 → N-11 (→ N-10 → N-11 보정 1회) | `judge_debate`, 웹 판정 화면, T-04 | 1~2 |
| [T-04 · A/B Compare](T-04.md) | 적용 전후 비교 | N-12 → N-13, T-01·T-02·T-03 재사용, N-10·N-11, N-14 → N-15 | `scripts/ab_compare.py` | 약 60~70 |

**문서 책임:** Small Node 문서에는 Big Node의 엣지를 쓰지 않는다. 연결 관계는 이 폴더에서만 관리한다.

## 한 판 전체 흐름 (interactive, 3:3, 사용자 PRO-1)

```mermaid
sequenceDiagram
  participant U as 사용자 (웹)
  participant T1 as T-01
  participant T2 as T-02
  participant T3 as T-03
  U->>T1: 시작 (topic 1, PRO, seat 1)
  T1-->>U: debate_id, roster, next=agent_turn(opening)
  U->>T2: 진행 (opening, 템플릿, LLM 0회)
  T2-->>U: next=user_turn(PRO-1 입론, 120초)
  U->>T2: submit_speech
  loop CON-1 입론 ~ CON-3 재반론 (AI 5칸) + CON-1 최종 발언
    T2-->>U: 스트리밍 발언
  end
  T2-->>U: next=user_turn(PRO-1 최종 발언)
  U->>T2: submit_speech
  T2-->>U: next=judge_ready
  U->>T3: 판정
  T3-->>U: 점수표·승패·피드백 3줄
```

[목차](../README.md) · [명칭 기준](../naming-conventions.md) · [Small Node 목록](../small-nodes/README.md)

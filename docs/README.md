# solo-debate — 설계 문서 목차

> **상태:** MVP 개념 계약 작성 (2026-12-13). 구현 미착수.
>
> **문서 구조는 ReportAnchor `JS/docs`의 규칙을 따른다.** Big Node는 업무 단위 워크플로(실행 순서·조건부 엣지·결과 정책)를, Small Node는 단일 책임 단위(내부 함수·입출력·실패 상태·테스트)를 관리한다. 모든 Small Node는 [NodeResult\[T\] 공통 반환 계약](small-nodes/common-result-contract.md)으로 반환한다.

## 읽는 순서

1. [PRD](PRD.md): 무엇을 왜 만드는가 (제품 요구사항, 결정 기록)
2. [명칭 기준](naming-conventions.md): 좌석 ID, 단계 이름, 필드 표기
3. [아키텍처](architecture.md): 계층, 저장소 구조, MCP 도구 ↔ Big Node 매핑, 하네스(H-xx)
4. [Big Node 목록](big-nodes/README.md): T-01 ~ T-04 워크플로
5. [Small Node 목록](small-nodes/README.md): N-01 ~ N-15 계약
6. [구현 계획](implementation-plan.md): 빌드 순서, 시간표, 완료 기준, 테스트 전략

## 한눈에 보기

```mermaid
flowchart LR
  subgraph Surface["입출구 (Surface)"]
    WEB["Streamlit app.py"]
    MCP["FastMCP mcp_server.py"]
    CLI["scripts/ab_compare.py"]
  end
  subgraph Big["Big Node (워크플로)"]
    T01["T-01 Debate Setup"]
    T02["T-02 Turn Cycle"]
    T03["T-03 Judging"]
    T04["T-04 A/B Compare"]
  end
  subgraph Harness["하네스 (H-xx)"]
    H01["H-01 LLM 어댑터"]
    H02["H-02 토론 저장소"]
    H03["H-03 설정·비밀값"]
  end
  WEB --> T01 & T02 & T03
  MCP --> T01 & T02 & T03
  CLI --> T04
  T04 --> T01 & T02 & T03
  T01 & T02 & T03 --> H01 & H02
```

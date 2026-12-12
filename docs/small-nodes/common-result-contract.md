# Small Node 공통 반환 계약 — NodeResult[T]

> **상태:** 확정 (2026-12-13). N-01 ~ N-15의 모든 반환에 적용한다. ReportAnchor의 같은 이름 계약을 이 프로젝트에 맞게 줄였다.
>
> 관련 문서: [Small Node 목록](README.md) · [명칭 기준](../naming-conventions.md)

## 1. 공통 4필드

| 필드 | 타입 | 필수 | 역할 |
|---|---|---|---|
| `status` | `"success" \| "partial" \| "error"` | 예 | 노드의 **실행** 상태 |
| `data` | `T \| None` | 예 (값은 `None` 허용) | 안전하게 쓸 수 있는 결과 |
| `diagnostics` | `dict[str, StepDiagnostic]` | 예 (`{}` 허용) | 내부 단계별 실행·실패·생략 기록 |
| `outcome` | `str \| None` | 예 (값은 `None` 허용) | 실행 성공/실패와 별개인 **업무상 결과 코드** |

```python
# src/solo_debate/contracts.py
from typing import Generic, Literal, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")

class StepDiagnostic(BaseModel):
    status: Literal["success", "failed", "skipped"]
    error_code: str | None = None      # 예: "LLM_TIMEOUT"
    reason: str | None = None          # 짧은 안전한 설명. 원문·키 금지
    retryable: bool | None = None
    count: int | None = None
    latency_ms: int | None = None

class NodeResult(BaseModel, Generic[T]):
    status: Literal["success", "partial", "error"]
    data: T | None = None
    diagnostics: dict[str, StepDiagnostic] = Field(default_factory=dict)
    outcome: str | None = None
```

## 2. `status`의 의미

| status | 의미 | `data` |
|---|---|---|
| `success` | 필수 단계가 모두 정상 완료 | 정상 결과 |
| `partial` | 일부 단계가 실패했지만 **안전하게 쓸 수 있는 결과가 있다** | 유효한 결과 보존. 무엇이 빠졌는지는 `diagnostics`에 |
| `error` | 입력 검증 실패, 필수 단계 실패 등으로 안전한 결과가 없다 | 원칙적으로 `None` |

**`status`와 `outcome`을 섞지 않는다.** 예: 사용자가 시간을 넘겨 제출하면 N-07은 정상 실행된 것이므로 `status=success, outcome=timed_out`이다. 이것은 오류가 아니라 업무 결과다.

## 3. 이 프로젝트의 `partial` 사용처 (전부)

| 노드 | `partial`이 되는 경우 | 보존하는 `data` |
|---|---|---|
| N-05 `generate_speech` | LLM 호출이 재시도까지 실패해 예비 발언을 썼다 | 예비 발언 (`outcome=fallback_used`) |
| N-05 `generate_speech` | 발언은 받았지만 팀 메모 구분자가 없다 | 발언 전체, `team_memo=""` |
| N-11 `validate_judgment` | 사용자 피드백만 형식이 틀렸다 (팀 점수는 정상) | 점수·승패, `user_feedback=None` |
| N-13 `parse_baseline` | 일부 머리말만 인식됐다 | 인식된 발언 목록 (지표 계산에는 그대로 사용, 순서 위반으로 셈) |

그 외 노드는 `success` 또는 `error`만 반환한다.

## 4. 진단 딕셔너리 규칙

- 키는 노드 내부 함수 이름(단계명)이다. 예: `{"call_llm": {...}, "parse_reply": {...}}`.
- 단계 `status`는 `success` / `failed` / `skipped` 세 가지만 쓴다.
- `reason`에는 발언 원문, 사용자 입력, API 키, 스택 트레이스를 넣지 않는다. 오류 코드와 짧은 설명만.
- 의도적으로 꺼 둔 단계가 `skipped`라는 이유만으로 노드 전체를 `partial`로 만들지 않는다.

## 5. 예시 — N-05가 예비 발언으로 넘어간 경우

```json
{
  "status": "partial",
  "outcome": "fallback_used",
  "data": {
    "seat": "CON-2",
    "stage": "rebuttal",
    "speech": "(예비 발언) 찬성 측 주장은 …",
    "team_memo": "",
    "raw_char_count": 0,
    "source": "fallback"
  },
  "diagnostics": {
    "call_llm": {"status": "failed", "error_code": "LLM_RATE_LIMITED", "retryable": true, "count": 3},
    "parse_reply": {"status": "skipped", "reason": "NO_REPLY"},
    "load_fallback": {"status": "success"}
  }
}
```

## 6. 공통 테스트 체크리스트 (모든 노드)

1. 정상 입력 → `status=success`, `data`가 타입에 맞다.
2. 필수 입력 누락 → `status=error`, `data=None`, 해당 단계 `diagnostics`에 `error_code`.
3. `diagnostics`의 모든 값이 `StepDiagnostic` 스키마를 통과한다.
4. `reason`·`error_code` 어디에도 테스트용 API 키 문자열과 사용자 입력 원문이 없다.
5. 노드가 예상한 실패(LLM 오류, 입력 오류)를 예외로 밖에 던지지 않는다. 노드 안에서 잡아 `error`로 바꾼다. 프로그래밍 오류(`TypeError` 등)는 테스트에서 드러나도록 그대로 둔다.

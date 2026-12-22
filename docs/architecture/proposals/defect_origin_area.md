# 제안: 결함 관측 위치와 발생 영역 분류 (미반영)

- 상태: **제안.** 스키마에 반영하지 않았다.
- 배경: 파일럿 검토 001에서 같은 화면에 보인 문제라도 출처가 다른 경우가 있었다. 오프닝 오류, 플랫폼 치환으로 의심되는 조사 오류, 모델 응답 결함이 섞여 있었다. 현재 스키마는 이 차이를 `metadata`의 자유 텍스트로만 표현한다.

## 1. 원칙

두 개념을 분리한다.

| 개념 | 성격 | 예 |
|---|---|---|
| **관측 위치** (where observed) | 사실. 메시지의 작성 주체 | "오프닝 메시지 m00에서 보임" |
| **발생 영역** (origin area) | 추정. 왜 생겼는가 | "플랫폼의 이름 치환 처리일 가능성" |

관측 위치는 작성 주체가 확인된 경우에만 사실로 기록한다. 발생 영역은 증거와 함께 가설로만 기록하며 CONFIRMED 상태를 두지 않는다. 기존 `RootCauseHypothesis`와 같은 원칙이다.

## 2. 제안 1: 메시지 작성 주체 (관측 위치)

`ConversationMessage`에 다음을 추가한다(현재는 `metadata.authorship` 문자열).

```python
class Authorship(StrEnum):
    CREATOR_OPENING = "CREATOR_OPENING"
    MODEL_GENERATED = "MODEL_GENERATED"
    USER_AUTHORED = "USER_AUTHORED"
    PLATFORM_GENERATED = "PLATFORM_GENERATED"   # 플랫폼이 넣은 표시·자동 메시지
    UNKNOWN = "UNKNOWN"

class AuthorshipBasis(StrEnum):
    CREATOR_STATED = "CREATOR_STATED"            # 창작자가 명시
    PLATFORM_EXPORT = "PLATFORM_EXPORT"          # 내보내기 메타데이터
    NOT_ESTABLISHED = "NOT_ESTABLISHED"

authorship: Authorship = Authorship.UNKNOWN
authorship_basis: AuthorshipBasis = AuthorshipBasis.NOT_ESTABLISHED
```

검증 규칙:
- `authorship`이 UNKNOWN이 아니면 `authorship_basis`도 NOT_ESTABLISHED일 수 없다.
- 참조 검증: 모델 결함(EvaluationResult)의 판정 대상 응답은 `MODEL_GENERATED`여야 한다. UNKNOWN이면 경고한다.

## 3. 제안 2: 발생 영역 가설 (DefectRecord)

```python
class OriginArea(StrEnum):
    CREATOR_OPENING = "CREATOR_OPENING"          # 오프닝 원문
    CHARACTER_SPECIFICATION = "CHARACTER_SPECIFICATION"  # 설정·프롬프트 지시
    MODEL_GENERATION = "MODEL_GENERATION"        # 모델의 생성 행동
    PLATFORM_RENDERING = "PLATFORM_RENDERING"    # 치환·표시
    PLATFORM_FEATURE = "PLATFORM_FEATURE"        # 자동진행 등 플랫폼 기능
    CONTEXT_MANAGEMENT = "CONTEXT_MANAGEMENT"    # 요약·기억·참고노트 활성화
    USER_INPUT = "USER_INPUT"
    UNKNOWN = "UNKNOWN"

class OriginAreaHypothesis(QABaseModel):
    area: OriginArea
    status: HypothesisStatus = HypothesisStatus.UNVERIFIED   # CONFIRMED 없음
    basis_evidence_ids: list[IdStr] = []
    verification_plan: str | None = None          # 가설을 확인할 방법

DefectRecord.observed_in: list[Authorship]       # 사실: 연결된 판정 대상의 작성 주체에서 도출
DefectRecord.origin_area_hypotheses: list[OriginAreaHypothesis] = []
```

검증 규칙:
- `observed_in`은 직접 입력하지 않는다. 연결된 평가의 `target_range` 메시지 작성 주체에서 계산하며, 참조 검증에서 일치를 확인한다.
- SUPPORTED 가설은 근거 증거가 1건 이상 필요하다(기존 규칙과 같음).
- 가설이 비어 있어도 된다. "원인 미상"은 결함 기록의 정상 상태이다.

파일럿 001에 적용하면 다음과 같다. 현재 데이터에는 기록하지 않았다.
- **DEF-CP1-001 (상태창):** observed_in = [MODEL_GENERATED]. 가설 후보는 CHARACTER_SPECIFICATION(지시 누락 또는 우선순위)과 MODEL_GENERATION이며, 둘 다 UNVERIFIED이다.
  - 확인 방법: 설정 원문에 상태창 지시가 있는지 확인하고, 같은 입력으로 반복 실행해 재현율을 본다.
- **오프닝 OR-2 (조사 오류):** observed_in = [CREATOR_OPENING]. 가설 후보는 CREATOR_OPENING과 PLATFORM_RENDERING이며 UNVERIFIED이다.
  - 확인 방법: 오프닝 원문의 치환 변수를 확인하고, 다른 이름으로 실행해 비교한다.

## 4. 함께 해결할 스키마 공백 (파일럿에서 발견)

| # | 문제 | 제안 |
|---|---|---|
| G1 | TURN 단위 지표의 "세션 전체에서 기회 없음"(예: OOC 명령 없음 → PRS-03)을 결과로 남길 수 없다. TURN 결과는 `target_range`가 필수이기 때문 | NOT_OBSERVED·NOT_APPLICABLE 결과에 한해 `target_range=null`(= 세션 전체 탐색)을 허용하거나, 별도의 `CoverageRecord`(지표, 세션, 탐색 범위, 사유)를 둔다. 후자를 권장한다. 판정과 커버리지를 섞지 않기 위해서다 |
| G2 | 결함 발생 수(`recurrence_count`)와 연결된 평가 수가 같은 축으로 검사된다. 한 사건에 여러 지표의 평가를 연결하면 과대 집계될 위험이 있다 | 평가에 `event_id`를 두고 `recurrence_count >= 고유 event_id 수`로 검사한다. 현재는 "한 사건 = 주 지표 평가 1건" 운영 규칙으로 회피 중 |
| G3 | DefectRecord에 검토 상태가 없어 잠정 결함과 확정 결함을 구분할 수 없다 | `DefectRecord.review_status` 추가. 연결된 평가가 모두 CONFIRMED일 때만 CONFIRMED 허용 |
| G4 | 오프닝 검토 항목(OR-1, OR-2)을 담을 모델이 없다(현재는 문서로만 존재) | 오프닝을 별도 평가 대상으로 할지 결정한 뒤 `ReviewNote` 또는 오프닝 전용 지표 검토 |

## 5. 하위 호환성

- 제안 1·2는 모두 기본값이 있는 추가 필드라서 기존 데이터를 그대로 읽을 수 있다.
- `metadata.authorship`에서 새 필드로 옮기는 명시적 마이그레이션이 필요하다. 값 매핑은 1:1이고 basis는 `metadata.authorship_basis`에서 가져온다.
- G1을 `CoverageRecord`로 해결하면 기존 모델은 변경되지 않는다.

## 6. 결정 필요

- 발생 영역 분류값이 충분한지. 특히 CONTEXT_MANAGEMENT를 더 세분할지.
- 오프닝 품질을 평가 대상으로 삼을지(G4).
- 반영 시점. 권장은 Phase 2 실제 로그 2~3건을 더 수집한 뒤 분류값을 확정하는 것이다.

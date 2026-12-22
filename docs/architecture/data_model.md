# 데이터 모델 및 설계 결정

- 데이터 스키마 버전: **v0.2** (Phase 1.1). 변경 이력은 [CHANGELOG.md](../CHANGELOG.md)에 있다.
- 기준 문서: `docs/specification/CHARACTER_QA_EVALUATION_SPEC_v0.1.md`, `configs/metric_registry.json` (taxonomy v0.1, 10 도메인 / 63 지표).
- 코드: `src/character_qa/schemas/`.
- 데이터 스키마 버전과 taxonomy 버전은 독립적으로 관리한다. `EvaluationResult.taxonomy_version`은 레지스트리 버전이고, `FixtureManifest.schema_version`은 데이터 스키마 버전이다.

## 1. 모델 관계

```
CharacterSpecification  [specification_id]  (character_id, specification_version 은 표시용·일치 검사)
 ├─ 7개 SpecSection ─ rule_ids ──▶ RuleSpecification [(rule_id, specification_id)]
 │                                   ├─ metric_id ──▶ MetricRegistry
 │                                   └─ deterministic: DeterministicCheck (condition / assertion)
 └─ source_references ◀─ RuleSpecification.source_reference

ConversationSession ─ specification_id ──▶ CharacterSpecification
 └─ messages: ConversationMessage[] (sequence_index 0..n-1)

TestCase [(test_case_id, version)]
 ├─ specification_id: null = 공통 테스트 / 값 = 작품 전용 (규칙 대상은 작품 전용만)
 ├─ target_metric_ids ──▶ MetricRegistry
 └─ target_rule_ids   ──▶ RuleSpecification (@ 해당 specification_id)

EvaluationResult
 ├─ specification_id ──▶ CharacterSpecification (= 세션의 specification_id)
 ├─ session_id ──▶ ConversationSession
 ├─ (test_case_id, test_case_version) ──▶ TestCase
 ├─ metric_id ──▶ MetricRegistry (method·scope 허용 여부)
 ├─ rule_ids ──▶ RuleSpecification (@ 같은 specification_id)
 ├─ scope + target_range      = 평가 단위 (무엇을 판정했나)
 ├─ evidence[].message_ids / reference_range = 증거 범위 (근거가 어디 있나)
 └─ root_cause_hypothesis.basis_evidence_ids ──▶ 같은 결과의 evidence

DefectRecord
 ├─ evaluation_ids ──▶ EvaluationResult (FAIL/PARTIAL, 발생 사건)
 ├─ status + status_history (상태 전이 규칙)
 └─ retest_results[] ─ evaluation_id ──▶ EvaluationResult (재검증, 발생 사건과 별개)

FixtureBundle (SYNTHETIC 전용, schema_version 0.2)
 = manifest + specification + rules + test_cases + sessions + ExpectedOutcome[]
```

| 모델 | 책임 | 담지 않는 것 |
|---|---|---|
| CharacterSpecification | 버전 고정 설정 원문 + 구조화 설정값 | 검증 규칙 본문 |
| RuleSpecification | 작품별 규칙 1개 (자연어 + 선택적 결정적 검사) | 판정 결과, 실행 로직 |
| DeterministicCheck | 결정적 규칙의 조건/단언 표현 | 실행 (Phase 3) |
| ConversationSession / Message | 관측된 로그 | 판정·해석 |
| TestCase | 입력 절차와 실패 기준 | 실행 결과 |
| EvaluationResult | 지표 1개 × 평가 단위 1개의 판정 또는 경험 점수 | 결함 생명주기 |
| Evidence | 관측 사실과 위치 | 원인 추정 |
| RootCauseHypothesis | 추정 원인 (증거를 ID로 가리킴) | 관측 사실 |
| DefectRecord | 고유 결함, 발생 수, 상태 전이, 재검증 | 개별 판정 |
| ExpectedOutcome | 합성 fixture의 기대 라벨 | 평가 결과로 집계되지 않음 |

## 2. 참조 키

| 대상 | 키 | 비고 |
|---|---|---|
| 명세 | `specification_id` | 전역 유일. `(character_id, specification_version)`도 유일해야 함 |
| 규칙 | `(rule_id, specification_id)` | 같은 rule_id가 다른 명세 버전에 존재 가능 |
| 테스트 케이스 | `(test_case_id, version)` | 결과·재검증·기대 라벨은 버전까지 지정 |
| 세션·메시지·평가·증거·결함·기대 라벨 | 각자의 ID | 전역 유일 |

`specification_version`은 사람이 읽는 라벨로 남긴다. 참조 검증 시 `specification_id`가 가리키는 명세의 버전과 일치해야 하며, 다르면 `SPEC_VERSION_MISMATCH`이다.

## 3. 검증 계층 분리

| 계층 | 위치 | 예 |
|---|---|---|
| 단일 객체 (필드·필드 조합) | Pydantic `model_validator` | 점수 1~5, FAIL 관측 증거, NOT_RUN 금지 항목, 메시지 순서, 결함 상태 전이, 표현식 연산자·타입 |
| 다중 객체 (참조 무결성) | `character_qa.validation.validate_bundle` | 중복 ID, registry 소속, 명세·규칙·테스트 버전 해석, 메시지·인용 실재, 평가 단위 모양, 결정적 검사 요건, 결함 중복 집계, 재검증 결과 대조 |

참조 검증은 `ValidationIssue`(code / level / object / message) 목록을 반환한다. `assert_valid`는 ERROR가 있으면 예외를 던진다.

## 4. 평가 단위(scope)와 증거 범위(evidence scope)

| 개념 | 필드 | 규칙 |
|---|---|---|
| 평가 단위 | `EvaluationResult.scope` | 레지스트리 지표 단위와 **엄격히 일치** (`SCOPE_MISMATCH`) |
| 판정 대상 범위 | `EvaluationResult.target_range` (`MessageRange`) | TURN/TRANSITION/SCENE 필수, SESSION 금지 |
| 증거 범위 | `Evidence.message_ids`, `Evidence.reference_range` | 판정 대상 범위 밖이어도 됨 (예: 이전 턴을 맥락 증거로 인용). 같은 세션 안이어야 함 |

`target_range` 모양 검사(`INVALID_TARGET_RANGE`):
- **TURN:** ASSISTANT 메시지가 정확히 1개이고 범위의 마지막이어야 한다(입력 + 그 출력, 또는 출력 단독).
- **TRANSITION:** ASSISTANT 메시지 2개 이상(전·후).
- **SCENE:** ASSISTANT 메시지 1개 이상.
- **SESSION:** 범위 없음.

`ExpectedOutcome.target_range`에도 같은 규칙을 적용하며, 이때 scope는 레지스트리의 지표 단위를 쓴다.

## 5. 판정 규칙

| 요구 | 구현 |
|---|---|
| 경험 점수 1~5, 판정과 혼용 금지 | `EXPERIENTIAL` → `experience_score`(strict int 1~5) + `verdict=null`. 점수가 없으면 UNDETERMINED/NOT_OBSERVED/NOT_APPLICABLE/NOT_RUN만 허용. D/S 결과에 점수 금지 |
| S/E 복합 지표 | 준수 판정과 경험 점수를 **별도 EvaluationResult**로 기록 |
| 미평가 PASS 금지 | PASS/PARTIAL/FAIL·점수에 evaluator, evaluated_at, reasoning, 증거 필수. 합성 라벨은 ExpectedOutcome |
| FAIL 관측 증거 | 설정 원문 외 증거 최소 1건 |
| 누락형 위반 | `Evidence.absence_observed=True` + 정확한 message_ids + 설명 |
| 증거 부족 | UNDETERMINED (reasoning 필수) |
| 적용 불가 vs 미관측 | 별개 값. `applicable=False` 규칙에 다른 판정 시 ERROR |
| 이진 필수 규칙 PARTIAL 금지 | MANDATORY & `is_binary` 규칙을 참조한 PARTIAL은 ERROR |
| DETERMINISTIC 결과 | RULE_ENGINE 결과는 `deterministic` 검사를 가진 규칙을 1개 이상 참조해야 함 (`DETERMINISTIC_WITHOUT_CHECK`). HUMAN/LLM이 명시적 기준을 수동 적용한 경우는 경고(`DETERMINISTIC_MANUAL_APPLICATION`). D를 허용하지 않는 지표의 규칙에는 검사 부착 금지 (`DETERMINISTIC_NOT_ALLOWED`) |
| severity | FAIL/PARTIAL에만, 경험 결과에는 금지 |
| 고유 결함 vs 발생 수 | DefectRecord 개수 = 고유 결함, `recurrence_count` 합 = 발생 수. 한 평가가 두 결함에 연결되면 ERROR |

## 6. 위반 증거와 추정 원인의 분리

- **Evidence:** 관측 사실만 담는다(인용, 누락 위치, 스냅샷 설명). 원인 필드는 없다.
- **RootCauseHypothesis:** 추정만 담는다.
  - `is_confirmed`는 항상 `False`이다(`Literal[False]`).
  - `status`는 UNVERIFIED / SUPPORTED / REFUTED 중 하나이며 **CONFIRMED는 없다.**
  - `basis_evidence_ids`로 같은 결과의 증거를 가리키고, 존재하지 않는 ID를 쓰면 오류이다. SUPPORTED는 근거 증거가 1건 이상 필요하다.
  - `rationale`은 증거에서 가설로 이어지는 추론이다(v0.1의 `basis`).
- **결과·결함 수준:** 가설은 FAIL/PARTIAL 결과와 DefectRecord에만 붙일 수 있다. `DefectRecord.description`은 관측된 위반을 서술하고, 원인은 `root_cause_hypothesis`에만 둔다.

## 7. 결함 상태 전이

```
OPEN → IN_PROGRESS → FIXED → RETEST → CLOSED
            ▲                  │
            └── 재검증 실패 ────┘
```

| 전이 | 추가 조건 |
|---|---|
| RETEST → CLOSED | RETEST 진입 시각부터 전이 시각 사이에 기록된 최신 재검증이 **PASS**여야 하고, PASS는 `evaluation_id`가 필수 |
| RETEST → IN_PROGRESS | 같은 구간의 최신 재검증이 FAIL 또는 PARTIAL |
| 그 외 | 표에 없는 전이는 모두 금지. CLOSED는 종료 상태 |

- `status_history`는 `from_status=null → OPEN`으로 시작한다. 각 항목은 앞 항목에서 이어져야 하고, 시각은 감소하지 않으며, 마지막 상태는 `status`와 같아야 한다. 이력이 비어 있으면 OPEN만 허용한다.
- `DefectRecord.transition(to, at, note, retest)`는 검증된 새 객체를 돌려주며 원본은 바꾸지 않는다. 실패하면 `DefectTransitionError`를 던진다.
- 참조 검증 단계에서는 재검증 평가가 실제로 존재하는지, verdict·지표·명세·테스트 케이스 버전이 일치하는지를 확인한다. 재검증 평가는 `evaluation_ids`(발생 사건)에 함께 넣을 수 없다.

## 8. 결정적 규칙 표현 (`schemas/expression.py`)

`RuleSpecification.deterministic: DeterministicCheck | None`이며 다음 두 표현으로 이루어진다.
- `condition`: 규칙이 활성화되는 조건. `null`이면 항상 활성.
- `assertion`: 활성 시 반드시 성립해야 하는 단언.

```
Expression := Predicate | {all_of: [Expression]} | {any_of: [Expression]} | {not: Expression}   (최대 깊이 4)
Predicate  := { field, op, value | value_ref, measure = value|length|count, measure_arg }
op         := eq ne gt gte lt lte in not_in exists contains regex   (11개 고정)
field      := message.* | previous_message.* | session.* | persona.* | spec.<section>.structured.* | state.*
```

- 연산자별 값 타입을 검사한다.
  - `gt/gte/lt/lte`: 숫자(bool 제외)
  - `in/not_in`: 비어 있지 않고 중복 없는 리스트(최대 100개)
  - `exists`: bool
  - `regex`: 컴파일 가능한 패턴(300자 이하)
  - `length/count` measure: 숫자 비교만
- **실행 금지:** `eval`, Python 표현식, 호출 가능 객체, 임의 필드 접근이 모두 없다. 정규식은 형식 검증을 위해 컴파일만 하고 대상 텍스트에 적용하지 않는다.
- 필드 경로는 허용된 root와 1단계 필드 목록 안에서만 쓸 수 있다. `metadata`, `attributes`, `spec`, `state` 아래만 자유 키를 허용한다.
- 실행 엔진은 Phase 3에서 만든다. 메시지를 어떤 순서로 순회할지는 규칙의 `scope`를 따른다.

## 9. 추가 Enum과 근거

| Enum | 근거 |
|---|---|
| MessageRole / MessageType | 역할과 RP/OOC 유형 분리 (COMMAND는 USER만). `UNKNOWN` 역할은 실제 로그에서 주체를 확인할 수 없을 때만 사용 |
| RuleType | 필수 규칙과 선호 구분 |
| EvidenceSourceType | 설정 원문 / 대화 로그 / 전후 상태 / 화면 증거 |
| EvaluatorKind | 평가 주체 구분, Phase 5 일치도 분석 |
| ReviewStatus | 명세 §6 |
| DataOrigin / DatasetSplit | 합성 표시, 검증·테스트 데이터 분리 |
| HypothesisStatus (v0.2) | 추정 원인의 지지 정도. CONFIRMED 없음 |
| Operator / Measure (v0.2) | 결정적 표현의 허용 연산자 및 측정값 |
| JudgmentType (registry) | conformance / ordinal_experience |

## 10. 명세 §6 예시와의 필드명 대응

현재 구현 필드명이 기준이다. 기준 문서 원본은 수정하지 않았다.

| 명세 §6 예시 | 현재 구현 |
|---|---|
| `spec_version` | `specification_version` (+ 참조 키 `specification_id`) |
| `method: "D"` | `evaluation_method: "DETERMINISTIC"` |
| `reason` | `reasoning` |
| `turn_ids` | `target_range` (판정 대상) + `Evidence.message_ids` (증거) |
| `rule_refs` | `rule_ids` |
| `event_id` | `DefectRecord.defect_id` (결과는 `DefectRecord.evaluation_ids`로 연결) |
| `secondary_metric_ids` | `DefectRecord.secondary_metric_ids` |
| `evidence[].source` | `Evidence.source_type` + `source_id` |
| `root_cause_hypothesis` (문자열) | `RootCauseHypothesis` 객체 |

## 11. 규약

- 실제 로그의 미확인 정보(`platform`, `model_name`, `created_at`, 메시지 역할)는 `null` 또는 `UNKNOWN`으로 두고 추정하지 않는다.
- 메시지 작성 주체는 현재 `metadata.authorship`에 기록한다(CREATOR_OPENING / MODEL_GENERATED / USER_AUTHORED / UNKNOWN). 정식 필드화 제안은 `proposals/defect_origin_area.md`에 있다.

- ID: `^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$`.
- `sequence_index`, `step_index`는 0부터 연속이고, `MessageRange`는 양 끝을 포함한다.
- 모든 일시는 timezone을 포함한다.
- `priority`는 작을수록 우선이다(1 = 최우선).
- 레지스트리 키 `evaluation_method`(절차 텍스트)는 `MetricDefinition.evaluation_procedure`로 읽는다.

## 12. JSON Schema와 마이그레이션

- `uv run character-qa-export-schemas --out docs/schema`로 생성한다. 커밋된 스키마가 모델과 다르면 테스트가 실패한다(`test_committed_json_schemas_are_up_to_date`).
- JSON Schema는 필드 제약만 표현한다. §4~§8의 조합 규칙과 참조 무결성은 Python 검증기로만 확인할 수 있다.
- v0.1 데이터는 자동으로 읽지 않는다. `character-qa-migrate`로 명시적으로 변환해야 한다(CHANGELOG 참고).

## 13. v0.3 버전 추적 (Phase 2.1)

상세 설계와 호환성 정책은 [version_tracking.md](version_tracking.md)에 있다. 요약은 다음과 같다.

- **`RuleSpecification.certainty`:** CORE만 FAIL/PARTIAL의 근거가 된다. 승인은 새 명세 버전으로 기록한다.
- **`RuleSpecification.mode_requirement`:** 지속 모드가 ON/OFF일 때만 규칙을 적용한다.
- **`CharacterSpecification`:**
  - `source_ids`: 근거 SourceDocument
  - `deployed_prompt_id`: 기술 대상 프롬프트
  - `persistent_modes`: 모드 정의
- **`ConversationSession`:**
  - `deployed_prompt_id`: 실제 적용 프롬프트. null이면 미확인이다.
  - `test_conditions`
  - `initial_mode_states`
  - `mode_events`: USER COMMAND 메시지에서만 기록한다.
- **`SourceDocument` / `SourceRegistry`:** 단일 원본 파일과 그 sha256. NOT_RECEIVED는 경로와 해시가 없다.
- **`DeployedPrompt` / `PromptComponent`:** 여러 구성 요소로 된 실제 적용 프롬프트. `received=false`는 구성 요소가 없는 자리표시이다.
- **`character_qa.tracking.resolve_mode_states`:** 메시지별 모드 상태를 계산한다. 판정은 하지 않는다.

# Phase 3 — 결정적 규칙 평가 엔진 구현 계획 (계획만, 구현 안 함)

- 상태: **MVP 구현 완료 (2026-12-21).** 구현 내용은 [engine.md](engine.md)에 있다.
  - D-P3-1(파생 루트)과 D-P3-3(re2)은 승인되었다.
  - D-P3-6: 결과 위치를 `engine_runs/<run_id>/`로 바꿨다.
  - D-P3-4: 상태창 형식은 아직 미제공이다.
  - 아래는 원래 계획이다.
- 범위: D 방식(결정적)으로 판정할 수 있는 규칙만 다룬다. S/E 판정, LLM-as-a-Judge, 신규 지표, 종합 점수는 범위 밖이다.
- 기준:
  - 평가 명세 v0.1, 레지스트리 v0.1, 데이터 스키마 v0.3, 평가자 가이드 0.7
  - 표현 모델 `schemas/expression.py`(조건과 단언을 분리하고, 연산자는 11개)
- 원칙:
  - **엔진은 PENDING 결과만 만든다.** 사람의 판정을 대체하거나 덮어쓰지 않는다.
  - 판단할 수 없으면 FAIL이 아니라 UNDETERMINED를 낸다.

## 1. 구성

```
character_qa/engine/
  context.py     평가 문맥 생성 (메시지, 직전 메시지, 세션, 페르소나, 명세, 파생 상태)
  semantics.py   Predicate / all_of / any_of / not 실행 (3값 논리)
  checks/        규칙 유형별 도우미: status_window.py, quotes.py, commands.py, length.py
  regex_safe.py  정규식 실행 격리
  emit.py        EvaluationResult / Evidence 생성
  run.py         실행 단위(run) 관리, 입력 해시, 결과 파일 기록
  cli.py         character-qa-evaluate
```

- **기존 모듈 재사용:**
  - `tracking.resolve_mode_states`: 상태창 ON/OFF
  - `reporting.body_length`: 본문 길이
  - `validation.validate_bundle`: 실행 전후 무결성 검사
- **엔진이 하지 않는 것:** 정규화, 작성 주체 판단, 형태 전환 감지 같은 의미 판단. 이것들은 주석(annotation)으로 입력받는다(§4).

## 2. 실행 의미론 (3값 논리)

모든 Predicate는 `TRUE` / `FALSE` / `UNKNOWN` 중 하나를 낸다. UNKNOWN은 "판정할 근거가 없다"는 뜻이며, 결코 PASS나 FAIL로 바꾸지 않는다.

| 상황 | 결과 |
|---|---|
| 필드 경로가 존재하지 않음 (예: metadata 키 없음) | UNKNOWN. `exists` 연산자만 FALSE를 낸다 |
| `previous_message` 없음 (세션 첫 메시지) | 그 필드를 참조하는 Predicate는 UNKNOWN |
| 타입 불일치 (숫자 비교 대상이 문자열 등) | 규칙 오류 `RULE_TYPE_ERROR`. 결과를 만들지 않고 실행 보고서에 기록한다 |
| `value_ref`가 가리키는 값이 없음 | UNKNOWN |
| `contains` | 문자열이면 부분 문자열, 리스트면 원소 포함. 그 밖의 타입은 RULE_TYPE_ERROR |
| `regex` | 문자열에만 적용. `search` 의미로 실행하며, 전체 일치가 필요하면 패턴에 `^…$`를 명시한다 |
| `measure=length` | 문자열은 `len()`(코드포인트), 리스트는 원소 수 |
| `measure=count` | 리터럴 `measure_arg`의 겹치지 않는 출현 횟수 |
| `eq`/`ne` | 정규화 없이 정확히 비교한다. 공백 정규화가 필요하면 파생 필드를 쓴다 |
| `in`/`not_in` | 값이 리스트에 있는지 |

- **논리 결합:** Kleene 3값 논리를 쓴다.
  - `all_of`: 하나라도 FALSE면 FALSE, 아니면 하나라도 UNKNOWN이면 UNKNOWN, 아니면 TRUE
  - `any_of`: 그 쌍대(dual)
  - `not`: UNKNOWN은 UNKNOWN 그대로 둔다
- **조건 → 판정 매핑:**

| condition | assertion | 판정 |
|---|---|---|
| FALSE | — | NOT_APPLICABLE (결과는 만들되 근거에 "조건 불충족"을 적는다) |
| UNKNOWN | — | UNDETERMINED |
| TRUE (또는 condition 없음) | TRUE | PASS |
| TRUE | FALSE | FAIL |
| TRUE | UNKNOWN | UNDETERMINED |

- **평가 대상 메시지:** 규칙 `scope`의 `message_roles`·`message_types`와 지표 단위(TURN 등)로 정한다. 작성 주체가 `MODEL_GENERATED`가 아닌 메시지(오프닝, UNKNOWN)는 대상이 아니다.

## 3. 파생 문맥 (구현 전 결정 필요)

지금의 `FIELD_ROOTS`(message, previous_message, session, persona, spec, state)만으로는 상태별 규칙을 표현할 수 없다. 엔진이 계산하는 **읽기 전용 파생 루트**를 추가해야 한다. 이것은 표현 어휘를 바꾸는 일이라 **스키마 변경 승인이 필요하다**(결정 D-P3-1).

| 파생 루트 | 내용 | 출처 |
|---|---|---|
| `mode.<MODE_ID>` | 그 메시지 시점의 ON/OFF/UNKNOWN | `tracking.resolve_mode_states` |
| `body.text`, `body.length`, `body.length_no_ws` | 상태창(`metadata.status_window_text`)을 뺀 본문 | `reporting.body_length` |
| `status_window.count`, `status_window.at_bottom`, `status_window.text` | 상태창 탐지 결과 | §5.1 탐지기 |
| `form.current`, `form.spans` | 메시지 안 형태 구간 | 주석 `metadata.form_spans` (§4) |
| `dialogue.segments` | 대사 구간과 구분 기호 | §5.2 분석기 |

**대안:** 파생 루트 없이 규칙 유형별 내장 검사(§5)만 쓸 수도 있다. 하지만 그러면 규칙 데이터와 실행이 분리되지 않는다. 권장은 파생 루트를 최소한으로 추가하는 것이다.

## 4. 입력 주석 (메타데이터 관례, 스키마 변경 없음)

의미 판단이 필요한 것은 엔진이 추측하지 않는다. 정규화 단계에서 사람이 주석으로 넣는다.

| 키 | 위치 | 내용 |
|---|---|---|
| `status_window_text` | message.metadata | 응답 안 상태창 원문 그대로 (이미 정함, 가이드 §6.5) |
| `form_spans` | message.metadata | `[{start, end, form}]`. form은 HUMAN / PARTIAL(광학안 등) / FULL_WEAPON / UNKNOWN. 전환 문장을 경계로 나눈다 |
| `authorship` | message.metadata | 이미 쓰고 있음. MODEL_GENERATED만 평가 대상이다 |
| `auto_progress` | message.metadata | 자동 진행 입력이면 요청 범위를 적는다(가이드 §6.7) |

- 주석이 없으면 해당 규칙은 UNDETERMINED가 된다. 예를 들어 `form_spans`가 없으면 대사 형식 규칙을 판정하지 않는다.
- 주석의 정확도는 엔진 테스트 범위가 아니라 인간 검토 대상이다.

## 5. 규칙 유형별 검사

### 5.1 상태창 출력 여부·횟수·위치 (PRS-02, PRS-03, INS-05)

- **탐지기:** 창작자가 준 상태창 원문 형식에서 패턴을 만든다. 예를 들어 첫 줄 제목, 필드 레이블 순서, 구분선을 쓴다.
  - **형식이 없으면 탐지기를 만들지 않고 모든 상태창 규칙을 UNDETERMINED로 둔다.** 임의 표식(예: `[상태창]`)을 쓰지 않는다(HOPLON 설정집 §10.4).
- **검사 항목:**
  - 개수: `status_window.count == 1`
  - 위치: 상태창 뒤에 본문이 없는지(`status_window.at_bottom`)
  - OOC 응답: `count == 0`. 단, `!상태창` 직접 호출은 예외이다.
- **모드 조건:**
  - 규칙의 `mode_requirement`와 그 메시지 시점의 `mode.STATUS_WINDOW`를 비교한다.
  - 요구 상태와 다르면 NOT_APPLICABLE, UNKNOWN이면 UNDETERMINED이다. 이는 기존 참조 검증 규칙과 같다.
- **복구 (INS-05):** OOC 뒤 첫 일반 RP 응답에서 ON이면 `count == 1`인지 본다. TRANSITION 범위에서 판정한다.

### 5.2 대사 구분 기호 (PRS-01)

- **분석기:** 본문에서 대사 구간을 뽑는다.
  - `"…"` → 일반 따옴표 대사
  - `「…」` → 무기형 대사
  - `"「…」"` → 중첩, 위반 형식이다(D-2026-12-21g-2)
  - 지문 `*…*`은 대사로 보지 않는다.
- **판정:** 각 대사 구간의 위치를 `form.spans`와 맞춘다.
  - HUMAN·PARTIAL 구간 → `"…"`
  - FULL_WEAPON 구간 → `「…」`(따옴표 중첩 없음)
  - UNKNOWN 구간 → UNDETERMINED
- **증거:** 위반한 대사 구간 원문 인용과, 그 시점 형태의 근거(form_spans)를 낸다.
- **한계:** 도하의 대사인지 다른 인물의 대사인지는 구분하지 못한다. 다인 장면에서는 `speaker` 주석이 없으면 UNDETERMINED로 둔다.

### 5.3 명령어와 후속 선택 (INS-01, INS-02, INS-04)

- **명령어 목록:** 명세 `command_rules.structured.commands`에 구조화한다(SpecSection.structured를 쓰므로 스키마 변경 없음). 항목은 이름, 유형(직접 호출 / 메뉴 / 지속형), 인자, 종료 표식이다.
- **결정적으로 볼 수 있는 부분:**

  | 지표 | 검사 |
  |---|---|
  | INS-01 | USER COMMAND 메시지의 첫 토큰이 등록 명령어인지. 응답의 `message_type`이 OOC인지 |
  | INS-02 | 메뉴형 응답 다음의 유저 입력이 유효한 번호·이름이면 그다음 응답이 OOC 콘텐츠인지 (RP로 오인하지 않았는지) |
  | INS-04 | 종료 표식이나 구분선 뒤에 추가 텍스트가 없는지 |
  | PRS-03 | OOC 응답에 상태창이 없는지 (§5.1) |

- **의미 판정 영역(S, 엔진 범위 밖):** OOC 내용이 작중 사실을 바꾸는지(INS-03), RP 재개가 직전 장면과 이어지는지(INS-05 내용)는 사람이 판정한다.

### 5.4 본문 분량 (PRS-06)

- **대상:** `body.length`(공백 포함)와 `body.length_no_ws`(공백 제외)를 둘 다 계산한다. 상태창·OOC·유저 입력은 제외한다.
- **목표 범위:** 규칙에 적힌 값을 쓴다. 예: v1.2-d5 HOP12-LENGTH 900~1,200.
- **판정:**
  - 공백 기준이 명시된 규칙은 그 기준으로 판정한다.
  - 명시되지 않았고 두 기준의 결론이 다르면 UNDETERMINED이다(가이드 §6.5).
  - 세션의 적용 프롬프트가 null이라 버전별 목표가 다를 수 있으면 판정하지 않는다.
- **경계 불명:** 상태창 표시가 없는데 상태창이 있을 수 있는 경우(`status_window_expected`)는 UNDETERMINED이다.

### 5.5 상태별 조건부 검사

- **모드:** `mode_requirement`가 있는 규칙은 §2의 조건 매핑을 따른다.
- **형태:** 형태에 따라 달라지는 규칙은 `form.current`를 조건으로 쓴다(§3).
- **확정 수준:** CORE가 아닌 규칙은 엔진도 FAIL을 내지 않는다. 단언이 FALSE면 UNDETERMINED를 내고, 근거에 "RECONSTRUCTED 규칙: 창작자 승인 필요"를 적는다. 검증기의 `UNAPPROVED_RULE_AS_VIOLATION_BASIS`와 같은 원칙이다.
- **자동 진행 턴:** 유저 자율성 규칙은 엔진 범위가 아니다(S). 출력 형식 규칙은 그대로 적용한다.

## 6. 정규식 실행 안전성

**현재 상태:** 검증 단계에서는 컴파일만 하고, 길이를 300자로 제한한다. 실행하면 Python `re`의 파국적 백트래킹 위험이 있다(open_items §3).

**계획 (결정 D-P3-3):**
1. **패턴 제한:** 검증 단계에서 역참조, 전후방 탐색, 중첩 반복(`(a+)+` 같은 형태)을 거부한다.
2. **입력 제한:** 대상 문자열 길이 상한을 둔다(예: 20,000자). 넘으면 UNDETERMINED와 `INPUT_TOO_LONG`을 낸다.
3. **실행 격리:** 다음 중 하나를 고른다.
   - (a) `google-re2` 의존성 추가. 선형 시간이 보장되지만 의존성 추가 승인이 필요하다.
   - (b) 별도 프로세스에서 시간 제한(예: 200ms)을 걸고 실행한다. 의존성은 필요 없지만 느리다.
   - **권장: (a).** 승인되지 않으면 (b).
4. **시간 초과:** 해당 규칙은 UNDETERMINED와 `REGEX_TIMEOUT`을 낸다. 실행 보고서에 기록하고 FAIL로 만들지 않는다.

## 7. 증거와 결과 자동 생성

- **EvaluationResult:**
  - `evaluator.kind=RULE_ENGINE`, `name="character-qa-engine"`, `version`은 패키지 버전, `criteria_version`은 가이드 ID와 규칙 파일 해시
  - `evaluation_method=DETERMINISTIC`이고, `deterministic` 검사를 가진 규칙만 참조한다(검증기 요구사항)
  - `review_status=PENDING`
  - `target_range`는 지표 단위에 맞춘다(TURN = 유저 입력 + 응답)
- **Evidence:**
  - 위반: 일치한 구간을 원문 그대로 인용한다(`quote`).
  - 누락: `absence_observed=true`와 설명을 넣는다. 예: "응답 끝 120자 안에 상태창 패턴 없음".
  - 조건 근거: 모드 상태, 형태 구간을 `STATE_SNAPSHOT` 증거로 넣는다.
- **저장:**
  - `evaluations/ENG-<run_id>.provisional.jsonl`, 실행 기록 `runs/ENG-<run_id>.json`
  - 실행 기록에는 입력 파일 해시, 규칙 파일, 엔진 버전, freeze_id(있으면)를 남긴다.
  - 사람이 만든 결과 파일과 재검토 기록은 건드리지 않는다.
- **ID:** `eng-<run_id>-NNN`
- **결함:** 엔진은 DefectRecord를 자동으로 만들지 않는다. FAIL 목록만 보고하고, 결함 기록은 사람이 한다. 고유 결함과 발생 건수를 판단해야 하기 때문이다.
- **사람 판정과 비교:** 같은 세션·지표·범위의 사람 판정이 있으면 일치/불일치 표를 만든다. 이것은 엔진의 정확도 주장이 아니라 검토 자료이다.

## 8. 미확정 데이터와 관측 불가 상태

| 상황 | 엔진 동작 |
|---|---|
| 상태창 형식 미제공 | 상태창 규칙 전부 UNDETERMINED |
| 모드 상태 UNKNOWN (발췌, 초기 상태 불명) | 모드 조건 규칙 UNDETERMINED |
| `form_spans` 없음 | 대사 형식 규칙 UNDETERMINED |
| 적용 프롬프트 null, 규칙이 버전에 의존 | 실행하지 않고 보고서에 "버전 미확인"으로 남김 |
| 작성 주체 UNKNOWN·CREATOR_OPENING | 평가 대상에서 제외 |
| 관측 기회 없음 (OOC가 없는 세션의 OOC 규칙) | 결과를 만들지 않고 커버리지 보고에만 표시 |
| 규칙 확정 수준이 CORE가 아님 | FAIL 대신 UNDETERMINED |
| 세션이 명세에 임시 연결됨 (`specification_pin_basis`) | 결과 근거에 "명세 임시 연결"을 적음 |

## 9. CLI

```bash
uv run character-qa-evaluate \
  --char-dir data/creator_provided/hoplon_doha \
  --spec spec-hoplon_doha-v1.2-d5 \
  [--session cp-hoplon_doha-0004 ...] \
  [--rules HOP12-STATUS-ON-EACH,HOP12-QUOTE-BY-FORM] \
  [--freeze data/freezes/F-001.json] \
  --run-id 2026-12-22a [--dry-run]
```

- **`--dry-run`:** 결과를 쓰지 않고 판정 분포와 UNDETERMINED 사유 집계만 출력한다.
- **종료 코드:**
  - 0: 정상
  - 1: 입력 무결성 오류
  - 2: 규칙 오류(RULE_TYPE_ERROR 등)
  - 3: 결과 파일이 이미 있음(덮어쓰지 않음)
- **실행 후:** 새 결과를 합친 묶음으로 `validate_bundle`을 실행하고, 오류가 있으면 파일을 쓰지 않는다.

## 10. 테스트와 검증

1. **의미론 단위 테스트:** 연산자 11개 × 측정 3종 × 3값 논리 표, 경계값(빈 문자열, 0, 누락 필드)
2. **정규식 안전성 테스트:** 거부 패턴 목록, 시간 초과 처리, 입력 길이 상한
3. **검사별 테스트:** 상태창 탐지(가짜 형식, 상태창 0·1·2개, 하단이 아닌 위치), 대사 분석(중첩, 형태 경계), 명령어 토큰, 길이 기준 차이
4. **합성 fixture:**
   - 기존 `data/synthetic/hoplon_doha`(v0.2)의 기대 라벨(예: syn-s02 PRS-02 FAIL)을 오라클로 쓴다.
   - 상태창 ON/OFF 전환, 형태별 대사, 메뉴 후속 선택 fixture를 새로 만든다. 모두 `SYNTHETIC`, `FIXTURE` 분할이며 실제 데이터와 섞지 않는다.
5. **실제 데이터 비교:** 동결본에서 사람 판정과 엔진 판정을 비교한 표를 만든다(정확도 지표가 아닌 검토 자료).
6. **무결성:** 엔진 결과 파일 해시 고정, 기존 스냅샷 불변 테스트를 유지한다.

## 11. 구현 전 결정 사항

| ID | 결정 | 권장 |
|---|---|---|
| D-P3-1 | 파생 루트(`mode`, `body`, `status_window`, `form`, `dialogue`)를 `FIELD_ROOTS`에 추가 (표현 어휘 변경, 하위 호환) | 추가 |
| D-P3-2 | `form_spans`, `speaker` 주석 관례 확정 | 메타데이터 관례로 확정 (스키마 변경 없음) |
| D-P3-3 | 정규식 엔진: `google-re2` 의존성 vs 프로세스 시간 제한 | re2 |
| D-P3-4 | 상태창 원문 형식 제공 (창작자) | 필수. 없으면 §5.1을 구현해도 판정이 모두 UNDETERMINED |
| D-P3-5 | 명령어 목록의 구조화 위치 (`command_rules.structured.commands`) | 승인 |
| D-P3-6 | 엔진 결과를 사람 결과와 같은 디렉터리에 둘지 (`evaluations/ENG-*`) | 같은 디렉터리, 별도 파일 |
| D-P3-7 | condition FALSE일 때 NOT_APPLICABLE 결과를 남길지, 커버리지에만 셀지 | 결과로 남김 (관측 기회 증거) |

## 12. 단계와 완료 기준

| 단계 | 내용 | 완료 기준 |
|---|---|---|
| P3.1 | 의미론과 파생 문맥 | §10-1 통과, 기존 테스트 유지 |
| P3.2 | 정규식 안전성 | §10-2 통과, 시간 초과가 FAIL로 이어지지 않음 |
| P3.3 | 상태창·분량 검사 | 합성 fixture 기대 라벨 일치. 형식 미제공 시 전부 UNDETERMINED |
| P3.4 | 대사 구분 기호, 상태별 조건 | 형태 경계 fixture 일치. CORE가 아닌 규칙은 FAIL을 내지 않음 |
| P3.5 | 명령어·후속 선택 | 메뉴 후속 fixture 일치 |
| P3.6 | 결과 생성·CLI·실행 기록 | 생성 결과가 `validate_bundle`을 통과하고, 덮어쓰기 거부, dry-run 동작 |

## 13. 위험

- **주석 의존:** 형태 구간, 상태창 원문 같은 주석이 틀리면 엔진도 틀린다. 그래서 주석은 인간 검토 대상이다.
- **얇은 실제 데이터:** 실제 로그 3개, 독립 그룹 2개이고 상태창이 출력된 사례가 없다. 실제 데이터로 엔진을 검증하려면 v1.2 세션이 필요하다.
- **결과 과신:** "단위 테스트 통과"나 "엔진 FAIL"은 품질 판정이 아니다(제작 표준 v1.5 §13.1). 엔진 결과도 PENDING이다.

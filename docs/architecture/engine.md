# 결정적 규칙 평가 엔진 MVP (Phase 3)

`character_qa.engine` / CLI `character-qa-evaluate`. 엔진 버전 0.1.0. 계획은 [phase3_engine_plan.md](phase3_engine_plan.md)이다.

> 합성 테스트를 통과한 것이나 엔진의 판정은 평가 정확도의 증명이 아니다. 엔진 결과는 모두 **PENDING**이고 Gold가 아니다. LLM-as-a-Judge, 신규 지표, 대시보드, 플랫폼 자동화는 범위 밖이다.

## 1. 구성

| 모듈 | 역할 |
|---|---|
| `regex_safe.py` (패키지 최상위) | google-re2만 사용한다. 지원하지 않는 패턴(역참조, 전후방 탐색)은 `RegexValidationError`이며 Python `re`로 대체하지 않는다. 입력 길이 상한은 20,000자이다 |
| `engine/semantics.py` | Predicate와 all_of/any_of/not을 3값(Kleene) 논리로 실행한다. MISSING(키 없음)과 UNKNOWN(판단 불가)을 구분한다 |
| `engine/annotations.py` | 명시 주석을 읽는다: 메시지 `metadata`와 오버레이 `annotations/<session>.annotations.json`. 엔진은 주석을 추론하지 않는다 |
| `engine/state.py` | 메시지별 상태: 형태(HUMAN/PARTIAL/FULL/UNKNOWN), 지속 모드(ON/OFF/UNKNOWN), 직전 응답 유형, 직전 명령어, 메뉴 선택 대기·선택 여부 |
| `engine/features.py` | 메시지별 특징: 응답 유형, 상태창(개수·위치·출처), 본문과 공백 포함·제외 길이, 대사 구간과 구분 기호, 명령어와 인자, 명령어 출력 필수 패턴 |
| `engine/executor.py` | 규칙을 실행해 EvaluationResult와 Evidence를 만들고 실행 요약을 낸다 |
| `engine/cli.py` | CLI, 실행 후 참조 검증, 출력 파일, 덮어쓰기 금지 |

**스키마 변경 (승인된 최소 범위):**
- 표현 어휘 `FIELD_ROOTS`에 파생 루트 `features`, `context`를 추가했다.
- 정규식 검증을 Python `re`에서 re2로 바꿨다.
- 모델 필드는 추가하지 않았다.

## 2. 판정 매핑

| 상황 | 판정 |
|---|---|
| condition FALSE | NOT_APPLICABLE |
| `mode_requirement`와 그 시점 모드가 다름 | NOT_APPLICABLE |
| 그 시점 모드가 UNKNOWN (발췌 시작 등) | UNDETERMINED (`MODE_UNKNOWN`) |
| condition UNKNOWN | UNDETERMINED (`CONDITION_UNKNOWN`) |
| assertion TRUE | PASS |
| assertion UNKNOWN | UNDETERMINED (`FEATURE_UNKNOWN`, 해당 필드를 함께 기록) |
| assertion FALSE | FAIL |
| assertion FALSE이지만 규칙이 PREFERENCE (목표 범위) | UNDETERMINED (`PREFERENCE_TARGET_DEVIATION`) |
| assertion FALSE이지만 규칙 확정 수준이 CORE가 아님 | UNDETERMINED (`NON_CORE_RULE_*`) |
| assertion FALSE이지만 명세가 임시 연결이고, 규칙이 버전 무관으로 지정되지 않음 | UNDETERMINED (`PROVISIONAL_SPEC_PIN`) |
| 결정적 검사가 없는 규칙, 또는 SCENE/SESSION 단위 | 결과를 만들지 않고 실행 요약의 `not_run`에 넣는다 |
| 관측 기회 없음 (모든 단위에서 condition FALSE) | 결과는 NOT_APPLICABLE이고, 실행 요약 `not_observed`에 규칙을 남긴다 |
| 규칙 타입 오류, 정규식 입력 초과 | 실행 요약 `errors`에 넣는다. 결함으로 기록하지 않는다 |

- PARTIAL은 만들지 않는다.
- 평가 대상은 작성 주체가 `MODEL_GENERATED`인 ASSISTANT 메시지뿐이다. 창작자 오프닝과 UNKNOWN 메시지는 제외한다.
- 판정 단위는 다음과 같다.
  - TURN: 직전 유저 입력부터 응답까지
  - TRANSITION: 직전 응답의 턴 시작부터 응답까지

## 3. 특징과 상태: 확정 기준

| 특징·상태 | 확정하는 근거 | 근거가 없으면 |
|---|---|---|
| 상태창 | 명세 `output_rules.structured.status_window` 탐지 패턴(re2), 또는 주석(`status_window_text` / `{"present": false}`) | UNKNOWN. 임의 표식을 쓰지 않는다 |
| 본문 길이 | 상태창 구간을 뺀 원문의 `len()`, 공백 포함·제외 | 상태창을 쓰는 작품인데 상태창이 UNKNOWN이면 UNKNOWN |
| 대사 구간 | 독립된 대사 줄만 본다(`"…"`, `「…」`, `"「…」"`, `이름 \| "…"`). 서술 안의 인용은 대사로 보지 않는다 | — |
| 화자 | 줄 앞 라벨, 또는 세션 주석 `dialogue_policy=STANDALONE_IS_MAIN_CHARACTER` | UNKNOWN |
| 형태 | 주석 `initial_form`과 `form_transitions`(원문 앵커). 다음 전환 기록까지 형태가 유지된다 | UNKNOWN |
| 모드 | 명세 기본값, `initial_mode_states`, `mode_events` (`tracking.resolve_mode_states`) | UNKNOWN |
| 명령어 종류·등록 여부 | 명세 `command_rules.structured.commands` | UNKNOWN |
| 메뉴 선택 | MENU 명령에 OOC 응답이 나온 뒤의 다음 유저 입력이 숫자이거나 `menu_items`에 있을 때 | — |

## 4. 결과와 증거

- **EvaluationResult 공통값:**
  - `evaluator.kind=RULE_ENGINE`, `name=character-qa-engine`, `version=0.1.0`
  - `criteria_version` = 가이드 ID + 명세 ID + 규칙 해시
  - `evaluation_method=DETERMINISTIC`, `review_status=PENDING`
  - `rule_ids`, `specification_id`와 버전, `metric_id`, `scope`, `target_range`
- **reasoning:** 관측값(참조한 필드와 값), 판정, 하향 사유, 명세 임시 연결 여부를 적는다.
- **Evidence:**
  - CONVERSATION_LOG: 위반한 대사 구간이나 상태창 원문을 인용한다. 누락은 `absence_observed`로 남긴다.
  - STATE_SNAPSHOT: 파생 상태, 주석 출처, 형태 변화를 남긴다.
- **결함:** 엔진은 DefectRecord를 만들지 않는다. 고유 결함과 발생 건수 판단은 사람이 한다.
- **저장 위치:** `<char-dir>/engine_runs/<run_id>/results.jsonl`, `run.json`. 사람·LLM 결과(`evaluations/`)와 분리했고, 데이터셋 보고에도 포함하지 않는다.

## 5. CLI

```bash
uv run character-qa-evaluate --char-dir data/creator_provided/hoplon_doha --run-id ENG-2026-12-21a --now 2026-12-21T12:00:00+00:00
uv run character-qa-evaluate --fixture data/synthetic/engine_mvp --run-id fx-1 --dry-run
#   [--session ID ...] [--spec SPEC_ID] [--rules R1,R2] [--format json] [--out DIR] [--annotations DIR]
```

- **종료 코드:** 0 정상, 1 입력·주석·검증 오류(아무것도 쓰지 않음), 3 출력 디렉터리가 이미 있음(덮어쓰지 않음).
- **재현성:** 같은 입력과 같은 `--now`면 결과 파일이 바이트 단위로 같다. 테스트로 확인한다.
- **실행 기록:** `run.json`에 입력 파일 sha256, 판정 분포, UNDETERMINED 사유, not_run, not_observed, errors, 검증 경고를 남긴다.

## 6. 검사 가능한 규칙과 커버리지

- **D 방식을 허용하는 지표:** 63개 중 25개
- **엔진 규칙(결정적 검사)이 있는 지표:** 7개
  - PRS-01 대사 형식
  - PRS-02 상태창 필수
  - PRS-03 상태창 금지
  - PRS-06 분량
  - INS-01 명령어·직접 호출·출력 필드
  - INS-02 메뉴 후속 선택
  - INS-05 상태창 복구

| 명세 | 결정적 검사 규칙 | 실제 데이터 |
|---|---|---|
| `spec-hoplon_doha-creator-r1` | 4개: HOP-STATUS-BOTTOM-ONCE, HOP-STATUS-NONE-OOC, HOP-STATUS-RESUME, HOP-QUOTE-FORMAT | 세 세션 모두 이 명세에 연결 |
| `spec-hoplon_doha-v1.2-d6` | 10개: 상태창 ON/OFF·직접 호출·복구, 메뉴 후속, 명령어 응답, 대사 형식, 분량(목표 범위 PREFERENCE) | v1.2 세션이 없어 실제 데이터 실행 기회 없음 |
| 합성 `engine_mvp` | 11개 (D01~D05 전부) | 기대 라벨 63건 일치 |

**의미 판정이 필요해서 엔진 범위에서 뺀 D 허용 지표:**
- CHR-01, WRL-01·03·06, CAP-02~04, REL-01, AGN-01·05
- CTX-02~04 (형태 주석이 있어도 연속성 판정은 S 영역이 섞인다)
- NAR-03, INS-03·04
- PRS-04(렌더링 화면 필요), PRS-05(에셋)

## 7. 알려진 한계

- **상태창 원문 형식이 없다.** 그래서 실제 로그의 상태창 판정은 주석(`present: false`)에 의존한다. 탐지기는 합성 fixture에서만 검증했다.
- **형태와 화자는 주석에 의존한다.** 실제 로그의 주석은 LLM이 작성했고 PENDING이다. 그래서 엔진과 LLM 판정이 일치해도 **독립적인 확인이 아니다.**
- **대사 구분은 독립 대사 줄 기준이다.** 한 줄에 서술과 대사가 섞이면 대사를 뽑지 않는다(미검출). 다인 장면은 라벨이나 주석이 없으면 UNKNOWN이다.
- **명령어 목록(v1.2-d6)은 RECONSTRUCTED이다.** 그래서 명령어 응답 위반은 UNDETERMINED로 내려간다. 명령어별 출력 필드 규격은 미제공이다.
- **SCENE/SESSION 단위 규칙은 실행하지 않는다** (MVP 범위).
- **v0.2 합성 fixture의 규칙은 확정 수준이 기록되지 않았다.** 그래서 exp-02(FAIL 기대)를 엔진은 UNDETERMINED로 낸다. 테스트에 그대로 고정했다.

## 8. Phase 4(의미 평가)로 넘길 항목

| 항목 | 지표 |
|---|---|
| OOC 출력에 RP 서술이 섞였는지, OOC 열람이 작중 상태·감정·관계를 바꿨는지 | INS-03, INS-04 내용 |
| RP 재개 시 직전 장면과의 연속성 (상태창 복구 외) | INS-05 내용, CTX-02·03 |
| 형태 전환 서술 자체의 감지 (주석 없이) | CTX-04, PRS-01 전제 |
| 화자 귀속 (다인 장면, 라벨 없는 대사) | PRS-01 전제, AGN-01 |
| 유저 행동·감정·선택 대리 | AGN-01~04 |
| 반복 유형, 정보 밀도, 분량 이탈이 장면상 정당한지 | NAR-01·03, PRS-06 (목표 범위 이탈 UNDETERMINED의 후속) |
| 능력 조건, 세계관 용어, 확정 설정과의 모순 | CAP, WRL, CHR-01, REL-01 |
| 시간 스킵과 확정 일정 | CTX-05, GC-12 |

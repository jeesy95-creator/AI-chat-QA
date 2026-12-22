# 실제 로그 수집·등록 절차 (Phase 2.2)

창작자가 제공한 실제 로그를 `CREATOR_PROVIDED`로 등록하는 순서이다. 스키마는 바꾸지 않고(v0.3), 기존 필드와 메타데이터 관례만 쓴다. 양식은 [intake.template.json](../../data/creator_provided/_templates/intake.template.json)이다.

**새 로그가 없으면 데이터를 만들지 않는다.** 부족한 실제 데이터를 합성 데이터로 채우지 않는다. 합성 데이터는 `data/synthetic/`에만 두고, 실제 데이터 집계에 섞지 않는다.

## 1. 원본 보존

- `data/creator_provided/<character>/sessions/<session_id>/raw/transcript.txt`에 원문을 그대로 저장한다.
- 오타, 공백, 따옴표 누락도 고치지 않는다.
- 로그가 아닌 지시문이나 창작자 메모는 원문에서 빼되, `provenance.excluded_from_raw`에 그 사실을 적고 메모 원문은 보존한다.
- `raw/provenance.json`에 sha256을 기록한다.
- 이미 보존한 원본, 정규화 세션, 평가·결함 파일은 **덮어쓰지 않는다.**

## 2. 정규화

- `normalized/session.json`(ConversationSession)을 만든다. 턴 경계에서 나누고 바깥 공백만 제거한다.
- 나눈 조각을 다시 이으면 원문 텍스트가 빠짐없이 복원되어야 한다. 테스트로 확인한다.
- 메시지 `metadata.authorship`을 기록한다.
  - CREATOR_OPENING, MODEL_GENERATED, USER_AUTHORED, UNKNOWN 중 하나이다.
  - 작성 주체를 확인할 수 없는 줄(예: `(자동진행: …)`, 잘린 첫 줄)은 `role=UNKNOWN`으로 두고 평가 대상에서 뺀다.
- 응답에 상태창이 있으면 그 부분 원문을 `metadata.status_window_text`에 그대로 넣는다. 분량 측정 때 본문에서 뺀다.

## 3. 적용 명세·프롬프트·모델·플랫폼

| 항목 | 기록 위치 | 확인된 경우 | 확인 안 된 경우 |
|---|---|---|---|
| 적용 프롬프트 | `session.deployed_prompt_id` | `dp-<character>-vX.Y` (창작자가 명시했을 때만) | null + `metadata.prompt_version_creator_statement` |
| 명세 | `session.specification_id` | 해당 버전 명세 (v1.2 → `spec-hoplon_doha-v1.2-d2`) | 가장 가까운 명세에 임시 연결하고 `metadata.specification_pin_basis`에 근거를 적는다 |
| 모델 | `session.model_name` | 창작자가 알려 준 이름 | null |
| 플랫폼 | `session.platform` | 창작자가 알려 준 이름 | null |
| 일시 | `session.created_at` | 시간대가 포함된 일시 | null |
| 테스트 조건 | `session.test_conditions` | 새 채팅 여부, 재생성 여부 등 | 비워 둠 |
| 플랫폼 모드 | `session.test_conditions.platform_mode` | `STORY`(스토리 모드) / `AFFECTION`(호감도 모드). 자동 진행 판정 범위가 모드에 따라 다르다(가이드 §6.7, D-2026-12-21l) | `UNKNOWN` |
| 출력 확인 시점 | `session.test_conditions.text_capture_stage` | 로그 텍스트가 최종 출력이면 `FINAL_OUTPUT`. 스트리밍 중 표시가 달랐다면 메시지 `metadata`에 관측으로 적는다(D-2026-12-21i) | `UNKNOWN` |
| 상태창 초기 상태 | `session.initial_mode_states` | 명세 기본값과 다를 때만 기록 | 발췌이거나 이전 전환을 모르면 `UNKNOWN` |
| 상태창 전환 | `session.mode_events` | `!상태창` / `!상태창OFF` 메시지마다 기록 | — |

- 버전을 모르는 세션에서는, 기대가 버전마다 다른 항목을 UNDETERMINED로 둔다(가이드 §6.2 9항, §6.5).
- HOPLON 이도하에서 버전마다 기대가 다른 항목은 상태창, 분량, 배경 재설명, 대사 형식 지속, 메뉴 처리이다.
- 창작자가 v1.0으로 확인한 세션은 creator-r1(상태창 상시 출력)을 그대로 적용할 수 있다. v1.0 요약은 "정상 RP 매 턴 출력"으로 creator-r1 규칙 1과 같다.

## 4. 확인할 수 없는 정보

null이나 UNKNOWN으로 둔다. `provenance.unconfirmed`에 목록으로 적는다. 페르소나는 원문에 나온 이름만 기록한다.

## 5. 발췌 여부와 누락된 맥락

- `provenance.excerpt`에 `truncated_start`, `truncated_end`, `missing_context`를 기록한다.
- 같은 내용을 세션 `metadata.excerpt`에도 적는다.
- 발췌 이전 맥락이 필요한 판정(약속 성립, 초기 상태창 상태 등)은 UNDETERMINED로 둔다.

## 6. 같은 채팅인지 독립 세션인지

- `provenance.chat_relation.relation`에 기록한다. 값은 `UNKNOWN`, `SAME_CHAT_EXCERPT`, `INDEPENDENT` 중 하나이다.
- 창작자 확인 전에는 UNKNOWN이다.
- 같은 채팅의 발췌는 세션 간 패턴 집계(§6.6)에서 독립 표본으로 세지 않는다.

## 7. 정상 사례와 결함 사례를 모두 보존

- 관측 기회가 있었던 지표는 PASS도 근거(인용, 메시지 ID)와 함께 기록한다. 정상 작동 사례는 검토 문서에 따로 정리한다.
- 관측 기회가 없었던 지표는 결과를 만들지 않는다. 검토 문서의 "관측되지 않은 항목"에 적는다.
- 모든 신규 평가는 `review_status=PENDING`이다. 경험 점수(EXP)는 창작자가 제공하기 전까지 NOT_RUN이다.
- 결함은 고유 결함 1건에 발생 여러 건으로 센다. 한 사건은 주 지표 하나로 세고, 다른 지표는 부 지표로만 연결한다.

## 8. ID와 참조 무결성

| 객체 | ID 규칙 (N = 세션 번호) |
|---|---|
| 세션 | `cp-<character>-NNNN` (기존 최대 번호 + 1) |
| 메시지 | `<session_id>-mNN` |
| 평가 | `cpN-eNNN` |
| 증거 | `cpN-evNNN` |
| 결함 | `DEF-CPN-NNN` |

- 평가 파일은 `evaluations/<session_id>.provisional.jsonl`, 결함 파일은 `defects/<session_id>.provisional.json`이다.
- 등록 후 다음을 실행한다.
  ```bash
  uv run pytest                                  # tests/test_dataset_reporting.py가 전체 데이터셋을 한 묶음으로 검증한다 (ID 충돌, 참조)
  uv run character-qa-report --char-dir data/creator_provided/hoplon_doha --out docs/pilot/dataset_report.md
  ```
- 테스트의 세션 수, 평가 수, 결함 수 기대값(`test_whole_dataset_is_consistent`)은 새 로그를 등록할 때 함께 갱신한다.
- 세션별 검토 문서 `docs/pilot/pilot_review_NNN.md`를 쓰고, `human_review_packet.md`에 로그별 보고(1~9)를 추가한다.

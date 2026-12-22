# 버전 추적 (데이터 스키마 v0.3, Phase 2.1)

평가 결과 하나가 **어떤 기준으로, 어떤 프롬프트에서 나온 출력을** 판정한 것인지 나중에 정확히 되짚을 수 있게 한다. 비교 평가 엔진은 만들지 않았다(결정 D-2026-12-21-5). 이 문서는 비교에 필요한 데이터를 남기는 방법만 다룬다.

## 1. 버전 레이어

| 레이어 | 무엇 | 저장 위치 | 식별자 | 현재 값 |
|---|---|---|---|---|
| 제작 표준 | 공통 창작 기준 | 루트 원문 + `SourceDocument` | `std-master-creation-v1.5` | v1.5 (v1.4는 SUPERSEDED) |
| 세계관 명세 | HOPLON 공식 설정집 | 루트 원문 + `SourceDocument` | `world-hoplon-master-v1.0` | v1.0 (적용 기준 v1.4) |
| 창작자 결정 | 작업 지시에서 명시한 결정 | `data/creator_provided/hoplon_doha/decisions/` | `decision-hoplon_doha` | D-2026-12-21 |
| 실제 적용 프롬프트 | 플랫폼에 실제로 입력한 원문 | `data/creator_provided/<char>/prompts/` + `DeployedPrompt` | `dp-hoplon_doha-v1.0` → `-v1.1` → `-v1.2` | 셋 다 **미수령** (사슬은 창작자 요약표로 확인) |
| 캐릭터 명세 | QA가 판정에 쓰는 구조화된 규칙 | `CharacterSpecification` + `RuleSpecification` | `specification_id` | creator-r1, v1.2-d1, v1.2-d2 (최신) |
| 평가 기준 | 평가 명세 · 지표 레지스트리 · 평가자 가이드 | 원문 + `SourceDocument` | `qa-eval-spec-v0.1`, `qa-metric-registry-v0.1`, `qa-annotation-guideline-0.4` | 레지스트리 v0.1 (`EvaluationResult.taxonomy_version`), 가이드 0.4 (0.3은 SUPERSEDED, archive 보존) (`Evaluator.criteria_version`) |
| 데이터 스키마 | Pydantic 모델 | `DATA_SCHEMA_VERSION` | — | 0.3 (0.2 읽기 가능) |
| 관측 세션 | 실제 대화 | `ConversationSession` | `session_id` | `deployed_prompt_id`, `test_conditions` |

원본 소스 등록부는 `data/sources/source_registry.json`이다. 등록된 원문은 수정하지 않는다. `sha256`이 일치하는지는 테스트로 확인한다. 원문이 바뀌면 같은 ID를 덮어쓰지 않고 새 버전을 등록한 뒤 이전 버전을 `SUPERSEDED`로 바꾼다. 평가자 가이드처럼 작업 중인 초안은 내용을 고칠 때 버전과 해시를 함께 올린다.

## 2. 참조 관계

```
SourceDocument (표준·세계관·결정)
        │ source_ids
CharacterSpecification ──deployed_prompt_id──▶ DeployedPrompt
        │ specification_id                        ▲
RuleSpecification (certainty, mode_requirement)   │ deployed_prompt_id (null = 미확인)
        │                                         │
EvaluationResult ──session_id──▶ ConversationSession (test_conditions, mode_events)
```

- 세션은 **당시 명세**(`specification_id`)와 **실제 적용 프롬프트**(`deployed_prompt_id`)를 따로 가진다. 프롬프트를 모르면 null로 둔다. 버전을 추정하거나 임의로 지정하지 않는다.
- 명세의 `deployed_prompt_id`는 그 명세가 어떤 프롬프트를 기술하는지를 나타낸다. 세션이 다른 프롬프트를 가리키면 `SESSION_PROMPT_DIFFERS_FROM_SPEC` 경고가 난다.
- 평가 결과는 세션과 명세를 거쳐 모든 레이어로 거슬러 올라갈 수 있다. 결과 모델 자체는 바꾸지 않았다.

## 3. 규칙 확정 수준 (G6)

`RuleSpecification.certainty`: CORE / RECONSTRUCTED / PROPOSED / OPEN. 어휘는 HOPLON 설정집 §0.1과 같다.

| 검증 코드 | 수준 | 조건 |
|---|---|---|
| `UNAPPROVED_RULE_AS_VIOLATION_BASIS` | ERROR | FAIL/PARTIAL이 CORE가 아닌 규칙을 근거로 함 |
| `RULE_CERTAINTY_UNRECORDED` | WARNING | FAIL/PARTIAL이 certainty가 없는(v0.2) 규칙을 근거로 함 |

창작자 승인은 수준을 올린 새 명세 버전으로 기록한다. 기존 명세는 그 시점의 기준이므로 고치지 않는다.

## 4. v1.2 프롬프트 수령 절차

1. **보존:** `character-qa-register-prompt`로 받은 파일을 바이트 그대로 복사한다.
   ```bash
   uv run character-qa-register-prompt --id dp-hoplon_doha-v1.2 --character hoplon_doha --version v1.2 \
     --prompt-dir data/creator_provided/hoplon_doha/prompts \
     --component 'setting|CHARACTER_SETTING|캐릭터 설정|<받은 파일>' \
     --component 'opening|OPENING|오프닝|<받은 파일>' ...
   ```
   - 파일은 `prompts/dp-hoplon_doha-v1.2/`에 복사된다. 구성 요소마다 sha256과 `len()`이 기록된다.
   - 덮어쓸 수 있는 것은 `received=false` 자리표시 기록뿐이다. 이미 받은 프롬프트는 덮어쓰지 않는다.
   - 플랫폼과 수령 일시는 확인된 경우에만 넣는다.
2. **새 명세 버전:** 보존한 원문에서 `spec-hoplon_doha-v1.2-r1`을 만든다(수작업, 자동 추출 없음).
   - v1.2-d1의 RECONSTRUCTED 규칙은 원문과 대조한다. 원문에 있으면 CORE로 올리고, 없거나 다르면 원문 기준으로 다시 쓴다.
   - 상태창 형식이 원문에 있으면 결정적 검사(`deterministic`)를 붙인다.
   - v1.2-d1은 지우지 않는다.
3. **대응표 갱신:** `data/sources/mappings/`에 v1.2-r1과 설정집 v1.0의 대응을 추가한다.
4. **세션 연결:** v1.2로 플레이한 새 세션에 `deployed_prompt_id`와 `test_conditions`를 기록한다. 상태창 명령마다 `mode_events`를 기록한다.

## 5. 과거 로그 정책

- `cp-hoplon_doha-0001`은 실제 적용 프롬프트를 확인할 수 없다. 그래서 `deployed_prompt_id`를 null로 두고 `test_conditions`도 비워 둔다.
- 평가 40건과 결함 3건은 당시 명세 `spec-hoplon_doha-creator-r1` 기준으로 유지한다(결정 D-2026-12-21-2). 이 파일들의 해시는 테스트에 고정되어 있다.
- v1.2의 기본 OFF 규칙은 이 세션에 적용하지 않는다. 나중에 이 세션이 v1.2였다는 근거가 나오면 기존 결과를 고치지 않는다. 새 명세를 기준으로 새 결과를 만들고, 바꾼 사유를 검토 문서에 남긴다.

## 6. 지속 모드 (G7)

- **명세:** `persistent_modes`에 `mode_id`, `default_state`, `on_commands`, `off_commands`, `certainty`를 둔다.
- **세션:**
  - `mode_events`(USER COMMAND 메시지에서 일어난 명시적 전환)를 기록한다.
  - `initial_mode_states`(필요할 때만, UNKNOWN 가능)를 둔다.
- **규칙:** `mode_requirement`(`mode_id`, ON/OFF)를 둔다.
- **추적 함수:** `character_qa.tracking.resolve_mode_states`가 메시지마다 상태를 계산한다. 출력을 판정하지는 않는다.
- **검증 코드:**
  - `UNKNOWN_MODE`, `MODE_EVENT_COMMAND_MISMATCH`, `MODE_INACTIVE_VIOLATION`, `MODE_STATE_UNKNOWN`는 ERROR이다.
  - `MISSING_MODE_EVENT`, `MODE_INACTIVE_JUDGED`는 WARNING이다.

## 7. 버전 비교 준비 (G8, 엔진 없음)

비교할 두 세션 묶음이 "한 가지 변경만 다른 동일 조건"인지 확인하려면 아래 데이터가 있어야 한다. 데이터 기록까지만 했다.

- `deployed_prompt_id`: 무엇이 바뀌었나. `DeployedPrompt.supersedes`가 버전 사슬을 만든다.
- `test_conditions`: 새 채팅 여부, 재생성 여부, 누적 문맥 등을 자유 키-값으로 기록한다. 같은 키를 쓰는 관례는 비교 실험 설계 때 정한다.
- `platform`, `model_name`: 모르면 null로 둔다.
- 판정 기준 버전: `taxonomy_version`, `Evaluator.criteria_version`.

`ComparisonRun` 엔티티와 집계는 만들지 않았다. 다음 단계에서 정한다.

## 8. 호환성과 마이그레이션

- **v0.2 → v0.3은 추가만 한다.**
  - 새 필드는 모두 기본값이 있다(빈 목록, null).
  - 새 객체(`SourceDocument`, `SourceRegistry`, `DeployedPrompt`)는 별도 파일이다.
- **읽기:**
  - `load_fixture`는 manifest `schema_version`이 0.2와 0.3인 경우를 모두 읽는다.
  - 0.1은 이전과 같이 명시적 마이그레이션 안내와 함께 거부한다.
- **마이그레이션 불필요:**
  - v0.2 데이터는 변환하지 않는다.
  - certainty가 없는 규칙은 "미기록"으로 읽히고, 위반 근거로 쓰이면 경고가 난다.
  - 합성 fixture(`data/synthetic/`)는 v0.2 그대로 둔다. v0.1 → v0.2 마이그레이션 결과와 일치해야 하기 때문이다.
- **역방향:** v0.2 코드는 v0.3 필드를 거부한다(`extra="forbid"`). 그래서 v0.3 데이터를 이전 코드로 읽을 수 없다.
- **기존 데이터의 변경 (판정 무관 메타데이터만):**
  - creator-r1 규칙 4개에 `certainty: CORE`를 넣었다. 근거는 창작자 규칙 1~4이다.
  - creator-r1 명세에 `source_ids`를 넣었다.

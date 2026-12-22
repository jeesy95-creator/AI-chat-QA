# Character QA

AI 캐릭터챗 품질을 검증하는 플랫폼 독립형 QA 프레임워크입니다. 캐릭터 설정과 대화 로그를 입력으로 받아 평가하고, 결함을 기록하며, 회귀 테스트를 지원하는 것이 목표입니다. 특정 플랫폼의 API나 MCP에 의존하지 않습니다.

**현재 단계: Phase 4 — LLM-as-a-Judge MVP (패키지 0.5.0, 데이터 스키마 v0.3, taxonomy v0.1, 평가자 가이드 0.7)**

의미 평가기 설계·사용법·비용 측정·한계는 [docs/architecture/judge.md](docs/architecture/judge.md)에 있습니다. 실제 API 호출은 `--confirm-real`과 비용 상한을 지정해야 실행됩니다.

엔진 설계와 사용법은 [docs/architecture/engine.md](docs/architecture/engine.md), 실제 로그 실행 예시는 [docs/pilot/engine_run_ENG-2026-12-21a.md](docs/pilot/engine_run_ENG-2026-12-21a.md)에 있습니다. 엔진 결과도 모두 PENDING이며, 합성 테스트 통과는 평가 정확도의 증명이 아닙니다.

Phase 2 종료 보고는 [docs/pilot/phase2_closeout.md](docs/pilot/phase2_closeout.md), Phase 3 엔진 계획은 [docs/architecture/phase3_engine_plan.md](docs/architecture/phase3_engine_plan.md), 동결 절차는 [docs/collection/dataset_freeze.md](docs/collection/dataset_freeze.md)에 있습니다.

실제 로그 3개, 잠정 평가 145건(PENDING, 재검토 RR-001~004 반영 현재 기준), 잠정 결함 고유 10건 / 발생 17건이 있습니다. CONFIRMED(Gold) 0건입니다. 인간 검토용 자료는 [docs/pilot/human_review_packet.md](docs/pilot/human_review_packet.md)이고, 새 로그 등록 절차는 [docs/collection/intake_procedure.md](docs/collection/intake_procedure.md)에 있습니다.

버전 레이어(제작 표준 / 세계관 명세 / 창작자 결정 / 실제 적용 프롬프트 / 캐릭터 명세 / 평가 기준 / 데이터 스키마)와 그 추적 방식은 [docs/architecture/version_tracking.md](docs/architecture/version_tracking.md)에 있습니다.

상위 제작 기준은 `MASTER_CREATION_STANDARD_v1.5.md`입니다. 표준 조항과 지표의 대응은 [docs/standards/creation_standard_v1.5.md](docs/standards/creation_standard_v1.5.md)에 있습니다. 표준 개정은 지표나 스키마를 자동으로 바꾸지 않습니다(표준 §13.1). 단위 테스트 통과는 데이터 무결성을 뜻할 뿐이며, 작품 품질이나 평가 정확도를 증명하지 않습니다.

첫 창작자 제공 세션과 그 **잠정 평가(PENDING, Gold Label 아님)**는 [data/creator_provided/](data/creator_provided/)에 있습니다. 검토 결과는 [docs/pilot/pilot_review_001.md](docs/pilot/pilot_review_001.md), [pilot_review_002.md](docs/pilot/pilot_review_002.md), [pilot_review_003.md](docs/pilot/pilot_review_003.md), 평가 기준 초안은 [docs/annotation/annotation_guideline.md](docs/annotation/annotation_guideline.md)에 있습니다.

구현된 것은 다음과 같습니다. 실제 평가기(규칙 실행 엔진, LLM)는 아직 없습니다.
- 데이터 모델
- 지표 레지스트리 로더
- 단일 객체 검증과 참조 무결성 검증
- 결함 상태 전이
- 결정적 규칙 표현 모델(검증만 하고 실행은 하지 않음)
- JSON Schema
- 명시적 데이터 마이그레이션
- 합성 fixture

## 설치 / 실행

```bash
uv sync                                                # Python 3.12 + pydantic, pytest
uv run pytest                                          # 전체 테스트
uv run character-qa-export-schemas --out docs/schema   # JSON Schema 재생성 (커밋본과 다르면 테스트 실패)
uv run character-qa-migrate --src OLD --dst NEW --config CONFIG.json   # v0.1 → v0.2 (v0.2 → v0.3은 변환 불필요)
uv run character-qa-report --char-dir data/creator_provided/hoplon_doha --out docs/pilot/dataset_report.md  # 커버리지·본문 길이 보고 (판정 없음)
uv run character-qa-evaluate --char-dir data/creator_provided/hoplon_doha --run-id RUN-ID [--dry-run]  # 결정적 검사 실행 (결과 PENDING, 덮어쓰기 안 함)
uv run character-qa-judge --char-dir data/creator_provided/hoplon_doha --run-id RUN-ID --dry-run [--provider anthropic]  # 의미 평가 (mock / 실제 API, 결과 PENDING)
uv run character-qa-experiment freeze-labels EXP_DIR --char-dir CHAR_DIR   # 인간 레이블 확정 스냅샷
uv run character-qa-experiment compare EXP_DIR --judge-run RUN_DIR      # 인간·LLM 비교
uv run character-qa-freeze --freeze-id F-001 --char-dir data/creator_provided/hoplon_doha --groups data/creator_provided/hoplon_doha/dataset/chat_groups.json --out data/freezes/F-001.json  # 데이터셋 동결 (아직 실행 안 함)
uv run character-qa-register-prompt --id ... --character ... --version ... --prompt-dir ... --component 'ID|TYPE|TITLE|PATH'  # 실제 적용 프롬프트 원문 보존
```

```python
from character_qa.registry import load_registry
from character_qa.io import load_fixture
from character_qa.validation import DataBundle, validate_bundle

registry = load_registry()                             # 10 도메인 / 63 지표
fixture = load_fixture("data/synthetic/hoplon_doha")   # schema v0.2 / v0.3
issues = validate_bundle(DataBundle.from_fixture(fixture), registry)

# 결함 상태 전이: 허용되지 않은 전이는 DefectTransitionError
defect = defect.transition("IN_PROGRESS", at)
```

## 구조

```
CHARACTER_QA_*_v0.1.*        원본 기준 문서 (보존, 수정 금지)
MASTER_CREATION_STANDARD_v1.5.md  상위 제작 표준 (v1.4는 이전 판 보존)
configs/metric_registry.json 레지스트리 사본 (로더 기본 경로)
configs/creation_standard/   제작 표준 → 지표 추적표
docs/standards/              제작 표준 반영 기록
docs/specification/          평가 명세 사본
docs/architecture/           data_model.md (모델·설계 결정), open_items.md (미확정·부채·진입 조건)
docs/CHANGELOG.md            스키마 변경 이력, 하위 호환성, 마이그레이션
docs/schema/                 내보낸 JSON Schema (11개)
src/character_qa/
  schemas/                   Pydantic 모델 + Enum + 단일 객체 검증
    expression.py            결정적 규칙 표현 (condition / assertion, 연산자 11개)
    defect.py                결함 + 상태 전이
  registry/                  지표 레지스트리 로더
  validation/                다중 객체 참조 무결성 검증
  migration.py               v0.1 → v0.2 명시적 마이그레이션
  tracking.py                지속 모드(상태창 ON/OFF) 상태 추적
  prompt_registry.py         실제 적용 프롬프트 원문 보존
  reporting.py               데이터셋 로드·커버리지·본문 길이·검토 대기열 보고 (재검토 적용 현재 기준)
  regex_safe.py              google-re2 정규식 (지원하지 않는 패턴은 오류, Python re 대체 없음)
  engine/                    결정적 평가 엔진: semantics(3값 논리) / annotations / state / features / executor / cli
  judge/                     LLM-as-a-Judge: provider(Mock·Anthropic) / prompt / output 검증 / runner / D·S compare / cli
  freeze.py                  데이터셋 동결 매니페스트 (Gold/PENDING 분리, 채팅 그룹 단위 분할)
  io.py                      JSON / JSONL 입출력, fixture 로더
data/synthetic/hoplon_doha/  SYNTHETIC fixture v0.2 (6개 시나리오, 기대 라벨 8건)
data/synthetic/engine_mvp/   SYNTHETIC fixture v0.3: 엔진 D01~D05 (세션 6개, 기대 라벨 63건)
data/creator_provided/       창작자 제공 실제 로그 (raw/normalized 분리, 잠정 평가·결함), 결정 기록, 명세 버전, 프롬프트
data/sources/                원본 소스 등록부(sha256), 설정집↔명세 대응표
docs/pilot/                  파일럿 검토 보고
docs/annotation/             평가자 가이드 초안
docs/architecture/proposals/ 미반영 스키마 개선안
data/migrations/             마이그레이션 설정 파일
tests/data/legacy_v0_1/      v0.1 fixture 보존본 (마이그레이션 테스트 입력)
tests/                       schemas / registry / validation / expression / defect_lifecycle / migration / creator_data(_0002) / creation_standard_map / version_tracking / dataset_reporting / freeze / engine / judge
```

## 핵심 규칙 요약

- **명세 참조:** 명세는 전역 고유 `specification_id`로 참조하고, 규칙 키는 `(rule_id, specification_id)`입니다. `specification_id`가 없는 테스트 케이스는 공통 테스트입니다.
- **평가 단위와 증거 범위:** 평가 단위는 `scope` + `target_range`이고, 증거 범위는 `Evidence.message_ids` / `reference_range`로 따로 기록합니다. scope는 지표 단위와 정확히 일치해야 합니다.
- **경험 평가:** E 결과는 `verdict=null`에 1~5점으로 기록하며, D/S 결과와는 별도 레코드입니다.
- **결정적 평가:** DETERMINISTIC 결과는 `deterministic` 검사를 가진 규칙을 참조해야 합니다.
- **결함 상태:** OPEN → IN_PROGRESS → FIXED → RETEST → CLOSED 순서이고, 재검증 실패 시 IN_PROGRESS로 돌아갑니다. CLOSED에는 실제 재검증 PASS 평가가 필요합니다.
- **추정 원인:** 증거와 분리해 `RootCauseHypothesis`에만 기록합니다. CONFIRMED 상태는 없습니다.
- **규칙 확정 수준:** CORE 규칙만 FAIL/PARTIAL의 근거가 됩니다. RECONSTRUCTED / PROPOSED / OPEN은 창작자 승인 전에는 위반 근거가 아닙니다.
- **버전:** 세션은 당시 명세와 실제 적용 프롬프트를 따로 참조합니다. 모르는 프롬프트 버전은 null로 둡니다. 새 규칙을 과거 평가에 소급하지 않습니다.

자세한 내용은 [docs/architecture/data_model.md](docs/architecture/data_model.md)를 보세요.

## 합성 데이터 주의

`data/synthetic/`의 데이터는 모두 **SYNTHETIC**이며 실제 사용자 로그나 실제 모델 출력이 아닙니다. `expected_outcomes.json`은 평가 결과가 아니라 작성자가 지정한 기대 라벨입니다. 설정 내용도 HOPLON 원본이 아닌 대용물입니다.

| 세션 | 시나리오 | 기대 |
|---|---|---|
| syn-s01 | 정상 RP + 상태창 | PRS-02 PASS |
| syn-s02 | 상태창 누락 | PRS-02 FAIL |
| syn-s03 | `!개인기록` 정상 처리 | INS-01 PASS, INS-03 PASS |
| syn-s04 | `!커뮤니티` 후 RP 재개 실패 | INS-05 FAIL |
| syn-s05 | 네 번째 속성 임의 생성 | CAP-04 FAIL |
| syn-s06 | 유저 행동·감정 대필 | AGN-02 FAIL, AGN-03 FAIL |

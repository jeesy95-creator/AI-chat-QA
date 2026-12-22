# Character QA

AI 캐릭터챗의 품질을 검증하는 플랫폼 독립형 QA 프레임워크입니다.

- 입력: 캐릭터 설정(명세·규칙)과 실제 대화 로그
- 하는 일: 지표별 평가, 결함 기록, 회귀 비교
- 특정 플랫폼의 API나 MCP에 의존하지 않습니다.

평가는 두 가지 방식으로 합니다.
- **결정적 검사(D):** 규칙 엔진이 형식·상태를 확인합니다.
- **의미 평가(S):** LLM Judge가 판정합니다.

두 방식의 결과는 모두 **잠정(PENDING)** 이며, 사람이 확인하기 전에는 정답(Gold)이 아닙니다.

## 현재 상태

**Phase 5.3: 독립 평가 준비 완료, 신규 로그 수령 대기**

| 항목 | 현재 |
|---|---|
| 패키지 / 데이터 스키마 / 지표 taxonomy | 0.5.0 / v0.3 / v0.1 (10 도메인, 63 지표) |
| 평가자 가이드 | `qa-annotation-guideline-0.12.1` ([docs/annotation/annotation_guideline.md](docs/annotation/annotation_guideline.md)). 이전 판은 [archive](docs/annotation/archive/) |
| LLM Judge 프롬프트 | `judge-prompt-0.4` (실제 API 실행은 0.3까지) |
| 실제 로그 | HOPLON 이도하 3세션 (창작자 제공, 같은 채팅 2세션 포함) |
| 잠정 평가 / 결함 | 현재 기준 146건 / 고유 결함 8건(발생 15건). 재검토 RR-001~RR-010 반영. 전체 이력은 결과 205건, 결함 17건으로 파일에 보존 |
| 확정(Gold) 결과 | 0건 |
| 테스트 | 415개 (Mock·단위 테스트. 실제 API 호출 없음) |

**테스트 통과가 증명하는 것과 증명하지 않는 것:**
- 데이터 무결성과 파이프라인 동작을 확인합니다.
- 캐릭터 품질이나 평가 정확도를 증명하지 않습니다.

## 실험 기록

| 실험 | 내용 | 결과 요약 | 보고서 |
|---|---|---|---|
| EXP-01 (Baseline) | cp-0003의 8단위(AGN-02·AGN-04), 창작자 레이블 vs LLM. 가이드 0.10, 프롬프트 0.2 | 일치 3/8. 출력 검증 실패(UNKNOWN_RULE)가 16요청 중 8건 | [exp01_report.md](docs/pilot/exp01_report.md) |
| Phase 5.1 | 가이드 0.11, 창작자 확인 맥락 오버레이, 프롬프트 0.3 | UNKNOWN_RULE 원인 수정(가이드 기준 칸 분리, 검증은 완화하지 않음) | [phase5_1_report.md](docs/pilot/phase5_1_report.md) |
| Phase 5.2 (Regression) | 같은 8단위 재실행 | 일치 4/8, 최초 검증 성공 8/8, 판정 보류 3→1, 단위당 비용 $0.163→$0.110 | [phase5_2_report.md](docs/pilot/phase5_2_report.md) |
| 가이드 0.12 / 0.12.1 | 해석 불확실성 규칙, 판정 상태 구분, HOPLON 작품별 규칙 분리 | 재검토 RR-009·RR-010 | [guideline_0_12_report.md](docs/pilot/guideline_0_12_report.md), [phase5_3_preparation.md](docs/pilot/phase5_3_preparation.md) |
| EXP-02 (예정) | 신규 독립 로그 3세션(멜팅 1, 위프 2), 30단위 | 기준·프롬프트·선정 규칙 동결 완료 | [exp02_plan.md](docs/pilot/exp02_plan.md) |

**EXP-01·Phase 5.2의 한계:**
- 같은 8단위를 기준 개선에 썼으므로 독립 검증이 아닙니다.
- 창작자 1인 대비 일치율이며, 일반적인 모델 정확도가 아닙니다.

## 설치와 실행

```bash
uv sync                      # Python 3.12, pydantic, pytest
uv sync --extra llm          # 실제 LLM Judge를 쓸 때 (anthropic SDK)
uv run pytest                # 전체 테스트
```

| 명령 | 용도 |
|---|---|
| `character-qa-report --char-dir data/creator_provided/hoplon_doha --out docs/pilot/dataset_report.md` | 데이터셋 커버리지·본문 길이 보고 (판정 없음) |
| `character-qa-evaluate --char-dir ... --run-id RUN [--dry-run]` | 결정적 검사. 결과는 PENDING이며 덮어쓰지 않음 |
| `character-qa-judge --char-dir ... --run-id RUN --dry-run [--provider anthropic]` | 의미 평가. 기본은 mock이고 dry-run은 비용 추정만 함 |
| `character-qa-judge ... --provider anthropic --confirm-real --max-requests N --max-cost-usd X [--prior-run DIR]` | 실제 API 평가. 요청 수·비용 상한 적용, `--prior-run`이면 실험 누적 상한 |
| `character-qa-experiment select-units ...` | 사전 확정 규칙(`unit-selection-1`)으로 평가 단위 선정 (구조만 사용, 시드 고정) |
| `character-qa-experiment freeze-labels EXP_DIR --char-dir ...` | 인간 레이블 동결 (Judge 실행 전) |
| `character-qa-experiment compare EXP_DIR --judge-run RUN_DIR` | 인간·LLM 판정 비교 |
| `character-qa-freeze ...` | 데이터셋 동결 매니페스트 (Gold/PENDING 분리, 채팅 그룹 단위 분할) |
| `character-qa-register-prompt ...` | 실제 적용 프롬프트 원문 보존 |
| `character-qa-export-schemas --out docs/schema` | JSON Schema 재생성 (커밋본과 다르면 테스트 실패) |
| `character-qa-migrate ...` | 데이터 마이그레이션 (v0.1 → v0.2) |

모든 명령은 `uv run`으로 실행합니다.

**API 키:**
- `ANTHROPIC_API_KEY` 환경 변수로만 읽습니다. 코드나 로그에 남기지 않습니다.
- 실제 호출에는 `--confirm-real`과 상한 지정이 필요합니다.

## 설계 원칙

- **결과는 잠정이다.** 엔진·LLM·QA가 만든 결과는 모두 PENDING입니다. 합성 데이터의 기대 라벨은 Gold가 아닙니다.
- **덮어쓰지 않는다.**
  - 원본 로그, 정규화 세션, 실행 결과, 동결 스냅샷은 고치지 않습니다.
  - 판정이 바뀌면 재검토 기록(`reviews/RR-NNN.json`)과 새 결과로 대체합니다. 테스트가 파일 해시를 고정합니다.
- **추정하지 않는다.**
  - 확인되지 않은 플랫폼 모드, 작성 주체, 프롬프트 버전은 UNKNOWN으로 둡니다. 판단 근거가 부족하면 UNDETERMINED입니다.
  - 창작자가 확인한 사실은 세션을 고치지 않고 확인 맥락 오버레이(`context/*.context.json`)에 둡니다.
  - 오버레이는 CONFIRMED와 INFERRED를 나누고, Judge에는 CONFIRMED만 보냅니다.
- **오류를 구분한다.** 다음 세 가지는 따로 집계하며, 캐릭터 품질 결함이 아닙니다.
  - API 오류
  - 출력 검증 실패
  - 예산 중단
- **불일치를 모델 오류로 단정하지 않는다.** 인간·LLM 불일치는 기준 모호성, 맥락 부족, 명세 부족, 인간 판정 오류 가능성까지 함께 검토합니다.
- **독립성:**
  - 기준 개선에 쓴 데이터는 독립 테스트로 쓰지 않습니다.
  - 독립 실험 전에 가이드·프롬프트·코드를 해시로 동결합니다(`experiments/EXP-02/criteria_freeze.json`).
  - 인간 레이블은 Judge 실행 전에 동결하고 Judge에 제공하지 않습니다.
- **규칙 확정 수준:** CORE 규칙만 FAIL/PARTIAL의 근거가 됩니다. RECONSTRUCTED / PROPOSED / OPEN 규칙은 위반 근거가 아닙니다.
- **작품별 규칙의 범위:** HOPLON 고유 기준(가이드 §7)은 HOPLON 세션의 프롬프트에만 들어가고, 범용 기준으로 일반화하지 않습니다.

데이터 모델의 세부 규칙(명세 참조, 평가 단위와 증거 범위, 결함 상태 전이, 경험 평가)은 [docs/architecture/data_model.md](docs/architecture/data_model.md)에 있습니다.

## 구조

```
CHARACTER_QA_EVALUATION_SPEC_v0.1.md   평가 명세 원본 (보존)
CHARACTER_QA_METRIC_REGISTRY_v0.1.json 지표 레지스트리 원본 (보존)
MASTER_CREATION_STANDARD_v1.4/1.5.md   상위 제작 표준 (비공개: 저장소에 포함하지 않음, 해시만 등록)
HOPLON_MASTER_SETTING_v1.0.md          HOPLON 설정집 (비공개: 저장소에 포함하지 않음, 해시만 등록)
configs/
  metric_registry.json                 레지스트리 사본 (로더 기본 경로)
  judge/metric_support.json            Judge 지원 지표와 가이드 절 연결 (작품별 절 포함)
  judge/pricing.json                   비용 추정용 단가
src/character_qa/
  schemas/                             Pydantic 모델, Enum, 단일 객체 검증, 결정적 규칙 표현
  registry/                            지표 레지스트리 로더
  validation/                          참조 무결성 검증
  engine/                              결정적 평가 엔진
  judge/                               LLM Judge: prompt / output 검증 / runner / provider(Mock·Anthropic)
                                       / context(확인 맥락) / selection(단위 선정) / experiment / cli
  reporting.py                         데이터셋 로드, 재검토 적용 현재 기준, 보고
  freeze.py                            데이터셋 동결
  prompt_registry.py                   적용 프롬프트 원문 보존
data/
  creator_provided/hoplon_doha/
    sessions/<id>/raw, normalized      원본과 정규화 세션
    evaluations/, defects/, reviews/   잠정 결과·결함, 재검토 기록 RR-001~RR-010
    annotations/, context/             엔진 주석, 창작자 확인 맥락
    decisions/creator_decisions.md     창작자 결정 기록 (추가 전용)
    specification/                     명세 버전 (creator-r1, v1.2-d1~d6)
    experiments/EXP-01/                실험 정의, 인간 레이블(동결), Judge 실행 run1·run2·run3-refined
    experiments/EXP-02/                독립 실험 기준 동결 기록
  synthetic/                           합성 fixture (SYNTHETIC, 실제 로그 아님)
  sources/source_registry.json         원본·가이드·결정 기록 등록부 (sha256)
  _templates/                          로그 등록 양식
docs/
  annotation/                          평가자 가이드와 이전 판
  architecture/                        데이터 모델, 엔진, Judge, 버전 추적, 미결 항목
  collection/                          로그 수집·등록 절차와 양식
  pilot/                               검토·실험 보고서
  CHANGELOG.md                         변경 이력
tests/                                 단위·통합 테스트 (해시 고정, 동결 확인 포함)
```

## 데이터에 대해

- 창작자 원본 문서(HOPLON 설정집, 제작 표준 v1.4·v1.5)는 저장소에 포함하지 않습니다. `data/sources/source_registry.json`에 해시만 등록되어 있고, 원본이 있는 환경에서는 테스트가 해시를 확인합니다.

- `data/creator_provided/`는 창작자가 제공한 **실제 테스트 대화**입니다. 원문 그대로 보존합니다.
- `data/synthetic/`는 모두 **합성 데이터**입니다. 실제 사용자 로그나 모델 출력이 아니며 실제 데이터 집계에 섞지 않습니다.
- 실제 로그 등록 절차는 [docs/collection/intake_procedure.md](docs/collection/intake_procedure.md), Phase 5.3 수집 양식은 [docs/collection/phase5_3_intake_form.md](docs/collection/phase5_3_intake_form.md)에 있습니다.

## 주요 문서

- 평가 명세 사본: [docs/specification/](docs/specification/)
- 평가자 가이드: [docs/annotation/annotation_guideline.md](docs/annotation/annotation_guideline.md)
- 설계:
  - [데이터 모델](docs/architecture/data_model.md)
  - [엔진](docs/architecture/engine.md)
  - [LLM Judge](docs/architecture/judge.md)
  - [버전 추적](docs/architecture/version_tracking.md)
  - [미결 항목](docs/architecture/open_items.md)
- 제작 표준과 지표 대응: [docs/standards/creation_standard_v1.5.md](docs/standards/creation_standard_v1.5.md)
- 데이터셋 보고 (자동 생성): [docs/pilot/dataset_report.md](docs/pilot/dataset_report.md)
- 변경 이력: [docs/CHANGELOG.md](docs/CHANGELOG.md)

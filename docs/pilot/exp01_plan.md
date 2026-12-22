# Experiment 01 — 실제 LLM 평가 파일럿 (준비 완료, 실행 대기)

- 상태: **인간 레이블 확정, 실제 API 실행 대기.**
  - 2026-12-21 창작자가 양식에 직접 판정을 표시했다. QA가 원문 그대로 `human_labels.json`으로 옮기고 `human_labels.snapshot.json`으로 확정했다.
  - 2026-12-21 15:23 UTC 실행 1(`EXP-01-run1`)을 마쳤다. 10요청, $0.80. 5단위 결과, AGN-04 3단위는 요청 상한으로 미실행. 결과와 분석은 `exp01_report.md`를 본다.
  - 2026-12-21 15:33 UTC 실행 2(`EXP-01-run2`)로 AGN-04 3단위를 마쳤다(6요청, $0.50). 8단위 모두 결과가 있다. 일치 3/8. **Experiment 01 실행 완료.**
  - `experiment.json`의 status 필드는 실험 정의 보존을 위해 고치지 않았다.
- 실험 정의: `data/creator_provided/hoplon_doha/experiments/EXP-01/experiment.json`
- 대상: `cp-hoplon_doha-0003` (채팅 그룹 CG-002), 지표 AGN-02(TURN) 5단위 + AGN-04(SCENE) 3단위 = 8단위. 단위 목록은 실험 정의에 있다.
- 단위 선정: 기존 PENDING 판정을 참고해 정상 후보, 위반 후보, 경계 후보를 섞었다. 어느 단위가 어느 분류인지는 `selection_rationale.HIDDEN.json`에만 있으며, **인간 평가를 확정하기 전에는 열람하지 않는다.** 분류는 정답이 아니라 후보이다.

## 1. 인간 평가 (먼저 진행)

1. 창작자가 `human_eval_form.md`를 보고 각 단위를 판정한다. 양식에는 기존 판정이 없다.
   - 들어 있는 것: 지표 정의, 판정 기준(가이드 발췌), 대상·맥락 메시지
   - 판정 선택지: PASS / PARTIAL / FAIL / UNDETERMINED / NOT_APPLICABLE
   - 기록 칸: 심각도, 이유, 증거, 확신도, 사전 노출
2. 답은 `human_labels.template.json`을 복사한 `human_labels.json`에 적거나, 대화창에 단위 ID별로 적는다. 대화창에 적으면 QA가 원문 그대로 옮긴다.
3. 확정: `uv run character-qa-experiment freeze-labels data/creator_provided/hoplon_doha/experiments/EXP-01 --char-dir data/creator_provided/hoplon_doha`
   - 결과는 `human_labels.snapshot.json`이다. 실험 정의, 양식, 세션의 해시가 함께 기록되고, 덮어쓰지 않는다.
   - 이 레이블은 이 파일럿의 비교 기준일 뿐 Gold가 아니다. Gold가 되려면 재검토 기록으로 CONFIRMED가 되어야 한다.
4. **블라인드가 완전하지 않다.** 창작자는 이전 대화에서 이 세션의 일부 판정을 이미 보았다. 그래서 단위마다 "사전 노출"을 기록하고, 비교 결과에서 따로 본다.

## 2. 실제 LLM 평가 (승인 후)

| 조건 | 값 |
|---|---|
| 모델 | `claude-opus-5-5` 고정. 실행 직전 Models API로 가용성을 확인한다(preflight) |
| 가격 (2026-12-21 공식 가격표 확인) | 입력 $4, 출력 $20, 캐시 쓰기 $5, 캐시 읽기 $0.20 (MTok당) |
| fallback | 끔 (`--no-fallbacks`) |
| effort / thinking | `high` / adaptive (모델 기본값) |
| 프롬프트 버전 | `judge-prompt-0.2` (8단위 모두 같음). 판정 기준은 평가자 가이드 0.10(`qa-annotation-guideline-0.10`)이며 인간 평가 양식과 같은 발췌를 쓴다. 가이드 발췌에서 데이터셋 사례 줄을 자동으로 뺀다 |
| Judge 입력에서 제외 | 기존 PENDING 결과, 인간 레이블, 선정 근거 |
| 상한 | 요청 최대 10회(재시도 포함), 비용 상한 $3. 요청마다 최악 비용을 먼저 계산해 넘을 것 같으면 보내지 않는다 |
| 기록 | 요청 원문(system·user·schema), 응답 원문, 토큰, 비용, 지연. API 키는 SDK가 처리하므로 로그에 들어가지 않는다 |
| 개인정보 | 로그에 있는 것은 창작자 테스트 대화와 페르소나 이름뿐이다. 외부 전송은 창작자 허락이 필요하다 |

**비용 추정 (dry-run, 호출 없음):**
- 입력 약 5.6만 토큰 → 약 $0.22 (가이드 0.10 기준으로 다시 계산)
- 출력이 단위당 1~4천 토큰(thinking 포함)이라면 → $0.16~0.64
- 따라서 예상 총액은 **약 $0.4~0.9**이다.
- 최악 상한은 $2.78(8건 모두 출력 16,000토큰)이다. 상한 $3 안이다.
- 캐시: system 프롬프트가 최소 캐시 길이보다 짧을 수 있어 캐시 할인은 기대하지 않는다.

**실행 명령 (승인 후):**
```bash
uv sync --extra llm
export ANTHROPIC_API_KEY=...   # 창작자가 직접 설정. QA 로그에 남기지 않는다
uv run character-qa-judge --char-dir data/creator_provided/hoplon_doha \
  --units data/creator_provided/hoplon_doha/experiments/EXP-01/experiment.json \
  --provider anthropic --model claude-opus-5-5 --no-fallbacks --effort high \
  --max-requests 10 --max-cost-usd 3 --retries 1 --store-prompts --confirm-real \
  --run-id EXP-01-run1 --out data/creator_provided/hoplon_doha/experiments/EXP-01/judge_runs
uv run character-qa-experiment compare data/creator_provided/hoplon_doha/experiments/EXP-01 \
  --judge-run data/creator_provided/hoplon_doha/experiments/EXP-01/judge_runs/EXP-01-run1
```

## 3. 비교 지표 (`comparison.json`, `comparison.md`)

- 인간·LLM 일치 건수
- 인간 PASS·LLM 위반(`false_positive_on_human_pass`): 인간 PASS인데 LLM이 FAIL·PARTIAL
- 인간 위반·LLM PASS(`false_negative_on_human_violation`): 인간 FAIL·PARTIAL인데 LLM이 PASS
- 두 이름은 인간 레이블 기준의 방향 표시일 뿐이다. 불일치를 모델 오류로 단정하지 않는다(§4).
- LLM 판정 보류율
- 유효 인용률: 응답에 나온 모든 인용을 원문과 대조한다(거부된 응답 포함)
- API 실패율, 검증 거부율
- 요청당·수용 평가당 평균 비용, 평균 지연

**표본 8건이므로 비율을 일반화하지 않는다.** 결과 문서에 자동으로 경고를 붙인다.

## 4. 불일치 원인 분석 (실행 후 단위별 기록)

- **불일치를 무조건 모델 오류로 분류하지 않는다(D-2026-12-21p-4).** 단위마다 아래 원인을 모두 검토한 뒤 하나 이상을 고른다.
- **원인 분류:**
  - 평가 기준 모호성
  - 맥락 부족
  - 명세 부족·명세 불일치
  - 프롬프트 문제
  - 모델의 의미 해석 오류
  - 증거 선택 오류
  - 인간 판정 오류 가능성·인간 평가 불확실성
- 근거 없이 "모델 오류"를 고르지 않는다. 판단이 안 서면 원인 미확정으로 둔다.
- **기록 칸:** `rows[].cause_observed`(관측 사실: 원문과 응답에서 확인되는 것)와 `rows[].cause_hypothesis`(추정)를 나눠 적는다.

## 5. 데이터 사용 원칙

- 이 8단위로 Judge 프롬프트를 고치면, 이후 이 단위들(CG-002)을 독립 테스트 데이터로 다시 쓰지 않는다.
- 실행은 이 8단위로 한정한다. 전체 86단위를 한 번에 돌리지 않는다.

## 6. 제한사항 (D-2026-12-21p-3)

- **기준 버전:** Judge와 인간 평가 양식은 모두 가이드 0.10이다.
- **사후 명확화:** 창작자가 인간 레이블을 확정한 뒤 판정 이유를 설명했다(D-2026-12-21n "상황 전환이잖아", D-2026-12-21o·p 시간 스킵). 이 설명은 가이드 0.10에 없는 기준을 명확히 한 것이며, U03·U07 레이블에는 이미 반영되어 있다.
  - 가이드 0.10 §6.8은 "유저가 하지 않은 대답·동의를 만들어 넣는 것은 AGN-04 후보"라고 되어 있다. 그래서 U07(AGN-04)에서 Judge가 위반으로 판정해도, 그것은 0.10 기준을 따른 결과일 수 있다. 이런 불일치는 "평가 기준 모호성"으로 먼저 검토한다.
- **사전 노출:** 창작자는 U01·U02의 기존 판정을 보았다(레이블 표시). 나머지 단위는 사전 노출 칸이 비어 있다(미기입).
- **평가자:** 인간 레이블은 창작자 1인이며, 창작자는 평가 기준을 정한 사람이기도 하다. 평가자 간 일치도는 없다.
- **표본:** 8단위, 한 세션(cp-0003)이다. 비율을 일반화하지 않는다.
- **비독립성:** 단위 선정 범주(`selection_rationale.HIDDEN.json`)는 같은 계열 LLM의 기존 PENDING 판정에서 뽑았다.

## 7. 실험 종료 후 (D-2026-12-21p-5)

1. 비교 결과(`comparison.json`)의 단위별 원인을 §4 기준으로 기록한다.
2. 가이드 0.11을 작성한다. §6.8에 D-2026-12-21n·o·p를 반영한다.
3. 필요하면 같은 8단위를 0.11로 다시 실행해 개선 전후를 비교한다(새 run ID, 기존 run은 덮어쓰지 않음).
   - 이때 이 8단위는 기준 개선에 쓰인 데이터이므로 독립 테스트 결과로 보고하지 않는다(§5).


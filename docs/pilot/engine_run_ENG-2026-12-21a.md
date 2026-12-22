# 엔진 실행 예시 — ENG-2026-12-21a (실제 로그 3개)

- 명령: `uv run character-qa-evaluate --char-dir data/creator_provided/hoplon_doha --run-id ENG-2026-12-21a --now 2026-12-21T12:00:00+00:00`
- 출력: `data/creator_provided/hoplon_doha/engine_runs/ENG-2026-12-21a/` (`results.jsonl` 49건, `run.json`)
- 엔진 0.1.0, 규칙: `spec-hoplon_doha-creator-r1`의 결정적 검사 4개. 세 세션 모두 이 명세에 연결되어 있다.
- 입력 주석: `annotations/cp-hoplon_doha-000{1,2,3}.annotations.json` (LLM 작성, PENDING)
  - 상태창 없음 관측
  - 형태 전환 앵커
  - 독립 대사 줄 = 도하
  - 명세 연결 상태
- 재현성: 같은 입력과 `--now`로 다시 실행하면 결과가 같다. 다른 작업 디렉터리에서 실행해도 같다(테스트로 확인).

## 1. 결과

| 규칙 | PASS | FAIL | UNDETERMINED | NOT_APPLICABLE |
|---|---|---|---|---|
| HOP-STATUS-BOTTOM-ONCE (PRS-02) | 0 | 5 (cp-0001) | 12 (cp-0002 ×5, cp-0003 ×7) | 0 |
| HOP-QUOTE-FORMAT (PRS-01) | 13 | 4 (cp-0003 m07·m09·m11·m13) | 0 | 0 |
| HOP-STATUS-RESUME (INS-05) | 0 | 0 | 0 | 15 (OOC 없음) |
| HOP-STATUS-NONE-OOC (PRS-03) | — | — | — | 단위 없음 (OOC 응답 0개) → not_observed |

- **UNDETERMINED 12건의 사유:** 모두 `PROVISIONAL_SPEC_PIN`이다. cp-0002와 cp-0003은 적용 프롬프트 버전을 모르고 명세가 임시로 연결되어 있다. 상태창 기대가 버전마다 다르기 때문에 위반 근거로 쓰지 않았다.
- **대사 형식 FAIL 4건을 위반으로 쓴 이유:** 명세 연결이 임시이지만, 이 규칙은 주석에서 "버전 무관"으로 지정했다. 근거는 요약표 D-2026-12-21b(v1.0~v1.2 공통)와 D-2026-12-21g-2이다.
- **not_observed:** HOP-STATUS-NONE-OOC와 HOP-STATUS-RESUME는 세 세션 모두 관측 기회가 없었다(OOC 응답 0개).

## 2. 기존 PENDING 판정과 비교

NOT_APPLICABLE이 아닌 엔진 결과 34건은 같은 세션·지표·범위의 현재 PENDING 판정(LLM)과 **전부 일치**한다.

| 비교 | 결과 |
|---|---|
| cp-0001 상태창 5건 | 엔진 FAIL = LLM FAIL (DEF-CP1-001) |
| cp-0002·0003 상태창 12건 | 엔진 UNDETERMINED = LLM UNDETERMINED |
| 대사 형식 17건 | 엔진 PASS 13 / FAIL 4 = LLM 판정 (DEF-CP3-007의 4건 포함. 이후 RR-005로 DEF-CP3-011로 대체, 결과는 같음) |

**이 일치를 해석할 때 주의할 점:**
- 두 쪽 모두 Gold가 아니다(PENDING).
- 엔진 입력 주석(형태 앵커, 상태창 없음, 화자 정책)은 같은 LLM이 작성했다. 그래서 **독립적인 교차 확인이 아니다.** 같은 관측을 결정적 규칙으로 다시 표현했을 때 결과가 같다는 일관성 확인일 뿐이다.
- 정확도를 말하려면 창작자가 확인한 판정(CONFIRMED)과 비교해야 한다.

## 3. 엔진이 판정하지 않은 것 (기존 판정만 있는 항목)

- 유저 자율성, 반복, 감정 전개, 맥락 연속성 같은 의미 판정 전부 → Phase 4
- 분량: creator-r1에 분량 규칙이 없다(v1.0에는 목표가 없음). 분량 특징은 계산하지만 판정 규칙이 없어 결과를 만들지 않았다.

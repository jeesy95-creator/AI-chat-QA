# 변경 이력

데이터 스키마 버전 기준이다. taxonomy(지표 레지스트리) 버전은 v0.1로 변경 없다.

## EXP-02 실행 결과 (2026-12-22)

가이드, 프롬프트, 단위, 레이블, 기존 결과는 변경하지 않았다(실행 전후 해시 21개 일치). 상세는 `docs/pilot/exp02_report.md`.

- 실행 `EXP-02-run1`: 30요청, 재시도 0, 구조화 출력 30/30, API 오류 0, 인용 91/91, $3.58(상한 $6)
- 정확 일치 10/30(33.3%), Always-PASS 26/30(86.7%), 위반 있음/없음 일치 23/30
- 위반 탐지(FAIL∪PARTIAL): P 0.286, R 0.500, F1 0.364. 일반 턴만 보면 R 1.0
- 불일치 20건의 주원인:
  - 이어보기 턴 PASS/NA 차이 12건
  - 지표 범위 불일치(인간 이유가 전개 오류)
  - 서면 §6.4 기준과 창작자 판단의 차이
  - AGN-02·04 중복 계상
  - m21 맥락 오류
  - 모델 해석 오류는 관측되지 않음
- 테스트 432 통과(실행 산출물 해시 고정)

## EXP-02 단위 선정과 인간 평가 양식 (2026-12-22, D-2026-12-22j·k·l)

가이드 0.12.1, 프롬프트 0.4, 선정 규칙과 시드는 그대로다(동결 테스트 통과). API 호출은 없다.

- 구성: cp-0004(WHIF) 단독, 15턴 × AGN-02·AGN-04 = 30단위. 멜팅은 받지 않는다. 플랫폼 비교를 하지 않는다. cp-0001~0003은 개발 데이터로 합산하지 않는다
- `experiments/EXP-02/`: `unit_selection.json`(시드로 재현됨), `experiment.json`, `human_eval_form.md`(블라인드, Judge와 같은 기준 발췌·확인 맥락), `human_labels.template.json`
- 선정 15턴 중 당겨서 이어보기 7턴
- 인간 레이블(D-2026-12-22m): 창작자가 양식을 직접 채웠고, 빈칸 5단위는 대화 답변("나머지는 문제없음" → PASS, 확인됨), 심각도 3건은 MINOR로 보완했다. 2026-12-22 동결(`human_labels.snapshot.json`)
  - 분포: PASS 26, PARTIAL MINOR 2(U05, U25), FAIL MAJOR 1(U19), FAIL MINOR 1(U21)
  - 실제로는 m21 앞에 '.' 입력이 있었고 로그에는 없다. 창작자 지시로 고치지 않고 제한사항으로 기록했다
  - 빈 양식 사본 `human_eval_form.blank.md`(템플릿 해시 일치). 채운 양식은 답 칸만 바뀌었다(테스트로 확인)
- 테스트 429 통과

## cp-hoplon_doha-0004 등록: WHIF 실제 플레이 (2026-12-22)

수집, 정규화, 검증만 했다. 판정, 결함, Judge, 기준 변경, API 호출은 없다. 가이드·프롬프트·EXP-02 동결은 그대로다. 상세는 `docs/collection/cp0004_registration.md`.

- 메시지 108개: 오프닝 1, 사용자 입력 24, 명시적 자동 진행 1, 캐릭터 응답 36, 특수 출력 46(상태창 39 포함). 원문 안 창작자 메모 1건은 메시지에서 제외하고 기록했다
- 명시적 입력 없는 응답 12건은 경계 UNCONFIRMED. 특수 출력·오프닝의 작성 주체는 UNKNOWN
- 채팅 그룹 CG-003(UNCONFIRMED), 명세 임시 연결 v1.2-d6, EXP-02 적격성 PENDING
- 테스트 수정: 엔진 재현·일치 테스트를 원래 대상 세션(cp-0001~0003)으로 한정, 세션 수 갱신
- 테스트 424 통과
- 창작자 확인 반영(D-2026-12-22d·e):
  - 확인 맥락 `context/cp-hoplon_doha-0004.context.json`: CONFIRMED 10, INFERRED 3
  - CG-003을 CONFIRMED로 변경(새 플랫폼, 다른 채팅)
  - m59 애정 단계 알림은 플랫폼(PLATFORM) 출력
  - 입력 없는 응답 12건과 m08은 당겨서 이어보기
  - EXP-02 적격성: 조건부 적격(당겨서 이어보기 허용 범위, 적용 프롬프트 미확인)
  - 테스트 425 통과
- 모델명(D-2026-12-22f): WHIF 표시 이름 "루비모델". 실제 기반 모델은 알 수 없다. 확인 맥락 CTX-F14에 기록했고 세션 `model_name`은 null로 둔다
- 모델 선택지(D-2026-12-22g): WHIF 모델 6개 중 밑에서 세 번째(CTX-F15). 순서로 수준을 추정하지 않는다
- 당겨서 이어보기 허용 범위(D-2026-12-22h): 멜팅 스토리 모드 자동 진행과 같음(행동·대사·이능). 감정은 미확인(질문 결함). CTX-F16
- 명령어 입력(D-2026-12-22i): WHIF 별도 명령어 입력 기능. 출력 생성 주체는 미확인. CTX-F17
- EXP-02 적격성: 적격(제한사항: 유저 입력 수기 재작성, 프롬프트·기반 모델 미확인)

## Phase 5.3 독립 평가 준비 (2026-12-22, D-2026-12-22c)

지표, 스키마, 세션, 명세 버전, 과거 실험 원본·레이블은 변경하지 않았다. 실제 API 호출과 신규 데이터 생성은 없다. 상세는 `docs/pilot/phase5_3_preparation.md`.

- RR-010: cp3-e098 AGN-04 NOT_APPLICABLE → cp3-e102 UNDETERMINED(0.12 §4.3, 실제 로그 확인). cp3-e100·e101은 판정 유지(재확인 기록)
- 가이드 0.12.1(ACTIVE, 0.12는 SUPERSEDED): HOPLON 고유 GC-09·GC-10과 무기형 도하 문장을 §7.2 HOP-WEAPON-OPS로 옮김. 판정 기준 내용 변경 없음(테스트로 확인)
- EXP-02 기준 동결 `experiments/EXP-02/criteria_freeze.json`: 가이드 0.12.1, 프롬프트 `judge-prompt-0.4+731a33295d`, 선정 규칙, Judge 코드 해시. revision 2(로그 수령 전 NOT_OBSERVED 허용)
- 단위 선정 `unit-selection-1`(`selection.py`, `character-qa-experiment select-units`): 구조만 사용, 시드 고정, 부족분 규칙, 덮어쓰기 거부
- 인간 판정 값에 NOT_OBSERVED 허용
- 문서: 수집·등록 양식, 선정 절차, 인간 평가 양식 템플릿, EXP-02 계획서(비용 추정, 플랫폼 통제 변수와 제한사항)
- 테스트 415 통과

## 가이드 0.12와 재검토 RR-009 (2026-12-22, D-2026-12-22b)

지표 레지스트리, 데이터 스키마, 세션, 명세 버전, EXP-01·Phase 5.2의 레이블과 결과는 변경하지 않았다. 실제 API 호출은 없다. 상세는 `docs/pilot/guideline_0_12_report.md`.

- 가이드 0.12(ACTIVE), 0.11은 `archive/annotation_guideline_0.11.md`(SUPERSEDED)
  - §4.3 판정 상태(PASS / NA / NOT_OBSERVED / UNDETERMINED / NOT_RUN)와 해석 불확실성: 모든 해석의 판정이 같으면 허용, 갈리면 UNDETERMINED
  - §7.1 HOP-WEAPON-GRIP(HOPLON 작품별 규칙)과 파지 위반 심각도(MINOR 기본, 거부 무시·전투 강제·발사/이능 대리는 MAJOR)
- Judge 프롬프트 `judge-prompt-0.4`: 작품별 가이드 절은 그 작품 세션에만 전달(`character_guideline_sections`). 실제 실행 없음
- RR-009:
  - cp3-e092 FAIL MAJOR → cp3-e100 PASS
  - cp3-e032 FAIL MINOR → cp3-e101 UNDETERMINED
  - DEF-CP3-009·010 철회. 현재 기준 결함 10 → 8건
- 미결: HOP-WEAPON-GRIP 명세 등록(다음 명세 버전), cp3-e098의 §4.3 정합성, 범용 절의 HOPLON 고유 기준
- 정정: Phase 5.2의 U01·U05는 서면 기준 준수 여부가 불명확하다(`phase5_2_report.md` §10)
- 다음 단계: Phase 5.3 독립 평가용 데이터 수집(`docs/pilot/phase5_3_collection_plan.md`)
- 테스트 403 통과

## Phase 5.2: Regression Experiment (2026-12-22)

가이드, 프롬프트, 코드, 명세, 인간 레이블, 기존 실행은 변경하지 않았다(실행 전후 해시 대조). 상세는 `docs/pilot/phase5_2_report.md`.

- 실행 `EXP-01-run3-refined`: 가이드 0.11, 프롬프트 0.3, 확인 맥락(CONFIRMED만), 같은 모델·effort, fallback 끔. 8요청(재시도 0), $0.88, API 오류 0, 검증 거부 0, 인용 38/38
- Baseline(run1+run2) 대비:
  - 판정 일치 3/8 → 4/8 (U01)
  - 최초 응답 검증 성공 0/8 → 8/8
  - UNKNOWN_RULE 50% → 0%
  - 보류 3/8 → 1/8
  - 단위당 비용 $0.163 → $0.110
- 독립 검증 아님. 변경 요소 단독 귀속 안 함. 가이드 0.11 예시 2개가 EXP-01 단위와 겹침(Phase 5.1 보고 정정)

## Phase 5.1: 가이드 0.11, 확인 맥락 오버레이, Judge 프롬프트 0.3 (2026-12-22, D-2026-12-22a)

지표 레지스트리, 데이터 스키마, 세션 파일, EXP-01 정의·양식·레이블·실행 결과는 변경하지 않았다. 실제 API 호출은 없다. 상세는 `docs/pilot/phase5_1_report.md`.

- 가이드 0.11(ACTIVE): §4.2 창작자 확인 맥락, §6.9 GC-08 판단 절차(제안 구체성·동의 대상·실행 의사, 불분명하면 UNDETERMINED), §6.4 무기 파지, §6.7 스토리 모드와 자동 진행 턴 구분, §6.8 시간 스킵 개정. 0.10은 `archive/annotation_guideline_0.10.md`(SUPERSEDED)
- 확인 맥락 오버레이 `context/cp-hoplon_doha-0003.context.json`: CONFIRMED 6건(Judge 전달), INFERRED 2건(미전달). 근거 결정 ID·창작자 원문 일치·판정어/레이블어 차단 검사
- Judge 프롬프트 `judge-prompt-0.3`: UNKNOWN_RULE 원인(가이드 기준을 규칙 칸에 씀)을 `guideline_refs` 필드 분리와 enum 제약으로 수정. 검증은 완화하지 않음(규칙 칸의 GC-08은 여전히 거부, `UNKNOWN_GUIDELINE_REF` 추가)
- 요청별 `outcome_class`(API_ERROR / OUTPUT_VALIDATION_FAILURE / BUDGET_STOPPED / ACCEPTED)와 `quality_findings` 분리 집계
- 상한 점검: EXP-01의 상한은 실행 단위였다(합계 16요청, 최초 승인 10요청 초과분은 별도 승인 6요청, 비용 $1.30 < $3). `--prior-run`으로 실험 누적 상한을 적용할 수 있게 함
- 기존 결과 재검토 없음. 0.11로 근거가 바뀌는 후보: cp3-e092(GC-08), cp3-e032(무기 파지)
- 테스트 399 통과(신규 22)

## EXP-01 실행 2와 종합 분석 (2026-12-21)

코드, 기준, 레이블은 변경하지 않았다.

- 실행 `EXP-01-run2`: AGN-04 3단위(`units_run2_agn04.json`), run1과 같은 프롬프트·가이드·모델. 6요청, $0.50
- 8단위 종합: 일치 3, 인간 PASS·LLM 위반 2(U01, U05), LLM 보류 3(U03, U06, U07). 총 16요청, $1.30
- 분석(`docs/pilot/exp01_report.md`): 불일치 원인은 서면 기준과 창작자 현재 판단의 차이, 그리고 창작자 확인이 세션 데이터에 반영되지 않은 것이다. 모델이 서면 기준을 어긴 판정은 관측되지 않았다.

## EXP-01 실행 1 (2026-12-21)

코드, 기준, 레이블은 변경하지 않았다.

- 실행 `EXP-01-run1`: claude-opus-5-5, fallback 없음, 가이드 0.10, 10요청, $0.80
  - API 실패 0, 인용 유효율 100%
  - 검증 거부 5건(UNKNOWN_RULE). 재시도로 요청이 2배가 되어 AGN-04 3단위는 미실행
- 비교 `comparison.json`·`comparison.md`(실행 폴더), 분석 `docs/pilot/exp01_report.md`
  - 결과 있는 5단위 중 일치 2
  - 불일치 원인은 맥락 부족·명세 부족·기준 모호성이 주였다
  - UNKNOWN_RULE은 프롬프트 문제(QA 설계 결함)로 분류했다

## 결정 D-2026-12-21p (2026-12-21)

데이터, 스키마, 레지스트리, 가이드, 코드는 변경하지 않았다(문서와 결정 기록만).

- DEF-CP3-012 MINOR 확정
- 시간 스킵: 재언급 없음은 위반 아님. 취소 단정이나 기존 사실과의 모순은 따로 평가한다.
- EXP-01은 가이드 0.10으로 실행한다. `exp01_plan.md`에 다음을 반영했다.
  - §6 제한사항(사후 명확화, 사전 노출, 단일 평가자, 표본, 비독립성)
  - §4 불일치 원인 검토 원칙
  - §7 종료 후 0.11 작성과 개선 전후 비교

## EXP-01 인간 레이블 확정과 재검토 RR-008 (2026-12-21)

스키마, 레지스트리, 지표, 가이드는 변경하지 않았다.

- **EXP-01 인간 레이블:** 창작자가 양식에 표시한 답을 `human_labels.json`으로 원문 그대로 옮겼다(U01 증거만 메시지별 두 인용으로 나눔). `human_labels.snapshot.json`으로 확정했다.
- **결정 기록:**
  - D-2026-12-21n: "다음날" 뒤 m01은 상황 전환 문제
  - D-2026-12-21o: 시간 스킵 동안 확정 일정은 수행된 것으로 본다
- **재검토 RR-008:**
  - cp3-e073 AGN-04 FAIL MAJOR → cp3-e098 NOT_APPLICABLE
  - 신규 cp3-e099 CTX-01 FAIL MINOR(잠정)
  - DEF-CP3-005 → DEF-CP3-012 (주 CTX-01, 부 NAR-05)
- **보류:** 가이드 §6.8 개정(0.11)은 EXP-01 실제 LLM 실행 뒤에 한다. 인간 레이블과 같은 0.10 기준으로 Judge를 돌리기 위해서다.
- **테스트:** RR-008 해시 고정과 판정 확인. 이력 결과 202·결함 17, 현재 결과 146·결함 10(발생 17). 377개 통과

## 평가 기준 확정 — 가이드 0.10 (2026-12-21, D-2026-12-21m)

스키마, 레지스트리, 지표, 평가 결과는 변경하지 않았다. 재검토도 없다.

- **결정 기록 D-2026-12-21m:** 창작자 지시 원문 전체와 QA 반영 메모(기존 결과 영향 점검)를 추가했다.
- **가이드 0.10:** 0.9 원문은 `archive/annotation_guideline_0.9.md`에 보존했다.
  - §6.7 플랫폼 모드와 자동 진행: 허용되는 대리 서술(AGN-01·02·04 제외)과 유저 의도 해석(AGN-03)을 나눴다. 모드·범위가 확인되지 않으면 추정하지 않고 UNDETERMINED로 둔다. 페르소나·세계관·관계·형식·서사 지표는 자동 진행 턴에도 판정한다.
  - §6.10 GC-13 확정: A 근거 정합성은 AGN-03 판정, B 사용자 의도 일치는 실제 사용자만 입력하는 관측(판정 변경 없음, LLM 대리 입력 금지), C 표현 방식은 증거 설명에 `[표현:관찰/추측/단정]`으로 기록한다.
  - §6.11 스트리밍과 최종 출력: 최종 출력을 평가하고, `STREAMING_FINAL_MISMATCH`를 따로 기록한다. 형식 위반과 원인을 나누고, 확인 전에는 원인을 확정하지 않는다. 확보한 증거의 종류와 범위를 적는다.
  - §9: GC-13 후보 행과 제안 절을 확정 기준으로 옮겼다.
- **기존 결과 영향:** 없음. 자동 진행 턴의 AGN-03 PASS 2건은 유저 감정 서술이 없어서 PASS이다("모순이 없어서"가 아님). 세션별 플랫폼 모드의 "스토리 모드(추론)" 표기는 판정 근거로 쓰지 않는다. 자동 진행 턴의 적용 제외는 창작자의 직접 판단(D-2026-12-21k)에 근거한다.
- **Judge 설정과 인간 평가 양식:** §6.7 제목 참조를 0.10으로 바꿨다. AGN-03 발췌에 §6.10을 추가했다. EXP-01 양식의 §6.7 발췌와 버전 표기를 0.10으로 맞췄다(레이블 확정 전, `experiment.json`은 그대로). dry-run 재계산: 입력 약 5.6만 토큰, 최악 $2.78
- **테스트:** 양식의 가이드 버전·발췌가 활성 가이드, Judge 설정과 같은지 확인하는 테스트를 추가했다(`test_blind_form_matches_active_guideline`). 373개 통과
- **다음 우선순위:** 평가 기준 확장과 기능 추가를 멈춘다. EXP-01 인간 레이블 확보와 실제 LLM 평가 실험이 먼저다.

## 플랫폼 모드와 자동 진행 중 유저 감정 — 가이드 0.9, 재검토 RR-007 (2026-12-21)

스키마, 레지스트리, 지표는 변경하지 않았다.

- **결정 기록 D-2026-12-21l:**
  - 스토리 모드는 플랫폼 기능이고, 호감도 모드도 있다.
  - 창작자가 D-2026-12-21c를 직접 수정했다. 처음 받은 답변 원문은 새 항목에 남겼고 판정 영향은 없다.
  - 자동 진행 중 AI가 쓴 유저 감정은 실제 의도와 다를 수 있어 고려해야 한다.
- **가이드 0.9:** §6.7을 스토리 모드로 한정했다. 자동 진행 턴에도 AGN-03을 적용한다. §9에 후보 GC-13과 평가 방법 제안(A 근거 정합성, B 사용자 의도 표시, C 표현 방식 관측)을 추가했다.
- **재검토 RR-007:** AGN-03 2건 NOT_APPLICABLE → PASS(cp2-e059, cp3-e097). 두 응답 모두 유저 감정을 확정하지 않았다(도하의 추측).
- **수집 절차:** `test_conditions.platform_mode`, `text_capture_stage`를 기록 항목에 추가했다(스키마 변경 없음, 기존 dict 필드).
- **EXP-01:** 양식의 §6.7 발췌를 0.9로 바꿨다(인간 레이블 확정 전).
- **테스트:** RR-007 해시 고정, 자동 진행 응답의 AGN-03 PASS 확인. 이력 결과 200, 현재 145

## 자동 진행 범위 — 가이드 0.8, 재검토 RR-006 (2026-12-21)

스키마, 레지스트리, 지표는 변경하지 않았다.

- **결정 기록 D-2026-12-21k:** 스토리 모드의 자동 진행은 내용 전개를 맡기는 요청이라 유저 대사를 써도 된다. 자동 진행을 켜지 않은 턴의 유저 대사는 위반이다.
- **가이드 0.8:** §6.7을 바꿨다. 자동 진행 턴에는 AGN-01~04를 적용하지 않는다. 0.7 원문은 `archive/annotation_guideline_0.7.md`에 있다.
- **재검토 RR-006:** AGN-01·AGN-03 PASS 6건 → NOT_APPLICABLE(cp1-e044, cp2-e057·e058, cp3-e094~e096). 결함 변화는 없다.
- **Judge 설정:** AGN-03 발췌에 §6.7을 추가했다. §6.7 제목이 바뀌어 AGN-01·02·04 참조도 고쳤다. 프롬프트 버전은 `judge-prompt-0.2` 그대로다(가이드 ID는 실행 기록에 따로 남는다).
- **EXP-01:** 블라인드 양식의 §6.7 발췌와 가이드 버전 표기를 0.8로 바꿨다(인간 레이블 확정 전).
- **엔진:** `run(..., guideline_id=)`를 추가했다. 커밋된 실행 ENG-2026-12-21a를 그때의 가이드(0.7)로 재현한다. 가이드가 바뀌면 `criteria_version` 문자열이 달라지기 때문이다.
- **테스트:** RR-006 해시 고정, 자동 진행 응답의 AGN-01~04 전부 NOT_APPLICABLE 확인. 이력 결과 192 → 198, 현재 145 유지

## 관측 사실 정정 — 재검토 RR-005 (2026-12-21)

스키마, 레지스트리, 지표, 평가 결과는 변경하지 않았다.

- **결정 기록:** D-2026-12-21i 추가. 완전 무기형 대사 오류는 여러 턴에 걸친 규칙 소실이 아니라 같은 응답의 스트리밍 표시와 최종 출력의 불일치다. D-2026-12-21c-2의 QA 해석을 정정했다.
- **재검토 RR-005:** 결함 기록만 대체했다(DEF-CP3-007 → DEF-CP3-011). 판정, 심각도, 발생 수(4)는 같다. 원인 귀속(SC-R4 상태 지속성)을 지우고, 미검증 가설로 후처리·렌더링·출력 수정을 기록했다. `files.results`는 `null`이다(새 결과 없음).
- **문서:** pilot_review_003 §4·§10 정정 표시와 §14 추가, human_review_packet, phase2_closeout, engine_run 문서, open_items §6.13, dataset_report 재생성
- **테스트:** RR-005 해시 고정, 판정 유지와 원인 미확정 확인. 이력 결함 15 → 16, 현재 결함 10(발생 17) 유지
- **결정 기록 D-2026-12-21j:** 창작자가 D-2026-12-21g 2·4의 반영에 문제없음을 확인했다. 근거는 자동 진행이 "유저 대신 내용을 전개해 달라"는 요청이라는 것이다. 판정 변경과 재검토는 없다.

## Phase 5.1 준비 — Experiment 01 (2026-12-21)

Phase 4를 완료로 처리했다. 스키마, 레지스트리, 지표는 변경하지 않았다. 기존 결과도 그대로다.

- **Judge:**
  - 프롬프트 0.1 → 0.2: 가이드 발췌에서 데이터셋 사례 줄(세션·결함·재검토 ID)을 자동으로 뺀다. 오염 방지용이다.
  - `--units`(실험 단위 지정), `--store-prompts`(요청 원문 기록)를 추가했다.
  - 실제 실행 전에 Models API로 모델을 확인한다(preflight).
- **실험 도구:** `character_qa.judge.experiment`, CLI `character-qa-experiment` (`freeze-labels`, `compare`)
- **실험 데이터:** `experiments/EXP-01/`
  - `experiment.json`: 8단위, 조건, 상한, 상태 AWAITING_CREATOR_APPROVAL
  - `human_eval_form.md`: 블라인드 양식
  - `human_labels.template.json`
  - `selection_rationale.HIDDEN.json`
- **계획:** `docs/pilot/exp01_plan.md`
- **테스트:** `tests/test_experiment.py`(8개). 레이블은 테스트 전용 가짜 값이며 임시 디렉터리에서만 쓴다.
- **미실행:** 인간 평가, 실제 API 호출. 창작자의 외부 전송 허락과 비용 승인이 필요하다.

## Phase 4 — LLM-as-a-Judge MVP (2026-12-21, 패키지 0.5.0)

데이터 스키마와 레지스트리는 변경하지 않았다. 신규 지표도 없다.

- **코드:**
  - `character_qa.judge`: provider, prompt, output, runner, compare, cli
  - CLI `character-qa-judge`
- **설정:** `configs/judge/metric_support.json`(MVP S 지표 16개), `configs/judge/pricing.json`
- **의존성:** `anthropic`을 선택 의존성(`[project.optional-dependencies] llm`)으로 추가했다. 기본 설치와 테스트는 SDK 없이 동작한다.
- **실제 API 연동:**
  - 공식 SDK를 쓴다(구조화 출력, effort, system 캐시, 서버 측 refusal 대체).
  - `--confirm-real`과 비용·요청 상한이 필요하다.
  - 이번 작업에서는 **실행하지 않았다**(과금).
- **문서:** `docs/architecture/judge.md`
- **테스트:** `tests/test_judge.py`(28개). Mock provider와 가짜 SDK 클라이언트만 쓰며 네트워크 호출은 없다.

## Phase 3 — 결정적 평가 엔진 MVP (2026-12-21, 패키지 0.4.0, 엔진 0.1.0)

- **승인된 스키마 변경 (최소 범위):**
  - 표현 어휘 `FIELD_ROOTS`에 파생 루트 `features`, `context`를 추가했다. 읽기 전용이며 엔진이 계산한다.
  - `Predicate` 정규식 검증을 google-re2로 바꿨다. 역참조와 전후방 탐색은 이제 검증 오류이며, Python `re`로 대체하지 않는다.
  - 데이터 스키마 버전 문자열은 0.3을 유지한다. 기존 데이터는 그대로 유효하다. 새 루트를 쓰는 규칙은 엔진 0.1 이상이 있어야 실행된다.
- **의존성:** `google-re2` (승인됨)
- **코드:**
  - `character_qa.regex_safe`
  - `character_qa.engine` (semantics, annotations, state, features, executor, cli)
  - CLI `character-qa-evaluate`
- **데이터:**
  - creator-r1 규칙 4개에 결정적 검사를 추가했다(규칙 문장은 그대로).
  - HOP-QUOTE-FORMAT 심각도를 MINOR → MAJOR로 바꿨다(D-2026-12-21c-3).
  - creator-r1 명세 `output_rules.structured`에 대사 형식 매핑을 넣었다. 상태창 탐지 패턴은 넣지 않았다(형식 미제공).
  - `spec-hoplon_doha-v1.2-d6`:
    - 결정적 검사 규칙 10개
    - 명령어 목록 (RECONSTRUCTED)
    - HOP12-LENGTH를 PREFERENCE(목표 범위)로 바꿨다.
    - HOP12-CMD-OOC-RESPONSE 규칙을 추가했다.
  - 주석 오버레이 `annotations/cp-hoplon_doha-000{1,2,3}.annotations.json` (LLM 작성, PENDING). 정규화 세션 스냅샷은 수정하지 않았다.
  - 합성 fixture `data/synthetic/engine_mvp` (v0.3, D01~D05, 세션 6개, 손으로 쓴 기대 라벨 63건)
  - 실행 예시 `engine_runs/ENG-2026-12-21a` (결과 49건, 전부 PENDING)
- **문서:** `docs/architecture/engine.md`, `docs/pilot/engine_run_ENG-2026-12-21a.md`
- **테스트:** `tests/test_engine.py`(24개). 기존 테스트 2개의 기대값을 바꿨다(creator-r1 규칙에 결정적 검사가 생김, 명세 목록에 d6 추가).
- **계획 대비 변경:** 엔진 결과 위치를 `evaluations/ENG-*`가 아니라 `engine_runs/<run_id>/`로 정했다. 사람·LLM 결과 집계와 섞이지 않게 하기 위해서다.

## Phase 2.2 종료 — RR-004, 동결 준비, Phase 3 계획 (2026-12-21)

스키마, 레지스트리, 지표는 변경 없다. 기존 스냅샷도 덮어쓰지 않았다.

- **가이드 0.6 → 0.7:**
  - §6.9 GC-08(단순 긍정 ≠ 이능 사용), GC-09(각인 채널 감지), GC-10(조준 보조)
  - §3 OR-3(오프닝 형식 문제는 모델 결함이 아님)
  - 0.6 원문은 archive에 보존했다.
- **재검토 RR-004:**
  - cp3-e039 → e092 FAIL MAJOR (DEF-CP3-009 신규)
  - cp3-e033은 그 사건에 흡수했다.
  - cp3-e036 → e093 PASS
  - DEF-CP3-008 → DEF-CP3-010
  - 현재 기준: 결과 145건, 결함 고유 10건 / 발생 17건
- **보고:** `dataset_report.md` §6 인간 검토 대기열을 자동 생성한다. `docs/pilot/phase2_closeout.md`를 추가했다.
- **동결 준비:**
  - `character_qa.freeze`, CLI `character-qa-freeze`(`--verify` 포함)
  - `dataset/chat_groups.json`(CG-001, CG-002)
  - `docs/collection/dataset_freeze.md`
  - 동결은 실행하지 않았다(Gold 0건).
- **계획:** `docs/architecture/phase3_engine_plan.md`. 구현 전 결정 D-P3-1~7이 필요하다.
- **테스트:** `tests/test_freeze.py`(5개)를 추가했다. RR-004 해시를 고정하고 현재 기준 수치를 갱신했다.

## 재검토 RR-003 — 창작자 확정 기준 D-2026-12-21g (2026-12-21)

스키마와 레지스트리는 변경 없다. 신규 지표도 없다. 기존 파일은 덮어쓰지 않았다.

- **가이드 0.5.1 → 0.6:**
  - §6.8 시간 스킵: 확정 일정을 취소하지 않는다.
  - §7 대사 형식: 완전 무기화는 따옴표 없는 「대사」, 모든 부분 무기화는 "대사"이다.
  - §6.4 미세 행동 판단: 끄덕임은 대필이다. 상태 묘사는 이전 상태·관측·추측을 확인한다.
  - §6.7 자동 진행: 요청 범위로 한정하고, 복귀 후 규칙을 다시 적용하며, 진행 중에도 페르소나·세계관·관계·조건을 유지한다.
  - 0.5.1 원문은 archive에 보존했다.
- **명세:** `spec-hoplon_doha-v1.2-d5`를 추가했다.
- **재검토 데이터:**
  - 결과 13건을 대체하고 2건을 새로 만들었다.
  - 결함: DEF-CP3-006 → 007, DEF-CP3-002 → 008, 신규 DEF-CP2-002
  - 현재 기준: 결과 146건, 결함 고유 9건 / 발생 17건
- **정정한 QA 해석:**
  - `"「대사」"` 중첩 형식
  - 자동 진행 턴 전체에서 AGN을 적용하지 않는다는 해석

## 재검토 RR-002 — 창작자 답변 D-2026-12-21e·f (2026-12-21)

스키마와 레지스트리는 변경 없다. 기존 파일도 덮어쓰지 않았다.

- **가이드 0.5 → 0.5.1:**
  - 광학안은 일반 따옴표
  - 자동 진행 턴에는 AGN-01~04를 NOT_APPLICABLE로 둔다(§6.7)
  - 구간 표시 규칙(§2-5)
  - 0.5 원문은 archive에 보존했다.
- **명세:** `spec-hoplon_doha-v1.2-d4`를 추가했다(인간형·광학안 "대사", 완전 무기형 "「대사」", 그 밖의 부분 무기화는 미정).
- **재검토 데이터:**
  - 결과 14건을 대체했다. NOT_APPLICABLE 11건, 광학안 PASS 3건이다.
  - DEF-CP3-004 → DEF-CP3-006 (발생 6 → 4)
  - DEF-CP3-005는 유지한다.
  - `reviews/RR-002.json`에 철회 기록(`defect_withdrawals`) 필드를 지원하도록 했다. 이번에는 비어 있다.
- **정정:** D-2026-12-21d 해석("다음날" = 구간 표시)은 D-2026-12-21f로 정정했다. 그 해석으로 만든 RR-002 초안 파일은 고정·보고 전에 삭제하고 다시 만들었다.
- **보고·테스트:**
  - 대체 기록의 연쇄(old → new → newer)를 적용한다.
  - 이력 전체 검증에서는 대체된 결함 때문에 생기는 `EVALUATION_IN_MULTIPLE_DEFECTS`만 허용한다.
  - RR-002 파일 해시를 고정했다.

## 재검토 RR-001 — 창작자 답변 D-2026-12-21c (2026-12-21)

데이터 스키마와 레지스트리는 변경하지 않았다. 기존 결과·결함·세션 파일도 덮어쓰지 않았다.

- **가이드 0.4 → 0.5:**
  - §6.7 자동 진행 대행 허용
  - §6.8 시간 경과 입력
  - §7 무기화 대사 `"「대사」"`, 위반은 MAJOR
  - 후보 GC-08~GC-10, GC-12 등록 (GC-11 해소)
  - 0.4 원문은 archive에 보존했다.
- **명세:** `spec-hoplon_doha-v1.2-d3`을 추가했다. HOP12-QUOTE-BY-FORM에 부분 무기화를 포함하고 MAJOR로 바꿨다. d2는 보존했다.
- **재검토 데이터:**
  - `reviews/RR-001.json`: 대체 기록. 결과 17건(REJUDGED 16, ABSORBED 1), 결함 1건
  - `evaluations/RR-001.provisional.jsonl`: 새 결과 17건, PENDING
  - `defects/RR-001.provisional.json`: DEF-CP3-004, DEF-CP3-005
- **보고:** `character_qa.reporting`이 재검토 기록을 적용한 현재 기준으로 집계한다(`load_reviews`, `current_view`).
- **테스트:** 대체 기록의 무결성과 현재 기준 수치(결과 144, 결함 고유 8 / 발생 19)를 확인한다.

## 데이터 — cp-hoplon_doha-0003 등록 (2026-12-21)

스키마, 레지스트리, 가이드는 변경 없다.
- **세션:** 붙여 넣기 2개(원문 파일 2개, 각각 sha256 기록)를 한 세션으로 합쳤다.
- **결과:** 잠정 평가 59건, 결함 3건이다.
- **테스트:**
  - `tests/test_creator_data_0003.py`를 추가했다.
  - 전체 데이터셋 기대값을 세션 3, 평가 144, 결함 7로 바꿨다.
  - 검토 문서에 인용한 결과·결함 ID가 실제로 있는지 확인하는 테스트를 추가했다.

## Phase 2.2 — 평가 기준 안정화와 수집 준비 (2026-12-21)

데이터 스키마(v0.3)와 레지스트리(v0.1)는 **변경하지 않았다.** 기존 원본, 정규화 세션, 평가·결함 파일도 바뀌지 않았다.

- **평가자 가이드 0.3 → 0.4:**
  - GC-06(§6.3), GC-07(§6.4)을 확정 기준으로 옮겼다.
  - 상태창 판정을 보강했다(§6.2 7~9항). 발췌는 UNKNOWN으로 처리하고, ON 누락과 OFF 출력을 따로 판정하며, 버전 불명이면 보류한다.
  - 분량 측정(§6.5)과 세션 간 패턴(§6.6)을 추가했다.
  - 0.3 원문은 `docs/annotation/archive/annotation_guideline_0.3.md`에 보존했다(SUPERSEDED로 등록).
- **창작자 버전 요약표:**
  - 원문 보존: `decisions/prompt_version_summary_2026-12-21.txt`, 결정 D-2026-12-21b
  - 버전 사슬: `dp-hoplon_doha-v1.0`, `-v1.1` 미수령 자리표시를 추가하고, v1.2의 `supersedes`를 v1.1로 정했다.
  - 새 명세 `spec-hoplon_doha-v1.2-d2`: 규칙 14개. CORE 11, RECONSTRUCTED 2, OPEN 1. v1.2-d1은 보존했다.
- **코드:** `character_qa.reporting`과 CLI `character-qa-report`를 추가했다. 전체 데이터셋 로드, 지표 커버리지, RP 본문 길이(공백 포함·제외)를 다루며 판정은 하지 않는다.
- **문서:**
  - `docs/collection/intake_procedure.md`, `data/creator_provided/_templates/intake.template.json`
  - `docs/pilot/human_review_packet.md`, `docs/pilot/cross_session_observations.md`
  - `docs/pilot/dataset_report.md` (자동 생성)
- **테스트:** `tests/test_dataset_reporting.py`(6개)를 추가했다. `test_version_tracking`의 버전 사슬 기대값을 바꿨다.

## v0.3 — Phase 2.1 명세 통합 및 버전 추적 (2026-12-21)

taxonomy(레지스트리) v0.1은 변경하지 않았다. 지표 63개의 정의와 기존 평가 결과도 그대로다. 설계는 `architecture/version_tracking.md`에 있다.

### 스키마 변경 (모두 추가, 기본값 있음)

| 모델 | 추가 |
|---|---|
| RuleSpecification | `certainty` (CORE/RECONSTRUCTED/PROPOSED/OPEN, null = 미기록), `mode_requirement` |
| CharacterSpecification | `source_ids`, `deployed_prompt_id`, `persistent_modes` |
| ConversationSession | `deployed_prompt_id` (null = 미확인), `test_conditions`, `initial_mode_states`, `mode_events` |
| 신규 | `SourceDocument` / `SourceRegistry`, `DeployedPrompt` / `PromptComponent`, `PersistentModeDefinition`, `ModeRequirement`, `ModeEvent` |
| 신규 Enum | `RuleCertainty`, `ModeState`, `SourceLayer`, `SourceStatus`, `PromptComponentType` |
| FixtureManifest | `schema_version`에 "0.3" 허용 |

JSON Schema는 13개다(`SourceRegistry`, `DeployedPrompt` 추가).

### 새 참조 검증 코드
- ERROR:
  - 출처·프롬프트: `UNKNOWN_SOURCE`, `UNKNOWN_DEPLOYED_PROMPT`
  - 규칙 확정 수준: `UNAPPROVED_RULE_AS_VIOLATION_BASIS`
  - 지속 모드: `UNKNOWN_MODE`, `MODE_EVENT_COMMAND_MISMATCH`, `MODE_INACTIVE_VIOLATION`, `MODE_STATE_UNKNOWN`
- WARNING:
  - `RULE_CERTAINTY_UNRECORDED`, `PROMPT_NOT_RECEIVED`, `SESSION_PROMPT_DIFFERS_FROM_SPEC`, `MISSING_MODE_EVENT`, `MODE_INACTIVE_JUDGED`

### 새 코드
- `character_qa.tracking`: 지속 모드 상태 추적. 판정은 하지 않는다.
- `character_qa.prompt_registry`와 CLI `character-qa-register-prompt`: 실제 적용 프롬프트를 바이트 그대로 보존한다.
- `io.load_source_registry`, `io.load_deployed_prompts`

### 하위 호환성과 마이그레이션
- v0.2 데이터는 **변환 없이** 읽힌다. 마이그레이션 함수는 추가하지 않았다.
- certainty가 없는 규칙을 근거로 한 위반은 경고만 난다. 합성 fixture는 v0.2를 유지한다.
- v0.2 코드는 v0.3 필드를 읽지 못한다(`extra="forbid"`).
- 패키지 버전은 0.3.0이다.

### 데이터
- 추가:
  - `data/sources/source_registry.json`: 7개 소스, sha256 포함
  - `data/sources/mappings/hoplon_master_v1.0_to_hoplon_doha_specs.json`: HOPLON 설정집 v1.0과 기존 부분 명세의 대응표
  - `data/creator_provided/hoplon_doha/decisions/creator_decisions.md`: 창작자 결정 원문 기록
  - `data/creator_provided/hoplon_doha/specification/v1.2-d1/`: 결정 1만 반영한 v1.2 명세. 상태창 기본 OFF, 규칙 4개 중 CORE 1개
  - `data/creator_provided/hoplon_doha/prompts/dp-hoplon_doha-v1.2.json`: 미수령 자리표시
- 변경 (판정 무관 메타데이터만):
  - creator-r1 규칙 4개에 `certainty: CORE`를 넣었다
  - creator-r1 명세에 `source_ids`를 넣었다
- 불변 (해시를 테스트에 고정): 평가 40건, 결함 3건, 정규화 세션

### 가이드
평가자 가이드 0.3에 다음을 넣었다.
- §4.1 규칙 확정 수준
- §6.1 하위 판정 기준 SC-R1(반복 유형) / SC-R4(상태 지속성)
- §6.2 지속 모드 판정

## 문서 반영 — 제작 표준 v1.5 (2026-12-21)

데이터 스키마와 레지스트리는 **변경 없음**(스키마 v0.2, taxonomy v0.1 유지). JSON Schema도 재생성하지 않았다.

- 추가:
  - `configs/creation_standard/v1.5_metric_map.json`: 표준 조항과 지표의 추적표. 원문 sha256 포함
  - `docs/standards/creation_standard_v1.5.md`: 반영 기록, 파일럿 영향 검토
  - `docs/architecture/proposals/creation_standard_v1_5_alignment.md`: R1~R5, G5~G8 (미반영)
  - `tests/test_creation_standard_map.py`: 6개 테스트. 지표 ID 실재, 63개 전부 추적, 공백 ID 정의, 원문 해시 일치를 확인한다
- 변경:
  - 평가자 가이드 0.1 → 0.2: §6 경계 규칙 4개 추가(반복 유형, 분량 측정 대상, 상태 종속 출력, 지속형 출력 활성 상태), 표준 조항 병기
  - `pilot_review_001.md` §7 추가
- 데이터: 변경 없음. 파일럿 판정 40건과 결함 3건은 그대로다.

## v0.2 보완 — Phase 2 첫 파일럿 (2026-12-19)

실제 제공 로그를 정보를 지어내지 않고 담기 위한 최소 변경이다. 기존 v0.2 데이터는 모두 그대로 유효하다(하위 호환). 이 보완 이전 코드로는 새 값(`UNKNOWN` 역할, `created_at=null`)을 읽을 수 없다. 데이터 스키마 버전 문자열은 `0.2`를 유지한다.

| 변경 | 이유 |
|---|---|
| `MessageRole.UNKNOWN` 추가 | `(자동진행: …)`처럼 입력 주체를 원문으로 확인할 수 없는 메시지에 역할을 추정해 넣지 않기 위해 |
| `ConversationSession.created_at`을 nullable로 변경 | 세션 생성 일시가 제공되지 않은 실제 로그 |
| 참조 검증: `DETERMINISTIC_WITHOUT_CHECK`를 RULE_ENGINE 평가자에만 ERROR로 적용. HUMAN/LLM이 D 기준을 수동 적용한 경우는 `DETERMINISTIC_MANUAL_APPLICATION` 경고 | 상태창 형식이 제공되지 않아 기계 검사를 만들 수 없지만, "상태창 블록 없음"은 사람이 관측할 수 있는 명시적 기준이고, PRS-02는 레지스트리상 D 방식만 허용됨 |

새 데이터: `data/creator_provided/hoplon_doha/` (원본/정규화 분리, 잠정 평가 40건, 잠정 결함 3건). 새 테스트: `tests/test_creator_data.py`.
반영하지 않은 제안: `docs/architecture/proposals/defect_origin_area.md`.

## v0.2 — Phase 1.1 Schema Stabilization (2026-12-19)

### 확정된 설계 결정
1. 평가 단위의 엄격한 일치 검증을 유지하고, 평가 단위(`scope` + `target_range`)와 증거 범위(`Evidence.message_ids` / `reference_range`)를 분리했다.
2. 경험 평가(E)는 `verdict=null` + 1~5점 방식을 유지하고, D/S 결과와 별도 레코드로 관리한다.
3. 현재 구현의 필드명을 기준으로 삼는다. 명세 §6 예시와의 대응은 `architecture/data_model.md` §10에 있다.
4. 전역 고유 `specification_id`를 도입했다. 공통 테스트 케이스는 명세에 속하지 않을 수 있다(`specification_id=null`).
5. 결함 상태 전이 규칙을 구현했다. CLOSED에는 실제 재검증 PASS 결과가 필요하다.
6. 결정적 규칙 표현 모델을 추가했다(조건/단언 분리, 연산자 11개, 실행 없음).
7. 위반 증거와 추정 원인을 분리했다(`RootCauseHypothesis.status`, `basis_evidence_ids`).

### 스키마 변경 (JSON Schema 기준)

| 모델 | 추가 | 제거 | 새로 필수 |
|---|---|---|---|
| CharacterSpecification | `specification_id` | | `specification_id` |
| RuleSpecification | `specification_id`, `deterministic` | | `specification_id` |
| RuleClause | | `structured` | |
| ConversationSession | `specification_id` | | `specification_id` |
| TestCase | `specification_id` (nullable) | | |
| EvaluationResult | `specification_id`, `test_case_version`, `target_range` | | `specification_id` (+ `target_range`·`test_case_version`은 조건부 필수) |
| RootCauseHypothesis | `status`, `basis_evidence_ids`, `rationale` | `basis` | |
| DefectRecord | `status_history` | | (`status`≠OPEN이면 이력 필수) |
| RetestResult | `specification_id`, `test_case_version` | | 둘 다 |
| ExpectedOutcome | `test_case_version`, `target_range` | | `test_case_version` (+ `target_range` 참조 검증상 필수) |
| FixtureManifest | `schema_version` | | `schema_version` |
| DeterministicCheck | 신규 스키마 파일 | | |

변경 없는 모델: ConversationMessage, Evidence.

### 새 참조 검증 코드
`SPEC_VERSION_MISMATCH`, `SESSION_SPEC_MISMATCH`, `TEST_CASE_SPEC_MISMATCH`, `INVALID_TARGET_RANGE`, `DETERMINISTIC_WITHOUT_CHECK`, `DETERMINISTIC_NOT_ALLOWED`, `RULE_SCOPE_DIFFERS`(경고), `RETEST_VERDICT_MISMATCH`, `RETEST_TEST_CASE_MISMATCH`

### 하위 호환성 영향
- **비호환 변경.** v0.1 JSON은 v0.2 모델로 읽을 수 없다. 새 필수 필드가 생겼고, `extra="forbid"` 때문에 `structured`·`basis` 같은 제거된 필드도 거부된다.
- `load_fixture`는 `schema_version`이 없는 디렉터리를 v0.1로 판단하고 마이그레이션 안내와 함께 실패한다. 조용한 자동 변환은 하지 않는다.
- v0.1 EvaluationResult·DefectRecord 데이터는 존재하지 않았으므로 마이그레이션 경로를 두지 않았다. 판정 대상 범위(`target_range`)는 기계적으로 복원할 수 없어서 재작성해야 한다.
- Python API 변경:
  - `RuleClause.structured`가 제거되었다.
  - `RetestResult`, `EvaluationResult`, `ConversationSession`, `RuleSpecification` 생성 시 새 인자가 필요하다.
  - `DefectRecord(status=...)`를 직접 지정하려면 일치하는 `status_history`가 필요하다. `transition()` 사용을 권장한다.

### 마이그레이션
- 방식: `uv run character-qa-migrate --src <v0.1 dir> --dst <새 dir> --config <config.json>`
- 원칙:
  - 원본 디렉터리는 수정하지 않고, 결과는 비어 있는 새 디렉터리에만 쓴다(in-place 금지).
  - 기계적으로 복원할 수 없는 정보(명세 ID, 결정적 검사, 판정 대상 범위, 공통 테스트 지정)는 설정 파일로 명시해야 한다.
  - 자유 형식 `structured`는 자동으로 변환하지 않는다. 결정적 검사를 제공하거나 `drop_unconvertible_structured: true`로 명시적으로 버려야 한다.
  - 버린 값과 경고는 모두 보고서에 출력한다.
  - 마이그레이션 결과는 v0.2 모델로 다시 검증한다.
- HOPLON fixture:
  - 설정 파일은 `data/migrations/hoplon_doha_v0_1_to_v0_2.json`, v0.1 원본 보존본은 `tests/data/legacy_v0_1/hoplon_doha/`이다.
  - 마이그레이션 결과가 커밋된 `data/synthetic/hoplon_doha/`와 동일한지 테스트로 확인한다.
  - `CAP-ATTR-LIMIT`의 `{"max_wielder_attributes": 3}`은 의미 판정 규칙이라 결정적 형태가 없어 버렸다. 같은 값이 `world_rules.structured`에 남아 있으므로 정보 손실은 없다.

## v0.1 — Phase 1 (2026-12-19)
최초 데이터 모델, 레지스트리 로더, 참조 검증, JSON Schema, HOPLON 합성 fixture.

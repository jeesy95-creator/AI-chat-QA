# 창작자 제공 데이터 (CREATOR_PROVIDED)

창작자가 직접 제공한 실제 테스트 대화입니다. 합성 데이터(`data/synthetic/`)와 섞지 않습니다.

## 구조

```
hoplon_doha/
  decisions/creator_decisions.md 창작자 결정 원문 기록 (추가 전용, CORE의 근거)
  specification/                 창작자 확정 규칙만 담은 부분 명세 (spec-hoplon_doha-creator-r1, cp-0001 평가 당시 명세)
  specification/v1.2-d1/         v1.2 결정 1만 반영한 명세 (상태창 기본 OFF, 원문 미수령)
  specification/v1.2-d2/         창작자 버전 요약표 반영 v1.2 명세 (최신)
  annotations/<session>.annotations.json  엔진 입력용 명시 주석 (상태창 유무, 형태 전환 앵커, 화자 정책, 명세 연결 상태). 원본·정규화 스냅샷은 수정하지 않음. PENDING
  judge_runs/<run_id>/           LLM 의미 평가 실행 결과 (results / requests / run / comparison). 전부 PENDING
  engine_runs/<run_id>/          결정적 엔진 실행 결과 (results.jsonl, run.json). 전부 PENDING, 사람·LLM 결과와 분리
  dataset/chat_groups.json       같은 채팅 그룹 (분할은 그룹 단위, 관계 미확인 그룹은 VALIDATION/TEST 금지)
  reviews/RR-NNN.json            재검토 기록: 어떤 기존 결과·결함을 어떤 새 기록이 대체했는지 (기존 파일은 수정하지 않음)
  specification/v1.2-d3/         무기화 대사 형식·심각도 결정 반영 v1.2 명세 (최신)
  prompts/                       실제 적용 프롬프트 (DeployedPrompt). v1.0 → v1.1 → v1.2 모두 received=false 자리표시
  decisions/prompt_version_summary_2026-12-21.txt  창작자 버전 요약표 원문
  sessions/<session_id>/
    raw/transcript.txt           받은 원문 그대로 (수정 금지)
    raw/provenance.json          수신 경로, 제외한 부분, 미확인 정보, sha256
    normalized/session.json      ConversationSession (원문을 턴 단위로 분할만 함)
  evaluations/<session_id>.provisional.jsonl   잠정 평가 (전부 PENDING)
  defects/defects.provisional.json             잠정 결함 (PENDING 평가에서 도출)
```

## 원칙

- **원본 보존:** `raw/`는 수정하지 않습니다. 정규화는 턴 경계 분할과 바깥 공백 제거만 하며, 원문의 오타와 공백은 그대로 둡니다. `tests/test_creator_data.py`가 다음 두 가지를 확인합니다.
  - 정규화 데이터에서 원문 텍스트가 빠지지 않았는지
  - 원문 해시가 provenance 기록과 같은지
- **잠정 평가:** 모든 평가는 `review_status=PENDING`, 평가자는 LLM입니다. **인간 검증을 거친 Gold Label이 아닙니다.** 결함 기록도 잠정 평가에서 도출한 것입니다.
- **미확인 정보는 비워 둡니다.**
  - 플랫폼, 모델, 세션 생성 일시는 `null`입니다.
  - 페르소나는 원문에 나온 이름만 기록하고 시트 내용은 비워 둡니다.
  - `(자동진행: …)` 줄은 입력 주체를 알 수 없어 `role=UNKNOWN`입니다.
  - 상태창 형식이 제공되지 않아 결정적 검사(`deterministic`)를 붙이지 않았습니다.
- **경험 평가:** EXP-01~07은 창작자가 직접 점수를 제공하기 전까지 `NOT_RUN`입니다.
- **데이터 분할:** VALIDATION/TEST 분할은 아직 정하지 않았습니다(`dataset_split=null`).
- **세션 목록:**
  - `cp-hoplon_doha-0001` (2026-12-19 수신): 검토 문서 `docs/pilot/pilot_review_001.md`
  - `cp-hoplon_doha-0003` (2026-12-21 수신, 붙여 넣기 2개를 한 세션으로 합침, 첫 무기형 관측): 검토 문서 `docs/pilot/pilot_review_003.md`
  - `cp-hoplon_doha-0002` (2026-12-21 수신, 앞부분 잘린 발췌): 검토 문서 `docs/pilot/pilot_review_002.md`. 창작자가 "이전 버전 프롬프트"라고 했지만 버전과 구간이 확인되지 않아 `deployed_prompt_id=null`이다. 상태창 판정은 보류했다.
- **버전:** `cp-hoplon_doha-0001`의 실제 적용 프롬프트는 확인할 수 없어 `deployed_prompt_id=null`입니다. 평가는 당시 명세 creator-r1 기준이며, v1.2 규칙을 소급하지 않습니다. 평가·결함·정규화 세션 파일의 해시는 `tests/test_version_tracking.py`에 고정되어 있습니다.
- **개인정보:** 창작자 본인의 테스트 대화이며 제3자 대화나 개인정보가 없다는 전제로 보관합니다. 창작자의 확인이 필요합니다.

재검토 내용은 `docs/pilot/pilot_review_001.md`, 판정 기준은 `docs/annotation/annotation_guideline.md`에 있습니다.

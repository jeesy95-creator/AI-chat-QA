# 데이터셋 동결 절차 (준비 완료, 아직 동결하지 않음)

데이터셋 동결은 특정 시점의 데이터셋을 해시로 고정한 기록이다. 인간이 확인한 데이터(Gold)와 PENDING 데이터를 나누고, 데이터 분할(DEVELOPMENT / VALIDATION / TEST)을 정한다. 도구는 `character-qa-freeze`(`character_qa.freeze`)이며, 매니페스트 파일 하나를 새로 쓰는 것 말고는 기존 데이터를 건드리지 않는다.

**현재 상태:** CONFIRMED 결과 0건, PENDING 결과 145건. 지금 동결해도 Gold는 비어 있다. 동결은 아래 1~3단계가 끝난 뒤에 한다.

## 1. 인간 검토 → CONFIRMED 기록

- **검토 목록:** `docs/pilot/dataset_report.md` §6(자동 생성)에서 판정을 확인한다.
- **기록 방법:** 확인 결과는 기존 결과를 고치지 않고 **재검토 기록(RR-NNN)으로 새 결과**를 만든다.
  - 확인만 한 경우: 판정 그대로, `review_status=CONFIRMED`, `evaluator.kind=HUMAN`, `evaluator.name`에 검토자를 적는다.
  - 판정을 바꾼 경우: 새 판정, CONFIRMED, HUMAN, 변경 사유를 적는다.
  - 의견이 갈린 경우: `review_status=DISPUTED`로 두고 Gold에서 뺀다.
- **누가 확인했는가:** 창작자의 일반 기준 결정(D-…)은 판정 기준이지 개별 판정의 확인이 아니다. 개별 결과를 직접 확인했을 때만 CONFIRMED로 둔다.
- **Gold 정의:** Gold는 HUMAN 평가자의 CONFIRMED 결과뿐이다. LLM의 PENDING 결과는 Gold로 쓰지 않는다.

## 2. 같은 채팅 그룹 확정

- **그룹 파일:** `data/creator_provided/<character>/dataset/chat_groups.json`
  - 같은 채팅에서 나온 발췌는 한 그룹이다.
  - 관계를 모르는 세션은 `relation_status=UNCONFIRMED`인 별도 그룹이다.
- **현재 그룹:**

  | 그룹 | 세션 | 상태 |
  |---|---|---|
  | CG-001 | cp-0001 | UNCONFIRMED |
  | CG-002 | cp-0002, cp-0003 | CONFIRMED (같은 채팅, 연속) |

- **분할 전 확인:** VALIDATION/TEST에 넣으려면 그 그룹의 관계를 창작자에게 확인해 CONFIRMED로 바꾼다. 도구는 UNCONFIRMED 그룹을 VALIDATION/TEST에 넣으면 거부한다.
- **병합:** 그룹을 합쳐야 하면 새 그룹을 만들고, 기존 그룹에는 `merged_into`를 남긴다.

## 3. 분할 배정 원칙

- **그룹 단위 배정:** 분할은 그룹 단위로만 정한다. 한 채팅의 발췌가 서로 다른 분할에 들어가지 않게 하기 위해서다.
- **TEST 사용 제한:** TEST 그룹은 프롬프트 수정이나 평가 기준 조정에 쓰지 않는다(평가 명세 §8, 제작 표준 v1.5 §1.3). 수정 전후 비교에는 VALIDATION을 쓴다.
- **세션 스냅샷의 `dataset_split`:** null로 둔다. 분할은 동결 매니페스트에만 기록한다. 세션 스냅샷을 덮어쓰지 않기 위해서다.
- **표본 크기:** 현재 독립 그룹은 2개뿐이다(CG-001, CG-002). VALIDATION과 TEST를 나누려면 같은 프롬프트 버전의 독립 그룹이 더 필요하다.

## 4. 동결 실행

```bash
uv run character-qa-freeze --freeze-id F-001 \
  --char-dir data/creator_provided/hoplon_doha \
  --groups data/creator_provided/hoplon_doha/dataset/chat_groups.json \
  --split CG-002=VALIDATION --split CG-001=DEVELOPMENT \
  --out data/freezes/F-001.json
```

**도구가 확인하는 것:**
- 현재 기준(재검토 적용) 데이터의 참조 무결성
- 모든 세션이 정확히 한 그룹에 속하는지
- 분할 이름이 유효한지, UNCONFIRMED 그룹을 보호된 분할에 넣지 않았는지
- 같은 파일이 이미 있으면 덮어쓰지 않는다. 다시 동결하려면 새 `--freeze-id`를 쓴다.

**매니페스트에 들어가는 것:**
- 버전: 데이터 스키마, taxonomy, 평가자 가이드, 적용한 재검토 목록
- 그룹별 분할, 세션별 분할
- `gold` / `pending`: 결과·결함 ID
- `files`: 캐릭터 디렉터리 전체, 소스 등록부, 현재 가이드의 sha256

## 5. 동결 후

- **무결성 확인:** `uv run character-qa-freeze --verify data/freezes/F-001.json`으로 파일이 바뀌지 않았는지 확인한다.
- **이후 변경:** 동결 뒤의 새 로그, 재검토, 가이드 개정은 다음 동결(F-002)에 반영한다. 이전 동결 매니페스트는 지우지 않는다.
- **평가 엔진 검증 (Phase 3):** 동결 기준으로 하고, 결과에 freeze_id를 적는다.

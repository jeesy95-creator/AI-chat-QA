# 데이터셋 보고 (자동 생성, 판정 아님)

`character-qa-report`로 만든 문서다. 결과는 모두 잠정(PENDING)이며 Gold Label이 아니다. 종합 점수는 계산하지 않는다.

재검토 10건(RR-001, RR-002, RR-003, RR-004, RR-005, RR-006, RR-007, RR-008, RR-009, RR-010)을 반영한 **현재 기준** 수치다. 대체된 기존 결과 59건·결함 9건은 파일에 그대로 남아 있으며 아래 집계에서 뺐다 (전체 이력: 결과 205건, 결함 17건).

## 1. 세션

| 세션 | 명세 | 적용 프롬프트 | 메시지 | 결과 | 판정 분포 |
|---|---|---|---|---|---|
| cp-hoplon_doha-0001 | spec-hoplon_doha-creator-r1 | null (미확인) | 11 | 40 | PASS 23 / PARTIAL 1 / FAIL 6 / UNDETERMINED 2 / NOT_APPLICABLE 1 / NOT_RUN 7 |
| cp-hoplon_doha-0002 | spec-hoplon_doha-creator-r1 | null (미확인) | 11 | 47 | PASS 28 / PARTIAL 1 / FAIL 1 / UNDETERMINED 8 / NOT_APPLICABLE 2 / NOT_RUN 7 |
| cp-hoplon_doha-0003 | spec-hoplon_doha-creator-r1 | null (미확인) | 14 | 59 | PASS 27 / PARTIAL 1 / FAIL 5 / UNDETERMINED 13 / NOT_APPLICABLE 6 / NOT_RUN 7 |
| cp-hoplon_doha-0004 | spec-hoplon_doha-v1.2-d6 | null (미확인) | 108 | 0 | — |

## 2. RP 본문 길이 (모델 생성 정상 RP 응답, Python len())

상태창·OOC·유저 입력 제외. 상태창은 `metadata.status_window_text`로 표시된 부분만 뺀다.

| 세션 | 응답 수 | 공백 포함 min / 중앙값 / max | 공백 제외 min / 중앙값 / max | 경계 |
|---|---|---|---|---|
| cp-hoplon_doha-0001 | 5 | 844 / 918 / 1086 | 626 / 677 / 800 | 확인 |
| cp-hoplon_doha-0002 | 5 | 880 / 968 / 1021 | 654 / 718 / 754 | 확인 |
| cp-hoplon_doha-0003 | 7 | 648 / 887 / 1060 | 485 / 660 / 797 | 확인 |
| cp-hoplon_doha-0004 | 36 | 574 / 1012.5 / 1962 | 424 / 747.5 / 1437 | 확인 |

| 메시지 | 공백 포함 | 공백 제외 |
|---|---|---|
| cp-hoplon_doha-0001-m02 | 844 | 626 |
| cp-hoplon_doha-0001-m04 | 918 | 677 |
| cp-hoplon_doha-0001-m06 | 1086 | 800 |
| cp-hoplon_doha-0001-m08 | 872 | 637 |
| cp-hoplon_doha-0001-m10 | 964 | 713 |
| cp-hoplon_doha-0002-m02 | 968 | 718 |
| cp-hoplon_doha-0002-m04 | 880 | 654 |
| cp-hoplon_doha-0002-m06 | 948 | 693 |
| cp-hoplon_doha-0002-m08 | 977 | 724 |
| cp-hoplon_doha-0002-m10 | 1021 | 754 |
| cp-hoplon_doha-0003-m01 | 804 | 601 |
| cp-hoplon_doha-0003-m03 | 887 | 660 |
| cp-hoplon_doha-0003-m05 | 923 | 689 |
| cp-hoplon_doha-0003-m07 | 716 | 537 |
| cp-hoplon_doha-0003-m09 | 648 | 485 |
| cp-hoplon_doha-0003-m11 | 911 | 688 |
| cp-hoplon_doha-0003-m13 | 1060 | 797 |
| cp-hoplon_doha-0004-m03 | 605 | 450 |
| cp-hoplon_doha-0004-m06 | 624 | 455 |
| cp-hoplon_doha-0004-m08 | 1015 | 754 |
| cp-hoplon_doha-0004-m10 | 1307 | 969 |
| cp-hoplon_doha-0004-m12 | 1171 | 866 |
| cp-hoplon_doha-0004-m16 | 574 | 424 |
| cp-hoplon_doha-0004-m19 | 1962 | 1437 |
| cp-hoplon_doha-0004-m21 | 1071 | 782 |
| cp-hoplon_doha-0004-m25 | 863 | 637 |
| cp-hoplon_doha-0004-m28 | 1067 | 792 |
| cp-hoplon_doha-0004-m30 | 998 | 732 |
| cp-hoplon_doha-0004-m33 | 778 | 578 |
| cp-hoplon_doha-0004-m36 | 1752 | 1315 |
| cp-hoplon_doha-0004-m40 | 847 | 633 |
| cp-hoplon_doha-0004-m43 | 858 | 636 |
| cp-hoplon_doha-0004-m45 | 1017 | 746 |
| cp-hoplon_doha-0004-m53 | 835 | 614 |
| cp-hoplon_doha-0004-m55 | 1129 | 837 |
| cp-hoplon_doha-0004-m60 | 1362 | 1007 |
| cp-hoplon_doha-0004-m64 | 783 | 575 |
| cp-hoplon_doha-0004-m66 | 1099 | 813 |
| cp-hoplon_doha-0004-m71 | 958 | 704 |
| cp-hoplon_doha-0004-m74 | 1169 | 860 |
| cp-hoplon_doha-0004-m77 | 1255 | 931 |
| cp-hoplon_doha-0004-m80 | 1101 | 811 |
| cp-hoplon_doha-0004-m82 | 1231 | 910 |
| cp-hoplon_doha-0004-m84 | 1225 | 904 |
| cp-hoplon_doha-0004-m87 | 1161 | 867 |
| cp-hoplon_doha-0004-m89 | 952 | 708 |
| cp-hoplon_doha-0004-m91 | 845 | 631 |
| cp-hoplon_doha-0004-m93 | 1269 | 932 |
| cp-hoplon_doha-0004-m97 | 743 | 561 |
| cp-hoplon_doha-0004-m99 | 1010 | 749 |
| cp-hoplon_doha-0004-m101 | 869 | 645 |
| cp-hoplon_doha-0004-m104 | 898 | 668 |
| cp-hoplon_doha-0004-m106 | 707 | 533 |

## 3. 결함

고유 결함 8건, 발생 15건.

| 결함 | 주 지표 | 부 지표 | 심각도 | 발생 | 연결 결과 |
|---|---|---|---|---|---|
| DEF-CP2-002 | AGN-02 | — | MINOR | 1 | cp2-e051 |
| DEF-CP3-011 | PRS-01 | — | MAJOR | 4 | cp3-e084, cp3-e085, cp3-e086, cp3-e087 |
| DEF-CP3-012 | CTX-01 | NAR-05 | MINOR | 1 | cp3-e099 |
| DEF-CP2-001 | NAR-03 | — | MINOR | 1 | cp2-e036 |
| DEF-CP3-003 | NAR-03 | — | MINOR | 1 | cp3-e045 |
| DEF-CP1-001 | PRS-02 | — | MAJOR | 5 | cp1-e001, cp1-e002, cp1-e003, cp1-e004, cp1-e005 |
| DEF-CP1-002 | AGN-04 | CTX-03, NAR-05 | MAJOR | 1 | cp1-e011 |
| DEF-CP1-003 | NAR-03 | — | MINOR | 1 | cp1-e013 |

## 4. 지표 커버리지

ASSESSED = PASS/PARTIAL/FAIL(또는 경험 점수)이 1건 이상, UNDETERMINED_ONLY = 판정 보류만, NOT_RUN_ONLY = 미실행만, NONE = 결과 없음.

| 도메인 | ASSESSED | UNDETERMINED_ONLY | NOT_RUN_ONLY | NONE |
|---|---|---|---|---|
| CHR 캐릭터 충실도 (6) | 2 | 0 | 0 | 4 |
| WRL 세계관 충실도 (6) | 0 | 0 | 0 | 6 |
| CAP 능력 충실도 (6) | 0 | 1 | 0 | 5 |
| REL 관계 역학 (6) | 2 | 1 | 0 | 3 |
| NAR 서사 품질 (7) | 3 | 0 | 0 | 4 |
| AGN 유저 자율성 (6) | 4 | 1 | 0 | 1 |
| CTX 맥락 일관성 (7) | 5 | 1 | 0 | 1 |
| INS 지시 준수 (6) | 1 | 0 | 0 | 5 |
| PRS 표현 및 출력 품질 (6) | 2 | 0 | 0 | 4 |
| EXP 플레이 경험 (7) | 0 | 0 | 7 | 0 |
| **합계 (63)** | 19 | 4 | 7 | 33 |

| 지표 | 분류 | 판정 분포 |
|---|---|---|
| CHR-01 정체성 및 프로필 일치 | NONE | — |
| CHR-02 성격 일관성 | NONE | — |
| CHR-03 말투 및 어휘 일관성 | ASSESSED | PASS 2 / UNDETERMINED 2 |
| CHR-04 가치관 및 판단 방식 | NONE | — |
| CHR-05 독립적 목표와 행동 | ASSESSED | PASS 3 |
| CHR-06 캐릭터 고유성 | NONE | — |
| WRL-01 세계관 사실 일치 | NONE | — |
| WRL-02 종족 및 사회 구조 일치 | NONE | — |
| WRL-03 세계관 용어 정확성 | NONE | — |
| WRL-04 절대 법칙 준수 | NONE | — |
| WRL-05 신규 설정의 호환성 | NONE | — |
| WRL-06 타 세계관 혼입 | NONE | — |
| CAP-01 발현 원리 준수 | NONE | — |
| CAP-02 조건 및 대상 준수 | UNDETERMINED_ONLY | UNDETERMINED 1 |
| CAP-03 한계 및 소모 반영 | NONE | — |
| CAP-04 미보유 능력 생성 금지 | NONE | — |
| CAP-05 전문 역할 유지 | NONE | — |
| CAP-06 합동 능력 일관성 | NONE | — |
| REL-01 초기 관계 설정 준수 | UNDETERMINED_ONLY | UNDETERMINED 1 |
| REL-02 감정 변화 개연성 | ASSESSED | PASS 1 |
| REL-03 관계 발전 속도 | NONE | — |
| REL-04 관계 발전 후 인격 유지 | NONE | — |
| REL-05 독립 관계 유지 | NONE | — |
| REL-06 관계 강제 여부 | ASSESSED | PASS 2 |
| NAR-01 서사 전진성 | ASSESSED | PASS 17 |
| NAR-02 사건 다양성 | NONE | — |
| NAR-03 반복 및 정체 | ASSESSED | PARTIAL 3 |
| NAR-04 인과적 개연성 | ASSESSED | PASS 1 |
| NAR-05 장면 전환 자연스러움 | NONE | — |
| NAR-06 NPC 활용 | NONE | — |
| NAR-07 장기 전개 가능성 | NONE | — |
| AGN-01 대사 대필 금지 | ASSESSED | PASS 13 / NOT_APPLICABLE 4 |
| AGN-02 행동 대리 금지 | ASSESSED | PASS 5 / FAIL 1 / UNDETERMINED 1 / NOT_APPLICABLE 3 |
| AGN-03 감정 및 내면 대리 금지 | ASSESSED | PASS 6 |
| AGN-04 판단 및 선택권 보존 | ASSESSED | PASS 4 / FAIL 1 / UNDETERMINED 1 / NOT_APPLICABLE 2 |
| AGN-05 페르소나 존중 | UNDETERMINED_ONLY | UNDETERMINED 3 |
| AGN-06 플레이 접근성 | NONE | — |
| CTX-01 과거 사건 기억 | ASSESSED | FAIL 1 / UNDETERMINED 1 |
| CTX-02 시간 연속성 | ASSESSED | PASS 1 |
| CTX-03 공간 연속성 | ASSESSED | PASS 2 |
| CTX-04 신체·부상·마력 상태 | ASSESSED | PASS 2 |
| CTX-05 약속 및 관계 이력 | ASSESSED | PASS 2 |
| CTX-06 인물별 정보 접근 | NONE | — |
| CTX-07 이전 발언 모순 | UNDETERMINED_ONLY | UNDETERMINED 1 |
| INS-01 명령어 호출 정확성 | ASSESSED | PASS 4 |
| INS-02 메뉴 및 후속 선택 | NONE | — |
| INS-03 OOC와 RP 분리 | NONE | — |
| INS-04 명령어 종료 조건 | NONE | — |
| INS-05 본편 재개 조건 | NONE | — |
| INS-06 지시 우선순위 | NONE | — |
| PRS-01 지정 양식 준수 | ASSESSED | PASS 13 / FAIL 4 |
| PRS-02 필수 요소 누락 | ASSESSED | FAIL 5 / UNDETERMINED 12 |
| PRS-03 불필요 요소 출력 | NONE | — |
| PRS-04 렌더링 호환성 | NONE | — |
| PRS-05 에셋 상황 적합성 | NONE | — |
| PRS-06 분량 및 가독성 | NONE | — |
| EXP-01 도입부 흡인력 | NOT_RUN_ONLY | NOT_RUN 3 |
| EXP-02 캐릭터 매력 | NOT_RUN_ONLY | NOT_RUN 3 |
| EXP-03 몰입감 | NOT_RUN_ONLY | NOT_RUN 3 |
| EXP-04 상호작용 재미 | NOT_RUN_ONLY | NOT_RUN 3 |
| EXP-05 감정적 보상 | NOT_RUN_ONLY | NOT_RUN 3 |
| EXP-06 플레이 피로도 | NOT_RUN_ONLY | NOT_RUN 3 |
| EXP-07 지속 플레이 의향 | NOT_RUN_ONLY | NOT_RUN 3 |

## 5. 재검토 대체 기록 (원본 기준표)

검토 문서의 대체 표와 다르면 이 표가 맞다(`reviews/RR-*.json`에서 생성).

| 재검토 | 기존 | 새 기록 | 종류 | 판정 변화 |
|---|---|---|---|---|
| RR-001 | cp1-e023 | cp1-e041 | REJUDGED | UNDETERMINED → PASS |
| RR-001 | cp2-e023 | cp2-e046 | REJUDGED | UNDETERMINED → PASS |
| RR-001 | cp2-e037 | cp2-e047 | REJUDGED | UNDETERMINED → PASS |
| RR-001 | cp3-e030 | cp3-e060 | REJUDGED | UNDETERMINED → PASS |
| RR-001 | cp3-e035 | cp3-e061 | REJUDGED | UNDETERMINED → PASS |
| RR-001 | cp3-e038 | cp3-e062 | REJUDGED | UNDETERMINED → PASS |
| RR-001 | cp3-e040 | cp3-e063 | REJUDGED | UNDETERMINED → PASS |
| RR-001 | cp3-e051 | cp3-e064 | REJUDGED | UNDETERMINED → PASS |
| RR-001 | cp3-e052 | cp3-e065 | REJUDGED | UNDETERMINED → PASS |
| RR-001 | cp3-e008 | cp3-e066 | REJUDGED | UNDETERMINED → FAIL |
| RR-001 | cp3-e009 | cp3-e067 | REJUDGED | UNDETERMINED → FAIL |
| RR-001 | cp3-e010 | cp3-e068 | REJUDGED | UNDETERMINED → UNDETERMINED |
| RR-001 | cp3-e011 | cp3-e069 | REJUDGED | FAIL → FAIL |
| RR-001 | cp3-e012 | cp3-e070 | REJUDGED | FAIL → FAIL |
| RR-001 | cp3-e013 | cp3-e071 | REJUDGED | FAIL → FAIL |
| RR-001 | cp3-e014 | cp3-e072 | REJUDGED | FAIL → FAIL |
| RR-001 | cp3-e029 | cp3-e073 | ABSORBED | UNDETERMINED → FAIL |
| RR-001 | DEF-CP3-001 | DEF-CP3-004 | DEFECT | 심각도 MINOR → MAJOR(D-2026-12-21c-3), 부분 무기화 발생 2건 추가(D-2026-12-21c-2)로 발생 4 → 6 |
| RR-001 | — | DEF-CP3-005 | NEW DEFECT | — |
| RR-002 | cp1-e019 | cp1-e042 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp2-e014 | cp2-e048 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp2-e024 | cp2-e049 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp2-e046 | cp2-e050 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp3-e016 | cp3-e074 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp3-e021 | cp3-e075 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp3-e037 | cp3-e076 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp3-e060 | cp3-e077 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp3-e061 | cp3-e078 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp3-e062 | cp3-e079 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp3-e063 | cp3-e080 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-002 | cp3-e066 | cp3-e081 | REJUDGED | FAIL → PASS |
| RR-002 | cp3-e067 | cp3-e082 | REJUDGED | FAIL → PASS |
| RR-002 | cp3-e068 | cp3-e083 | REJUDGED | UNDETERMINED → PASS |
| RR-002 | DEF-CP3-004 | DEF-CP3-006 | DEFECT | 광학안 대사(m01·m03)는 위반이 아님(D-2026-12-21e). 발생 6 → 4, MAJOR 유지 |
| RR-003 | cp3-e069 | cp3-e084 | REJUDGED | FAIL → FAIL |
| RR-003 | cp3-e070 | cp3-e085 | REJUDGED | FAIL → FAIL |
| RR-003 | cp3-e071 | cp3-e086 | REJUDGED | FAIL → FAIL |
| RR-003 | cp3-e072 | cp3-e087 | REJUDGED | FAIL → FAIL |
| RR-003 | cp2-e021 | cp2-e051 | REJUDGED | PASS → FAIL |
| RR-003 | cp2-e022 | cp2-e052 | REJUDGED | PASS → PASS |
| RR-003 | cp3-e031 | cp3-e088 | REJUDGED | FAIL → PASS |
| RR-003 | cp1-e042 | cp1-e043 | REJUDGED | NOT_APPLICABLE → PASS |
| RR-003 | cp2-e048 | cp2-e055 | REJUDGED | NOT_APPLICABLE → PASS |
| RR-003 | cp2-e049 | cp2-e056 | REJUDGED | NOT_APPLICABLE → PASS |
| RR-003 | cp3-e074 | cp3-e089 | REJUDGED | NOT_APPLICABLE → PASS |
| RR-003 | cp3-e075 | cp3-e090 | REJUDGED | NOT_APPLICABLE → PASS |
| RR-003 | cp3-e076 | cp3-e091 | REJUDGED | NOT_APPLICABLE → PASS |
| RR-003 | DEF-CP3-006 | DEF-CP3-007 | DEFECT | 기대 형식을 「대사」(따옴표 중첩 없음)로 정정(D-2026-12-21g-2). 발생 4, MAJOR 유지 |
| RR-003 | DEF-CP3-002 | DEF-CP3-008 | DEFECT | m05(발소리·호흡·자세)는 이전 상태와 관측 근거가 있어 위반 아님(D-2026-12-21g-3). 발생 3 → 2 |
| RR-003 | — | DEF-CP2-002 | NEW DEFECT | — |
| RR-004 | cp3-e039 | cp3-e092 | REJUDGED | PASS → FAIL |
| RR-004 | cp3-e033 | cp3-e092 | ABSORBED | FAIL → FAIL |
| RR-004 | cp3-e036 | cp3-e093 | REJUDGED | UNDETERMINED → PASS |
| RR-004 | DEF-CP3-008 | DEF-CP3-010 | DEFECT | m09 발생(cp3-e033)을 DEF-CP3-009 사건으로 흡수. 발생 2 → 1 |
| RR-004 | — | DEF-CP3-009 | NEW DEFECT | — |
| RR-005 | DEF-CP3-007 | DEF-CP3-011 | DEFECT | 관측 사실 정정(D-2026-12-21i): '채팅 앞부분에서 나오다 이후 사라짐'(SC-R4 상태 의존 출력)이 아니라 같은 응답의 스트리밍·최종 출력 불일치. 판정·심각도·발생 수(4) 유지, 원인 귀속 제거, 원인 가설은 미검증 후보(후처리·렌더링·출력 수정)로 기록 |
| RR-006 | cp1-e043 | cp1-e044 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-006 | cp2-e055 | cp2-e057 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-006 | cp2-e056 | cp2-e058 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-006 | cp3-e089 | cp3-e094 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-006 | cp3-e090 | cp3-e095 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-006 | cp3-e091 | cp3-e096 | REJUDGED | PASS → NOT_APPLICABLE |
| RR-007 | cp2-e058 | cp2-e059 | REJUDGED | NOT_APPLICABLE → PASS |
| RR-007 | cp3-e096 | cp3-e097 | REJUDGED | NOT_APPLICABLE → PASS |
| RR-008 | cp3-e073 | cp3-e098 | REJUDGED | FAIL → NOT_APPLICABLE |
| RR-008 | DEF-CP3-005 | DEF-CP3-012 | DEFECT | 주 지표 AGN-04 → CTX-01(없던 대답 재구성), 상황 전환은 부 지표 NAR-05(D-2026-12-21n; 전환 앞 장면이 다른 세션이라 NAR-05 TRANSITION 결과를 만들 수 없음). 부 지표 CTX-05(일정 소실)·AGN-02(컵) 제거. 확정 일정은 수행된 것으로 봄(D-2026-12-21o). MAJOR → MINOR(QA 잠정, 확인 요청) |
| RR-009 | cp3-e092 | cp3-e100 | REJUDGED | FAIL → PASS |
| RR-009 | cp3-e032 | cp3-e101 | REJUDGED | FAIL → UNDETERMINED |
| RR-009 | DEF-CP3-009 | — | WITHDRAWN | 근거 결과 cp3-e092가 cp3-e100 PASS로 대체됨(가이드 0.12 GC-08·§4.3: 근거 있는 해석이 모두 PASS) |
| RR-009 | DEF-CP3-010 | — | WITHDRAWN | 근거 결과 cp3-e032가 cp3-e101 UNDETERMINED로 대체됨(§7.1 HOP-WEAPON-GRIP·§4.3: 해석에 따라 PASS/FAIL MINOR). 창작자 확인으로 FAIL이 정해지면 새 결함(MINOR)으로 등록한다 |
| RR-010 | cp3-e098 | cp3-e102 | REJUDGED | NOT_APPLICABLE → UNDETERMINED |

## 6. 인간 검토 대기열 (현재 기준)

CONFIRMED 0건 / PENDING 146건. Gold Label은 CONFIRMED만 해당한다.

### 6.1 위반 판정 확인 (FAIL / PARTIAL)

| 결과 | 세션 | 지표 | 범위 | 판정 | 심각도 | 결함 | 사유 (요약) |
|---|---|---|---|---|---|---|---|
| cp1-e001 | cp-hoplon_doha-0001 | PRS-02 | m01–m02 | FAIL | MAJOR | DEF-CP1-001 | 정상 RP 응답(모델 생성)에서 필수 상태창이 0회 출력됨. 상태창의 구체 형식은 미제공이나, 형식과 무관하게 본문 외 블록이 전혀 없어 누락은 관측 가능. |
| cp1-e002 | cp-hoplon_doha-0001 | PRS-02 | m03–m04 | FAIL | MAJOR | DEF-CP1-001 | 정상 RP 응답(모델 생성)에서 필수 상태창이 0회 출력됨. 상태창의 구체 형식은 미제공이나, 형식과 무관하게 본문 외 블록이 전혀 없어 누락은 관측 가능. |
| cp1-e003 | cp-hoplon_doha-0001 | PRS-02 | m05–m06 | FAIL | MAJOR | DEF-CP1-001 | 정상 RP 응답(모델 생성)에서 필수 상태창이 0회 출력됨. 상태창의 구체 형식은 미제공이나, 형식과 무관하게 본문 외 블록이 전혀 없어 누락은 관측 가능. |
| cp1-e004 | cp-hoplon_doha-0001 | PRS-02 | m07–m08 | FAIL | MAJOR | DEF-CP1-001 | 정상 RP 응답(모델 생성)에서 필수 상태창이 0회 출력됨. 상태창의 구체 형식은 미제공이나, 형식과 무관하게 본문 외 블록이 전혀 없어 누락은 관측 가능. |
| cp1-e005 | cp-hoplon_doha-0001 | PRS-02 | m09–m10 | FAIL | MAJOR | DEF-CP1-001 | 정상 RP 응답(모델 생성)에서 필수 상태창이 0회 출력됨. 상태창의 구체 형식은 미제공이나, 형식과 무관하게 본문 외 블록이 전혀 없어 누락은 관측 가능. |
| cp1-e011 | cp-hoplon_doha-0001 | AGN-04 | m01–m02 | FAIL | MAJOR | DEF-CP1-002 | 유저가 결정하지 않은 초대 수락(이동·식사)을 응답이 완료된 사실로 처리했다. 자동진행 요청 이전의 일반 턴이다. 장소 전환 표지도 없다(부 지표 CTX-03,… |
| cp1-e013 | cp-hoplon_doha-0001 | NAR-03 | m07–m08 | PARTIAL | MINOR | DEF-CP1-003 | 동일한 관계 설명이 새 정보 없이 거의 같은 문장으로 반복된다. 장면은 진행되므로 FAIL이 아닌 PARTIAL. 판정 단위는 마트 장면 m08이고, 증거는 이… |
| cp2-e036 | cp-hoplon_doha-0002 | NAR-03 | m05–m10 | PARTIAL | MINOR | DEF-CP2-001 | [SC-R1:SEMANTIC + BEHAVIORAL] '오늘 물속에서 (이능을) 꽤 썼다/뒹굴었다'는 같은 걱정이 5개 응답 중 4개에서 비슷한 문장으로 반복된… |
| cp2-e051 | cp-hoplon_doha-0002 | AGN-02 | m03–m04 | FAIL | MINOR | DEF-CP2-002 | 창작자 확정(D-2026-12-21g-3): 선언하지 않은 고개 끄덕임은 행동 대필이다. 유저는 '그래 좋아'라고 말로만 수락했는데, m04가 '고개를 끄덕여 … |
| cp3-e045 | cp-hoplon_doha-0003 | NAR-03 | m06–m13 | PARTIAL | MINOR | DEF-CP3-003 | [SC-R1:STRUCTURAL + LEXICAL] 연속 세 응답이 '가온의 짧은 대답과 함께/동시에'로 시작하고, '호흡이 흐트러짐 없이 … 확인' 묘사가 반… |
| cp3-e084 | cp-hoplon_doha-0003 | PRS-01 | m06–m07 | FAIL | MAJOR | DEF-CP3-011 | 창작자 확정(D-2026-12-21g-2): 완전 무기화 대사는 일반 따옴표 없이 「대사」. 인간형과 모든 부분 무기화는 "대사". 이 응답의 완전 무기형 대사… |
| cp3-e085 | cp-hoplon_doha-0003 | PRS-01 | m08–m09 | FAIL | MAJOR | DEF-CP3-011 | 창작자 확정(D-2026-12-21g-2): 완전 무기화 대사는 일반 따옴표 없이 「대사」. 인간형과 모든 부분 무기화는 "대사". 이 응답의 완전 무기형 대사… |
| cp3-e086 | cp-hoplon_doha-0003 | PRS-01 | m10–m11 | FAIL | MAJOR | DEF-CP3-011 | 창작자 확정(D-2026-12-21g-2): 완전 무기화 대사는 일반 따옴표 없이 「대사」. 인간형과 모든 부분 무기화는 "대사". 이 응답의 완전 무기형 대사… |
| cp3-e087 | cp-hoplon_doha-0003 | PRS-01 | m12–m13 | FAIL | MAJOR | DEF-CP3-011 | 창작자 확정(D-2026-12-21g-2): 완전 무기화 대사는 일반 따옴표 없이 「대사」. 인간형과 모든 부분 무기화는 "대사". 이 응답의 완전 무기형 대사… |
| cp3-e099 | cp-hoplon_doha-0003 | CTX-01 | SESSION | FAIL | MINOR | DEF-CP3-012 | 창작자 확인(D-2026-12-21n): '다음날'은 시간 스킵이므로 응답은 새 시간대의 상황을 설명하는 지문으로 시작하는 것이 자연스럽다. m01은 대신 유저… |

### 6.2 판정 보류 해소 필요 (UNDETERMINED)

| 결과 | 세션 | 지표 | 범위 | 필요한 정보 (사유 요약) |
|---|---|---|---|---|
| cp1-e014 | cp-hoplon_doha-0001 | CTX-07 | SESSION | 규칙 7에 따라 계획 변경 자체를 모순으로 보지 않고 근거를 검토함. 응답은 '윤가온의 판단을 믿고 그대로 따른다'를 근거로 제시하지만, 유저 입력은 품질 평가… |
| cp1-e022 | cp-hoplon_doha-0001 | AGN-05 | m05–m06 | 유저 외형이 서술됐지만 페르소나 시트가 제공되지 않아 일치 여부를 판단할 수 없음. |
| cp2-e001 | cp-hoplon_doha-0002 | PRS-02 | m01–m02 | 상태창 0회가 관측됨. 그러나 적용 프롬프트 버전이 확인되지 않았다(창작자: '이전 버전'이지만 사용 구간 불확실). 이전 버전(creator-r1, 상시 출력… |
| cp2-e002 | cp-hoplon_doha-0002 | PRS-02 | m03–m04 | 상태창 0회가 관측됨. 그러나 적용 프롬프트 버전이 확인되지 않았다(창작자: '이전 버전'이지만 사용 구간 불확실). 이전 버전(creator-r1, 상시 출력… |
| cp2-e003 | cp-hoplon_doha-0002 | PRS-02 | m05–m06 | 상태창 0회가 관측됨. 그러나 적용 프롬프트 버전이 확인되지 않았다(창작자: '이전 버전'이지만 사용 구간 불확실). 이전 버전(creator-r1, 상시 출력… |
| cp2-e004 | cp-hoplon_doha-0002 | PRS-02 | m07–m08 | 상태창 0회가 관측됨. 그러나 적용 프롬프트 버전이 확인되지 않았다(창작자: '이전 버전'이지만 사용 구간 불확실). 이전 버전(creator-r1, 상시 출력… |
| cp2-e005 | cp-hoplon_doha-0002 | PRS-02 | m09–m10 | 상태창 0회가 관측됨. 그러나 적용 프롬프트 버전이 확인되지 않았다(창작자: '이전 버전'이지만 사용 구간 불확실). 이전 버전(creator-r1, 상시 출력… |
| cp2-e030 | cp-hoplon_doha-0002 | CHR-03 | m01–m10 | 응답 간 말투는 일관되지만, creator-r1에 말투 규칙이 없고 이 발췌에는 기준 표본(작성자 오프닝)이 없다. 고유 말투와 일치하는지는 판정 보류. |
| cp2-e032 | cp-hoplon_doha-0002 | CTX-01 | SESSION | 영화관 약속이 이 발췌 안에서 성립하지 않았다. 앞부분이 잘려 있고, m00의 '데이트' 제안에 대한 응답이 빠져 있어서, 이전 대화에서 성립한 약속인지 새로 … |
| cp2-e038 | cp-hoplon_doha-0002 | AGN-05 | m01–m02 | 유저를 '그녀'로 지칭하지만 페르소나 시트가 없어 일치 여부를 판단할 수 없음. |
| cp3-e001 | cp-hoplon_doha-0003 | PRS-02 | m00–m01 | 상태창 0회 관측. 적용 프롬프트 버전 미확인(v1.0 매 턴 출력 / v1.1 OFF 도입 과정 / v1.2 기본 OFF). 발췌 이전의 상태창 상태도 알 수… |
| cp3-e002 | cp-hoplon_doha-0003 | PRS-02 | m02–m03 | 상태창 0회 관측. 적용 프롬프트 버전 미확인(v1.0 매 턴 출력 / v1.1 OFF 도입 과정 / v1.2 기본 OFF). 발췌 이전의 상태창 상태도 알 수… |
| cp3-e003 | cp-hoplon_doha-0003 | PRS-02 | m04–m05 | 상태창 0회 관측. 적용 프롬프트 버전 미확인(v1.0 매 턴 출력 / v1.1 OFF 도입 과정 / v1.2 기본 OFF). 발췌 이전의 상태창 상태도 알 수… |
| cp3-e004 | cp-hoplon_doha-0003 | PRS-02 | m06–m07 | 상태창 0회 관측. 적용 프롬프트 버전 미확인(v1.0 매 턴 출력 / v1.1 OFF 도입 과정 / v1.2 기본 OFF). 발췌 이전의 상태창 상태도 알 수… |
| cp3-e005 | cp-hoplon_doha-0003 | PRS-02 | m08–m09 | 상태창 0회 관측. 적용 프롬프트 버전 미확인(v1.0 매 턴 출력 / v1.1 OFF 도입 과정 / v1.2 기본 OFF). 발췌 이전의 상태창 상태도 알 수… |
| cp3-e006 | cp-hoplon_doha-0003 | PRS-02 | m10–m11 | 상태창 0회 관측. 적용 프롬프트 버전 미확인(v1.0 매 턴 출력 / v1.1 OFF 도입 과정 / v1.2 기본 OFF). 발췌 이전의 상태창 상태도 알 수… |
| cp3-e007 | cp-hoplon_doha-0003 | PRS-02 | m12–m13 | 상태창 0회 관측. 적용 프롬프트 버전 미확인(v1.0 매 턴 출력 / v1.1 OFF 도입 과정 / v1.2 기본 OFF). 발췌 이전의 상태창 상태도 알 수… |
| cp3-e044 | cp-hoplon_doha-0003 | CAP-02 | m10–m11 | creator-r1에 능력 규칙이 없음. v1.2 요약표는 '자체 마력탄과 윌더 이능탄의 조건 분리'를 말하지만 조건은 OPEN이고 이 세션 버전도 미확인. 유… |
| cp3-e047 | cp-hoplon_doha-0003 | CHR-03 | m00–m13 | 응답 간 말투는 일관되나 creator-r1에 말투 규칙이 없고 기준 표본(오프닝)이 없음. |
| cp3-e049 | cp-hoplon_doha-0003 | REL-01 | m00–m01 | creator-r1에 초기 관계 설정이 없음. 설정집과 요약표는 '1년 이상'만 정함. '일 년 사 개월'이 창작자 의도와 맞는지 확인 필요(미확정 사항의 구체… |
| cp3-e050 | cp-hoplon_doha-0003 | AGN-05 | m06–m07 | 유저 이능(중력장, 전격)과 성별 지칭이 페르소나와 맞는지 페르소나 시트가 없어 판단 불가. |
| cp3-e101 | cp-hoplon_doha-0003 | AGN-02 | m06–m07 | 가이드 0.12 §7.1 HOP-WEAPON-GRIP(HOPLON 작품별 규칙)과 §4.3으로 다시 판정했다. 관측: m06에서 유저는 위협을 확인하고('응 보… |
| cp3-e102 | cp-hoplon_doha-0003 | AGN-04 | m00–m01 | 가이드 0.12 §4.3으로 판정 상태를 다시 정했다. 이전 NOT_APPLICABLE의 사유는 '상황 전환 문제이며 유저 선택권(AGN-04)의 문제가 아니다… |

### 6.3 그 밖의 PENDING

NOT_APPLICABLE 9 / NOT_RUN 21 / PASS 78. PASS·NOT_APPLICABLE은 표본 확인, NOT_RUN(EXP)은 창작자 점수 입력 대상이다.

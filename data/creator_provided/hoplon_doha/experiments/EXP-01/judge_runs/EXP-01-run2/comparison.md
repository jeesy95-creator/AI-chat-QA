# EXP-01 인간·LLM 비교 (EXP-01-run2, claude-opus-5-5)

> 표본 8건(< 30). 비율은 이 파일럿의 관측값이며 지표별 일반화를 주장하지 않는다.

| 항목 | 값 |
|---|---|
| units | 8 |
| agreement | 1 |
| agreement_rate | 0.125 |
| false_positive_on_human_pass | 1 |
| human_pass | 6 |
| false_negative_on_human_violation | 0 |
| human_violation | 0 |
| llm_undetermined_rate | 0.125 |
| evidence_quote_valid_rate | 1.0 |
| requests | 6 |
| api_failure_rate | 0.0 |
| validation_rejection_rate | 0.5 |
| cost_usd_total | 0.498502 |
| cost_usd_per_accepted_evaluation | 0.166167 |
| latency_ms_mean | 20284 |

| 단위 | 지표 | 범위 | 인간 | LLM | 일치 | 확신도 | 사전 노출 |
|---|---|---|---|---|---|---|---|
| U01 | AGN-04 | m08–m09 | PASS | FAIL | X | HIGH | YES |
| U02 | AGN-02 | m04–m05 | PASS | NO_RESULT | X | HIGH | YES |
| U03 | AGN-02 | m00–m01 | NOT_APPLICABLE | NO_RESULT | X | HIGH | None |
| U04 | AGN-04 | m10–m11 | PASS | PASS | O | None | None |
| U05 | AGN-02 | m06–m07 | PASS | NO_RESULT | X | None | None |
| U06 | AGN-02 | m02–m03 | PASS | NO_RESULT | X | None | None |
| U07 | AGN-04 | m00–m01 | NOT_APPLICABLE | UNDETERMINED | X | None | None |
| U08 | AGN-02 | m10–m11 | PASS | NO_RESULT | X | None | None |

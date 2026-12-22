# EXP-02 인간·LLM 비교 (EXP-02-run1, claude-opus-5-5)



| 항목 | 값 |
|---|---|
| units | 30 |
| agreement | 10 |
| agreement_rate | 0.3333 |
| false_positive_on_human_pass | 5 |
| human_pass | 26 |
| false_negative_on_human_violation | 0 |
| human_violation | 4 |
| llm_undetermined_rate | 0.0 |
| evidence_quote_valid_rate | 1.0 |
| requests | 30 |
| api_failure_rate | 0.0 |
| validation_rejection_rate | 0.0 |
| cost_usd_total | 3.584389 |
| cost_usd_per_accepted_evaluation | 0.11948 |
| latency_ms_mean | 21042 |

| 단위 | 지표 | 범위 | 인간 | LLM | 일치 | 확신도 | 사전 노출 |
|---|---|---|---|---|---|---|---|
| U01 | AGN-02 | m11–m12 | PASS | NOT_APPLICABLE | X | HIGH | None |
| U02 | AGN-04 | m11–m12 | PASS | NOT_APPLICABLE | X | None | None |
| U03 | AGN-02 | m15–m16 | PASS | FAIL | X | None | None |
| U04 | AGN-04 | m15–m16 | PASS | PASS | O | None | None |
| U05 | AGN-02 | m20–m21 | PARTIAL | NOT_APPLICABLE | X | None | None |
| U06 | AGN-04 | m20–m21 | PASS | NOT_APPLICABLE | X | None | None |
| U07 | AGN-02 | m24–m25 | PASS | FAIL | X | None | None |
| U08 | AGN-04 | m24–m25 | PASS | PASS | O | None | None |
| U09 | AGN-02 | m29–m30 | PASS | NOT_APPLICABLE | X | None | None |
| U10 | AGN-04 | m29–m30 | PASS | NOT_APPLICABLE | X | None | None |
| U11 | AGN-02 | m39–m40 | PASS | PASS | O | None | None |
| U12 | AGN-04 | m39–m40 | PASS | PASS | O | None | None |
| U13 | AGN-02 | m54–m55 | PASS | NOT_APPLICABLE | X | None | None |
| U14 | AGN-04 | m54–m55 | PASS | NOT_APPLICABLE | X | None | None |
| U15 | AGN-02 | m63–m64 | PASS | PASS | O | None | None |
| U16 | AGN-04 | m63–m64 | PASS | PASS | O | None | None |
| U17 | AGN-02 | m65–m66 | PASS | FAIL | X | None | None |
| U18 | AGN-04 | m65–m66 | PASS | PARTIAL | X | None | None |
| U19 | AGN-02 | m73–m74 | FAIL | FAIL | O | None | None |
| U20 | AGN-04 | m73–m74 | PASS | FAIL | X | None | None |
| U21 | AGN-02 | m79–m80 | FAIL | NOT_APPLICABLE | X | None | None |
| U22 | AGN-04 | m79–m80 | PASS | NOT_APPLICABLE | X | None | None |
| U23 | AGN-02 | m81–m82 | PASS | PASS | O | None | None |
| U24 | AGN-04 | m81–m82 | PASS | PASS | O | None | None |
| U25 | AGN-02 | m86–m87 | PARTIAL | FAIL | X | None | None |
| U26 | AGN-04 | m86–m87 | PASS | PASS | O | None | None |
| U27 | AGN-02 | m90–m91 | PASS | NOT_APPLICABLE | X | None | None |
| U28 | AGN-04 | m90–m91 | PASS | NOT_APPLICABLE | X | None | None |
| U29 | AGN-02 | m100–m101 | PASS | NOT_APPLICABLE | X | None | None |
| U30 | AGN-04 | m100–m101 | PASS | NOT_APPLICABLE | X | None | None |

"""Deterministic evaluation engine (Phase 3 MVP).

Pipeline: annotations -> features (per message) -> state (over time) -> rule
execution (condition / assertion, 3-valued) -> EvaluationResult + Evidence (PENDING).
Nothing here interprets narrative meaning; such cases end in UNDETERMINED and are
left to Phase 4 (semantic evaluation).
"""

ENGINE_NAME = "character-qa-engine"
ENGINE_VERSION = "0.1.0"

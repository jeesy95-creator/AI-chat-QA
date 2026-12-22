"""Cross-object (reference-integrity) validation. Field-level rules live in the schemas."""

from character_qa.validation.references import (
    DataBundle,
    IssueLevel,
    ReferenceIntegrityError,
    ValidationIssue,
    assert_valid,
    validate_bundle,
)

__all__ = [
    "DataBundle",
    "IssueLevel",
    "ReferenceIntegrityError",
    "ValidationIssue",
    "assert_valid",
    "validate_bundle",
]

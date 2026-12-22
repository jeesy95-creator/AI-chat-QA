"""The only regex entry point of Character QA: google-re2 (linear time, no backtracking).

* Patterns RE2 does not support (back-references, look-around, ...) raise
  :class:`RegexValidationError`. There is deliberately **no fallback** to Python ``re``.
* Inputs longer than :data:`MAX_INPUT_LENGTH` raise :class:`RegexInputTooLong`;
  callers turn that into UNDETERMINED, never into a quality defect.
"""

from __future__ import annotations

from functools import lru_cache

import re2

MAX_PATTERN_LENGTH = 300
MAX_INPUT_LENGTH = 20_000


class RegexValidationError(ValueError):
    """The pattern is invalid or uses syntax RE2 does not support."""


class RegexInputTooLong(ValueError):
    """The text to search exceeds MAX_INPUT_LENGTH."""


def _options() -> "re2.Options":
    opts = re2.Options()
    opts.log_errors = False  # errors are reported through exceptions, not stderr
    return opts


@lru_cache(maxsize=512)
def compile_pattern(pattern: str, multiline: bool = False):
    """Compile with RE2 or raise RegexValidationError. ``multiline`` makes ^/$ match at line breaks."""
    if not isinstance(pattern, str) or not pattern:
        raise RegexValidationError("regex pattern must be a non-empty string")
    if len(pattern) > MAX_PATTERN_LENGTH:
        raise RegexValidationError(f"regex pattern longer than {MAX_PATTERN_LENGTH} characters")
    source = f"(?m){pattern}" if multiline else pattern
    try:
        return re2.compile(source, _options())
    except re2.error as e:
        msg = e.args[0].decode() if e.args and isinstance(e.args[0], bytes) else str(e)
        raise RegexValidationError(f"unsupported or invalid regex (RE2): {msg}") from None


def _guard(text: str) -> None:
    if len(text) > MAX_INPUT_LENGTH:
        raise RegexInputTooLong(f"input of {len(text)} characters exceeds {MAX_INPUT_LENGTH}")


def search(pattern: str, text: str, multiline: bool = False):
    """First match (RE2 match object) or None."""
    _guard(text)
    return compile_pattern(pattern, multiline).search(text)


def finditer(pattern: str, text: str, multiline: bool = False) -> list[tuple[int, int]]:
    """All non-overlapping match spans."""
    _guard(text)
    return [m.span() for m in compile_pattern(pattern, multiline).finditer(text)]

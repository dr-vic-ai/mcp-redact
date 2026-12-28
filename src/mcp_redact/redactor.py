"""Recursive, lexical redaction of JSON-compatible Python objects."""

from __future__ import annotations

from typing import Any

from .patterns import DEFAULT_MASK, PatternSet

REDACTED = DEFAULT_MASK


class Redactor:
    """Apply a :class:`~mcp_redact.patterns.PatternSet` to JSON data.

    Traversal rules:

    * ``dict``: every key is tested against the patterns. A matching key has
      its entire value replaced by the mask. Non-matching keys are recursed
      into.
    * ``list``: every element is recursed into.
    * ``str``: a value matching any pattern is replaced by the mask.
    * other scalars (``int``, ``float``, ``bool``, ``None``) are untouched.
    """

    def __init__(self, pattern_set: PatternSet) -> None:
        self.pattern_set = pattern_set

    @property
    def mask(self) -> str:
        return self.pattern_set.mask

    def redact(self, value: Any) -> tuple[Any, int]:
        """Return ``(redacted_value, redaction_count)``."""
        return self._walk(value, apply=True)

    def count_matches(self, value: Any) -> int:
        """Return how many values would be redacted, without modifying input."""
        _, count = self._walk(value, apply=False)
        return count

    def _walk(self, value: Any, apply: bool) -> tuple[Any, int]:
        if isinstance(value, dict):
            count = 0
            result: dict[Any, Any] = {} if apply else value
            for key, item in value.items():
                if self.pattern_set.matches_key(key):
                    count += 1
                    if apply:
                        result[key] = self.mask
                    continue
                new_item, inner = self._walk(item, apply)
                count += inner
                if apply:
                    result[key] = new_item
            return result, count

        if isinstance(value, list):
            count = 0
            result: list[Any] = [] if apply else value
            for index, item in enumerate(value):
                new_item, inner = self._walk(item, apply)
                count += inner
                if apply:
                    result.append(new_item)
            return result, count

        if isinstance(value, str):
            if self.pattern_set.matches_value(value):
                return (self.mask if apply else value), 1
            return value, 0

        return value, 0


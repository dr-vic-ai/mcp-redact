"""Loading, validation and compilation of regex redaction rules.

The rules file is a small YAML document. Two shapes are accepted::

    patterns:
      - "(?i)password"
      - "(?i)api[_-]?key"
    mask: "[REDACTED]"

or, as a shorthand, a plain list of regular expressions::

    - "(?i)password"
    - "(?i)token"
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

DEFAULT_CONFIG_NAME = "rules.yaml"
DEFAULT_MASK = "[REDACTED]"

#: Patterns used when no explicit ``--config`` file is given and the default
#: ``rules.yaml`` is not present in the working directory.
DEFAULT_PATTERNS: tuple[str, ...] = (
    r"(?i)password",
    r"(?i)passwd",
    r"(?i)secret",
    r"(?i)api[_-]?key",
    r"(?i)access[_-]?token",
    r"(?i)auth[_-]?token",
    r"(?i)client[_-]?secret",
    r"(?i)private[_-]?key",
    r"(?i)credential",
    r"(?i)session[_-]?cookie",
)


class PatternError(ValueError):
    """Raised when a rules file or one of its patterns cannot be used."""


@dataclass(frozen=True)
class PatternSet:
    """Compiled regex rules plus the mask used for redacted values."""

    patterns: tuple[re.Pattern[str], ...]
    mask: str = DEFAULT_MASK
    source: str = "built-in defaults"

    def __len__(self) -> int:
        return len(self.patterns)

    def matches_key(self, key: Any) -> bool:
        """Return True when an object key matches any pattern."""
        return self._matches(str(key))

    def matches_value(self, value: Any) -> bool:
        """Return True when a string value matches any pattern."""
        return isinstance(value, str) and self._matches(value)

    def _matches(self, text: str) -> bool:
        return any(pattern.search(text) for pattern in self.patterns)


def compile_patterns(items: Iterable[Any], source: str) -> tuple[re.Pattern[str], ...]:
    """Compile an iterable of regex strings, reporting the offending entry."""
    compiled: list[re.Pattern[str]] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, str):
            raise PatternError(
                f"{source}: pattern #{index} must be a string, "
                f"got {type(item).__name__}"
            )
        if not item.strip():
            raise PatternError(f"{source}: pattern #{index} is empty")
        try:
            compiled.append(re.compile(item))
        except re.error as exc:
            raise PatternError(
                f"{source}: pattern #{index} ({item!r}) is not a valid regex: {exc}"
            ) from exc
    return tuple(compiled)


def build_pattern_set(data: Any, source: str) -> PatternSet:
    """Build a :class:`PatternSet` from parsed YAML data."""
    if data is None:
        return PatternSet((), DEFAULT_MASK, source)

    if isinstance(data, dict):
        raw_patterns = data.get("patterns", [])
        mask = data.get("mask", DEFAULT_MASK)
        if not isinstance(mask, str) or not mask:
            raise PatternError(f"{source}: 'mask' must be a non-empty string")
    elif isinstance(data, (list, tuple)):
        raw_patterns = data
        mask = DEFAULT_MASK
    else:
        raise PatternError(
            f"{source}: expected a mapping with a 'patterns' list "
            "or a plain list of regex strings"
        )

    if not isinstance(raw_patterns, (list, tuple)):
        raise PatternError(f"{source}: 'patterns' must be a list of regex strings")

    return PatternSet(compile_patterns(raw_patterns, source), mask, source)


def load_patterns(config_path: str | Path | None = None) -> PatternSet:
    """Load and validate rules from ``config_path``.

    When ``config_path`` is ``None`` the default ``rules.yaml`` in the current
    working directory is used; if that file does not exist the built-in
    :data:`DEFAULT_PATTERNS` are used instead. An explicitly requested file
    that is missing is an error.
    """
    explicit = config_path is not None
    path = Path(config_path) if explicit else Path(DEFAULT_CONFIG_NAME)

    if not path.is_file():
        if explicit:
            raise PatternError(f"config file not found: {path}")
        return PatternSet(
            compile_patterns(DEFAULT_PATTERNS, "built-in defaults"),
            DEFAULT_MASK,
            "built-in defaults",
        )

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:  # pragma: no cover - depends on the environment
        raise PatternError(f"cannot read config file {path}: {exc}") from exc

    try:
        data = yaml.safe_load(text) if text.strip() else None
    except yaml.YAMLError as exc:
        raise PatternError(f"invalid YAML in {path}: {exc}") from exc

    return build_pattern_set(data, str(path))


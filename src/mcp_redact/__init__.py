"""mcp-redact: lexical redaction of JSON/JSONL payloads on stdin."""

from .patterns import (
    DEFAULT_MASK,
    DEFAULT_PATTERNS,
    PatternError,
    PatternSet,
    load_patterns,
)
from .redactor import REDACTED, Redactor

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_MASK",
    "DEFAULT_PATTERNS",
    "PatternError",
    "PatternSet",
    "REDACTED",
    "Redactor",
    "load_patterns",
    "__version__",
]


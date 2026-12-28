"""One pytest test per numbered test in the spec.

Every test builds its own fixtures inside ``tmp_path``: the JSON payload is
copied from ``tests/fixtures`` (or written inline) and a rules file with the
exact patterns from the spec is written next to it. The CLI is invoked
in-process through ``mcp_redact.cli.main`` with in-memory streams.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import yaml

from mcp_redact import cli

FIXTURES = Path(__file__).parent / "fixtures"


def _fixture(tmp_path: Path, name: str) -> Path:
    """Copy a spec fixture into the test's own temporary directory."""
    source = FIXTURES / name
    target = tmp_path / name
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    return target


def _rules(tmp_path: Path, patterns: list[str]) -> Path:
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump({"patterns": patterns, "mask": "[REDACTED]"}), encoding="utf-8")
    return path


def _run(
    tmp_path: Path,
    payload_path: Path,
    patterns: list[str],
    fmt: str = "json",
    extra: tuple[str, ...] = (),
) -> tuple[int, str, str]:
    config = _rules(tmp_path, patterns)
    stdin = io.StringIO(payload_path.read_text(encoding="utf-8"))
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = cli.main(
        ["--config", str(config), "--format", fmt, *extra],
        stdin=stdin,
        stdout=stdout,
        stderr=stderr,
    )
    return code, stdout.getvalue(), stderr.getvalue()


def test_01_password_key_is_redacted(tmp_path):
    payload = _fixture(tmp_path, "test1.json")
    code, out, _ = _run(tmp_path, payload, ["(?i)password"])
    assert code == 0
    assert json.loads(out) == {"password": "[REDACTED]"}


def test_02_api_key_redacted_other_fields_kept(tmp_path):
    payload = _fixture(tmp_path, "test2.json")
    code, out, _ = _run(tmp_path, payload, ["(?i)api[_-]?key"])
    assert code == 0
    assert json.loads(out) == {"api_key": "[REDACTED]", "name": "test"}


def test_03_token_key_is_redacted(tmp_path):
    payload = _fixture(tmp_path, "test3.json")
    code, out, _ = _run(tmp_path, payload, ["(?i)token"])
    assert code == 0
    assert json.loads(out) == {"token": "[REDACTED]"}


def test_04_no_patterns_leaves_payload_unchanged(tmp_path):
    payload = _fixture(tmp_path, "test4.json")
    code, out, _ = _run(tmp_path, payload, [])
    assert code == 0
    assert json.loads(out) == {"safe_field": "hello"}


def test_05_nested_secret_is_redacted(tmp_path):
    payload = _fixture(tmp_path, "test5.json")
    code, out, _ = _run(tmp_path, payload, ["(?i)secret"])
    assert code == 0
    assert json.loads(out) == {"nested": {"secret": "[REDACTED]"}}


def test_06_dry_run_does_not_modify_output(tmp_path):
    payload = _fixture(tmp_path, "test6.json")
    code, out, _ = _run(tmp_path, payload, ["(?i)password"], extra=("--dry-run",))
    assert code == 0
    assert json.loads(out) == {"password": "abc123"}


def test_07_verbose_reports_redaction_count(tmp_path):
    payload = _fixture(tmp_path, "test7.json")
    code, out, _ = _run(tmp_path, payload, ["(?i)password"], extra=("--verbose",))
    assert code == 0
    # The spec requires the count on stdout *alongside* the sanitized JSON, so
    # stdout holds the verbose line plus the payload. Parse the payload by
    # dropping the verbose status line rather than comparing raw text.
    assert "1 redaction(s)" in out
    payload_lines = [
        line for line in out.splitlines() if "redaction(s)" not in line
    ]
    assert json.loads("\n".join(payload_lines)) == {"password": "[REDACTED]"}


def test_08_multiple_patterns_redact_multiple_keys(tmp_path):
    payload = _fixture(tmp_path, "test8.json")
    code, out, _ = _run(tmp_path, payload, ["(?i)password", "(?i)token"])
    assert code == 0
    assert json.loads(out) == {"password": "[REDACTED]", "token": "[REDACTED]"}


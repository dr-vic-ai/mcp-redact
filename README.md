# mcp-redact

`mcp-redact` is a small CLI that reads a JSON or JSONL payload from stdin, walks it recursively, and replaces any value whose key — or whose own string content — matches a configurable regular expression with a mask (by default `[REDACTED]`), then writes the sanitized payload to stdout. It is strictly lexical: it knows nothing about semantics, context, or what a real secret looks like, and it makes no network calls. It is meant to sit in a pipe between an MCP server response and an agent that would otherwise see plaintext credentials in logs or downstream tool calls.

## How it works

The whole input is read from stdin first, then either parsed as one JSON document (`--format json`) or split into lines and parsed one at a time (`--format jsonl`). Rules are loaded and compiled before any payload is touched; a bad rules file aborts with exit code `2`, and malformed JSON aborts with exit code `1`.

```mermaid
flowchart TD
    A["stdin"] --> B["read entire input into memory"]
    B --> C["load_patterns(--config)"]
    C -->|"PatternError"| D["stderr: config error, exit 2"]
    C -->|"PatternSet"| E{"--format"}
    E -->|"json"| F["json.loads whole input"]
    E -->|"jsonl"| G["split lines, skip blanks, json.loads each"]
    F -->|"JSONDecodeError"| H["stderr: invalid JSON input, exit 1"]
    G -->|"JSONDecodeError"| I["stderr: line N invalid JSON, exit 1"]
    F --> J{"--dry-run"}
    G --> J
    J -->|"yes"| K["count_matches: walk without mutating"]
    J -->|"no"| L["redact: walk and replace with mask"]
    K --> M{"--verbose"}
    L --> M
    M -->|"yes"| N["stdout: record N: count ..."]
    M -->|"no"| O["stdout: sanitized payload"]
    N --> O
```

The walk in `redactor.py` follows three rules:

* **dict** — every key is tested against the compiled patterns. A matching key contributes `1` to the count and its *entire* value is replaced by the mask; the subtree under a matching key is discarded rather than recursed into. Non-matching keys are recursed into.
* **list** — every element is recursed into.
* **str** — the string itself is tested against the patterns; a match replaces the whole string with the mask.
* numbers, booleans and `null` are never modified.

Patterns are compiled with `re` and applied with `search`, so they match anywhere inside a key or string and `(?i)` inline flags work as usual.

Rules come from a small YAML file. Two shapes are accepted:

```yaml
patterns:
  - "(?i)password"
  - "(?i)api[_-]?key"
mask: "[REDACTED]"
```

or, as a shorthand, a plain list of regex strings (in which case the mask defaults to `[REDACTED]`). Each entry must be a non-empty string that compiles; anything else raises a `PatternError` naming the offending entry.

| Module | What it does |
| --- | --- |
| `src/mcp_redact/cli.py` | `argparse` front end; reads stdin, dispatches to the JSON or JSONL runner, prints verbose status lines, maps errors to exit codes `0` / `1` / `2` |
| `src/mcp_redact/redactor.py` | `Redactor` with `redact()` (returns payload + count) and `count_matches()` (returns count only); recursive dict/list/str walk |
| `src/mcp_redact/patterns.py` | YAML loading, type and regex validation, `PatternSet` with `matches_key` / `matches_value`, built-in default pattern list |
| `src/mcp_redact/__init__.py` | Public exports (`Redactor`, `PatternSet`, `load_patterns`, `REDACTED`, …) and `__version__` |
| `rules.yaml` | Default rules shipped at the repo root (password, secret, api key, token, credential, cookie patterns) |
| `tests/` | Eight tests, one per numbered case in the spec, each building its own payload and rules file in `tmp_path` |

## Usage

```bash
# single JSON document, pretty-printed output
cat server_response.json | mcp-redact --config rules.yaml

# JSONL, one record per line
echo '{"db_password":"s3cret","host":"localhost"}' | mcp-redact --config rules.yaml --format jsonl

# count what would be redacted, emit the payload unchanged
mcp-redact --config rules.yaml --dry-run --verbose < input.jsonl
```

| Option | Default | Effect |
| --- | --- | --- |
| `--config PATH` | `rules.yaml` | Path to the YAML rules file. A missing or unreadable file is an error (exit `2`); there is no silent fallback from the CLI |
| `--format {json,jsonl}` | `json` | `json` parses one document and writes it pretty-printed with `indent=2`; `jsonl` parses one record per line and writes compact lines |
| `--dry-run` | off | Counts matches and writes the payload back out unmodified |
| `--verbose` | off | Writes a status line per record to stdout before the payload (`record 1: N redaction(s)`, or `record 1: N match(es) detected (dry-run, output unchanged)`); JSONL mode adds a trailing `N record(s), M redaction(s)` summary |

Exit codes: `0` success (including empty input and a broken downstream pipe), `1` invalid JSON, `2` config or pattern error.

## Example

```text
$ cat tests/fixtures/test8.json
{"password": "abc123", "token": "tok_1"}

$ mcp-redact --config tests/fixtures/rules.yaml --verbose < tests/fixtures/test8.json
record 1: 2 redaction(s)
{
  "password": "[REDACTED]",
  "token": "[REDACTED]"
}

$ printf '{"password":"abc123","host":"localhost"}\n{"name":"test"}\n' \
    | mcp-redact --config rules.yaml --format jsonl --verbose
record 1: 1 redaction(s)
{"password": "[REDACTED]", "host": "localhost"}
record 2: 0 redaction(s)
{"name": "test"}
2 record(s), 1 redaction(s)

$ mcp-redact --config tests/fixtures/rules.yaml --dry-run < tests/fixtures/test6.json
{
  "password": "abc123"
}

$ mcp-redact --config missing.yaml < tests/fixtures/test1.json
mcp-redact: config error: config file not found: missing.yaml
$ echo $?
2

$ echo '{oops' | mcp-redact --config rules.yaml
mcp-redact: invalid JSON input: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)
$ echo $?
1
```

Nested and list-valued payloads are handled the same way:

```text
$ echo '{"nested":{"secret":"xyz"},"items":[{"api_key":"sk-1","ok":true}]}' \
    | mcp-redact --config rules.yaml
{
  "nested": {
    "secret": "[REDACTED]"
  },
  "items": [
    {
      "api_key": "[REDACTED]",
      "ok": true
    }
  ]
}
```

## Limitations

* **Matching is lexical only.** It cannot tell a real secret from a false positive, and it cannot detect a secret that is not named or shaped like one. Because patterns use `search`, an unanchored rule such as `(?i)token` also matches keys like `tokenizer` or `token_count`.
* **Replacement is all-or-nothing.** A matching key replaces its entire value — including nested objects and lists, which are dropped rather than recursed into — and a matching string value is replaced whole. There is no partial or substring masking.
* **The built-in fallback patterns are unreachable from the CLI.** `patterns.load_patterns(None)` falls back to `DEFAULT_PATTERNS` when `rules.yaml` is absent, but the CLI always passes a path (defaulting to `rules.yaml`), so running without `--config` outside a directory containing `rules.yaml` exits with code `2` instead of falling back.
* **No streaming.** The entire input is read into memory before processing, and JSONL records are produced from that buffer, so very large payloads are buffered in full.
* **JSONL errors abort mid-stream.** Records before the offending line are already written to stdout, then the run stops with exit code `1`; there is no `--skip-invalid` or per-line error recovery.
* **`--dry-run` still emits the payload.** It writes the unmodified document to stdout rather than only reporting; the count line appears only with `--verbose`.
* **Verbose labels are coarse.** JSON mode always reports `record 1`, and the JSONL summary line says `redaction(s)` even under `--dry-run`, where nothing was redacted.
* **The rules format is a custom YAML schema**, not a standardized one, and is only lightly validated (top-level shape, entry types, regex compilation).
* **No JSONPath or precise key targeting** — only regex against keys and string values.
* **Scope is narrow by design:** JSON and JSONL only, no network interception, no authentication or authorization, no semantic analysis, no cloud deployment. Requires Python 3.11+ and PyYAML.

## Installation

Needs Python 3.11 or newer. These steps were run in a fresh container before publishing.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pytest .
```

## Reproducing the results

```bash
python -m pytest -q tests
```

Result before publishing: `8 passed in 0.02s`

## Verification

| Check | Result |
|---|---|
| Tests written from the spec | pass |
| Clean-room re-test, no network | pass |
| Fresh install following this README | pass |
| Secret scan | clean |
| Independent acceptance check | none available |

No independent acceptance check exists for this project. The tests were written by the same model that wrote the code, so passing them is weak evidence.

### Automated code review (another local model; a hint, not a proof)

(Qwen3.6-35B-A3B-oQ8e-mtp; treat as a hint)
VERDICT: PASS
- All CLI flags (`--config`, `--format`, `--dry-run`, `--verbose`) implemented in `src/mcp_redact/cli.py` exactly as specified, with correct exit codes (0, 1, 2).
- Recursive lexical redaction in `src/mcp_redact/redactor.py` correctly traverses dicts, lists, and strings, replacing matching keys/values with the mask.
- `tests/test_redactor.py` implements all 8 spec tests with proper `tmp_path` isolation and in-memory `io.StringIO` streams, validating exact expected outputs.
- `src/mcp_redact/patterns.py` handles YAML config parsing, regex compilation, and the built-in fallback list exactly as documented in the spec and README.
- README claims regarding buffering limitations, lexical-only matching, and JSONL line-by-line processing are fully supported by the implementation.
- No network access, external dependencies, or unsafe file operations; strictly local stdin/stdout piping with safe `path.read_text()` for config.
- Test 7 correctly handles the spec's "alongside" requirement by filtering the verbose status line before parsing the JSON payload.
- No evidence of copied code; project structure, logic, and error handling are original and tightly scoped to the v0.1 specification.

## Provenance

The code, tests and README prose were generated by AI models running locally
(Qwen4-35B-A3B-oQ4e-mtp; review by Qwen3.6-35B-A3B-oQ8e-mtp). See BUILD_REPORT.md and SPEC.md.

## Author

Developed and owned by [Waqas Rasheed](https://www.linkedin.com/in/waqasrasheed/). The code was generated with AI models running locally; see Provenance.

## License

MIT, see LICENSE.

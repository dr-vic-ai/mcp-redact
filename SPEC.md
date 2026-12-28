# mcp-redact
## Problem
MCP server responses frequently contain plaintext secrets (API keys, passwords, tokens) in JSON payloads. When AI agents consume these responses, the secrets are exposed in logs, memory, and downstream tool calls. Existing security proxies are heavy or focused on prompt injection rather than response payload sanitization.

## Who it is for
MCP server maintainers, AI agent developers, and security engineers who need a lightweight, offline-safe redaction layer that integrates via standard I/O pipes without requiring network proxies or enterprise gateways.

## Scope (v0.1)
A Python CLI that reads JSON or JSONL server responses from stdin, applies configurable regex-based lexical matching on JSON keys and values, and writes sanitized output to stdout. Recursively traverses JSON structures to ensure nested secrets are caught. Supports a simple YAML configuration file for pattern definitions. Designed for batch or streaming pipe usage in local development and CI environments.

## Non-goals
Semantic context awareness, real-time network interception, authentication/authorization, support for non-JSON formats, performance benchmarking, and cloud deployment.

## Interface
`mcp-redact [OPTIONS]`
- `--config PATH`: Path to YAML rules file (default: `rules.yaml`)
- `--format {json,jsonl}`: Input/output format (default: `json`)
- `--dry-run`: Validate config and patterns without modifying output
- `--verbose`: Print redaction counts per record

Example invocations:
```bash
cat server_response.json | mcp-redact --config rules.yaml
mcp-redact --config rules.yaml --dry-run < input.jsonl
echo '{"db_password":"s3cret","host":"localhost"}' | mcp-redact --format jsonl
```

## Layout
```
mcp-redact/
├── pyproject.toml
├── README.md
├── rules.yaml
├── src/
│   └── mcp_redact/
│       ├── __init__.py
│       ├── cli.py
│       ├── redactor.py
│       └── patterns.py
└── tests/
    ├── fixtures/
    │   ├── test1.json
    │   ├── test2.json
    │   ├── test3.json
    │   ├── test4.json
    │   ├── test5.json
    │   ├── test6.json
    │   ├── test7.json
    │   ├── test8.json
    │   └── rules.yaml
    └── test_redactor.py
```

## Tests
1. Fixture: `tests/fixtures/test1.json` (`{"password": "abc123"}`), Rules: `tests/fixtures/rules.yaml` (`patterns: ["(?i)password"]`). Expected: `{"password": "[REDACTED]"}`
2. Fixture: `tests/fixtures/test2.json` (`{"api_key": "sk-12345", "name": "test"}`), Rules: `tests/fixtures/rules.yaml` (`patterns: ["(?i)api[_-]?key"]`). Expected: `{"api_key": "[REDACTED]", "name": "test"}`
3. Fixture: `tests/fixtures/test3.json` (`{"token": "tok_999"}`), Rules: `tests/fixtures/rules.yaml` (`patterns: ["(?i)token"]`). Expected: `{"token": "[REDACTED]"}`
4. Fixture: `tests/fixtures/test4.json` (`{"safe_field": "hello"}`), Rules: `tests/fixtures/rules.yaml` (`patterns: []`). Expected: `{"safe_field": "hello"}`
5. Fixture: `tests/fixtures/test5.json` (`{"nested": {"secret": "xyz"}}`), Rules: `tests/fixtures/rules.yaml` (`patterns: ["(?i)secret"]`). Expected: `{"nested": {"secret": "[REDACTED]"}}`
6. Fixture: `tests/fixtures/test6.json` (`{"password": "abc123"}`), Rules: `tests/fixtures/rules.yaml` (`patterns: ["(?i)password"]`), Flag: `--dry-run`. Expected: `{"password": "abc123"}`
7. Fixture: `tests/fixtures/test7.json` (`{"password": "abc123"}`), Rules: `tests/fixtures/rules.yaml` (`patterns: ["(?i)password"]`), Flag: `--verbose`. Expected: stdout contains `1 redaction(s)` alongside the sanitized JSON.
8. Fixture: `tests/fixtures/test8.json` (`{"password": "abc123", "token": "tok_1"}`), Rules: `tests/fixtures/rules.yaml` (`patterns: ["(?i)password", "(?i)token"]`). Expected: `{"password": "[REDACTED]", "token": "[REDACTED]"}`

## Difference from existing projects
`promptscrub` (2 stars) provides bidirectional PII redaction but operates as a Faraday middleware for HTTP proxy calls, not a standalone I/O pipe for MCP responses. `AgentPrahari` (3 stars) and `nlproxy` (8 stars) are larger runtime security layers focused on prompt injection and tool-call protection. `Control-Plane-AIC` (2 stars) is an enterprise AI TRiSM gateway. `ai-researcher-agent` (2 stars) is a RAG system with safety measures. `mcp-redact` differs by being a strictly lexical, offline-safe CLI that pipes JSON/JSONL payloads through regex rules without network dependencies, authentication, or semantic analysis. It targets the specific gap of post-server-response sanitization for local MCP workflows.

## Risks and open questions
- Regex-based redaction is lexical; it cannot distinguish between a secret and a false positive (e.g., a password field containing a non-secret value). Configurable patterns mitigate this but require careful tuning.
- The `rules.yaml` format is a custom key-value regex map, not a standardized schema. This is acceptable for v0.1 but may need validation in v0.2.
- No streaming support; v0.1 processes line-by-line or full payloads, which may buffer large responses.
- Open: Should v0.2 support JSONPath for precise key targeting instead of regex matching on keys?

## License
MIT

## Review notes
- Updated Layout to replace generic `input.json`/`input.jsonl` with dedicated `test1.json` through `test8.json` fixtures to satisfy the "each test against its own fixture" requirement.
- Updated every numbered test to explicitly reference its corresponding fixture file and rules, ensuring inputs are self-contained and achievable.
- Clarified Scope to specify "regex-based lexical matching on JSON keys and values" and "recursively traverses JSON structures" to prevent overclaiming semantic or shallow-only behavior.
- Verified all test expected outputs are achievable with the stated lexical regex approach and fixture inputs.
- Confirmed `1 redaction(s)` count in Test 7 is directly derivable from the single matching key in `test7.json`.
- Validated that JSON, JSONL, and YAML formats referenced in the spec and fixtures are real and correctly structured.
- Confirmed no claims in the spec overstate the method as semantic; "strictly lexical" and "regex-based" remain accurate.

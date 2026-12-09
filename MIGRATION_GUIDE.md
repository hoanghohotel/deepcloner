# Migration Guide: DeepCloner v1.x -> v2.0.0 (Next Generation)

DeepCloner `2.0.0` is **backward compatible** with all existing `scripts/*.py`, `scripts/*.mjs`, `universal_installer.py`, and browser companion extension workflows. Every prior standalone CLI script continues to function unchanged while gaining a unified SQLite session core, local `stdio` MCP server, deep JS AST engine, and measured token optimization.

---

## 1. Existing Commands (Unchanged)

All v1.x commands work exactly as before:
```bash
python universal_installer.py install --platform codex,claude,gemini,opencode --project .
python universal_installer.py doctor --platform codex,claude,gemini,opencode --project .
python scripts/plan.py https://example.com --mode foundation --out run
python scripts/blueprint.py reviewed-capture.json --out my-blueprint
python scripts/verify.py --run-dir run --mode foundation
```

## 2. Adopting the Unified Core & CLI (`scripts/deepcloner_cli.py`)

Instead of managing scattered loose JSON files manually, you can create retained workspace sessions backed by `.deepcloner/core.sqlite` and SHA-256 content-addressed blobs:

```bash
# Check runtime capabilities (Python/Node/Playwright/optional REA)
python scripts/deepcloner_cli.py assess-access --json '{"target_url":"https://example.com/"}'

# Create a persistent session
python scripts/deepcloner_cli.py inspect-session --json '{"action":"create","target_url":"https://example.com/","mode":"selective"}'

# Analyze local JS/TS/JSX source directory statically (zero execution)
python scripts/deepcloner_cli.py analyze-javascript --json '{"session_id":"sess-...","source_dir":"./src","detail":"summary"}'

# Trace a UI feature across components, event handlers, and network APIs
python scripts/deepcloner_cli.py trace-feature --json '{"session_id":"sess-...","feature_query":"checkout"}'

# Seal and diff snapshots across iterations
python scripts/deepcloner_cli.py compare-snapshots --json '{"action":"create","session_id":"sess-...","label":"before"}'
```

## 3. Enabling the DeepCloner MCP Server

Install project MCP configurations non-destructively alongside skill files:

```bash
python universal_installer.py install --platform claude,codex,cursor,gemini --project . --mcp
python universal_installer.py mcp-doctor --platform claude,codex,cursor,gemini --project .
```

Recommended startup profile: `--profile hot-cold` (default when using `--mcp`). This starts with `5` hot core tools and loads the remaining `9` specialized tools dynamically via `discover_tools`, reducing startup schema token overhead by **62.4%**.

## 4. Token Optimization Migration Tips

- Pass `"detail": "summary"` (or rely on `"detail": "auto"` with `byte_budget`) on large DOM, discovery, or JS AST calls.
- When `truncated: true`, read pages cleanly via `"inspect_evidence_view"` using the returned `"parentEvidenceId"`, `offset`, `limit`, and optional `feature_filter`.
- Repeated identical route discovery or JS AST runs hit the SHA-256 SQLite cache automatically (`cacheHit: true`).

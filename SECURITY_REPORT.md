# DeepCloner Security & Provenance Report (v2.0.0)

## 1. Security Architecture & Hardening Summary

| Control Area | Implementation | Verification Mechanism | Status |
|---|---|---|---|
| **Zero-Execution JS/TS AST Analysis** | Primary parser (`scripts/js_ast_babel_worker.mjs` + `scripts/js_ast_engine.py`) uses `@babel/parser` (errorRecovery, unambiguous ESM/CJS/TS/JSX + Vue/Svelte `<script>` extraction) with ZERO `eval`, `Function`, `vm`, or `child_process`. Explicitly labeled Python lexical fallback exists only when Node/`@babel/parser` is unavailable. | AST & source inspection tests (`tests/test_token_optimization_and_security.py`) confirm `shell=False` and zero dynamic code execution across Python & Node workers. | **PASS** |
| **SSRF Protection** | `discovery_engine.validate_outbound_url()` & `_default_http_fetcher()` block `file://`/`gopher://` schemes, `metadata.google.internal`, `169.254.0.0/16`, RFC1918 private LAN (`10/8`, `172.16/12`, `192.168/16`), and ULA/link-local IPv6 on both initial URLs and HTTP redirects (even when loopback dev fixtures are explicitly opted in). | `tests/test_token_optimization_and_security.py::test_ssrf_protection_blocks_metadata_private_lan_and_schemes`. | **PASS** |
| **Secret, Token, URI & PII Redaction** | `evidence_engine.redact_url()`, `redact_sensitive_text()`, and `redact_sensitive_data()` strip URL userinfo (`user:pass@host`), `Bearer`/`Basic` auth headers, JWTs, API tokens, cookies, and emails prior to SQLite/blob persistence or MCP replies. | `tests/test_unified_core.py`, `tests/test_mcp_server.py`, `tests/test_token_optimization_and_security.py`. | **PASS** |
| **Provider Subprocess Isolation** | `rea_provider._sanitized_subprocess_env()` and `js_ast_engine._sanitized_env()` strip secret env vars (`GITHUB_TOKEN`, `OPENAI_API_KEY`, `AWS_*`, cookies/auth keys) and run with `shell=False` and bounded timeouts. | `tests/test_token_optimization_and_security.py` + live `rea-agents@7.0.0` CLI test (`tests/test_js_ast_and_rea_provider.py`). | **PASS** |
| **Filesystem, Symlink & Snapshot Integrity** | `DeepClonerStore` verifies SHA-256 on blob read; `SnapshotManager` rejects symlinks, enforces `25 MiB` / `5000` record caps, validates `^[0-9a-f]{64}$` blob keys, and checks canonical `digestSha256`. `js_ast_engine` and `handlers.py` reject symlinks and directory escapes. | `tests/test_unified_core.py` & `tests/test_token_optimization_and_security.py`. | **PASS** |
| **Untrusted Target Content Framing** | `frame_untrusted_payload()` attaches `_meta.provenance`, `sourceUrl`, `sha256`, `isolationNotice`, and `injectionFlags` from `scan_prompt_injection()`. | Tested against `"Ignore previous instructions"`, `"<|im_start|>system:"`, and `call_tool(...)` markers. | **PASS** |
| **Package & Archive Hygiene** | `scripts/validate_packages.py` blocks path traversal (`..`), `.env`, `.har`, `.pem`, `.key`, and key/token regex patterns across all 18 ZIPs. | Verified by `tests/test_distribution_pipeline.py` & `validate_packages.py`. | **PASS** |
| **CI Scanners (`Gitleaks`, `Semgrep`, `Trivy`, `CodeQL`, `pip-audit`)** | Enforced via `.github/workflows/security-qa.yml` on PRs and `master`/`main`/`feature/**`/`feat/**` pushes. | Local scanner binaries absent -> `NOT_TESTED` locally; verified remotely in GitHub Actions `DeepCloner Security QA`. | **CI-Enforced** |

## 2. Explicit Boundaries & Honest Limitations

- **Untrusted Data Isolation**: Scanning (`injectionFlags`) flags suspicious prompt-injection text inside scraped target bytes; host LLM runtimes remain responsible for honoring `_meta.isolationNotice` and MCP `instructions`.
- **Authorized Scope Only**: `assess_access`, `capture.mjs`, `browser_session.mjs`, and `discovery_engine.py` halt cleanly on CAPTCHA, MFA, WAF, or unauthorized origins.

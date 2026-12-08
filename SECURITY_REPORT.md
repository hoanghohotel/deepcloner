# DeepCloner Security & Provenance Report (v2.0.0)

## 1. Security Architecture Summary

| Control Area | Implementation | Verification Mechanism | Status |
|---|---|---|---|
| **Zero-Execution JS Analysis** | `scripts/js_ast_engine.py` uses pure-Python lexical/comment-stripped pattern parsing without `eval`, `exec`, `compile`, `new Function`, or `subprocess`. | AST static inspection test (`tests/test_token_optimization_and_security.py`) confirms zero `subprocess` imports and zero dynamic execution calls. | **PASS** |
| **Secret, Token & PII Redaction** | `evidence_engine.redact_url()`, `redact_sensitive_text()`, and `redact_sensitive_data()` run automatically before persisting any session, evidence, job checkpoint, cache entry, or MCP response. | `tests/test_unified_core.py` & `tests/test_mcp_server.py` (including live stdio MCP subprocess session test). | **PASS** |
| **Untrusted Target Content Framing** | `deepcloner_core.store.frame_untrusted_payload()` attaches `_meta.provenance`, `sourceUrl`, `sha256`, `isolationNotice`, and `injectionFlags` from `scan_prompt_injection()`. | Tested against injected `"Ignore previous instructions"`, `"<|im_start|>system:"`, and `call_tool(...)` payloads in `tests/test_unified_core.py` and `tests/test_token_optimization_and_security.py`. | **PASS** |
| **Content-Addressed Integrity** | Immutable blobs verified by SHA-256 on read (`get_blob_bytes`), snapshots verified against canonical `digestSha256` and embedded blob hashes on import. | Tamper tests in `tests/test_unified_core.py` raise `ErrorTag.INTEGRITY_ERROR` on modified blobs or snapshots. | **PASS** |
| **Workflow & Access Control Refusal** | `WorkflowEngine` halts stages `> 1` when Stage 1 is `BLOCKED`; `auth_session_engine.py` refuses CAPTCHA/MFA/WAF bypass and rejects in-repo session credential storage paths. | `tests/test_unified_core.py` & `tests/test_discovery_interaction_auth_network.py`. | **PASS** |
| **Package & Archive Hygiene** | `scripts/validate_packages.py` blocks path traversal (`..`), `.env`, `.har`, `.pem`, `.key`, `AKIA*`, `ghp_*`, `sk-*`, `xox*` keys across all 18 ZIPs. | Verified by `tests/test_distribution_pipeline.py` and `validate_packages.py`. | **PASS** |
| **External Scanners (CodeQL/Gitleaks/Semgrep/Trivy)** | Enforced in GitHub Actions workflow `.github/workflows/security-qa.yml`. | Not executed locally where scanner binaries are absent (`NOT_TESTED` in local `quality_gate.py`). | **NOT_TESTED (Local)** |

## 2. Explicit Boundaries & Honest Limitations

- **Untrusted Data Isolation**: Scanning (`injectionFlags`) alerts agents and callers to suspicious prompt-injection patterns in scraped DOM/JS strings; host AI models remain responsible for honoring the MCP `instructions` and `_meta.isolationNotice` boundaries.
- **Authorized Scope Only**: `assess_access`, `capture.mjs`, `browser_session.mjs`, and `discovery_engine.py` remain restricted to explicitly permitted origins and stop cleanly when authentication, CAPTCHA, MFA, or WAF controls are encountered.
- **No Native Exploit/Binary Instrumentation**: DeepCloner inspects authorized client web/DOM/CSS/JS/source-map evidence and never bundles bypass exploits or offensive binary analysis tools.

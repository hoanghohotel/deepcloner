# DeepCloner MCP Tools & Shared Contract Reference

- **Catalog Digest (SHA-256)**: `b1367062b8d33e3c45546af33e81222ee31649948b90ad2960aab744b225718a`
- **Total Contracts**: `14`
- **Hot Startup Tools (`profile=hot-cold`)**: `5` (`assess_access, discover_tools, inspect_evidence_view, inspect_session, search_evidence`)
- **Default Transport**: Local `stdio` JSON-RPC 2.0 (`python scripts/mcp_server.py` or `python scripts/deepcloner_cli.py mcp-serve`)

| Tool Name | CLI Command | Family | Startup Profile | Target Content Provenance | Read-Only |
|---|---|---|---|---|---|
| `inspect_session` | `inspect-session` | `session` | hot | internal | `False` |
| `search_evidence` | `search-evidence` | `session` | hot | untrusted-framed | `True` |
| `inspect_evidence_view` | `inspect-evidence-view` | `session` | hot | untrusted-framed | `True` |
| `discover_tools` | `discover-tools` | `catalog` | hot | internal | `True` |
| `assess_access` | `assess-access` | `discovery` | hot | internal | `True` |
| `discover_routes` | `discover-routes` | `discovery` | cold (via `discover_tools`) | untrusted-framed | `False` |
| `capture_browser` | `capture-browser` | `capture` | cold (via `discover_tools`) | untrusted-framed | `False` |
| `analyze_design` | `analyze-design` | `analysis` | cold (via `discover_tools`) | untrusted-framed | `False` |
| `analyze_javascript` | `analyze-javascript` | `analysis` | cold (via `discover_tools`) | untrusted-framed | `False` |
| `inspect_network` | `inspect-network` | `analysis` | cold (via `discover_tools`) | untrusted-framed | `False` |
| `trace_feature` | `trace-feature` | `analysis` | cold (via `discover_tools`) | untrusted-framed | `True` |
| `compare_snapshots` | `compare-snapshots` | `session` | cold (via `discover_tools`) | internal | `False` |
| `generate_blueprint` | `generate-blueprint` | `reconstruction` | cold (via `discover_tools`) | untrusted-framed | `False` |
| `verify_reconstruction` | `verify-reconstruction` | `verification` | cold (via `discover_tools`) | internal | `False` |

## Detailed Contract Specifications

### `inspect_session` (`cli: inspect-session`)

Create, open, list, check workflow stages, or advance verified stage transitions in a retained SQLite analysis session.

- **Family**: `session`
- **Required Inputs**: `action`
- **Input Properties**: `action, evidence_ids, fidelity, job_id, limit, mode, notes, operation, progress_message, progress_pct, session_id, stage_num, target_url, to_status`

### `search_evidence` (`cli: search-evidence`)

Search retained evidence records in a session by kind, keyword, or verification status with deterministic pagination.

- **Family**: `session`
- **Required Inputs**: `session_id`
- **Input Properties**: `kind, limit, offset, query, session_id, verification_status`

### `inspect_evidence_view` (`cli: inspect-evidence-view`)

Inspect retained evidence payload under token-budget delivery ('summary', 'page', 'complete', or 'auto') with feature filtering.

- **Family**: `session`
- **Required Inputs**: `evidence_id`
- **Input Properties**: `byte_budget, collection_key, detail, evidence_id, feature_filter, limit, offset`

### `discover_tools` (`cli: discover-tools`)

Progressive tool catalog search & schema loader. Search cold tools by keyword or supply exact names to activate them for this MCP connection.

- **Family**: `catalog`
- **Required Inputs**: `none`
- **Input Properties**: `limit, names, offset, query`

### `assess_access` (`cli: assess-access`)

Inspect host runtime capabilities (Python/Node/Playwright/REA) and evaluate authorized target scope without bypassing controls.

- **Family**: `discovery`
- **Required Inputs**: `target_url`
- **Input Properties**: `auth_mode, session_id, target_url`

### `discover_routes` (`cli: discover-routes`)

Analyze HTML pages or pre-collected URL sets via DeepCloner discovery engine to infer route patterns, templates, and navigation graphs.

- **Family**: `discovery`
- **Required Inputs**: `session_id, pages`
- **Input Properties**: `base_url, byte_budget, detail, pages, session_id`

### `capture_browser` (`cli: capture-browser`)

Ingest reviewed browser companion captures or DOM/CSS snapshots into content-addressed storage and validate Stage 9 completeness.

- **Family**: `capture`
- **Required Inputs**: `session_id`
- **Input Properties**: `byte_budget, capture_json, capture_path, detail, session_id`

### `analyze_design` (`cli: analyze-design`)

Extract design tokens, typography, color roles, and component specs with hard isolation between Mode A (faithful) and Mode B (design_inspired).

- **Family**: `analysis`
- **Required Inputs**: `session_id, capture`
- **Input Properties**: `capture, design_mode, detail, profile_name, session_id`

### `analyze_javascript` (`cli: analyze-javascript`)

Perform zero-execution static AST/module/component/event/network analysis on JavaScript/TS/JSX bundles, optional source maps, and optional REA provider enrichment.

- **Family**: `analysis`
- **Required Inputs**: `session_id`
- **Input Properties**: `byte_budget, detail, files, max_bytes_per_file, max_files, semantic_analysis, session_id, source_dir, use_fallback, use_rea_provider`

### `inspect_network` (`cli: inspect-network`)

Classify REST/GraphQL/WebSocket request observations, redact secrets/PII, and store API inventory + data dependencies.

- **Family**: `analysis`
- **Required Inputs**: `session_id, requests`
- **Input Properties**: `detail, requests, session_id`

### `trace_feature` (`cli: trace-feature`)

Trace a user-facing feature across the SQLite relationship graph linking UI triggers, handlers, modules, API calls, and evidence IDs.

- **Family**: `analysis`
- **Required Inputs**: `session_id, feature_query`
- **Input Properties**: `detail, feature_query, max_depth, session_id`

### `compare_snapshots` (`cli: compare-snapshots`)

Create, export, import (with SHA-256 tamper verification), or structurally diff immutable session snapshots.

- **Family**: `session`
- **Required Inputs**: `action`
- **Input Properties**: `action, base_snapshot_id, file_path, label, session_id, snapshot_id, target_snapshot_id`

### `generate_blueprint` (`cli: generate-blueprint`)

Generate traceable component/route/architecture blueprint from retained capture evidence without inventing backend internals.

- **Family**: `reconstruction`
- **Required Inputs**: `session_id`
- **Input Properties**: `capture, detail, project_dir, session_id`

### `verify_reconstruction` (`cli: verify-reconstruction`)

Run functional equivalence, design-token/selector alignment, a11y, security redaction, and final quality gates.

- **Family**: `verification`
- **Required Inputs**: `session_id, original_capture, reconstructed_capture`
- **Input Properties**: `expected_interactions, expected_routes, original_capture, reconstructed_capture, session_id, strict`

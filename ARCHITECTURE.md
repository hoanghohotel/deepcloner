# DeepCloner Architecture (v2.0.0 — Next Generation)

## Overview

DeepCloner is a local-first, offline-capable, website-agnostic **Evidence-Driven Website Analysis, Reconstruction, and Verification Platform** shared across **12 AI coding agent platforms** and **4 MV3 browser companion extensions**.

Its layered Next-Generation architecture adapts MIT-licensed architectural patterns from [morluto/rea](https://github.com/morluto/rea) (`Copyright (c) 2026 morluto`) while preserving 100% compatibility with DeepCloner's 17-stage execution contract, 4 reconstruction modes (`foundation`, `selective`, `full`, `extend`), i18n-first scaffolding, visual/multi-device verification, and zero paid external API requirement.

## Architectural Flow

```
  [ AI Agent Clients (Claude, Codex, Gemini, Cursor, OpenCode, etc.) ]
             |                                      |
       stdio JSON-RPC 2.0                      CLI Invocation
             |                                      |
             v                                      v
  [ scripts/mcp_server.py ]              [ scripts/deepcloner_cli.py ]
             \                                      /
              +--> [ deepcloner_core/contracts.py ] <-- Single Contract Registry + SHA-256 Digest
                            |
                            v
               [ deepcloner_core/handlers.py ] (ToolDispatcher)
                 /          |           |            \
                v           v           v             v
       [ Core State ]  [ Analysis ]  [ Design/UI ]  [ Verification ]
       - store.py       - js_ast     - design_intel - equivalence_verifier
       - workflow.py    - rea_prov   - i18n_scaffold - component_visual_diff
       - snapshots.py   - discovery  - adaptive_ui  - quality_gate / verify
       - token_budget   - network    - asset_pipe   - autonomous_qa
```

## Subsystems

1. **Unified Core (`scripts/deepcloner_core/`)**:
   - **`store.py`**: Local SQLite index (`.deepcloner/core.sqlite`, WAL mode + foreign keys) paired with content-addressed SHA-256 blob storage (`.deepcloner/blobs/<prefix>/<sha256>.blob`). Stores retained `sessions`, `blobs`, `evidence`, relationship `edges`, resumable `jobs` (progress checkpoints + cooperative cancellation), incremental SHA-256 `cache`, `snapshots`, and `stage_transitions`.
   - **`errors.py`**: Structured tagged errors (`AUTH_BLOCKED`, `CAPABILITY_MISSING`, `VALIDATION_ERROR`, `RESOURCE_LIMIT`, `CANCELLED`, `STATE_TRANSITION_ERROR`, `INTEGRITY_ERROR`, `NOT_FOUND`, `INTERNAL_ERROR`) with automatic secret redaction and recovery hints.
   - **`workflow.py`**: Executable 17-stage state machine enforcing Stage 1 access-block freezing, Stage 9 completeness gating before reconstruction, and Stage 16 independent verification gating before delivery.
   - **`snapshots.py`**: Immutable sealed snapshot export/import with SHA-256 tamper detection and structural diff (`compare_snapshots`).
   - **`token_budget.py`**: Context/token delivery optimizer (`ESTIMATED_JSON_BYTES_PER_TOKEN = 3`) converting oversized inline payloads into retained evidence + compact `summary` or paginated `page` views + feature-scoped slicing + continuation parameters.
   - **`contracts.py` & `handlers.py`**: Single contract definition driving MCP JSON Schemas, CLI subcommands, `MCP_TOOLS.md`, and deterministic `catalog_digest_sha256()`.

2. **MCP Server, Unified CLI & Doctor (`scripts/mcp_server.py`, `scripts/deepcloner_cli.py`, `scripts/mcp_doctor.py`)**:
   - Zero-dependency Python stdlib `stdio` JSON-RPC 2.0 MCP server supporting both `full` and progressive `hot-cold` (`discover_tools`) tool loading.
   - `mcp_doctor.py` spawns a live stdio server subprocess, validates `initialize`, `tools/list`, catalog SHA-256 parity, progressive discovery, live redaction, and error handling, plus non-destructive MCP client config installation/checking in `universal_installer.py`.

3. **Deep Analysis & Optional REA Provider (`scripts/js_ast_engine.py`, `scripts/rea_provider.py`, `scripts/equivalence_verifier.py`)**:
   - Zero-execution static JS/TS/JSX/Vue/Svelte AST/lexical analyzer extracting module dependency graphs, framework/store signals, React/Vue components & hooks, DOM/JSX/Vue event listeners, network endpoints, route hints, and authorized v3 `.map` source maps under explicit resource bounds (`COMPLETE` vs `PARTIAL`).
   - Strictly optional REA provider wrapper (`rea_provider.py`) with version/capability probing and graceful fallback to native analysis (`NOT_AVAILABLE`).

4. **Preserved Domain Modules (`scripts/`)**:
   - `evidence_engine.py`, `discovery_engine.py`, `interaction_engine.py`, `auth_session_engine.py`, `network_intel.py`, `design_intel.py`, `asset_pipeline.py`, `device_profiles.py`, `adaptive_ui.py`, `a11y_perf_intel.py`, `architecture_intel.py`, `autonomous_qa.py`, `component_visual_diff.py`, `visual_repair_loop.py`, `cross_device_visual_qa.py`, `i18n_catalog.py`, `i18n_scaffold.py`, `check_i18n.py`, `blueprint.py`, `quality_gate.py`, `output_contract.py`, `verify.py`.

5. **Third-Party & Open-Source Attribution**:
   - Design profile presets in `adapters/design-profiles/registry.json` adapt MIT concepts from `VoltAgent/awesome-design-md`.
   - Core architectural patterns (content-addressed snapshots, progressive hot-cold MCP catalog, catalog digest doctor, byte/token agent result budgets, untrusted-content provenance framing, and bounded static JS graph semantics) adapt MIT-licensed engineering patterns from `morluto/rea` (`Copyright (c) 2026 morluto`).

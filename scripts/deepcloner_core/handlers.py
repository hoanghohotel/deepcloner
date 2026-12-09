"""Shared contract-backed execution dispatcher for DeepCloner CLI and MCP Server."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import sys
import threading
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import agent_runtime  # noqa: E402
import architecture_intel  # noqa: E402
import blueprint  # noqa: E402
import design_intel  # noqa: E402
import discovery_engine  # noqa: E402
import equivalence_verifier  # noqa: E402
import evidence_completeness  # noqa: E402
import evidence_engine  # noqa: E402
import js_ast_engine  # noqa: E402
import network_intel  # noqa: E402
import rea_provider  # noqa: E402

from .contracts import (
    CONTRACTS_BY_NAME,
    HOT_TOOL_NAMES,
    TOOL_CONTRACTS,
    catalog_digest_sha256,
    validate_tool_arguments,
)
from .errors import CancellationToken, DeepClonerError, ErrorTag
from .snapshots import SnapshotManager, assert_no_symlink_components, compare_snapshots
from .store import DeepClonerStore, sha256_json
from .token_budget import DEFAULT_AGENT_BYTE_BUDGET, TokenBudgetManager
from .workflow import WorkflowEngine


class ToolDispatcher:
    """Executes every DeepCloner contract against a single workspace store cleanly."""

    def __init__(self, workspace: str | Path, *, profile: str = "full", byte_budget: int = DEFAULT_AGENT_BYTE_BUDGET) -> None:
        self.workspace = Path(workspace).resolve()
        self.store = DeepClonerStore(self.workspace)
        self.workflow = WorkflowEngine(self.store)
        self.snapshots = SnapshotManager(self.store)
        self.profile = profile if profile in ("full", "hot-cold") else "full"
        self.byte_budget = max(512, int(byte_budget))
        self._tls = threading.local()
        self._tools_lock = threading.Lock()
        self.activated_tools: set[str] = set(HOT_TOOL_NAMES) if self.profile == "hot-cold" else set(CONTRACTS_BY_NAME.keys())

    def advertised_contracts(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        with self._tools_lock:
            active = set(self.activated_tools)
        for c in TOOL_CONTRACTS:
            if self.profile == "hot-cold" and c.name not in active:
                continue
            out.append({
                "name": c.name,
                "description": c.description,
                "inputSchema": c.input_schema,
                "annotations": {
                    "readOnlyHint": c.read_only,
                    "idempotentHint": c.read_only,
                    "openWorldHint": False,
                },
            })
        return out

    def dispatch(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        cancel_token: CancellationToken | None = None,
    ) -> dict[str, Any]:
        if cancel_token is not None:
            cancel_token.check_cancelled()
            cancel_token.report_progress(0, total=100, message=f"Starting {name}")
        contract = CONTRACTS_BY_NAME.get(name)
        if not contract:
            raise DeepClonerError(ErrorTag.NOT_FOUND, f"Unknown tool: {name!r}")
        args = dict(arguments or {})
        val_errors = validate_tool_arguments(contract, args)
        if val_errors:
            raise DeepClonerError(
                ErrorTag.VALIDATION_ERROR,
                f"Invalid arguments for {name}: {'; '.join(val_errors)}",
                recoverable=True,
                context={"tool": name, "errors": val_errors},
            )
        handler = getattr(self, f"_handle_{name}", None)
        if handler is None:
            raise DeepClonerError(ErrorTag.INTERNAL_ERROR, f"Missing handler for {name}")
        self._tls.cancel_token = cancel_token
        try:
            result = handler(args)
        finally:
            self._tls.cancel_token = None
        if cancel_token is not None:
            cancel_token.check_cancelled()
            cancel_token.report_progress(100, total=100, message=f"Completed {name}")
        return result

    def _resolve_workspace_path(self, raw_path: str | Path) -> Path:
        p = Path(raw_path)
        candidate = p if p.is_absolute() else (self.workspace / p)
        assert_no_symlink_components(candidate)
        resolved = candidate.resolve()
        if not resolved.is_relative_to(self.workspace):
            raise DeepClonerError(
                ErrorTag.INTEGRITY_ERROR,
                f"Refusing path outside configured workspace boundary: {p.name}",
            )
        return resolved

    def _deliver_budgeted(self, payload: Any, *, evidence_id: str, detail: str = "auto", byte_budget: int | None = None) -> dict[str, Any]:
        budget = max(512, int(byte_budget)) if byte_budget else self.byte_budget
        return TokenBudgetManager(byte_budget=budget).deliver(
            payload,
            detail=detail,
            evidence_id=evidence_id,
        )

    def _handle_inspect_session(self, args: dict[str, Any]) -> dict[str, Any]:
        action = args["action"]
        if action == "create":
            target_url = args.get("target_url")
            if not target_url:
                raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "target_url is required for action='create'")
            sess = self.store.create_session(
                target_url,
                mode=args.get("mode", "foundation"),
                fidelity=args.get("fidelity", "strict"),
                session_id=args.get("session_id"),
            )
            return {"status": "OK", "session": sess}
        if action == "list":
            return {"status": "OK", "sessions": self.store.list_sessions(limit=args.get("limit", 50))}
        sid = args.get("session_id")
        if not sid:
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, f"session_id is required for action={action!r}")
        if action == "get":
            return {"status": "OK", "session": self.store.get_session(sid), "cacheStats": self.store.cache_stats()}
        if action == "workflow_status":
            return {"status": "OK", **self.workflow.summary(sid)}
        if action == "jobs":
            return {"status": "OK", "sessionId": sid, "resumableJobs": self.store.list_resumable_jobs(sid)}
        if action == "job_create":
            op = args.get("operation") or "analysis_job"
            return {"status": "OK", "job": self.store.create_job(sid, op, job_id=args.get("job_id"))}
        if action == "job_progress":
            jid = args.get("job_id")
            if not jid:
                raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "job_id is required for action='job_progress'")
            job = self.store.update_job_progress(
                jid,
                progress_pct=args.get("progress_pct", 0),
                message=args.get("progress_message", "progress update"),
            )
            return {"status": "OK", "job": job}
        if action == "job_cancel":
            jid = args.get("job_id")
            if not jid:
                raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "job_id is required for action='job_cancel'")
            self.store.request_cancel(jid)
            cancelled = self.store.cancel_job(jid, reason=args.get("notes") or "Cancelled via MCP client")
            return {"status": "OK", "job": cancelled}
        if action == "advance_stage":
            if "stage_num" not in args or "to_status" not in args:
                raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "stage_num and to_status are required for advance_stage")
            res = self.workflow.transition(
                sid,
                args["stage_num"],
                args["to_status"],
                evidence_ids=args.get("evidence_ids"),
                notes=args.get("notes", ""),
            )
            return {"status": "OK", **res}
        raise DeepClonerError(ErrorTag.VALIDATION_ERROR, f"Unsupported action: {action!r}")

    def _handle_search_evidence(self, args: dict[str, Any]) -> dict[str, Any]:
        return self.store.search_evidence(
            args["session_id"],
            kind=args.get("kind"),
            query=args.get("query"),
            verification_status=args.get("verification_status"),
            offset=args.get("offset", 0),
            limit=args.get("limit", 20),
        )

    def _handle_inspect_evidence_view(self, args: dict[str, Any]) -> dict[str, Any]:
        return self.store.inspect_evidence_view(
            args["evidence_id"],
            detail=args.get("detail", "auto"),
            byte_budget=args.get("byte_budget", self.byte_budget),
            offset=args.get("offset", 0),
            limit=args.get("limit", 20),
            collection_key=args.get("collection_key"),
            feature_filter=args.get("feature_filter"),
        )

    def _handle_discover_tools(self, args: dict[str, Any]) -> dict[str, Any]:
        names = args.get("names")
        query = (args.get("query") or "").strip().lower()
        offset = max(0, int(args.get("offset", 0)))
        limit = max(1, min(20, int(args.get("limit", 5))))

        matched = []
        if names:
            for n in names:
                if n in CONTRACTS_BY_NAME:
                    c = CONTRACTS_BY_NAME[n]
                    matched.append(c)
                    with self._tools_lock:
                        self.activated_tools.add(c.name)
            page = matched
            next_offset = None
        else:
            words = [w for w in query.split() if w]
            scored = []
            for c in TOOL_CONTRACTS:
                hay = f"{c.name} {c.family} {c.description}".lower()
                if not words:
                    scored.append((0, c))
                else:
                    hits = sum(1 for w in words if w in hay)
                    if hits > 0:
                        scored.append((-hits, c))
            scored.sort(key=lambda pair: (pair[0], pair[1].name))
            matched = [c for _, c in scored]
            page = matched[offset : offset + limit]
            with self._tools_lock:
                for c in page:
                    self.activated_tools.add(c.name)
            next_offset = offset + len(page) if offset + len(page) < len(matched) else None

        with self._tools_lock:
            loaded_count = len(self.activated_tools)
        return {
            "profile": self.profile,
            "inventoryCount": len(TOOL_CONTRACTS),
            "loadedCount": loaded_count,
            "totalMatches": len(matched),
            "nextOffset": next_offset,
            "catalogDigestSha256": catalog_digest_sha256(),
            "tools": [
                {
                    "name": c.name,
                    "cliCommand": c.cli_command,
                    "family": c.family,
                    "description": c.description,
                    "inputSchema": c.input_schema,
                }
                for c in page
            ],
            "nextStep": "Call activated tools directly by name or refine query/names in discover_tools.",
        }

    def _handle_assess_access(self, args: dict[str, Any]) -> dict[str, Any]:
        target_url = evidence_engine.redact_url(args["target_url"])
        auth_mode = args.get("auth_mode", "public")
        caps = agent_runtime.detect_runtime_capabilities()
        rea_probe = rea_provider.probe_rea_capability()
        caps["reaProvider"] = rea_probe
        policy = {
            "targetUrl": target_url,
            "authMode": auth_mode,
            "automatedAllowed": auth_mode in ("public", "interactive", "resume") and caps["canAutomateBrowserCapture"],
            "fallbackMode": "manual_bundle" if not caps["canAutomateBrowserCapture"] else None,
            "antiBotBypassForbidden": True,
            "notes": "DeepCloner never bypasses logins, CAPTCHAs, MFA, or WAF gates.",
        }
        sid = args.get("session_id")
        ev_id = None
        if sid:
            ev = self.store.record_evidence(
                sid,
                kind="access_assessment",
                source="static_analysis",
                target_ref=target_url,
                summary=f"Access & runtime capability assessment ({auth_mode})",
                payload={"capabilities": caps, "accessPolicy": policy},
                untrusted_target=False,
            )
            ev_id = ev["evidenceId"]
        return {"evidenceId": ev_id, "capabilities": caps, "accessPolicy": policy}

    def _handle_discover_routes(self, args: dict[str, Any]) -> dict[str, Any]:
        sid = args["session_id"]
        self.store.get_session(sid)
        pages_in = args["pages"]
        base_url = str(args.get("base_url") or self.store.get_session(sid)["target_url"])

        cached = self.store.cache_get("discover_routes", {"base_url": base_url, "pages": pages_in})
        if cached is not None:
            result = cached
            cache_hit = True
        else:
            page_map: dict[str, dict[str, Any]] = {}
            for p in pages_in:
                url = str(p.get("url") or base_url)
                page_map[url] = {
                    "status": int(p.get("status", 200)),
                    "finalUrl": str(p.get("finalUrl") or url),
                    "contentType": str(p.get("contentType") or "text/html"),
                    "body": str(p.get("html") or p.get("body") or ""),
                }
            result = discovery_engine.discover_website(
                base_url,
                fetcher=lambda u: page_map.get(u, {"status": 404, "finalUrl": u, "contentType": "text/html", "body": ""}),
            )
            self.store.cache_put("discover_routes", {"base_url": base_url, "pages": pages_in}, result, session_id=sid)
            cache_hit = False

        ev = self.store.record_evidence(
            sid,
            kind="route_discovery",
            source="playwright_runtime",
            target_ref=base_url,
            summary=f"Discovered {len(result.get('pages', []))} route(s)",
            payload=result,
        )
        for edge in result.get("edges", []):
            self.store.add_edge(
                sid,
                from_node=f"route:{evidence_engine.redact_url(str(edge.get('from', '')))}",
                to_node=f"route:{evidence_engine.redact_url(str(edge.get('to', '')))}",
                relation="links_to",
                evidence_id=ev["evidenceId"],
            )
        budgeted = self._deliver_budgeted(
            result,
            evidence_id=ev["evidenceId"],
            detail=args.get("detail", "auto"),
            byte_budget=args.get("byte_budget"),
        )
        return {"evidenceId": ev["evidenceId"], "cacheHit": cache_hit, **budgeted}

    def _handle_capture_browser(self, args: dict[str, Any]) -> dict[str, Any]:
        sid = args["session_id"]
        self.store.get_session(sid)
        raw = args.get("capture_json")
        if raw is None and args.get("capture_path"):
            p = self._resolve_workspace_path(args["capture_path"])
            if not p.is_file():
                raise DeepClonerError(ErrorTag.NOT_FOUND, f"Capture file not found: {p}")
            if p.stat().st_size > 25 * 1024 * 1024:
                raise DeepClonerError(ErrorTag.RESOURCE_LIMIT, "capture_path exceeds 25 MiB limit")
            raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "Provide capture_json object or valid capture_path")

        records = raw.get("records") if isinstance(raw.get("records"), list) else [raw]
        comp = evidence_completeness.evaluate_completeness(records)
        ev = self.store.record_evidence(
            sid,
            kind="browser_capture",
            source="dom_inspector",
            target_ref=str(raw.get("url") or self.store.get_session(sid)["target_url"]),
            summary=f"Browser capture ({len(records)} record(s), completeness={comp['status']})",
            payload={"capture": raw, "completeness": comp},
        )
        budgeted = self._deliver_budgeted(
            {"completeness": comp, "records": records},
            evidence_id=ev["evidenceId"],
            detail=args.get("detail", "auto"),
            byte_budget=args.get("byte_budget"),
        )
        return {"evidenceId": ev["evidenceId"], "completenessStatus": comp["status"], **budgeted}

    def _handle_analyze_design(self, args: dict[str, Any]) -> dict[str, Any]:
        sid = args["session_id"]
        self.store.get_session(sid)
        capture = args["capture"]
        mode = args.get("design_mode", "faithful")
        records = capture.get("records") if isinstance(capture.get("records"), list) else [capture]
        try:
            res = design_intel.build_design_intelligence(
                mode=mode,
                records=records,
                profile_id=args.get("profile_name"),
            )
        except ValueError as exc:
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, str(exc), recoverable=True) from exc

        ev = self.store.record_evidence(
            sid,
            kind="design_intelligence",
            source="dom_inspector",
            target_ref=str(capture.get("url") or "/"),
            summary=f"Design intelligence extracted (mode={mode})",
            payload=res,
        )
        budgeted = self._deliver_budgeted(res, evidence_id=ev["evidenceId"], detail=args.get("detail", "auto"))
        return {"evidenceId": ev["evidenceId"], "designMode": mode, **budgeted}

    @staticmethod
    def _compute_js_source_digest(*, files: list[dict[str, Any]] | None, source_dir: str | None) -> str:
        """Compute deterministic content digest for inline files or source_dir tree."""
        if files:
            normalized_files = []
            for item in files:
                p = str(item.get("path") or "inline.js").replace("\\", "/").lstrip("/")
                content_bytes = str(item.get("content") or "").encode("utf-8")
                normalized_files.append({
                    "path": p,
                    "size": len(content_bytes),
                    "sha256": hashlib.sha256(content_bytes).hexdigest(),
                })
            return sha256_json({"mode": "inline", "files": normalized_files})

        if not source_dir:
            return sha256_json({"mode": "empty"})

        root = Path(source_dir).resolve()
        if not root.is_dir():
            return sha256_json({"mode": "dir", "exists": False})

        entries: list[dict[str, Any]] = []
        skipped_dirs = {"node_modules", ".git", ".venv", "dist"}
        for fp in sorted(root.rglob("*")):
            if fp.is_symlink() or any(par.is_symlink() for par in fp.parents if par != root and root in par.parents):
                entries.append({"path": fp.name, "kind": "symlink_rejected"})
                continue
            if not fp.is_file():
                continue
            resolved_fp = fp.resolve()
            if not resolved_fp.is_relative_to(root):
                entries.append({"path": fp.name, "kind": "outside_root_rejected"})
                continue
            rel = resolved_fp.relative_to(root).as_posix()
            if any(part in skipped_dirs for part in Path(rel).parts):
                continue
            h = hashlib.sha256()
            size = 0
            with resolved_fp.open("rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    size += len(chunk)
                    h.update(chunk)
            entries.append({"path": rel, "kind": "file", "size": size, "sha256": h.hexdigest()})
        return sha256_json({"mode": "dir", "exists": True, "entries": entries})

    def _handle_analyze_javascript(self, args: dict[str, Any]) -> dict[str, Any]:
        sid = args["session_id"]
        self.store.get_session(sid)
        files = args.get("files")
        raw_source_dir = args.get("source_dir")
        source_dir: str | None = None
        if raw_source_dir:
            source_dir = str(self._resolve_workspace_path(raw_source_dir))
        if not files and not source_dir:
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "Provide 'files' array or 'source_dir' path")

        use_rea = bool(args.get("use_rea_provider", False))
        use_fallback = bool(args.get("use_fallback", False))
        max_files = int(args.get("max_files", js_ast_engine.MAX_JS_FILES))
        max_bytes_per_file = int(args.get("max_bytes_per_file", js_ast_engine.MAX_JS_BYTES_PER_FILE))
        semantic_analysis = str(args.get("semantic_analysis") or "structure-only")
        analysis_options = {
            "schema": js_ast_engine.SCHEMA_JS_ANALYSIS,
            "use_fallback": use_fallback,
            "max_files": max_files,
            "max_bytes_per_file": max_bytes_per_file,
            "semantic_analysis": semantic_analysis,
        }
        source_digest = self._compute_js_source_digest(files=files, source_dir=source_dir)
        cache_input: dict[str, Any] = {
            "source_dir": source_dir,
            "source_digest": source_digest,
            "analysis_options": analysis_options,
            "use_rea_provider": use_rea,
        }
        if use_rea:
            cache_input["rea_bin"] = str(os.environ.get("REA_CLI_BIN") or shutil.which("rea") or "")

        cached = self.store.cache_get("analyze_javascript", cache_input)
        rea_res: dict[str, Any] | None = None
        ct = getattr(self._tls, "cancel_token", None)
        if cached is not None:
            if isinstance(cached, dict) and cached.get("__cacheWrapper") == "analyze_javascript/v2":
                ast_res = copy.deepcopy(cached["ast"])
                rea_res = copy.deepcopy(cached.get("reaResult"))
            else:
                ast_res = copy.deepcopy(cached)
            cache_hit = True
        else:
            if ct is not None:
                ct.report_progress(35, total=100, message="Running Babel AST parser")
            ast_res = js_ast_engine.analyze_javascript_bundle(
                files=files,
                source_dir=source_dir,
                max_files=max_files,
                max_bytes_per_file=max_bytes_per_file,
                use_fallback=use_fallback,
                cancel_token=ct,
            )
            if use_rea:
                if ct is not None:
                    ct.report_progress(70, total=100, message="Querying REA provider")
                rea_res = rea_provider.enrich_javascript_with_rea(
                    source_dir,
                    semantic_analysis=semantic_analysis,
                    cancel_token=ct,
                )
                ast_res["reaProvider"] = {k: v for k, v in rea_res.items() if k != "normalizedEvidence"}
            self.store.cache_put(
                "analyze_javascript",
                cache_input,
                {"__cacheWrapper": "analyze_javascript/v2", "ast": ast_res, "reaResult": rea_res},
                session_id=sid,
            )
            cache_hit = False

        rea_ev_id = None
        if rea_res and rea_res.get("used"):
            rea_ev_id = rea_provider.retain_rea_evidence(self.store, sid, rea_res, target_ref=str(source_dir or "inline-bundle"))

        ev = self.store.record_evidence(
            sid,
            kind="javascript_ast",
            source="static_analysis",
            target_ref=str(source_dir or "inline-bundle"),
            summary=f"JS AST analysis ({ast_res['parserEngine']}, {ast_res['coverage']['analyzedFileCount']} file(s), status={ast_res['coverage']['status']})",
            payload=ast_res,
        )
        for edge in ast_res.get("edges", []):
            self.store.add_edge(
                sid,
                from_node=edge["from"],
                to_node=edge["to"],
                relation=edge["relation"],
                evidence_id=ev["evidenceId"],
            )
        budgeted = self._deliver_budgeted(
            ast_res,
            evidence_id=ev["evidenceId"],
            detail=args.get("detail", "auto"),
            byte_budget=args.get("byte_budget"),
        )
        return {
            "evidenceId": ev["evidenceId"],
            "reaEvidenceId": rea_ev_id,
            "parserEngine": ast_res["parserEngine"],
            "astBacked": ast_res["astBacked"],
            "cacheHit": cache_hit,
            "coverage": ast_res["coverage"],
            **budgeted,
        }

    def _handle_inspect_network(self, args: dict[str, Any]) -> dict[str, Any]:
        sid = args["session_id"]
        self.store.get_session(sid)
        res = network_intel.analyze_network_traffic(events=args["requests"])
        endpoints = res.get("endpoints") or []
        ev = self.store.record_evidence(
            sid,
            kind="network_inventory",
            source="network_observer",
            target_ref=self.store.get_session(sid)["target_url"],
            summary=f"Network analysis ({len(endpoints)} endpoint(s))",
            payload=res,
        )
        for ep in endpoints:
            self.store.add_edge(
                sid,
                from_node="route:/",
                to_node=f"api:{ep.get('method', 'GET')}:{ep.get('pathPattern', '/')}",
                relation="observes_endpoint",
                evidence_id=ev["evidenceId"],
            )
        budgeted = self._deliver_budgeted(res, evidence_id=ev["evidenceId"], detail=args.get("detail", "auto"))
        return {"evidenceId": ev["evidenceId"], "endpointCount": len(endpoints), **budgeted}

    def _handle_trace_feature(self, args: dict[str, Any]) -> dict[str, Any]:
        traced = self.store.trace_graph(
            args["session_id"],
            args["feature_query"],
            max_depth=args.get("max_depth", 4),
        )
        budgeted = self._deliver_budgeted(traced, evidence_id="", detail=args.get("detail", "auto"))
        return {"edgeCount": traced["edgeCount"], "coverage": traced["coverage"], **budgeted}

    def _handle_compare_snapshots(self, args: dict[str, Any]) -> dict[str, Any]:
        action = args["action"]
        if action == "create":
            sid = args.get("session_id")
            if not sid:
                raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "session_id required for action='create'")
            snap = self.snapshots.create_snapshot(sid, label=args.get("label", "checkpoint"))
            return {"status": "OK", "snapshotId": snap["snapshotId"], "digestSha256": snap["digestSha256"]}
        if action == "export":
            snap_id = args.get("snapshot_id")
            fp = args.get("file_path")
            if not snap_id or not fp:
                raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "snapshot_id and file_path required for export")
            safe_fp = self._resolve_workspace_path(fp)
            out = self.snapshots.export_snapshot(snap_id, safe_fp)
            return {"status": "OK", "exportedPath": str(out)}
        if action == "import":
            fp = args.get("file_path")
            if not fp:
                raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "file_path required for import")
            safe_fp = self._resolve_workspace_path(fp)
            res = self.snapshots.import_snapshot(safe_fp, target_session_id=args.get("session_id"))
            return {"status": "OK", **res}
        if action == "diff":
            b_id = args.get("base_snapshot_id")
            t_id = args.get("target_snapshot_id")
            if not b_id or not t_id:
                raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "base_snapshot_id and target_snapshot_id required for diff")
            diff = compare_snapshots(self.snapshots.get_snapshot(b_id), self.snapshots.get_snapshot(t_id))
            return {"status": "OK", **diff}
        raise DeepClonerError(ErrorTag.VALIDATION_ERROR, f"Unsupported snapshot action: {action!r}")

    def _handle_generate_blueprint(self, args: dict[str, Any]) -> dict[str, Any]:
        sid = args["session_id"]
        sess = self.store.get_session(sid)
        project_dir = args.get("project_dir")
        arch = architecture_intel.inspect_target_workspace(Path(project_dir)) if project_dir and Path(project_dir).is_dir() else {"detected": False}
        capture = args.get("capture") or {}
        if capture and capture.get("schema") == "deepcloner-browser-evidence/v1":
            bp = blueprint.generate([capture], sha=sess["target_identity_sha256"])
        else:
            bp = {
                "schema": "deepcloner-blueprint/v2",
                "targetUrl": sess["target_url"],
                "mode": sess["mode"],
                "architecture": arch,
                "observedSummary": evidence_engine.redact_sensitive_data(capture),
            }
        ev = self.store.record_evidence(
            sid,
            kind="blueprint",
            source="static_analysis",
            target_ref=sess["target_url"],
            summary="Architecture & component reconstruction blueprint",
            payload=bp,
        )
        budgeted = self._deliver_budgeted(bp, evidence_id=ev["evidenceId"], detail=args.get("detail", "auto"))
        return {"evidenceId": ev["evidenceId"], **budgeted}

    def _handle_verify_reconstruction(self, args: dict[str, Any]) -> dict[str, Any]:
        sid = args["session_id"]
        self.store.get_session(sid)
        res = equivalence_verifier.verify_functional_equivalence(
            args["original_capture"],
            args["reconstructed_capture"],
            expected_routes=args.get("expected_routes"),
            expected_interactions=args.get("expected_interactions"),
            strict=bool(args.get("strict", True)),
        )
        ev = self.store.record_evidence(
            sid,
            kind="equivalence_verification",
            source="visual_diff" if res["status"] == "PASS" else "static_analysis",
            target_ref=self.store.get_session(sid)["target_url"],
            summary=f"Functional equivalence verification: {res['status']}",
            payload=res,
            verification_status="VERIFIED" if res["status"] == "PASS" else "CONFLICTED",
            untrusted_target=False,
        )
        return {"evidenceId": ev["evidenceId"], **res}

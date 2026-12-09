"""Executable, Atomic 17-Stage Workflow State Machine enforcing Real Evidence & Quality Gates (DC-001)."""
from __future__ import annotations

import json
import threading
from typing import Any
from urllib.parse import urlsplit

from .errors import DeepClonerError, ErrorTag
from .store import DeepClonerStore, _utc_now

VERIFIED_ONLY_STAGES = frozenset({1, 9, 13, 14, 15, 16, 17})
MANDATORY_STAGE16_CATEGORIES: tuple[str, ...] = ("visual_diff", "equivalence_verification", "quality_gate")
INDEPENDENT_VERIFIER_SOURCES = frozenset({"visual_diff", "playwright_runtime", "static_analysis"})
UPSTREAM_ARTIFACT_KINDS: tuple[str, ...] = ("browser_capture", "dom_capture", "reconstruction_artifact", "route_discovery")

MODES = ("foundation", "selective", "full", "extend")

STAGES: tuple[dict[str, Any], ...] = (
    {"num": 1, "name": "authorization_and_scope", "requiredGate": True},
    {"num": 2, "name": "website_survey", "requiredGate": False},
    {"num": 3, "name": "route_discovery", "requiredGate": False},
    {"num": 4, "name": "independent_device_capture", "requiredGate": False},
    {"num": 5, "name": "dom_hierarchy_collection", "requiredGate": False},
    {"num": 6, "name": "css_layout_evidence", "requiredGate": False},
    {"num": 7, "name": "asset_font_icon_inventory", "requiredGate": False},
    {"num": 8, "name": "interaction_state_discovery", "requiredGate": False},
    {"num": 9, "name": "evidence_completeness_gate", "requiredGate": True},
    {"num": 10, "name": "blueprint_and_ai_bridge", "requiredGate": False},
    {"num": 11, "name": "architecture_selection", "requiredGate": False},
    {"num": 12, "name": "evidence_driven_reconstruction", "requiredGate": False},
    {"num": 13, "name": "component_level_verification", "requiredGate": False},
    {"num": 14, "name": "visual_repair_loop", "requiredGate": False},
    {"num": 15, "name": "functional_verification", "requiredGate": False},
    {"num": 16, "name": "independent_quality_gates", "requiredGate": True},
    {"num": 17, "name": "documentation_and_delivery", "requiredGate": True},
)

STAGE_BY_NUM = {s["num"]: s for s in STAGES}
VALID_TRANSITION_STATUSES = ("PENDING", "IN_PROGRESS", "PASS", "PARTIAL", "BLOCKED", "FAIL", "NOT_TESTED", "SKIPPED")

# Expected evidence kinds & sources per stage (forged/wrong-type evidence rejected).
STAGE_EVIDENCE_CONTRACT: dict[int, dict[str, set[str]]] = {
    1: {"kinds": {"access_assessment"}, "sources": {"static_analysis"}},
    2: {"kinds": {"route_discovery", "browser_capture", "access_assessment"}, "sources": {"playwright_runtime", "dom_inspector", "manual_bundle", "static_analysis"}},
    3: {"kinds": {"route_discovery", "browser_capture"}, "sources": {"playwright_runtime", "dom_inspector", "manual_bundle"}},
    4: {"kinds": {"browser_capture"}, "sources": {"dom_inspector", "playwright_runtime", "manual_bundle"}},
    5: {"kinds": {"browser_capture", "dom_capture", "dom_nodes"}, "sources": {"dom_inspector", "playwright_runtime", "manual_bundle"}},
    6: {"kinds": {"browser_capture", "design_intelligence"}, "sources": {"dom_inspector", "playwright_runtime", "manual_bundle"}},
    7: {"kinds": {"browser_capture", "asset_inventory", "design_intelligence"}, "sources": {"dom_inspector", "playwright_runtime", "manual_bundle", "static_analysis"}},
    8: {"kinds": {"browser_capture", "interaction_states", "javascript_ast"}, "sources": {"playwright_runtime", "dom_inspector", "manual_bundle", "static_analysis"}},
    9: {"kinds": {"browser_capture", "dom_capture"}, "sources": {"dom_inspector", "playwright_runtime", "manual_bundle"}},
    10: {"kinds": {"blueprint", "design_intelligence", "javascript_ast", "rea_javascript_application"}, "sources": {"static_analysis", "dom_inspector", "playwright_runtime"}},
    11: {"kinds": {"blueprint", "design_intelligence", "javascript_ast"}, "sources": {"static_analysis", "dom_inspector"}},
    12: {"kinds": {"blueprint", "reconstruction_artifact", "browser_capture"}, "sources": {"static_analysis", "dom_inspector", "playwright_runtime"}},
    13: {"kinds": {"visual_diff", "equivalence_verification", "browser_capture"}, "sources": {"visual_diff", "playwright_runtime", "static_analysis"}},
    14: {"kinds": {"visual_diff", "repair_loop"}, "sources": {"visual_diff", "static_analysis"}},
    15: {"kinds": {"equivalence_verification", "visual_diff"}, "sources": {"visual_diff", "playwright_runtime", "static_analysis"}},
    16: {"kinds": {"equivalence_verification", "quality_gate", "visual_diff"}, "sources": {"visual_diff", "playwright_runtime", "static_analysis"}},
    17: {"kinds": {"equivalence_verification", "quality_gate", "blueprint"}, "sources": {"visual_diff", "playwright_runtime", "static_analysis"}},
}

# Prerequisite stages that must already be PASS (or SKIPPED where allowed) before transitioning to PASS.
REQUIRED_PREDECESSORS: dict[int, tuple[int, ...]] = {
    1: (),
    2: (1,),
    3: (1, 2),
    4: (1, 3),
    5: (1, 4),
    6: (1, 5),
    7: (1, 5),
    8: (1, 5),
    9: (1, 3, 5),
    10: (1, 9),
    11: (1, 9, 10),
    12: (1, 9, 10, 11),
    13: (1, 9, 12),
    14: (1, 9, 13),
    15: (1, 9, 12, 13),
    16: (1, 9, 13, 15),
    17: (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16),
}

_WORKFLOW_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(db_path: str) -> threading.RLock:
    with _LOCKS_GUARD:
        return _WORKFLOW_LOCKS.setdefault(db_path, threading.RLock())


class WorkflowEngine:
    """Persisted atomic 17-stage state machine enforcing verified evidence and quality gates."""

    def __init__(self, store: DeepClonerStore) -> None:
        self.store = store
        self._lock = _lock_for(str(store.db_path))

    def _read_states_in_conn(self, conn: Any, session_id: str) -> dict[int, dict[str, Any]]:
        states = {
            s["num"]: {
                "stage": s["num"],
                "name": s["name"],
                "requiredGate": s["requiredGate"],
                "status": "PENDING",
                "gateStatus": "NOT_TESTED",
                "evidenceIds": [],
                "notes": "",
            }
            for s in STAGES
        }
        rows = conn.execute(
            "SELECT stage_num, to_status, gate_status, evidence_ids_json, notes, created_at FROM stage_transitions WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        for r in rows:
            num = int(r["stage_num"])
            if num in states:
                states[num]["status"] = r["to_status"]
                states[num]["gateStatus"] = r["gate_status"]
                states[num]["evidenceIds"] = json.loads(r["evidence_ids_json"])
                states[num]["notes"] = r["notes"]
                states[num]["updatedAt"] = r["created_at"]
        return states

    def get_stage_states(self, session_id: str) -> dict[int, dict[str, Any]]:
        self.store.get_session(session_id)
        with self._lock, self.store._connect() as conn:
            return self._read_states_in_conn(conn, session_id)

    def _verify_supplied_evidence(
        self,
        session_id: str,
        stage_num: int,
        evidence_ids: list[str],
        *,
        require_non_empty: bool,
    ) -> list[dict[str, Any]]:
        if require_non_empty and not evidence_ids:
            raise DeepClonerError(
                ErrorTag.STATE_TRANSITION_ERROR,
                f"Stage {stage_num} ({STAGE_BY_NUM[stage_num]['name']}) cannot transition to PASS without verified evidence IDs.",
                recoverable=True,
                recovery_hint="Execute the underlying capture/analysis/verification tool first and supply its evidenceId.",
            )
        contract = STAGE_EVIDENCE_CONTRACT[stage_num]
        loaded_records: list[dict[str, Any]] = []
        for eid in evidence_ids:
            try:
                rec = self.store.get_evidence(eid, include_payload=True)
            except DeepClonerError as exc:
                raise DeepClonerError(
                    ErrorTag.STATE_TRANSITION_ERROR,
                    f"Stage {stage_num} referenced missing or corrupt evidence {eid!r}: {exc.message}",
                    context={"evidenceId": eid, "innerTag": exc.tag.value},
                ) from exc
            if rec["sessionId"] != session_id:
                raise DeepClonerError(
                    ErrorTag.INTEGRITY_ERROR,
                    f"Cross-session evidence rejected: {eid!r} belongs to session {rec['sessionId']!r}, not {session_id!r}.",
                    context={"evidenceId": eid},
                )
            if rec["verificationStatus"] in ("CONFLICTED", "UNKNOWN"):
                raise DeepClonerError(
                    ErrorTag.STATE_TRANSITION_ERROR,
                    f"Evidence {eid!r} has status {rec['verificationStatus']!r} and cannot verify stage PASS.",
                    context={"evidenceId": eid},
                )
            if stage_num in VERIFIED_ONLY_STAGES and rec["verificationStatus"] != "VERIFIED":
                raise DeepClonerError(
                    ErrorTag.STATE_TRANSITION_ERROR,
                    f"Stage {stage_num} requires VERIFIED evidence, got {rec['verificationStatus']!r} ({eid!r}).",
                    context={"evidenceId": eid},
                )
            if rec["kind"] not in contract["kinds"] or rec["source"] not in contract["sources"]:
                raise DeepClonerError(
                    ErrorTag.VALIDATION_ERROR,
                    f"Evidence {eid!r} (kind={rec['kind']!r}, source={rec['source']!r}) is not valid proof for Stage {stage_num}.",
                    context={"evidenceId": eid, "expectedKinds": sorted(contract["kinds"])},
                )
            content = (rec.get("payload") or {}).get("content", {})
            prov = rec.get("provenance") or {}
            if stage_num in (13, 14, 15, 16):
                if rec["source"] not in INDEPENDENT_VERIFIER_SOURCES or prov.get("provenance") in ("manual_bundle", "UNTRUSTED_TARGET_CONTENT"):
                    raise DeepClonerError(
                        ErrorTag.STATE_TRANSITION_ERROR,
                        f"Stage {stage_num} requires independent verifier proof, rejecting {eid!r} ({rec['source']!r}).",
                        context={"evidenceId": eid},
                    )
                p_status = content.get("status") or content.get("overallStatus")
                if p_status != "PASS":
                    raise DeepClonerError(
                        ErrorTag.STATE_TRANSITION_ERROR,
                        f"Stage {stage_num} rejected evidence {eid!r} whose payload status is {p_status!r} (expected 'PASS').",
                        context={"evidenceId": eid, "payloadStatus": p_status},
                    )
            elif stage_num == 3:
                if content.get("status") in ("FAIL", "BLOCKED"):
                    raise DeepClonerError(
                        ErrorTag.STATE_TRANSITION_ERROR,
                        f"Stage 3 cannot PASS with {content.get('status')!r} route discovery {eid!r}.",
                        context={"evidenceId": eid},
                    )
            loaded_records.append(rec)
        return loaded_records

    def _compute_stage1_auth(self, session_id: str, records: list[dict[str, Any]], *, session_target_url: str = "") -> str:
        candidates = records
        if not candidates:
            search = self.store.search_evidence(session_id, kind="access_assessment", limit=50)
            candidates = [self.store.get_evidence(item["evidenceId"], include_payload=True) for item in search["items"]]
        if not candidates:
            return "BLOCKED"
        sess_origin = urlsplit(session_target_url).netloc.lower() if "://" in session_target_url else ""
        for rec in candidates:
            if rec.get("verificationStatus") != "VERIFIED":
                continue
            content = (rec.get("payload") or {}).get("content", {})
            policy = content.get("accessPolicy") or {}
            caps = content.get("capabilities") or {}
            if caps.get("accessStatus") == "BLOCKED_OR_RESTRICTED":
                continue
            pol_url = str(policy.get("targetUrl") or rec.get("targetRef") or "")
            if sess_origin and "://" in pol_url and urlsplit(pol_url).netloc.lower() != sess_origin:
                continue
            if policy.get("antiBotBypassForbidden") is True and policy.get("authMode") in ("public", "interactive", "resume", "manual_bundle"):
                return "PASS"
        return "BLOCKED"

    def _compute_stage9_gate(self, session_id: str, explicit_records: list[dict[str, Any]]) -> tuple[str, list[str]]:
        """Compute Stage 9 Evidence Completeness deterministically across ALL session captures."""
        found = self.store.search_evidence(session_id, kind="browser_capture", limit=100)
        candidates = [self.store.get_evidence(it["evidenceId"], include_payload=True) for it in found["items"]]
        if not candidates:
            candidates = [r for r in explicit_records if r["kind"] == "browser_capture"]
        if not candidates:
            return "BLOCKED", []
        used_ids: list[str] = []
        for rec in candidates:
            if rec.get("verificationStatus") != "VERIFIED":
                return "BLOCKED", [rec["evidenceId"]]
            content = (rec.get("payload") or {}).get("content", {})
            comp = content.get("completeness") or {}
            if comp.get("status") != "PASS":
                return "BLOCKED", [rec["evidenceId"]]
            used_ids.append(rec["evidenceId"])
        if explicit_records:
            explicit_ids = {r["evidenceId"] for r in explicit_records}
            latest_id = candidates[-1]["evidenceId"]
            if latest_id not in explicit_ids and any(r["evidenceId"] not in used_ids for r in explicit_records):
                return "BLOCKED", sorted(explicit_ids)
        return "PASS", used_ids

    def _compute_stage16_gate(self, session_id: str, explicit_records: list[dict[str, Any]]) -> tuple[str, list[str]]:
        """Require ALL mandatory independent verification categories (`visual_diff`, `equivalence_verification`, `quality_gate`), VERIFIED & fresh."""
        # Find latest upstream capture/reconstruction/discovery timestamp so stale verification is rejected cleanly
        upstream_timestamps: list[str] = []
        for uk in UPSTREAM_ARTIFACT_KINDS:
            ufound = self.store.search_evidence(session_id, kind=uk, limit=100)
            for item in ufound["items"]:
                if item.get("createdAt"):
                    upstream_timestamps.append(str(item["createdAt"]))
        latest_upstream_ts = max(upstream_timestamps) if upstream_timestamps else ""

        latest_by_kind: dict[str, dict[str, Any]] = {}
        used_ids: list[str] = []
        for req_kind in MANDATORY_STAGE16_CATEGORIES:
            found = self.store.search_evidence(session_id, kind=req_kind, limit=100)
            if not found["items"]:
                return "NOT_TESTED", used_ids
            records = [self.store.get_evidence(it["evidenceId"], include_payload=True) for it in found["items"]]
            latest = records[-1]
            latest_by_kind[req_kind] = latest
            used_ids.append(latest["evidenceId"])

            # Require independently generated, non-inferred, non-self-attested verification artifact
            if latest.get("verificationStatus") != "VERIFIED":
                return "FAIL", used_ids
            if latest.get("source") not in INDEPENDENT_VERIFIER_SOURCES:
                return "FAIL", used_ids
            prov = latest.get("provenance") or {}
            if prov.get("provenance") == "UNTRUSTED_TARGET_CONTENT" or prov.get("provenance") == "manual_bundle":
                return "FAIL", used_ids
            if latest_upstream_ts and str(latest.get("createdAt", "")) < latest_upstream_ts:
                return "FAIL", used_ids

            content = (latest.get("payload") or {}).get("content", {})
            st = content.get("status") or content.get("overallStatus")
            if st != "PASS":
                return (st if st in ("FAIL", "BLOCKED", "NOT_TESTED") else "FAIL"), used_ids

        # Reject caller attempts to pass older/stale or failed explicit IDs from a subset
        for exp in explicit_records:
            k = exp.get("kind")
            if k in latest_by_kind and exp["evidenceId"] != latest_by_kind[k]["evidenceId"]:
                return "FAIL", used_ids
        return "PASS", used_ids

    def transition(
        self,
        session_id: str,
        stage_num: int,
        to_status: str,
        *,
        gate_status: str | None = None,
        evidence_ids: list[str] | None = None,
        notes: str = "",
    ) -> dict[str, Any]:
        if stage_num not in STAGE_BY_NUM:
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, f"Unknown stage number: {stage_num}")
        if to_status not in VALID_TRANSITION_STATUSES:
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, f"Invalid stage status: {to_status!r}")

        # Contradictory gate status rejected cleanly
        if gate_status is not None:
            if gate_status not in VALID_TRANSITION_STATUSES:
                raise DeepClonerError(ErrorTag.VALIDATION_ERROR, f"Invalid gate_status: {gate_status!r}")
            if (to_status == "PASS" and gate_status != "PASS") or (to_status in ("FAIL", "BLOCKED") and gate_status == "PASS"):
                raise DeepClonerError(
                    ErrorTag.STATE_TRANSITION_ERROR,
                    f"Contradictory transition status {to_status!r} with gate_status {gate_status!r}.",
                )

        ev_list = list(evidence_ids or [])

        with self._lock:
            sess = self.store.get_session(session_id)
            with self.store._connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                states = self._read_states_in_conn(conn, session_id)

                # Stage 1 authorization prerequisite for ALL downstream active/passing work
                if stage_num > 1 and to_status in ("IN_PROGRESS", "PASS", "PARTIAL"):
                    if states[1]["status"] == "BLOCKED":
                        raise DeepClonerError(
                            ErrorTag.AUTH_BLOCKED,
                            "Stage 1 (authorization_and_scope) is BLOCKED; automated progression is halted.",
                            recoverable=True,
                        )
                    if states[1]["status"] != "PASS":
                        raise DeepClonerError(
                            ErrorTag.AUTH_BLOCKED,
                            f"Stage 1 (authorization_and_scope) must PASS before Stage {stage_num} (current={states[1]['status']!r}).",
                            recoverable=True,
                            recovery_hint="Run assess_access and pass Stage 1 authorization first.",
                        )

                # Enforce stage prerequisites when entering PASS/IN_PROGRESS
                if to_status == "PASS":
                    for req_stage in REQUIRED_PREDECESSORS.get(stage_num, ()):
                        if states[req_stage]["status"] != "PASS":
                            raise DeepClonerError(
                                ErrorTag.STATE_TRANSITION_ERROR,
                                f"Prerequisite Stage {req_stage} ({STAGE_BY_NUM[req_stage]['name']}) must be PASS before Stage {stage_num} can PASS (current={states[req_stage]['status']!r}).",
                                recoverable=True,
                                context={"missingStage": req_stage, "currentStatus": states[req_stage]["status"]},
                            )

                # Never accept caller-only PASS without verified, session-owned evidence & gate computation
                loaded_records: list[dict[str, Any]] = []
                if to_status == "PASS" or ev_list:
                    require_non_empty = to_status == "PASS" and stage_num not in (9, 16)
                    loaded_records = self._verify_supplied_evidence(
                        session_id,
                        stage_num,
                        ev_list,
                        require_non_empty=require_non_empty,
                    )

                resolved_gate = gate_status or ("PASS" if to_status == "PASS" else to_status)
                if stage_num == 1 and to_status == "PASS":
                    computed_s1 = self._compute_stage1_auth(session_id, loaded_records, session_target_url=sess["target_url"])
                    if computed_s1 != "PASS":
                        raise DeepClonerError(
                            ErrorTag.AUTH_BLOCKED,
                            "Stage 1 cannot PASS without valid access_assessment evidence matching session target scope.",
                        )
                elif stage_num == 9 and to_status == "PASS":
                    computed_s9, used_s9 = self._compute_stage9_gate(session_id, loaded_records)
                    if computed_s9 != "PASS":
                        raise DeepClonerError(
                            ErrorTag.STATE_TRANSITION_ERROR,
                            "Computed Stage 9 completeness gate did not PASS based on retained browser_capture artifacts.",
                            context={"computedGate": computed_s9, "evidenceIds": used_s9},
                        )
                    if not ev_list:
                        ev_list = used_s9
                elif stage_num == 16 and to_status == "PASS":
                    computed_s16, used_s16 = self._compute_stage16_gate(session_id, loaded_records)
                    if computed_s16 != "PASS":
                        raise DeepClonerError(
                            ErrorTag.STATE_TRANSITION_ERROR,
                            f"Computed Stage 16 independent quality gate returned {computed_s16!r}; caller PASS rejected.",
                            context={"computedGate": computed_s16, "evidenceIds": used_s16},
                        )
                    if not ev_list:
                        ev_list = used_s16
                elif stage_num == 17 and to_status == "PASS":
                    incomplete = [
                        (s_num, st["status"])
                        for s_num, st in states.items()
                        if s_num < 17
                        and (
                            st["status"] not in ("PASS", "SKIPPED")
                            or (st["status"] == "SKIPPED" and not (s_num == 14 and states[13]["status"] == "PASS"))
                        )
                    ]
                    if incomplete:
                        raise DeepClonerError(
                            ErrorTag.STATE_TRANSITION_ERROR,
                            f"Cannot complete Stage 17 while prior stages remain incomplete/failing: {incomplete}",
                            context={"incompleteStages": incomplete},
                        )
                    # Live re-check Stage 1, Stage 9, and Stage 16 computed gates so later capture/failure cannot slip into COMPLETED
                    if self._compute_stage1_auth(session_id, [], session_target_url=sess["target_url"]) != "PASS":
                        raise DeepClonerError(ErrorTag.AUTH_BLOCKED, "Stage 17 blocked: Stage 1 authorization no longer passes.")
                    if self._compute_stage9_gate(session_id, [])[0] != "PASS":
                        raise DeepClonerError(ErrorTag.STATE_TRANSITION_ERROR, "Stage 17 blocked: Stage 9 completeness gate no longer passes.")
                    s16_now, s16_ids = self._compute_stage16_gate(session_id, [])
                    if s16_now != "PASS":
                        raise DeepClonerError(
                            ErrorTag.STATE_TRANSITION_ERROR,
                            f"Stage 17 blocked: Stage 16 quality gate is now {s16_now!r} (stale or failing).",
                            context={"computedGate": s16_now, "evidenceIds": s16_ids},
                        )

                stage_meta = STAGE_BY_NUM[stage_num]
                from_status = states[stage_num]["status"]
                now = _utc_now()
                session_status = "BLOCKED" if to_status == "BLOCKED" else ("COMPLETED" if stage_num == 17 and to_status == "PASS" else "ACTIVE")
                conn.execute(
                    "UPDATE sessions SET current_stage = ?, status = ?, updated_at = ? WHERE session_id = ?",
                    (stage_num, session_status, now, session_id),
                )
                conn.execute(
                    """
                    INSERT INTO stage_transitions(session_id, stage_num, stage_name, from_status, to_status, gate_status, evidence_ids_json, notes, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        stage_num,
                        stage_meta["name"],
                        from_status,
                        to_status,
                        resolved_gate,
                        json.dumps(ev_list),
                        notes,
                        now,
                    ),
                )
        return {
            "sessionId": session_id,
            "mode": sess["mode"],
            "stage": stage_num,
            "stageName": stage_meta["name"],
            "fromStatus": from_status,
            "toStatus": to_status,
            "gateStatus": resolved_gate,
            "evidenceIds": ev_list,
        }

    def summary(self, session_id: str) -> dict[str, Any]:
        sess = self.store.get_session(session_id)
        states = self.get_stage_states(session_id)
        counts = {s: sum(1 for v in states.values() if v["status"] == s) for s in VALID_TRANSITION_STATUSES if any(v["status"] == s for v in states.values())}
        return {
            "sessionId": session_id,
            "targetUrl": sess["target_url"],
            "mode": sess["mode"],
            "fidelity": sess["fidelity"],
            "sessionStatus": sess["status"],
            "currentStage": sess["current_stage"],
            "counts": counts,
            "stages": [states[s["num"]] for s in STAGES],
        }

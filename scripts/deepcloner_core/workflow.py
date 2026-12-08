"""Executable 17-Stage Workflow State Machine enforcing DeepCloner quality gates."""
from __future__ import annotations

import json
from typing import Any

from .errors import DeepClonerError, ErrorTag
from .store import DeepClonerStore, _utc_now

MODES = ("foundation", "selective", "full", "extend")

STAGES: tuple[dict[str, Any], ...] = (
    {"num": 1, "name": "authorization_and_scope", "requiredGate": False},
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
    {"num": 17, "name": "documentation_and_delivery", "requiredGate": False},
)

STAGE_BY_NUM = {s["num"]: s for s in STAGES}
VALID_TRANSITION_STATUSES = ("PENDING", "IN_PROGRESS", "PASS", "PARTIAL", "BLOCKED", "FAIL", "NOT_TESTED", "SKIPPED")


class WorkflowEngine:
    """Persisted 17-stage state machine enforcing Stage 9 and Stage 16 hard gates."""

    def __init__(self, store: DeepClonerStore) -> None:
        self.store = store

    def get_stage_states(self, session_id: str) -> dict[int, dict[str, Any]]:
        self.store.get_session(session_id)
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
        with self.store._connect() as conn:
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
        sess = self.store.get_session(session_id)
        if stage_num not in STAGE_BY_NUM:
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, f"Unknown stage number: {stage_num}")
        if to_status not in VALID_TRANSITION_STATUSES:
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, f"Invalid stage status: {to_status!r}")

        states = self.get_stage_states(session_id)
        # Hard Gate Enforcement:
        # 1. Stage 12+ (reconstruction & verification) cannot run or pass unless Stage 9 is PASS (or Stage 12 explicitly BLOCKED).
        if stage_num >= 12 and to_status in ("IN_PROGRESS", "PASS") and states[9]["status"] != "PASS":
            raise DeepClonerError(
                ErrorTag.STATE_TRANSITION_ERROR,
                "Cannot proceed to reconstruction/verification before Stage 9 (evidence_completeness_gate) is PASS.",
                recoverable=True,
                recovery_hint="Complete evidence capture and pass Stage 9 completeness gate first.",
                context={"stage9Status": states[9]["status"]},
            )
        # 2. Stage 17 (documentation & delivery) cannot PASS unless Stage 16 (independent_quality_gates) is PASS.
        if stage_num == 17 and to_status == "PASS" and states[16]["status"] != "PASS":
            raise DeepClonerError(
                ErrorTag.STATE_TRANSITION_ERROR,
                "Cannot pass Stage 17 delivery before Stage 16 (independent_quality_gates) is PASS.",
                recoverable=True,
                recovery_hint="Run independent verification and ensure Stage 16 gate passes.",
                context={"stage16Status": states[16]["status"]},
            )
        # 3. Stage 1 blocked access freezes reconstruction unless resolved cleanly.
        if stage_num > 1 and to_status in ("IN_PROGRESS", "PASS") and states[1]["status"] == "BLOCKED":
            raise DeepClonerError(
                ErrorTag.AUTH_BLOCKED,
                "Stage 1 (authorization_and_scope) is BLOCKED; automated progression is halted.",
                recoverable=True,
                recovery_hint="Obtain authorized manual capture or resolve scope authorization first.",
            )

        stage_meta = STAGE_BY_NUM[stage_num]
        from_status = states[stage_num]["status"]
        resolved_gate = gate_status or ("PASS" if to_status == "PASS" else to_status)
        now = _utc_now()
        with self._connect_and_update_session(session_id, stage_num, to_status, now) as conn:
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
                    json.dumps(list(evidence_ids or [])),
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
            "evidenceIds": list(evidence_ids or []),
        }

    def _connect_and_update_session(self, session_id: str, stage_num: int, to_status: str, now: str):
        class _Ctx:
            def __init__(self, store: DeepClonerStore) -> None:
                self._ctx = store._connect()
                self._conn = None

            def __enter__(self):
                self._conn = self._ctx.__enter__()
                session_status = "BLOCKED" if to_status == "BLOCKED" else ("COMPLETED" if stage_num == 17 and to_status == "PASS" else "ACTIVE")
                self._conn.execute(
                    "UPDATE sessions SET current_stage = ?, status = ?, updated_at = ? WHERE session_id = ?",
                    (stage_num, session_status, now, session_id),
                )
                return self._conn

            def __exit__(self, exc_type, exc, tb):
                return self._ctx.__exit__(exc_type, exc, tb)

        return _Ctx(self.store)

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

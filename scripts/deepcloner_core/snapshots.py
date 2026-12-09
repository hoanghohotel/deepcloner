"""Immutable content-addressed snapshots: create, verify integrity, export, import, and diff."""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import DeepClonerError, ErrorTag
from .store import DeepClonerStore, sha256_json

SCHEMA_SNAPSHOT = "deepcloner-analysis-snapshot/v1"
MAX_SNAPSHOT_BYTES = 25 * 1024 * 1024
MAX_SNAPSHOT_RECORDS = 5000
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


def assert_no_symlink_components(path: Path) -> None:
    """Reject symlinks at the leaf OR any ancestor path component cleanly (DC-007)."""
    cur = path
    while True:
        if cur.exists() and cur.is_symlink():
            raise DeepClonerError(ErrorTag.INTEGRITY_ERROR, f"Refusing symlink path component: {cur.name}")
        if cur.is_symlink():
            raise DeepClonerError(ErrorTag.INTEGRITY_ERROR, f"Refusing symlink path component: {cur.name}")
        parent = cur.parent
        if parent == cur:
            break
        cur = parent


def _compute_snapshot_digest(snapshot: dict[str, Any]) -> str:
    core = {
        "schema": snapshot["schema"],
        "snapshotId": snapshot["snapshotId"],
        "label": snapshot["label"],
        "targetUrl": snapshot["targetUrl"],
        "mode": snapshot["mode"],
        "fidelity": snapshot["fidelity"],
        "evidence": snapshot["evidence"],
        "edges": snapshot["edges"],
        "stages": snapshot["stages"],
    }
    return sha256_json(core)


def _index_evidence_records(snapshot: dict[str, Any]) -> dict[tuple[Any, ...], dict[str, Any]]:
    """Index every evidence record deterministically without collapsing duplicate (kind, targetRef) entries."""
    idx: dict[tuple[Any, ...], dict[str, Any]] = {}
    counts: dict[tuple[Any, ...], int] = {}
    for item in snapshot.get("evidence", []):
        eid = str(item.get("evidenceId") or "").strip()
        kind = str(item.get("kind", ""))
        target_ref = str(item.get("targetRef", ""))
        payload_sha = str(item.get("payloadSha256") or "")
        base_key: tuple[Any, ...] = ("id", eid) if eid else ("anon", kind, target_ref, payload_sha)
        occ = counts.get(base_key, 0)
        counts[base_key] = occ + 1
        idx[(base_key, occ)] = item
    return idx


def _evidence_sort_key(item: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(item.get("kind", "")),
        str(item.get("targetRef", "")),
        str(item.get("evidenceId") or ""),
        str(item.get("payloadSha256") or ""),
    )


def compare_snapshots(base_snapshot: dict[str, Any], target_snapshot: dict[str, Any]) -> dict[str, Any]:
    """Compare two sealed or imported snapshots across evidence items, graph edges, and stage statuses."""
    base_idx = _index_evidence_records(base_snapshot)
    target_idx = _index_evidence_records(target_snapshot)

    added = sorted((target_idx[k] for k in (target_idx.keys() - base_idx.keys())), key=_evidence_sort_key)
    removed = sorted((base_idx[k] for k in (base_idx.keys() - target_idx.keys())), key=_evidence_sort_key)
    changed: list[dict[str, Any]] = []
    unchanged_count = 0

    for key in sorted(base_idx.keys() & target_idx.keys()):
        b_item = base_idx[key]
        t_item = target_idx[key]
        if (
            b_item.get("payloadSha256") != t_item.get("payloadSha256")
            or b_item.get("verificationStatus") != t_item.get("verificationStatus")
            or b_item.get("kind") != t_item.get("kind")
            or b_item.get("targetRef") != t_item.get("targetRef")
        ):
            changed.append({
                "evidenceId": t_item.get("evidenceId") or b_item.get("evidenceId"),
                "kind": str(t_item.get("kind", "")),
                "targetRef": str(t_item.get("targetRef", "")),
                "beforeKind": str(b_item.get("kind", "")),
                "beforeTargetRef": str(b_item.get("targetRef", "")),
                "beforeSha256": b_item.get("payloadSha256"),
                "afterSha256": t_item.get("payloadSha256"),
                "beforeStatus": b_item.get("verificationStatus"),
                "afterStatus": t_item.get("verificationStatus"),
                "confidenceDelta": round(float(t_item.get("confidence", 0.0)) - float(b_item.get("confidence", 0.0)), 4),
            })
        else:
            unchanged_count += 1

    changed.sort(key=_evidence_sort_key)

    base_edges = {(e["from"], e["relation"], e["to"]) for e in base_snapshot.get("edges", [])}
    target_edges = {(e["from"], e["relation"], e["to"]) for e in target_snapshot.get("edges", [])}

    return {
        "schema": "deepcloner-snapshot-diff/v1",
        "baseSnapshotId": base_snapshot.get("snapshotId"),
        "targetSnapshotId": target_snapshot.get("snapshotId"),
        "baseDigest": base_snapshot.get("digestSha256"),
        "targetDigest": target_snapshot.get("digestSha256"),
        "evidenceSummary": {
            "added": len(added),
            "removed": len(removed),
            "changed": len(changed),
            "unchanged": unchanged_count,
        },
        "addedEvidence": [
            {
                "kind": e.get("kind", ""),
                "targetRef": e.get("targetRef", ""),
                "evidenceId": e.get("evidenceId"),
                "payloadSha256": e.get("payloadSha256"),
            }
            for e in added
        ],
        "removedEvidence": [
            {
                "kind": e.get("kind", ""),
                "targetRef": e.get("targetRef", ""),
                "evidenceId": e.get("evidenceId"),
                "payloadSha256": e.get("payloadSha256"),
            }
            for e in removed
        ],
        "changedEvidence": changed,
        "graphDelta": {
            "addedEdges": sorted(list(target_edges - base_edges)),
            "removedEdges": sorted(list(base_edges - target_edges)),
        },
    }


class SnapshotManager:
    """Create, seal, verify, export, import, and diff DeepCloner analysis snapshots."""

    def __init__(self, store: DeepClonerStore) -> None:
        self.store = store

    def create_snapshot(self, session_id: str, *, label: str = "checkpoint", include_payloads: bool = True) -> dict[str, Any]:
        sess = self.store.get_session(session_id)
        with self.store._connect() as conn:
            ev_rows = conn.execute(
                "SELECT evidence_id, kind, source, verification_status, confidence, target_ref, summary, payload_sha256, provenance_json, created_at FROM evidence WHERE session_id = ? ORDER BY kind ASC, target_ref ASC, evidence_id ASC",
                (session_id,),
            ).fetchall()
            edge_rows = conn.execute(
                "SELECT from_node, to_node, relation, evidence_id, metadata_json FROM edges WHERE session_id = ? ORDER BY from_node ASC, relation ASC, to_node ASC",
                (session_id,),
            ).fetchall()
            stage_rows = conn.execute(
                "SELECT stage_num, stage_name, to_status, gate_status, created_at FROM stage_transitions WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()

        blobs: dict[str, Any] = {}
        evidence_list: list[dict[str, Any]] = []
        for r in ev_rows:
            sha = r["payload_sha256"]
            if include_payloads and sha not in blobs:
                blobs[sha] = self.store.get_blob_json(sha, verify_integrity=True)
            evidence_list.append({
                "evidenceId": r["evidence_id"],
                "kind": r["kind"],
                "source": r["source"],
                "verificationStatus": r["verification_status"],
                "confidence": r["confidence"],
                "targetRef": r["target_ref"],
                "summary": r["summary"],
                "payloadSha256": sha,
                "provenance": json.loads(r["provenance_json"]),
                "createdAt": r["created_at"],
            })

        edges = [
            {
                "from": r["from_node"],
                "to": r["to_node"],
                "relation": r["relation"],
                "evidenceId": r["evidence_id"],
                "metadata": json.loads(r["metadata_json"]),
            }
            for r in edge_rows
        ]
        stages = [dict(r) for r in stage_rows]
        snap_id = f"snap-{uuid.uuid4().hex[:12]}"
        snapshot: dict[str, Any] = {
            "schema": SCHEMA_SNAPSHOT,
            "snapshotId": snap_id,
            "sessionId": session_id,
            "label": label,
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "targetUrl": sess["target_url"],
            "mode": sess["mode"],
            "fidelity": sess["fidelity"],
            "evidence": evidence_list,
            "edges": edges,
            "stages": stages,
            "blobs": blobs,
        }
        snapshot["digestSha256"] = _compute_snapshot_digest(snapshot)
        bundle_sha = self.store.put_blob_json(snapshot, sanitize=False)
        with self.store._connect() as conn:
            conn.execute(
                "INSERT INTO snapshots(snapshot_id, session_id, label, digest_sha256, bundle_sha256, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (snap_id, session_id, label, snapshot["digestSha256"], bundle_sha, snapshot["createdAt"]),
            )
        return snapshot

    @staticmethod
    def verify_snapshot(snapshot: dict[str, Any]) -> None:
        if snapshot.get("schema") != SCHEMA_SNAPSHOT:
            raise DeepClonerError(ErrorTag.INTEGRITY_ERROR, f"Unsupported snapshot schema: {snapshot.get('schema')!r}")
        expected = _compute_snapshot_digest(snapshot)
        if snapshot.get("digestSha256") != expected:
            raise DeepClonerError(
                ErrorTag.INTEGRITY_ERROR,
                f"Snapshot digest mismatch: expected {expected}, found {snapshot.get('digestSha256')!r}",
            )
        blobs = snapshot.get("blobs") or {}
        for sha, blob_val in blobs.items():
            actual_blob_sha = sha256_json(blob_val)
            if actual_blob_sha != sha:
                raise DeepClonerError(
                    ErrorTag.INTEGRITY_ERROR,
                    f"Embedded snapshot blob {sha} corrupted (actual {actual_blob_sha})",
                )

    def get_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        with self.store._connect() as conn:
            row = conn.execute("SELECT bundle_sha256 FROM snapshots WHERE snapshot_id = ?", (snapshot_id,)).fetchone()
        if not row:
            raise DeepClonerError(ErrorTag.NOT_FOUND, f"Snapshot {snapshot_id!r} not found")
        snap = self.store.get_blob_json(row["bundle_sha256"], verify_integrity=True)
        self.verify_snapshot(snap)
        return snap

    def export_snapshot(self, snapshot_id: str, out_path: str | Path) -> Path:
        snap = self.get_snapshot(snapshot_id)
        raw_dest = Path(out_path)
        assert_no_symlink_components(raw_dest)
        dest = raw_dest.resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return dest

    def import_snapshot(self, bundle_path: str | Path, *, target_session_id: str | None = None) -> dict[str, Any]:
        raw_src = Path(bundle_path)
        assert_no_symlink_components(raw_src)
        src = raw_src.resolve()
        if not src.is_file():
            raise DeepClonerError(ErrorTag.NOT_FOUND, f"Snapshot file not found: {src}")
        if src.stat().st_size > MAX_SNAPSHOT_BYTES:
            raise DeepClonerError(ErrorTag.RESOURCE_LIMIT, f"Snapshot exceeds {MAX_SNAPSHOT_BYTES} byte limit")
        try:
            snap = json.loads(src.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, f"Malformed snapshot JSON: {exc}") from exc
        if not isinstance(snap, dict):
            raise DeepClonerError(ErrorTag.VALIDATION_ERROR, "Snapshot root must be a JSON object")
        if len(snap.get("evidence") or []) > MAX_SNAPSHOT_RECORDS or len(snap.get("blobs") or {}) > MAX_SNAPSHOT_RECORDS:
            raise DeepClonerError(ErrorTag.RESOURCE_LIMIT, "Snapshot record or blob count exceeds limit")
        for sha_key in (snap.get("blobs") or {}):
            if not SHA256_HEX_RE.match(str(sha_key)):
                raise DeepClonerError(ErrorTag.INTEGRITY_ERROR, f"Invalid blob digest key in snapshot: {sha_key!r}")
        self.verify_snapshot(snap)

        sess = self.store.create_session(
            snap["targetUrl"],
            mode=snap.get("mode", "foundation"),
            fidelity=snap.get("fidelity", "strict"),
            session_id=target_session_id,
            metadata={"importedFromSnapshot": snap["snapshotId"]},
        )
        sid = sess["session_id"]
        blobs = snap.get("blobs") or {}
        for sha, payload in blobs.items():
            written_sha = self.store.put_blob_json(payload, sanitize=False)
            if written_sha != sha:
                raise DeepClonerError(ErrorTag.INTEGRITY_ERROR, f"Imported blob sha mismatch: {written_sha} != {sha}")
        for ev in snap.get("evidence", []):
            raw_blob = blobs.get(ev["payloadSha256"])
            if isinstance(raw_blob, dict) and "_meta" in raw_blob and "content" in raw_blob:
                # Re-insert exact verified evidence identity without double-wrapping _meta
                now = datetime.now(timezone.utc).isoformat()
                with self.store._connect() as conn:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO evidence(evidence_id, session_id, kind, source, verification_status, confidence, target_ref, summary, payload_sha256, provenance_json, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ev["evidenceId"],
                            sid,
                            ev["kind"],
                            ev["source"],
                            ev["verificationStatus"],
                            float(ev["confidence"]),
                            ev["targetRef"],
                            ev["summary"],
                            ev["payloadSha256"],
                            json.dumps(ev.get("provenance") or raw_blob["_meta"], sort_keys=True),
                            ev.get("createdAt", now),
                        ),
                    )
            else:
                self.store.record_evidence(
                    sid,
                    kind=ev["kind"],
                    source=ev["source"],
                    target_ref=ev["targetRef"],
                    summary=ev["summary"],
                    payload=raw_blob if raw_blob is not None else {"summary": ev["summary"]},
                    verification_status=ev["verificationStatus"],
                    confidence=ev["confidence"],
                    untrusted_target=False,
                    evidence_id=ev["evidenceId"],
                )
        for edge in snap.get("edges", []):
            self.store.add_edge(
                sid,
                from_node=edge["from"],
                to_node=edge["to"],
                relation=edge["relation"],
                evidence_id=edge.get("evidenceId"),
                metadata=edge.get("metadata"),
            )
        bundle_sha = self.store.put_blob_json(snap, sanitize=False)
        with self.store._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO snapshots(snapshot_id, session_id, label, digest_sha256, bundle_sha256, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (snap["snapshotId"], sid, snap.get("label", "imported"), snap["digestSha256"], bundle_sha, snap["createdAt"]),
            )
        return {"sessionId": sid, "snapshotId": snap["snapshotId"], "digestSha256": snap["digestSha256"]}

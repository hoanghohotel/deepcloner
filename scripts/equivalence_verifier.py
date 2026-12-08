#!/usr/bin/env python3
"""Functional Equivalence, Structural Parity & Untrusted-Leak Verification Engine."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
import evidence_engine  # noqa: E402
from deepcloner_core.store import scan_prompt_injection  # noqa: E402

SCHEMA_EQUIVALENCE = "deepcloner-equivalence-verification/v1"


def _extract_routes(capture: dict[str, Any]) -> set[str]:
    routes: set[str] = set()
    for r in capture.get("routes", []):
        if isinstance(r, str):
            routes.add(r)
        elif isinstance(r, dict) and r.get("path"):
            routes.add(str(r["path"]))
    for p in capture.get("pages", []):
        if isinstance(p, dict) and p.get("path"):
            routes.add(str(p["path"]))
    if capture.get("url"):
        routes.add(evidence_engine.redact_url(str(capture["url"])))
    return routes


def _extract_interactions(capture: dict[str, Any]) -> set[str]:
    actions: set[str] = set()
    for item in capture.get("interactions", []):
        if isinstance(item, str):
            actions.add(item)
        elif isinstance(item, dict):
            kind = str(item.get("kind") or item.get("action") or "action")
            target = str(item.get("target") or item.get("selector") or item.get("id") or "")
            actions.add(f"{kind}:{target}")
    return actions


def _extract_lang_and_a11y(capture: dict[str, Any]) -> dict[str, Any]:
    nodes = capture.get("domNodes") or capture.get("nodes") or []
    missing_alt = 0
    unlabeled_buttons = 0
    for n in nodes:
        if not isinstance(n, dict):
            continue
        tag = str(n.get("tag", "")).lower()
        if tag == "img" and not (n.get("alt") or n.get("ariaLabel")):
            missing_alt += 1
        if tag == "button" and not (n.get("text") or n.get("ariaLabel") or n.get("title")):
            unlabeled_buttons += 1
    return {
        "lang": capture.get("lang"),
        "dir": capture.get("dir", "ltr"),
        "missingAltCount": missing_alt,
        "unlabeledButtonCount": unlabeled_buttons,
    }


def verify_functional_equivalence(
    original_capture: dict[str, Any],
    reconstructed_capture: dict[str, Any],
    *,
    expected_routes: list[str] | None = None,
    expected_interactions: list[str] | None = None,
    strict: bool = True,
) -> dict[str, Any]:
    """Compare observable routes, interactive states, accessibility basics, and secret/injection leaks."""
    orig_routes = _extract_routes(original_capture) | set(expected_routes or [])
    recon_routes = _extract_routes(reconstructed_capture)
    missing_routes = sorted(orig_routes - recon_routes)

    orig_interactions = _extract_interactions(original_capture) | set(expected_interactions or [])
    recon_interactions = _extract_interactions(reconstructed_capture)
    missing_interactions = sorted(orig_interactions - recon_interactions)

    orig_a11y = _extract_lang_and_a11y(original_capture)
    recon_a11y = _extract_lang_and_a11y(reconstructed_capture)

    secret_leak = evidence_engine.contains_sensitive_leak(reconstructed_capture)
    injection_hits = scan_prompt_injection(reconstructed_capture)

    failures: list[str] = []
    if missing_routes:
        failures.append(f"Missing {len(missing_routes)} observed/expected route(s)")
    if missing_interactions:
        failures.append(f"Missing {len(missing_interactions)} observed/expected interaction(s)")
    if secret_leak:
        failures.append("Reconstructed capture contains unredacted secret/token/email data")
    if strict and recon_a11y["missingAltCount"] > orig_a11y["missingAltCount"]:
        failures.append("Reconstructed capture introduced images without alt text")
    if strict and recon_a11y["unlabeledButtonCount"] > orig_a11y["unlabeledButtonCount"]:
        failures.append("Reconstructed capture introduced unlabeled buttons")

    status = "PASS" if not failures else "FAIL"
    return {
        "schema": SCHEMA_EQUIVALENCE,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "strict": strict,
        "routeParity": {
            "expectedCount": len(orig_routes),
            "reconstructedCount": len(recon_routes),
            "missingRoutes": missing_routes,
        },
        "interactionParity": {
            "expectedCount": len(orig_interactions),
            "reconstructedCount": len(recon_interactions),
            "missingInteractions": missing_interactions,
        },
        "accessibilityAudit": {
            "original": orig_a11y,
            "reconstructed": recon_a11y,
        },
        "securityAudit": {
            "unredactedSecretDetected": secret_leak,
            "promptInjectionFlags": injection_hits,
        },
        "failures": failures,
    }

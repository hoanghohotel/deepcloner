"""Automated Visual Repair Loop for DeepCloner Full Fidelity reconstruction."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def diagnose_screen_differences(screen_result: dict[str, Any]) -> list[dict[str, Any]]:
    """Map failing whole-screen and component metrics to targeted repair actions."""
    if screen_result.get("status") == "PASS":
        return []

    findings: list[dict[str, Any]] = []
    comps = screen_result.get("components") or {}
    sorted_comps = sorted(
        comps.items(),
        key=lambda kv: kv[1].get("meanNormalizedDiff", 0.0),
        reverse=True,
    )
    for comp_name, metrics in sorted_comps:
        if metrics.get("meanNormalizedDiff", 0.0) > 0.05:
            findings.append({
                "component": comp_name,
                "meanNormalizedDiff": metrics["meanNormalizedDiff"],
                "ssim": metrics.get("ssim"),
                "recommendedAction": f"Align {comp_name} computed styles, bounding box, and authorized assets with captured evidence.",
            })
    if not findings:
        findings.append({
            "component": "viewport",
            "meanNormalizedDiff": screen_result.get("meanNormalizedDiff"),
            "ssim": screen_result.get("ssim"),
            "recommendedAction": "Inspect full-page layout spacing, typography, and background colors.",
        })
    return findings


def record_repair_iteration(
    history: list[dict[str, Any]],
    *,
    iteration: int,
    screens_before: list[dict[str, Any]],
    screens_after: list[dict[str, Any]],
    repairs_applied: list[str],
) -> list[dict[str, Any]]:
    """Append a bounded visual repair iteration preserving before-and-after metrics."""
    def _avg_diff(screens: list[dict[str, Any]]) -> float:
        vals = [s["meanNormalizedDiff"] for s in screens if isinstance(s.get("meanNormalizedDiff"), (int, float))]
        return round(sum(vals) / len(vals), 4) if vals else 1.0

    entry = {
        "iteration": iteration,
        "repairsApplied": repairs_applied,
        "beforeAvgMeanDiff": _avg_diff(screens_before),
        "afterAvgMeanDiff": _avg_diff(screens_after),
        "beforePassed": sum(1 for s in screens_before if s.get("status") == "PASS"),
        "afterPassed": sum(1 for s in screens_after if s.get("status") == "PASS"),
        "totalScreens": len(screens_after),
        "diagnostics": {
            f"{s['profile']}:{s['state']}": diagnose_screen_differences(s)
            for s in screens_after
            if s.get("status") != "PASS"
        },
    }
    return [*history, entry]


def write_repair_history(history: list[dict[str, Any]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"schema": "deepcloner-repair-history/v1", "iterations": history}, indent=2),
        encoding="utf-8",
    )

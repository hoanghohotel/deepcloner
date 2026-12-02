"""Generic Automated Visual Repair Loop for DeepCloner reconstructions."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

COMPARED_STYLE_KEYS = (
    "display",
    "flexDirection",
    "gridTemplateColumns",
    "padding",
    "margin",
    "border",
    "borderRadius",
    "backgroundColor",
    "color",
    "fontFamily",
    "fontSize",
    "fontWeight",
    "lineHeight",
)


def diff_computed_styles(
    orig_style: dict[str, Any] | None,
    recon_style: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Compare computed style dictionaries between original and reconstructed elements."""
    if not isinstance(orig_style, dict) or not isinstance(recon_style, dict):
        return []
    deltas: list[dict[str, Any]] = []
    for key in COMPARED_STYLE_KEYS:
        ov = orig_style.get(key)
        rv = recon_style.get(key)
        if ov != rv:
            deltas.append({"property": key, "original": ov, "reconstructed": rv})
    obox = orig_style.get("box") or {}
    rbox = recon_style.get("box") or {}
    if obox != rbox:
        deltas.append({"property": "box", "original": obox, "reconstructed": rbox})
    return deltas


def diagnose_screen_differences(screen_result: dict[str, Any]) -> list[dict[str, Any]]:
    """Map failing whole-screen and component metrics to generic repair actions."""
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
        if metrics.get("meanNormalizedDiff", 0.0) > 0.05 or metrics.get("ssim", 1.0) < 0.95:
            findings.append({
                "component": comp_name,
                "meanNormalizedDiff": metrics.get("meanNormalizedDiff"),
                "pixelMismatchRatio": metrics.get("pixelMismatchRatio"),
                "ssim": metrics.get("ssim"),
                "recommendedAction": f"Align {comp_name} computed styles, bounding box, and authorized assets with captured evidence.",
            })
    if not findings:
        findings.append({
            "component": "viewport",
            "meanNormalizedDiff": screen_result.get("meanNormalizedDiff"),
            "pixelMismatchRatio": screen_result.get("pixelMismatchRatio"),
            "ssim": screen_result.get("ssim"),
            "recommendedAction": "Inspect full-page layout spacing, typography, and background colors.",
        })
    return findings


def generate_repair_tasks(
    *,
    screen_result: dict[str, Any],
    orig_record: dict[str, Any] | None = None,
    recon_record: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Generate website-agnostic AI agent repair tasks from diff metrics and computed style deltas."""
    if screen_result.get("status") == "PASS":
        return []

    tasks: list[dict[str, Any]] = []
    orig_styles = (orig_record or {}).get("computedStyles") or {}
    recon_styles = (recon_record or {}).get("computedStyles") or {}

    for diag in diagnose_screen_differences(screen_result):
        comp = diag["component"]
        style_key = comp if comp in orig_styles else ("body" if comp == "viewport" else None)
        deltas = diff_computed_styles(orig_styles.get(style_key), recon_styles.get(style_key)) if style_key else []
        tasks.append({
            "profile": screen_result.get("profile"),
            "state": screen_result.get("state"),
            "component": comp,
            "metrics": {
                "meanNormalizedDiff": diag.get("meanNormalizedDiff"),
                "pixelMismatchRatio": diag.get("pixelMismatchRatio"),
                "ssim": diag.get("ssim"),
            },
            "styleDeltas": deltas,
            "instruction": diag["recommendedAction"],
        })
    return tasks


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

"""Generic Automated Visual Repair Loop for DeepCloner reconstructions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

COMPARED_STYLE_KEYS = (
    "display",
    "position",
    "height",
    "minHeight",
    "flexDirection",
    "alignItems",
    "justifyContent",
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
    "letterSpacing",
    "textAlign",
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


def _selector_hint(node: dict[str, Any]) -> str:
    tag = node.get("tag") or "div"
    if node.get("id"):
        return f"{tag}#{node['id']}"
    if node.get("dataTest"):
        return f"{tag}[data-test='{node['dataTest']}']"
    classes = node.get("classes") or []
    if classes:
        return f"{tag}." + ".".join(classes[:3])
    return tag


def match_dom_nodes(
    orig_nodes: list[dict[str, Any]],
    recon_nodes: list[dict[str, Any]],
) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Match equivalent DOM nodes across full domTree snapshots without site-specific selectors."""
    used_recon: set[int] = set()
    matched: list[tuple[dict[str, Any], dict[str, Any]]] = []
    unmatched_orig: list[dict[str, Any]] = []

    def _find_match(orig: dict[str, Any], key_fn) -> int | None:
        okey = key_fn(orig)
        if okey is None:
            return None
        for idx, rnode in enumerate(recon_nodes):
            if idx in used_recon:
                continue
            if key_fn(rnode) == okey:
                return idx
        return None

    key_fns = (
        lambda n: (n.get("tag"), n.get("id")) if n.get("id") else None,
        lambda n: (n.get("tag"), n.get("dataTest")) if n.get("dataTest") else None,
        lambda n: (n.get("tag"), tuple(n.get("classes") or [])) if n.get("classes") else None,
    )

    for orig in orig_nodes:
        matched_idx = None
        for fn in key_fns:
            matched_idx = _find_match(orig, fn)
            if matched_idx is not None:
                break
        if matched_idx is not None:
            used_recon.add(matched_idx)
            matched.append((orig, recon_nodes[matched_idx]))
        else:
            unmatched_orig.append(orig)

    # Structural fallback by tag order for remaining unmatched nodes
    still_missing: list[dict[str, Any]] = []
    for orig in unmatched_orig:
        tag = orig.get("tag")
        matched_idx = None
        for idx, rnode in enumerate(recon_nodes):
            if idx not in used_recon and rnode.get("tag") == tag:
                matched_idx = idx
                break
        if matched_idx is not None:
            used_recon.add(matched_idx)
            matched.append((orig, recon_nodes[matched_idx]))
        else:
            still_missing.append(orig)

    extra = [rnode for idx, rnode in enumerate(recon_nodes) if idx not in used_recon]
    return matched, still_missing, extra


def diff_asset_references(
    orig_record: dict[str, Any] | None,
    recon_record: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Compare captured image and SVG asset references between original and reconstructed records."""
    if not isinstance(orig_record, dict) or not isinstance(recon_record, dict):
        return []
    deltas: list[dict[str, Any]] = []
    o_imgs = orig_record.get("images") or []
    r_imgs = recon_record.get("images") or []
    if len(o_imgs) != len(r_imgs):
        deltas.append({"assetType": "images", "issue": "count_mismatch", "originalCount": len(o_imgs), "reconstructedCount": len(r_imgs)})
    for idx, o_img in enumerate(o_imgs):
        if idx >= len(r_imgs):
            break
        r_img = r_imgs[idx]
        if (o_img.get("naturalWidth"), o_img.get("naturalHeight")) != (r_img.get("naturalWidth"), r_img.get("naturalHeight")):
            deltas.append({
                "assetType": "image",
                "index": idx,
                "originalSrc": o_img.get("src"),
                "reconstructedSrc": r_img.get("src"),
                "originalSize": [o_img.get("naturalWidth"), o_img.get("naturalHeight")],
                "reconstructedSize": [r_img.get("naturalWidth"), r_img.get("naturalHeight")],
            })

    o_svgs = orig_record.get("svgs") or []
    r_svgs = recon_record.get("svgs") or []
    if len(o_svgs) != len(r_svgs):
        deltas.append({"assetType": "svgs", "issue": "count_mismatch", "originalCount": len(o_svgs), "reconstructedCount": len(r_svgs)})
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
            "recommendedAction": "Align root layout tokens, typography, spacing, and image dimensions with captured evidence.",
        })
    return findings


def generate_repair_tasks(
    *,
    screen_result: dict[str, Any],
    orig_record: dict[str, Any] | None = None,
    recon_record: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Generate website-agnostic AI agent repair tasks from diff metrics, full domTree, styles, and assets."""
    if screen_result.get("status") == "PASS":
        return []

    profile = screen_result.get("profile") or (orig_record or {}).get("profile")
    state = screen_result.get("state") or (orig_record or {}).get("state")
    evidence_id = f"{profile}:{state}"
    tasks: list[dict[str, Any]] = []
    orig_styles = (orig_record or {}).get("computedStyles") or {}
    recon_styles = (recon_record or {}).get("computedStyles") or {}

    for diag in diagnose_screen_differences(screen_result):
        comp = diag["component"]
        style_key = comp if comp in orig_styles else ("body" if comp == "viewport" else None)
        deltas = diff_computed_styles(orig_styles.get(style_key), recon_styles.get(style_key)) if style_key else []
        tasks.append({
            "evidenceId": evidence_id,
            "profile": profile,
            "state": state,
            "component": comp,
            "nodeId": None,
            "selectorHint": style_key or comp,
            "metrics": {
                "meanNormalizedDiff": diag.get("meanNormalizedDiff"),
                "pixelMismatchRatio": diag.get("pixelMismatchRatio"),
                "ssim": diag.get("ssim"),
            },
            "styleDeltas": deltas,
            "instruction": diag["recommendedAction"],
        })

    orig_tree = (orig_record or {}).get("domTree") or []
    recon_tree = (recon_record or {}).get("domTree") or []
    if orig_tree or recon_tree:
        matched, missing, extra = match_dom_nodes(orig_tree, recon_tree)
        for mnode in missing[:10]:
            tasks.append({
                "evidenceId": evidence_id,
                "profile": profile,
                "state": state,
                "component": "missing_dom_node",
                "nodeId": mnode.get("nodeId"),
                "selectorHint": _selector_hint(mnode),
                "styleDeltas": [{"property": k, "original": v, "reconstructed": None} for k, v in (mnode.get("style") or {}).items() if k in COMPARED_STYLE_KEYS or k == "box"],
                "instruction": f"Add missing DOM element {_selector_hint(mnode)} (evidence node {mnode.get('nodeId')}) matching captured style and geometry.",
            })
        for enode in extra[:10]:
            tasks.append({
                "evidenceId": evidence_id,
                "profile": profile,
                "state": state,
                "component": "extra_dom_node",
                "nodeId": enode.get("nodeId"),
                "selectorHint": _selector_hint(enode),
                "styleDeltas": [],
                "instruction": f"Remove or merge extra DOM element {_selector_hint(enode)} (reconstructed node {enode.get('nodeId')}) absent from original evidence.",
            })
        for onode, rnode in matched:
            node_deltas = diff_computed_styles(onode.get("style"), rnode.get("style"))
            if node_deltas:
                tasks.append({
                    "evidenceId": evidence_id,
                    "profile": profile,
                    "state": state,
                    "component": _selector_hint(onode),
                    "nodeId": onode.get("nodeId"),
                    "selectorHint": _selector_hint(onode),
                    "styleDeltas": node_deltas[:10],
                    "instruction": f"Align {_selector_hint(onode)} (evidence node {onode.get('nodeId')}) style/box deltas: {', '.join(d['property'] for d in node_deltas[:5])}.",
                })

    asset_deltas = diff_asset_references(orig_record, recon_record)
    if asset_deltas:
        tasks.append({
            "evidenceId": evidence_id,
            "profile": profile,
            "state": state,
            "component": "assets",
            "nodeId": None,
            "selectorHint": "img, svg",
            "styleDeltas": [],
            "assetDeltas": asset_deltas,
            "instruction": "Align image/SVG asset counts and natural dimensions with ASSET_MANIFEST.json and captured evidence.",
        })

    return tasks


def generate_repair_plan(
    orig_evidence: dict[str, Any],
    recon_evidence: dict[str, Any],
    diff_report: dict[str, Any],
) -> dict[str, Any]:
    """Generate a full-run repair task plan across all failing screens."""
    orig_map = {
        (r.get("profile"), r.get("state")): r
        for r in (orig_evidence.get("records") or [])
    }
    recon_map = {
        (r.get("profile"), r.get("state")): r
        for r in (recon_evidence.get("records") or [])
    }
    all_tasks: list[dict[str, Any]] = []
    failing_screens = 0
    for screen in diff_report.get("screens") or []:
        if screen.get("status") == "PASS":
            continue
        failing_screens += 1
        key = (screen.get("profile"), screen.get("state"))
        all_tasks.extend(
            generate_repair_tasks(
                screen_result=screen,
                orig_record=orig_map.get(key),
                recon_record=recon_map.get(key),
            )
        )
    return {
        "schema": "deepcloner-repair-tasks/v1",
        "failingScreens": failing_screens,
        "totalTasks": len(all_tasks),
        "tasks": all_tasks,
    }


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate generic DeepCloner visual repair tasks from evidence and diff report.")
    parser.add_argument("--orig-evidence", required=True, type=Path)
    parser.add_argument("--recon-evidence", required=True, type=Path)
    parser.add_argument("--diff-report", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)

    orig = json.loads(args.orig_evidence.read_text(encoding="utf-8"))
    recon = json.loads(args.recon_evidence.read_text(encoding="utf-8"))
    diff = json.loads(args.diff_report.read_text(encoding="utf-8"))
    plan = generate_repair_plan(orig, recon, diff)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(f"Generated {plan['totalTasks']} repair tasks across {plan['failingScreens']} failing screens -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

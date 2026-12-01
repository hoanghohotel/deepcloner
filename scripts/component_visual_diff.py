"""Component-level & whole-screen Visual Diff Engine and Strict Benchmark Quality Gate."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import device_profiles  # noqa: E402

PIXEL_TOLERANCE = 12  # per-channel RGB difference out of 255


def _compute_ssim_luma(img_a: Image.Image, img_b: Image.Image) -> float:
    """Compute global grayscale SSIM across two equal-sized images."""
    a = list(img_a.convert("L").getdata())
    b = list(img_b.convert("L").getdata())
    n = len(a)
    if n == 0:
        return 0.0
    mu_a = sum(a) / n
    mu_b = sum(b) / n
    var_a = sum((x - mu_a) ** 2 for x in a) / n
    var_b = sum((y - mu_b) ** 2 for y in b) / n
    cov = sum((x - mu_a) * (y - mu_b) for x, y in zip(a, b)) / n
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    num = (2 * mu_a * mu_b + c1) * (2 * cov + c2)
    den = (mu_a ** 2 + mu_b ** 2 + c1) * (var_a + var_b + c2)
    return round(num / den, 4) if den else 1.0


def _region_metrics(a_rgb: Image.Image, b_rgb: Image.Image) -> dict[str, float]:
    diff = ImageChops.difference(a_rgb, b_rgb)
    raw = diff.tobytes()
    total_pixels = len(raw) // 3
    if total_pixels == 0:
        return {"meanNormalizedDiff": 1.0, "pixelMismatchRatio": 1.0, "ssim": 0.0}

    channel_sum = 0
    mismatched = 0
    for i in range(0, len(raw), 3):
        r, g, b = raw[i], raw[i + 1], raw[i + 2]
        channel_sum += r + g + b
        if r > PIXEL_TOLERANCE or g > PIXEL_TOLERANCE or b > PIXEL_TOLERANCE:
            mismatched += 1

    mean_norm = channel_sum / (total_pixels * 3 * 255.0)
    mismatch_ratio = mismatched / total_pixels
    ssim = _compute_ssim_luma(a_rgb, b_rgb)
    return {
        "meanNormalizedDiff": round(mean_norm, 4),
        "pixelMismatchRatio": round(mismatch_ratio, 4),
        "ssim": ssim,
    }


def validate_browser_engine(profile_id: str, actual_engine: str) -> tuple[bool, str | None]:
    prof = device_profiles.get_profile(profile_id)
    expected = prof["browserEngine"]
    if actual_engine != expected:
        return False, f"Browser engine mismatch for {profile_id}: expected {expected}, got {actual_engine}"
    return True, None


def compare_screen_pair(
    *,
    profile_id: str,
    actual_engine: str,
    state: str,
    original_path: Path,
    reconstructed_path: Path,
    diff_path: Path,
    component_boxes: dict[str, dict[str, int]] | None = None,
    max_mean_diff: float = 0.05,
    min_ssim: float = 0.90,
) -> dict[str, Any]:
    """Compare original vs reconstructed screenshots without silent resizing or skipping."""
    ok_engine, engine_err = validate_browser_engine(profile_id, actual_engine)
    if not ok_engine:
        return {
            "profile": profile_id,
            "browserEngine": actual_engine,
            "state": state,
            "status": "FAIL",
            "reason": "wrong_browser_engine",
            "detail": engine_err,
        }

    if not original_path.is_file():
        return {
            "profile": profile_id,
            "browserEngine": actual_engine,
            "state": state,
            "status": "FAIL",
            "reason": "missing_original_screenshot",
            "detail": f"Missing original screenshot: {original_path}",
        }
    if not reconstructed_path.is_file():
        return {
            "profile": profile_id,
            "browserEngine": actual_engine,
            "state": state,
            "status": "FAIL",
            "reason": "missing_reconstructed_screenshot",
            "detail": f"Missing reconstructed screenshot: {reconstructed_path}",
        }

    with Image.open(original_path) as a, Image.open(reconstructed_path) as b:
        a_rgb = a.convert("RGB")
        b_rgb = b.convert("RGB")
        if a_rgb.size != b_rgb.size:
            return {
                "profile": profile_id,
                "browserEngine": actual_engine,
                "state": state,
                "status": "FAIL",
                "reason": "dimension_mismatch",
                "originalDimensions": list(a_rgb.size),
                "reconstructedDimensions": list(b_rgb.size),
                "detail": f"Dimension mismatch: {a_rgb.size} != {b_rgb.size} (silent resize forbidden)",
            }

        diff_path.parent.mkdir(parents=True, exist_ok=True)
        ImageChops.difference(a_rgb, b_rgb).save(diff_path)
        whole = _region_metrics(a_rgb, b_rgb)

        components: dict[str, Any] = {}
        w, h = a_rgb.size
        for comp_name, box in (component_boxes or {}).items():
            x0 = max(0, int(box.get("x", 0)))
            y0 = max(0, int(box.get("y", 0)))
            x1 = min(w, x0 + max(1, int(box.get("width", 0))))
            y1 = min(h, y0 + max(1, int(box.get("height", 0))))
            if x1 > x0 and y1 > y0:
                components[comp_name] = _region_metrics(
                    a_rgb.crop((x0, y0, x1, y1)),
                    b_rgb.crop((x0, y0, x1, y1)),
                )

    passed = whole["meanNormalizedDiff"] <= max_mean_diff and whole["ssim"] >= min_ssim
    return {
        "profile": profile_id,
        "browserEngine": actual_engine,
        "state": state,
        "dimensions": list(a_rgb.size),
        **whole,
        "components": components,
        "thresholds": {"maxMeanDiff": max_mean_diff, "minSsim": min_ssim},
        "status": "PASS" if passed else "FAIL",
        "reason": None if passed else "visual_threshold_exceeded",
    }


def evaluate_benchmark_gate(
    *,
    required_pairs: list[tuple[str, str]],
    screen_results: list[dict[str, Any]],
    e2e_results: dict[str, str],
    a11y_status: str,
    i18n_status: str,
    security_status: str,
    completeness_status: str,
    asset_status: str,
) -> dict[str, Any]:
    """Compute strict benchmark Quality Gate without unconditional PASS."""
    by_key = {(r["profile"], r["state"]): r for r in screen_results}
    missing_pairs = [f"{p}:{s}" for p, s in required_pairs if (p, s) not in by_key]
    failed_screens = [f"{r['profile']}:{r['state']}" for r in screen_results if r.get("status") != "PASS"]
    failed_e2e = [k for k, v in e2e_results.items() if v != "PASS"]

    checks = {
        "requiredPairsComplete": "PASS" if not missing_pairs else "FAIL",
        "visualFidelity": "PASS" if (not failed_screens and not missing_pairs) else "FAIL",
        "functionalE2E": "PASS" if (e2e_results and not failed_e2e) else "FAIL",
        "accessibility": a11y_status,
        "i18n": i18n_status,
        "security": security_status,
        "evidenceCompleteness": completeness_status,
        "assetAuthorization": asset_status,
    }

    blocking = [
        k for k, v in checks.items()
        if v not in ("PASS",)
    ]
    overall = "PASS" if not blocking else ("BLOCKED" if any(checks[k] == "BLOCKED" for k in blocking) else "FAIL")
    return {
        "schema": "deepcloner-benchmark-quality-gate/v1",
        "overallStatus": overall,
        "checks": checks,
        "blockingChecks": blocking,
        "missingPairs": missing_pairs,
        "failedScreens": failed_screens,
        "failedE2E": failed_e2e,
        "totalScreens": len(screen_results),
        "passedScreens": len(screen_results) - len(failed_screens),
    }


def write_component_diff_report(results: list[dict[str, Any]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"schema": "deepcloner-component-diff/v1", "screens": results}, indent=2), encoding="utf-8")

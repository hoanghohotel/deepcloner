"""Component-level & whole-screen Visual Diff Engine (windowed SSIM + DPR scaling) and Fail-Closed Quality Gates."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import device_profiles  # noqa: E402

PIXEL_TOLERANCE = 12  # per-channel RGB difference out of 255


def _compute_windowed_ssim(img_a: Image.Image, img_b: Image.Image) -> float:
    """Compute validated mean windowed SSIM (Wang et al. 2004, box-windowed local statistics) on luminance."""
    la = img_a.convert("L")
    lb = img_b.convert("L")
    w, h = la.size
    if w == 0 or h == 0:
        return 0.0

    # 8x8 uniform box filter via BoxBlur(radius=4) -> 9x9 window local means
    blur = ImageFilter.BoxBlur(4)
    mu_a_img = la.filter(blur)
    mu_b_img = lb.filter(blur)

    pa = list(la.get_flattened_data()) if hasattr(la, "get_flattened_data") else list(la.getdata())
    pb = list(lb.get_flattened_data()) if hasattr(lb, "get_flattened_data") else list(lb.getdata())
    ma = list(mu_a_img.get_flattened_data()) if hasattr(mu_a_img, "get_flattened_data") else list(mu_a_img.getdata())
    mb = list(mu_b_img.get_flattened_data()) if hasattr(mu_b_img, "get_flattened_data") else list(mu_b_img.getdata())

    # Local variance and covariance using 9x9 box blur on squared/product images
    # Compute in float-friendly integer chunks via Pillow or pure Python on 1D
    # For fast exactness, compute per-pixel deviations from local mean and average over 9x9 blocks
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2

    # Compute (a - ma)^2, (b - mb)^2, (a - ma)*(b - mb) as local 9x9 averages via integral/sliding or Image
    # Using Image.frombytes on scaled floats is lossy; instead use fast 2D prefix sums in Python!
    n = w * h
    da2 = [(a - m) * (a - m) for a, m in zip(pa, ma)]
    db2 = [(b - m) * (b - m) for b, m in zip(pb, mb)]
    dab = [(a - m1) * (b - m2) for a, m1, b, m2 in zip(pa, ma, pb, mb)]

    # Strided 9x9 window sampling (stride=2 for speed on 1440x900, exact stride=1 on small images)
    stride = 1 if n <= 200_000 else 4
    r = 4
    ssim_sum = 0.0
    count = 0
    for y in range(r, max(r + 1, h - r), stride):
        row_off = y * w
        for x in range(r, max(r + 1, w - r), stride):
            idx = row_off + x
            # 9x9 window around (x, y)
            y0, y1 = max(0, y - r), min(h, y + r + 1)
            x0, x1 = max(0, x - r), min(w, x + r + 1)
            win_n = (y1 - y0) * (x1 - x0)
            s_a2 = 0.0
            s_b2 = 0.0
            s_ab = 0.0
            for yy in range(y0, y1):
                base = yy * w
                s_a2 += sum(da2[base + x0 : base + x1])
                s_b2 += sum(db2[base + x0 : base + x1])
                s_ab += sum(dab[base + x0 : base + x1])
            var_a = s_a2 / win_n
            var_b = s_b2 / win_n
            cov = s_ab / win_n
            ua = ma[idx]
            ub = mb[idx]
            num = (2 * ua * ub + c1) * (2 * cov + c2)
            den = (ua * ua + ub * ub + c1) * (var_a + var_b + c2)
            ssim_sum += (num / den) if den else 1.0
            count += 1

    return round(ssim_sum / count, 4) if count else 1.0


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
    ssim = _compute_windowed_ssim(a_rgb, b_rgb)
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
    dpr: float = 1.0,
    max_mean_diff: float = 0.05,
    max_pixel_mismatch: float = 0.05,
    min_ssim: float = 0.95,
) -> dict[str, Any]:
    """Compare original vs reconstructed screenshots with DPR-scaled component boxes and no silent resizing."""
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
        scale = float(dpr) if dpr and dpr > 0 else 1.0
        for comp_name, box in (component_boxes or {}).items():
            x0 = max(0, int(round(float(box.get("x", 0)) * scale)))
            y0 = max(0, int(round(float(box.get("y", 0)) * scale)))
            bw = max(1, int(round(float(box.get("width", 0)) * scale)))
            bh = max(1, int(round(float(box.get("height", 0)) * scale)))
            x1 = min(w, x0 + bw)
            y1 = min(h, y0 + bh)
            if x1 > x0 and y1 > y0:
                components[comp_name] = {
                    "screenshotBox": {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0},
                    **_region_metrics(a_rgb.crop((x0, y0, x1, y1)), b_rgb.crop((x0, y0, x1, y1))),
                }

    passed = (
        whole["meanNormalizedDiff"] <= max_mean_diff
        and whole["pixelMismatchRatio"] <= max_pixel_mismatch
        and whole["ssim"] >= min_ssim
    )
    return {
        "profile": profile_id,
        "browserEngine": actual_engine,
        "state": state,
        "dimensions": list(a_rgb.size),
        "dpr": dpr,
        **whole,
        "components": components,
        "thresholds": {
            "maxMeanDiff": max_mean_diff,
            "maxPixelMismatch": max_pixel_mismatch,
            "minSsim": min_ssim,
        },
        "status": "PASS" if passed else "FAIL",
        "reason": None if passed else "visual_threshold_exceeded",
    }


def evaluate_visual_functional_gate(
    *,
    required_pairs: list[tuple[str, str]],
    screen_results: list[dict[str, Any]],
    e2e_results: dict[str, str],
    i18n_status: str,
) -> dict[str, Any]:
    """Evaluate functional + visual fidelity gate (separate from aggregated CI security/a11y/perf gate)."""
    by_key = {(r["profile"], r["state"]): r for r in screen_results}
    missing_pairs = [f"{p}:{s}" for p, s in required_pairs if (p, s) not in by_key]
    failed_screens = [f"{r['profile']}:{r['state']}" for r in screen_results if r.get("status") != "PASS"]
    failed_e2e = [k for k, v in e2e_results.items() if v != "PASS"]

    checks = {
        "requiredPairsComplete": "PASS" if (required_pairs and not missing_pairs) else "FAIL",
        "visualFidelity": "PASS" if (required_pairs and not failed_screens and not missing_pairs) else "FAIL",
        "functionalE2E": "PASS" if (e2e_results and not failed_e2e) else "FAIL",
        "i18n": i18n_status,
    }
    blocking = [k for k, v in checks.items() if v != "PASS"]
    return {
        "schema": "deepcloner-visual-functional-gate/v1",
        "overallStatus": "PASS" if not blocking else "FAIL",
        "checks": checks,
        "blockingChecks": blocking,
        "missingPairs": missing_pairs,
        "failedScreens": failed_screens,
        "failedE2E": failed_e2e,
        "totalScreens": len(screen_results),
        "passedScreens": len(screen_results) - len(failed_screens),
    }


def aggregate_final_gate(
    *,
    visual_functional_gate_path: Path | None,
    completeness_path: Path | None,
    asset_manifest_path: Path | None,
    axe_report_path: Path | None,
    lighthouse_manifest_path: Path | None,
    security_gate_path: Path | None,
    required_a11y_keys: list[str] | None = None,
    required_lhci_urls: list[str] | None = None,
    required_devices: list[str] | None = None,
    expected_commit: str | None = None,
    require_provenance: bool = False,
    min_lhci_score: float = 0.9,
    min_lhci_perf_score: float = 0.9,
) -> dict[str, Any]:
    """Aggregate actual result files into final benchmark Quality Gate. Missing/empty/stale files FAIL/BLOCK."""
    provenance_errors: list[str] = []

    def _check_provenance(data: Any, label: str) -> bool:
        if not expected_commit:
            return True
        if isinstance(data, list):
            if not data:
                if require_provenance:
                    provenance_errors.append(f"{label}:empty_report")
                    return False
                return True
            return all(_check_provenance(item, label) for item in data)
        if isinstance(data, dict):
            commit = data.get("commit") or (data.get("provenance") or {}).get("commit")
            if commit is None:
                if require_provenance:
                    provenance_errors.append(f"{label}:missing_commit")
                    return False
                return True
            if commit != expected_commit:
                provenance_errors.append(f"{label}:commit_mismatch({commit}!={expected_commit})")
                return False
            return True
        if require_provenance:
            provenance_errors.append(f"{label}:invalid_provenance_type")
            return False
        return True

    def _read_status(path: Path | None, key: str = "overallStatus", pass_val: str = "PASS", label: str = "") -> str:
        gate_label = label or key
        if path is None or not path.is_file():
            return "BLOCKED"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return "FAIL"
        if not _check_provenance(data, gate_label):
            return "FAIL"

        if key == "axe":
            if not isinstance(data, dict) or not data:
                return "FAIL"
            if required_a11y_keys:
                if any(k not in data for k in required_a11y_keys):
                    return "FAIL"
            entries = {k: v for k, v in data.items() if k not in ("commit", "provenance")}
            if not entries:
                return "FAIL"
            for entry in entries.values():
                if isinstance(entry, int):
                    if entry != 0:
                        return "FAIL"
                elif isinstance(entry, dict) and "violations" in entry:
                    if int(entry["violations"]) != 0:
                        return "FAIL"
                else:
                    return "FAIL"
            return "PASS"

        if key == "lhci":
            runs = data.get("runs") if isinstance(data, dict) and isinstance(data.get("runs"), list) else data
            if not isinstance(runs, list) or not runs:
                return "FAIL"
            urls_seen: list[str] = []
            for run in runs:
                if not isinstance(run, dict):
                    return "FAIL"
                summary = run.get("summary")
                if not isinstance(summary, dict):
                    return "FAIL"
                a11y = summary.get("accessibility")
                bp = summary.get("best-practices")
                perf = summary.get("performance")
                if (
                    not isinstance(a11y, (int, float))
                    or not isinstance(bp, (int, float))
                    or not isinstance(perf, (int, float))
                ):
                    return "FAIL"
                if a11y < min_lhci_score or bp < min_lhci_score or perf < min_lhci_perf_score:
                    return "FAIL"
                if isinstance(run.get("url"), str):
                    urls_seen.append(run["url"])
            if required_lhci_urls:
                for req in required_lhci_urls:
                    if not any(req in u for u in urls_seen):
                        return "FAIL"
            return "PASS"

        if not isinstance(data, dict):
            return "FAIL"
        if key == "overallStatus" and required_devices and path == visual_functional_gate_path:
            # Verify expected devices appear in visual-functional gate or aren't missing
            failed_or_missing = set(data.get("missingPairs") or [])
            if failed_or_missing:
                return "FAIL"
            total = int(data.get("totalScreens") or 0)
            if total < len(required_devices):
                return "FAIL"
        val = data.get(key) or data.get("status")
        return "PASS" if val == pass_val else "FAIL"

    vf_status = _read_status(visual_functional_gate_path, "overallStatus", "PASS", label="visualAndFunctional")
    comp_status = _read_status(completeness_path, "status", "PASS", label="evidenceCompleteness")
    if comp_status == "PASS" and required_devices and completeness_path and completeness_path.is_file():
        comp_data = json.loads(completeness_path.read_text(encoding="utf-8"))
        records = [r for r in (comp_data.get("records") or []) if isinstance(r, dict)]
        seen_devices = {r.get("device") or r.get("profile") for r in records}
        if seen_devices and not set(required_devices).issubset(seen_devices):
            comp_status = "FAIL"
        else:
            for rec in records:
                dev = rec.get("device") or rec.get("profile")
                eng = rec.get("browserEngine")
                if dev in device_profiles.BUILTIN_PROFILES and eng:
                    expected_eng = device_profiles.get_profile(dev)["browserEngine"]
                    if eng != expected_eng:
                        comp_status = "FAIL"
                        break
    asset_status = _read_status(asset_manifest_path, "status", "PASS", label="assetAuthorization")
    a11y_status = _read_status(axe_report_path, "axe", label="accessibility")
    perf_status = _read_status(lighthouse_manifest_path, "lhci", label="performance")
    sec_status = _read_status(security_gate_path, "overallStatus", "PASS", label="security")

    checks = {
        "visualAndFunctional": vf_status,
        "evidenceCompleteness": comp_status,
        "assetAuthorization": asset_status,
        "accessibility": a11y_status,
        "performance": perf_status,
        "security": sec_status,
    }
    blocking = [k for k, v in checks.items() if v != "PASS"]
    overall = "PASS" if not blocking else ("BLOCKED" if any(checks[k] == "BLOCKED" for k in blocking) else "FAIL")
    return {
        "schema": "deepcloner-benchmark-quality-gate/v2",
        "overallStatus": overall,
        "checks": checks,
        "blockingChecks": blocking,
        "provenanceErrors": provenance_errors,
    }


def write_component_diff_report(results: list[dict[str, Any]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"schema": "deepcloner-component-diff/v1", "screens": results}, indent=2), encoding="utf-8")

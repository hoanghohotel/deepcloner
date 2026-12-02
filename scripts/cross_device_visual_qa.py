#!/usr/bin/env python3
"""DeepCloner v1.6.0 Cross-Device Visual QA.

Compares reference vs implementation screenshots ONLY when browserProfile,
viewport, locale, theme, and interactionState match. Supports dynamic-region
masking (normalized or pixel boxes), configurable thresholds (maxDiffRatio,
maxMeanDiff), diff image output, and explicit policy fields stating that a
visual pass is not a functional pass.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw

REQUIRED_CONTEXT_FIELDS = (
    'browserProfile',
    'viewport',
    'locale',
    'theme',
    'interactionState',
)


def _normalize_viewport(vp: Any) -> tuple[int, int]:
    if not isinstance(vp, dict) or 'width' not in vp or 'height' not in vp:
        raise ValueError(f'Invalid viewport object: {vp!r}')
    return int(vp['width']), int(vp['height'])


def check_context_match(reference_ctx: dict[str, Any], implementation_ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """Verify all required context fields match between reference and implementation."""
    mismatches: list[dict[str, Any]] = []
    for field in REQUIRED_CONTEXT_FIELDS:
        ref_val = reference_ctx.get(field)
        impl_val = implementation_ctx.get(field)
        if ref_val is None or impl_val is None:
            mismatches.append({
                'field': field,
                'reference': ref_val,
                'implementation': impl_val,
                'reason': 'missing_context_field',
            })
            continue
        if field == 'viewport':
            ref_vp = _normalize_viewport(ref_val)
            impl_vp = _normalize_viewport(impl_val)
            if ref_vp != impl_vp:
                mismatches.append({
                    'field': 'viewport',
                    'reference': {'width': ref_vp[0], 'height': ref_vp[1]},
                    'implementation': {'width': impl_vp[0], 'height': impl_vp[1]},
                    'reason': 'value_mismatch',
                })
        elif ref_val != impl_val:
            mismatches.append({
                'field': field,
                'reference': ref_val,
                'implementation': impl_val,
                'reason': 'value_mismatch',
            })
    return mismatches


def _resolve_region_box(region: dict[str, Any], width: int, height: int) -> tuple[int, int, int, int]:
    """Convert normalized [0..1] or pixel box {x, y, width, height} into clamped (x0, y0, x1, y1)."""
    if not isinstance(region, dict):
        raise ValueError(f'Invalid ignoreRegion: {region!r}')
    x = float(region.get('x', 0))
    y = float(region.get('y', 0))
    w = float(region.get('width', 0))
    h = float(region.get('height', 0))
    if w <= 0 or h <= 0:
        raise ValueError(f'ignoreRegion width and height must be positive: {region!r}')

    normalized = bool(region.get('normalized', False))
    if normalized:
        x0 = int(round(x * width))
        y0 = int(round(y * height))
        x1 = int(round((x + w) * width))
        y1 = int(round((y + h) * height))
    else:
        x0 = int(round(x))
        y0 = int(round(y))
        x1 = int(round(x + w))
        y1 = int(round(y + h))

    x0 = max(0, min(width, x0))
    y0 = max(0, min(height, y0))
    x1 = max(0, min(width, x1))
    y1 = max(0, min(height, y1))
    return x0, y0, x1, y1


def compare_screenshots(
    reference_image: Path,
    implementation_image: Path,
    reference_ctx: dict[str, Any],
    implementation_ctx: dict[str, Any],
    *,
    out_dir: Path | None = None,
    max_diff_ratio: float = 0.01,
    max_mean_diff: float = 2.0,
    ignore_regions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare screenshots only when device/browser/locale/theme/state context matches."""
    base_policy = {
        'schema': 'deepcloner-cross-device-visual-qa/v1',
        'generatedAt': datetime.now(timezone.utc).isoformat(),
        'functionalE2ERequired': True,
        'visualPassIsNotFunctionalPass': True,
        'thresholds': {
            'maxDiffRatio': float(max_diff_ratio),
            'maxMeanDiff': float(max_mean_diff),
        },
        'referenceContext': reference_ctx,
        'implementationContext': implementation_ctx,
    }

    mismatches = check_context_match(reference_ctx, implementation_ctx)
    if mismatches:
        result = {
            **base_policy,
            'status': 'CONTEXT_MISMATCH',
            'passed': False,
            'mismatches': mismatches,
            'diffImage': None,
        }
        if out_dir is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / 'visual-qa-report.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        return result

    ref = Image.open(reference_image).convert('RGB')
    impl = Image.open(implementation_image).convert('RGB')
    if ref.size != impl.size:
        result = {
            **base_policy,
            'status': 'SIZE_MISMATCH',
            'passed': False,
            'referenceSize': list(ref.size),
            'implementationSize': list(impl.size),
            'diffImage': None,
        }
        if out_dir is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / 'visual-qa-report.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        return result

    width, height = ref.size
    diff = ImageChops.difference(ref, impl)

    # Apply dynamic-region masking by zeroing out ignored boxes on the diff image
    applied_boxes: list[dict[str, int]] = []
    if ignore_regions:
        draw = ImageDraw.Draw(diff)
        for region in ignore_regions:
            x0, y0, x1, y1 = _resolve_region_box(region, width, height)
            if x1 > x0 and y1 > y0:
                draw.rectangle([x0, y0, x1 - 1, y1 - 1], fill=(0, 0, 0))
            applied_boxes.append({'x0': x0, 'y0': y0, 'x1': x1, 'y1': y1})

    # Compute exact metrics over unmasked pixels
    mask = Image.new('L', (width, height), 1)
    if applied_boxes:
        mask_draw = ImageDraw.Draw(mask)
        for b in applied_boxes:
            if b['x1'] > b['x0'] and b['y1'] > b['y0']:
                mask_draw.rectangle([b['x0'], b['y0'], b['x1'] - 1, b['y1'] - 1], fill=0)

    diff_pix = diff.load()
    mask_pix = mask.load()
    evaluated_pixels = 0
    changed_pixels = 0
    channel_sum = 0

    for y in range(height):
        for x in range(width):
            if mask_pix[x, y] == 0:
                continue
            evaluated_pixels += 1
            r, g, b = diff_pix[x, y]
            if r or g or b:
                changed_pixels += 1
                channel_sum += r + g + b

    diff_ratio = (changed_pixels / evaluated_pixels) if evaluated_pixels > 0 else 0.0
    mean_diff = (channel_sum / (evaluated_pixels * 3)) if evaluated_pixels > 0 else 0.0
    passed = diff_ratio <= max_diff_ratio and mean_diff <= max_mean_diff

    diff_path_str: str | None = None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        diff_path = out_dir / 'diff.png'
        diff.save(diff_path)
        diff_path_str = str(diff_path)

    result = {
        **base_policy,
        'status': 'PASS' if passed else 'FAIL',
        'passed': passed,
        'dimensions': {'width': width, 'height': height},
        'totalPixels': width * height,
        'evaluatedPixels': evaluated_pixels,
        'maskedPixels': (width * height) - evaluated_pixels,
        'changedPixels': changed_pixels,
        'diffRatio': round(diff_ratio, 6),
        'meanDiff': round(mean_diff, 4),
        'ignoredRegions': applied_boxes,
        'diffImage': diff_path_str,
    }
    if out_dir is not None:
        (out_dir / 'visual-qa-report.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('reference_image', help='Path to reference PNG screenshot')
    ap.add_argument('implementation_image', help='Path to implementation PNG screenshot')
    ap.add_argument('--ref-context', required=True, help='JSON file with reference context metadata')
    ap.add_argument('--impl-context', required=True, help='JSON file with implementation context metadata')
    ap.add_argument('--ignore-regions', help='Optional JSON file with array of ignoreRegions')
    ap.add_argument('--max-diff-ratio', type=float, default=0.01)
    ap.add_argument('--max-mean-diff', type=float, default=2.0)
    ap.add_argument('--out', required=True, help='Output directory for diff.png and visual-qa-report.json')
    args = ap.parse_args(argv)

    try:
        ref_ctx = json.loads(Path(args.ref_context).read_text(encoding='utf-8'))
        impl_ctx = json.loads(Path(args.impl_context).read_text(encoding='utf-8'))
        regions = None
        if args.ignore_regions:
            regions = json.loads(Path(args.ignore_regions).read_text(encoding='utf-8'))
        report = compare_screenshots(
            Path(args.reference_image),
            Path(args.implementation_image),
            ref_ctx,
            impl_ctx,
            out_dir=Path(args.out),
            max_diff_ratio=args.max_diff_ratio,
            max_mean_diff=args.max_mean_diff,
            ignore_regions=regions,
        )
        print(json.dumps({'status': report['status'], 'passed': report['passed']}))
        return 0 if report['passed'] else 1
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({'status': 'ERROR', 'error': str(exc)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())

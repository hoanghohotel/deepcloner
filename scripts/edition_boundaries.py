#!/usr/bin/env python3
"""DeepCloner v1.6.0 Free-First Edition Boundaries.

Defines clean module and capability metadata across ``free``, ``pro``, and
``team`` editions without payment systems, subscriptions, cloud storage, or
license restrictions.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

EDITION_TIERS = ('free', 'pro', 'team')

FREE_FIRST_POLICY: dict[str, bool] = {
    'freeFirst': True,
    'noPaymentSystems': True,
    'noSubscriptions': True,
    'noCloudStorage': True,
    'noLicenseRestrictions': True,
}

EDITION_CAPABILITIES: dict[str, dict[str, Any]] = {
    'free': {
        'label': 'Free / Open Core',
        'description': 'Full local-first evidence capture, multi-device intelligence, visual QA, i18n scaffolding, and offline quality gates.',
        'modules': [
            'scripts/device_profiles.py',
            'scripts/adaptive_ui.py',
            'scripts/cross_device_visual_qa.py',
            'scripts/i18n_scaffold.py',
            'scripts/i18n_catalog.py',
            'scripts/check_i18n.py',
            'scripts/blueprint.py',
            'scripts/web_ai_bridge.py',
            'scripts/validate_ai_output.py',
            'scripts/verify.py',
            'scripts/visual_diff.py',
            'scripts/quality_gate.py',
            'universal_installer.py',
        ],
        'capabilities': [
            'multi_device_profiles',
            'physical_evidence_merge',
            'adaptive_ui_detection',
            'cross_device_visual_qa',
            'configurable_i18n_scaffold',
            'offline_blueprint_and_web_ai_bridge',
            'local_quality_gate',
        ],
    },
    'pro': {
        'label': 'Pro Workflow Metadata',
        'description': 'Extended local automation presets and multi-locale expansion auditing metadata; no paywall or license enforcement.',
        'inherits': 'free',
        'modules': [
            'scripts/build_distributions.py',
            'scripts/validate_packages.py',
        ],
        'capabilities': [
            'multi_locale_expansion_audit',
            'distribution_packaging_validation',
        ],
    },
    'team': {
        'label': 'Team Workflow Metadata',
        'description': 'Shared repository conventions, CI templates, and cross-team review checklists; fully local and open.',
        'inherits': 'pro',
        'modules': [
            'adapters/registry.json',
        ],
        'capabilities': [
            'shared_ci_quality_gates',
            'multi_agent_adapter_registry',
        ],
    },
}


def get_edition_boundaries() -> dict[str, Any]:
    """Return the complete Free-first edition boundary metadata."""
    return {
        'schema': 'deepcloner-edition-boundaries/v1',
        'policy': dict(FREE_FIRST_POLICY),
        'tiers': EDITION_CAPABILITIES,
    }


def get_tier_capabilities(tier: str) -> list[str]:
    """Return cumulative capabilities for a tier ('free', 'pro', or 'team')."""
    if tier not in EDITION_TIERS:
        raise ValueError(f'Unknown edition tier {tier!r}; expected one of {EDITION_TIERS}')
    caps: list[str] = []
    for t in EDITION_TIERS:
        caps.extend(EDITION_CAPABILITIES[t]['capabilities'])
        if t == tier:
            break
    return caps


def is_module_in_free(module_path: str) -> bool:
    """Return True if ``module_path`` is part of the Free core."""
    return module_path in EDITION_CAPABILITIES['free']['modules']


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--tier', choices=EDITION_TIERS, default=None, help='Inspect a specific tier')
    args = ap.parse_args(argv)

    if args.tier:
        payload = {
            'tier': args.tier,
            'policy': FREE_FIRST_POLICY,
            'capabilities': get_tier_capabilities(args.tier),
            'metadata': EDITION_CAPABILITIES[args.tier],
        }
    else:
        payload = get_edition_boundaries()
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())

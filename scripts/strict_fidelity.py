"""Strict Fidelity Mode policy and verification for DeepCloner reconstructions."""
from __future__ import annotations

import re
from typing import Any

VALID_MODES = ("strict", "extended")

UNOBSERVED_UI_PATTERNS = (
    (re.compile(r'id=["\']locale-switcher["\']', re.I), "Unobserved locale-switcher UI control in Strict Fidelity Mode"),
    (re.compile(r'data-deepcloner-extra-ui', re.I), "Unobserved extra UI control in Strict Fidelity Mode"),
)


def validate_strict_fidelity_html(html: str, mode: str = "strict") -> dict[str, Any]:
    """Verify rendered HTML/markup complies with Strict Fidelity Mode rules."""
    if mode not in VALID_MODES:
        raise ValueError(f"Unsupported fidelity mode: {mode}")

    violations: list[str] = []
    if mode == "strict":
        for pat, msg in UNOBSERVED_UI_PATTERNS:
            if pat.search(html):
                violations.append(msg)

    return {
        "mode": mode,
        "status": "PASS" if not violations else "FAIL",
        "violations": violations,
    }

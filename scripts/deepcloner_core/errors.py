"""Structured tagged errors adapted from REA's analysis error projection discipline."""
from __future__ import annotations

from enum import Enum
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
import evidence_engine  # noqa: E402


class ErrorTag(str, Enum):
    AUTH_BLOCKED = "AUTH_BLOCKED"
    CAPABILITY_MISSING = "CAPABILITY_MISSING"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    RESOURCE_LIMIT = "RESOURCE_LIMIT"
    CANCELLED = "CANCELLED"
    STATE_TRANSITION_ERROR = "STATE_TRANSITION_ERROR"
    INTEGRITY_ERROR = "INTEGRITY_ERROR"
    NOT_FOUND = "NOT_FOUND"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class DeepClonerError(Exception):
    """Structured error carrying machine-readable tag, recoverability, and redacted context."""

    def __init__(
        self,
        tag: ErrorTag | str,
        message: str,
        *,
        recoverable: bool = False,
        recovery_hint: str = "",
        context: dict[str, Any] | None = None,
    ) -> None:
        resolved_tag = ErrorTag(tag) if not isinstance(tag, ErrorTag) else tag
        safe_msg = evidence_engine.redact_sensitive_text(message)
        super().__init__(safe_msg)
        self.tag = resolved_tag
        self.message = safe_msg
        self.recoverable = bool(recoverable)
        self.recovery_hint = evidence_engine.redact_sensitive_text(recovery_hint)
        self.context = evidence_engine.redact_sensitive_data(context or {})

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": True,
            "tag": self.tag.value,
            "message": self.message,
            "recoverable": self.recoverable,
            "recoveryHint": self.recovery_hint,
            "context": self.context,
        }

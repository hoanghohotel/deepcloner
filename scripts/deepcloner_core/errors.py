"""Structured tagged errors adapted from REA's analysis error projection discipline."""
from __future__ import annotations

from enum import Enum
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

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


class CancellationToken:
    """Thread-safe cooperative cancellation & active child-subprocess registry."""

    def __init__(
        self,
        request_id: Any = None,
        *,
        progress_token: Any = None,
        notify_fn: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.request_id = request_id
        self.progress_token = progress_token
        self._notify_fn = notify_fn
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._procs: list[subprocess.Popen[Any]] = []
        self._reason = "Request cancelled by client"
        self.job_id: str | None = None

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    @property
    def reason(self) -> str:
        return self._reason

    def cancel(self, reason: str = "Request cancelled by client") -> None:
        with self._lock:
            self._reason = evidence_engine.redact_sensitive_text(reason or "Request cancelled by client")
            self._event.set()
            procs = list(self._procs)
        for proc in procs:
            _terminate_proc_tree(proc)

    def check_cancelled(self) -> None:
        if self._event.is_set():
            raise DeepClonerError(ErrorTag.CANCELLED, self._reason, recoverable=True)

    def register_process(self, proc: subprocess.Popen[Any]) -> None:
        with self._lock:
            if self._event.is_set():
                _terminate_proc_tree(proc)
                raise DeepClonerError(ErrorTag.CANCELLED, self._reason, recoverable=True)
            self._procs.append(proc)

    def unregister_process(self, proc: subprocess.Popen[Any]) -> None:
        with self._lock:
            if proc in self._procs:
                self._procs.remove(proc)

    def report_progress(self, progress: float, *, total: float | None = None, message: str = "") -> None:
        if self.progress_token is None or self._notify_fn is None or self._event.is_set():
            return
        params: dict[str, Any] = {"progressToken": self.progress_token, "progress": progress}
        if total is not None:
            params["total"] = total
        if message:
            params["message"] = evidence_engine.redact_sensitive_text(message)
        self._notify_fn({"jsonrpc": "2.0", "method": "notifications/progress", "params": params})


def _terminate_proc_tree(proc: subprocess.Popen[Any]) -> None:
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
    except OSError:
        return
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return
        time.sleep(0.02)
    try:
        proc.kill()
    except OSError:
        pass


def run_cancellable_popen(
    cmd: list[str],
    *,
    input_text: str | None = None,
    env: dict[str, str] | None = None,
    timeout_sec: float = 30.0,
    max_stdout_bytes: int = 10 * 1024 * 1024,
    cancel_token: CancellationToken | None = None,
    cwd: str | Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a child process cleanly with cooperative cancellation, timeout, and output bounds."""
    if cancel_token is not None:
        cancel_token.check_cancelled()
    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "env": env,
        "cwd": str(cwd) if cwd is not None else None,
        "shell": False,
    }
    if os.name != "nt":
        popen_kwargs["start_new_session"] = True
        try:
            import resource

            cpu_limit = max(5, int(float(timeout_sec)) + 5)

            def _apply_limits() -> None:
                resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit))

            popen_kwargs["preexec_fn"] = _apply_limits
        except Exception:
            pass
    proc = subprocess.Popen(cmd, **popen_kwargs)
    if cancel_token is not None:
        cancel_token.register_process(proc)

    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []
    stdout_bytes = 0
    stderr_limit = 512 * 1024
    stderr_bytes = 0
    overflow = False

    def _drain(stream: Any, target: list[bytes], limit: int, is_out: bool) -> None:
        nonlocal stdout_bytes, stderr_bytes, overflow
        if stream is None:
            return
        try:
            while True:
                chunk = stream.read(32768)
                if not chunk:
                    break
                if is_out:
                    stdout_bytes += len(chunk)
                    if stdout_bytes > max_stdout_bytes:
                        overflow = True
                        _terminate_proc_tree(proc)
                        break
                    target.append(chunk)
                else:
                    if stderr_bytes < limit:
                        remain = limit - stderr_bytes
                        target.append(chunk[:remain])
                        stderr_bytes += min(len(chunk), remain)
        except Exception:
            pass

    t_out = threading.Thread(target=_drain, args=(proc.stdout, stdout_chunks, max_stdout_bytes, True), daemon=True)
    t_err = threading.Thread(target=_drain, args=(proc.stderr, stderr_chunks, stderr_limit, False), daemon=True)
    t_out.start()
    t_err.start()

    if input_text is not None and proc.stdin is not None:
        try:
            proc.stdin.write(input_text.encode("utf-8"))
            proc.stdin.flush()
            proc.stdin.close()
        except OSError:
            pass

    deadline = time.monotonic() + max(0.1, float(timeout_sec))
    try:
        while proc.poll() is None:
            if cancel_token is not None and cancel_token.is_cancelled:
                _terminate_proc_tree(proc)
                t_out.join(timeout=1.0)
                t_err.join(timeout=1.0)
                raise DeepClonerError(ErrorTag.CANCELLED, cancel_token.reason, recoverable=True)
            if time.monotonic() > deadline:
                _terminate_proc_tree(proc)
                t_out.join(timeout=1.0)
                t_err.join(timeout=1.0)
                raise subprocess.TimeoutExpired(cmd, timeout_sec)
            time.sleep(0.02)
        t_out.join(timeout=2.0)
        t_err.join(timeout=2.0)
    finally:
        if cancel_token is not None:
            cancel_token.unregister_process(proc)

    if overflow:
        raise DeepClonerError(
            ErrorTag.RESOURCE_LIMIT,
            f"Subprocess stdout exceeded {max_stdout_bytes} byte cap",
            recoverable=False,
        )

    out_str = b"".join(stdout_chunks).decode("utf-8", errors="replace")
    err_str = b"".join(stderr_chunks).decode("utf-8", errors="replace")
    return subprocess.CompletedProcess(cmd, int(proc.returncode or 0), out_str, err_str)

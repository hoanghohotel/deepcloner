"""Token optimization, byte-budget delivery, pagination, and incremental savings tracking.

Adapted from morluto/rea (`src/domain/agentResultBudget.ts`, `src/server/toolResult.ts`, MIT):
- Uses conservative ESTIMATED_JSON_BYTES_PER_TOKEN = 3
- Never drops facts silently or refuses on budget overflow when retained evidence exists:
  instead retains the full artifact in store/blobs and returns a compact summary or page
  plus explicit `parentEvidenceId` and continuation guidance.
"""
from __future__ import annotations

import importlib.util
import json
from typing import Any

ESTIMATED_JSON_BYTES_PER_TOKEN = 3
DEFAULT_AGENT_BYTE_BUDGET = 32768
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def canonical_json_bytes(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8"))


def estimate_json_tokens(value: Any) -> int:
    """Conservative byte-based token estimate (bytes / 3). Not a BPE tokenizer count."""
    byte_len = canonical_json_bytes(value)
    return max(1, (byte_len + ESTIMATED_JSON_BYTES_PER_TOKEN - 1) // ESTIMATED_JSON_BYTES_PER_TOKEN)


def measure_actual_tokens(value: Any) -> dict[str, Any]:
    """Measure exact BPE token count with `tiktoken` (`cl100k_base`) when installed; otherwise report unavailable."""
    raw_str = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if importlib.util.find_spec("tiktoken") is not None:
        import tiktoken  # type: ignore
        enc = tiktoken.get_encoding("cl100k_base")
        return {
            "actualTokenizerTokens": len(enc.encode(raw_str)),
            "tokenizerMethod": "tiktoken_cl100k_base",
            "estimated": False,
        }
    return {
        "actualTokenizerTokens": None,
        "tokenizerMethod": "NOT_AVAILABLE",
        "estimated": True,
    }


def _summarize_item(item: Any, max_str: int = 160) -> Any:
    if isinstance(item, str):
        return item if len(item) <= max_str else item[: max_str - 3] + "..."
    if isinstance(item, dict):
        compact: dict[str, Any] = {}
        for idx, (k, v) in enumerate(item.items()):
            if idx >= 12:
                compact["_truncatedKeys"] = len(item) - idx
                break
            if isinstance(v, (dict, list)):
                if isinstance(v, list):
                    compact[k] = f"[{len(v)} items]"
                else:
                    compact[k] = f"{{{len(v)} keys}}"
            elif isinstance(v, str) and len(v) > max_str:
                compact[k] = v[: max_str - 3] + "..."
            else:
                compact[k] = v
        return compact
    if isinstance(item, list):
        return f"[{len(item)} items]"
    return item


def summarize_payload(payload: Any, *, max_preview_items: int = 5) -> dict[str, Any]:
    """Build a dense, truthful structural summary of an arbitrary evidence object."""
    if isinstance(payload, dict):
        keys_summary: dict[str, Any] = {}
        for k, v in payload.items():
            if isinstance(v, list):
                keys_summary[k] = {
                    "type": "array",
                    "count": len(v),
                    "preview": [_summarize_item(x) for x in v[:max_preview_items]],
                }
            elif isinstance(v, dict):
                keys_summary[k] = {
                    "type": "object",
                    "keyCount": len(v),
                    "sampleKeys": list(v.keys())[:10],
                }
            elif isinstance(v, str):
                keys_summary[k] = v if len(v) <= 200 else v[:197] + "..."
            else:
                keys_summary[k] = v
        return {"kind": "object_summary", "fields": keys_summary}
    if isinstance(payload, list):
        return {
            "kind": "array_summary",
            "totalItems": len(payload),
            "preview": [_summarize_item(x) for x in payload[:max_preview_items]],
        }
    return {"kind": "scalar_summary", "value": _summarize_item(payload, max_str=300)}


def paginate_collection(
    items: list[Any],
    *,
    offset: int = 0,
    limit: int = DEFAULT_PAGE_SIZE,
    feature_filter: str | None = None,
) -> dict[str, Any]:
    """Slice a list deterministically with optional feature-scope keyword filtering."""
    safe_offset = max(0, int(offset))
    safe_limit = max(1, min(MAX_PAGE_SIZE, int(limit)))
    filtered = items
    if feature_filter:
        needle = feature_filter.strip().lower()
        filtered = [
            item
            for item in items
            if needle in json.dumps(item, ensure_ascii=False, sort_keys=True).lower()
        ]
    total = len(filtered)
    slice_items = filtered[safe_offset : safe_offset + safe_limit]
    next_offset = (safe_offset + len(slice_items)) if (safe_offset + len(slice_items) < total) else None
    return {
        "totalCount": total,
        "offset": safe_offset,
        "limit": safe_limit,
        "returnedCount": len(slice_items),
        "nextOffset": next_offset,
        "featureFilter": feature_filter,
        "items": slice_items,
    }


class TokenBudgetManager:
    """Enforces byte/token delivery budgets and measures pre-vs-post token savings."""

    def __init__(self, byte_budget: int = DEFAULT_AGENT_BYTE_BUDGET) -> None:
        if byte_budget < 512:
            raise ValueError("byte_budget must be >= 512 bytes")
        self.byte_budget = int(byte_budget)

    def deliver(
        self,
        payload: Any,
        *,
        detail: str = "auto",
        evidence_id: str | None = None,
        offset: int = 0,
        limit: int = DEFAULT_PAGE_SIZE,
        collection_key: str | None = None,
        feature_filter: str | None = None,
    ) -> dict[str, Any]:
        """Return bounded delivery envelope with metrics and continuation instructions."""
        raw_bytes = canonical_json_bytes(payload)
        raw_tokens = estimate_json_tokens(payload)
        mode = detail if detail in ("auto", "summary", "page", "complete") else "auto"

        if mode == "complete" or (mode == "auto" and raw_bytes <= self.byte_budget and not feature_filter):
            delivered = payload
            delivery_mode = "complete"
            truncated = False
        elif mode == "page" or collection_key or feature_filter:
            target_list: list[Any]
            if isinstance(payload, list):
                target_list = payload
            elif isinstance(payload, dict):
                chosen = collection_key
                if not chosen:
                    for k, v in payload.items():
                        if isinstance(v, list):
                            chosen = k
                            break
                target_list = payload.get(chosen, []) if chosen and isinstance(payload.get(chosen), list) else []
            else:
                target_list = [payload]
            page = paginate_collection(
                target_list,
                offset=offset,
                limit=limit,
                feature_filter=feature_filter,
            )
            delivered = {"kind": "paged_evidence", "collection": collection_key, **page}
            delivery_mode = "page"
            truncated = page["nextOffset"] is not None or raw_bytes > canonical_json_bytes(delivered)
        else:
            delivered = summarize_payload(payload)
            delivery_mode = "summary"
            truncated = True

        # Ensure summary still respects tight byte budget by shrinking preview count if needed.
        if delivery_mode == "summary" and canonical_json_bytes(delivered) > self.byte_budget:
            delivered = summarize_payload(payload, max_preview_items=2)

        delivered_bytes = canonical_json_bytes(delivered)
        delivered_tokens = estimate_json_tokens(delivered)
        reduction_pct = round(
            max(0.0, (1.0 - (delivered_tokens / raw_tokens)) * 100.0), 2
        ) if raw_tokens > 0 else 0.0

        envelope: dict[str, Any] = {
            "deliveryMode": delivery_mode,
            "byteBudget": self.byte_budget,
            "rawBytes": raw_bytes,
            "deliveredBytes": delivered_bytes,
            "estimatedRawTokens": raw_tokens,
            "estimatedDeliveredTokens": delivered_tokens,
            "tokenReductionPercent": reduction_pct,
            "truncated": truncated,
            "parentEvidenceId": evidence_id,
            "data": delivered,
        }
        if truncated and evidence_id:
            envelope["continuation"] = {
                "tool": "inspect_evidence_view",
                "arguments": {
                    "evidence_id": evidence_id,
                    "detail": "page",
                    "offset": offset + limit if delivery_mode == "page" else 0,
                    "limit": limit,
                },
            }
        return envelope

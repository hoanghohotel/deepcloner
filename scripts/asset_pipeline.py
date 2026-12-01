"""Authorized Asset Pipeline for DeepCloner Strict Fidelity Mode."""
from __future__ import annotations

import hashlib
import json
import mimetypes
import shutil
from pathlib import Path
from typing import Any

from PIL import Image

AUTHORIZED_LICENSES = {"AUTHORIZED_MIT", "AUTHORIZED_PUBLIC_DOMAIN", "AUTHORIZED_OWNER"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def image_dimensions(path: Path) -> list[int] | None:
    try:
        with Image.open(path) as img:
            return [int(img.width), int(img.height)]
    except Exception:
        return None


def build_asset_manifest(
    assets: list[dict[str, Any]],
    strict_fidelity: bool = True,
) -> dict[str, Any]:
    """Validate asset rights and produce ASSET_MANIFEST.json."""
    entries: list[dict[str, Any]] = []
    blocked: list[str] = []

    for idx, item in enumerate(assets):
        license_status = str(item.get("licenseStatus") or "ASSET_RIGHTS_BLOCKED")
        source_url = str(item.get("sourceUrl") or "")
        asset_type = str(item.get("assetType") or "image")
        usage_location = str(item.get("usageLocation") or "")
        evidence_id = str(item.get("evidenceId") or f"ev-{idx + 1:04d}")
        local_path = item.get("localPath")

        content_hash = item.get("contentHash")
        dimensions = item.get("dimensions")
        mime_type = item.get("mimeType") or (mimetypes.guess_type(source_url)[0] or "application/octet-stream")

        if local_path and Path(local_path).is_file():
            p = Path(local_path)
            content_hash = content_hash or sha256_file(p)
            dimensions = dimensions or image_dimensions(p)

        if license_status in AUTHORIZED_LICENSES and item.get("downloadStatus") == "REUSED_EXACT":
            status = "AUTHORIZED_REUSED"
        else:
            status = "ASSET_RIGHTS_BLOCKED"
            blocked.append(source_url or usage_location)

        entries.append({
            "evidenceId": evidence_id,
            "sourceUrl": source_url,
            "assetType": asset_type,
            "contentHash": content_hash,
            "dimensions": dimensions,
            "mimeType": mime_type,
            "usageLocation": usage_location,
            "licenseStatus": license_status,
            "downloadStatus": item.get("downloadStatus") or "BLOCKED",
            "localPath": str(item.get("relativePath") or local_path or ""),
            "status": status,
        })

    overall = "PASS" if (not blocked or not strict_fidelity) else "ASSET_RIGHTS_BLOCKED"
    return {
        "schema": "deepcloner-asset-manifest/v1",
        "strictFidelity": strict_fidelity,
        "status": overall,
        "totalAssets": len(entries),
        "authorizedCount": len(entries) - len(blocked),
        "blockedCount": len(blocked),
        "assets": entries,
    }


def copy_authorized_asset(
    src_file: Path,
    dest_file: Path,
    *,
    source_url: str,
    usage_location: str,
    license_status: str,
    evidence_id: str,
    relative_path: str,
) -> dict[str, Any]:
    """Copy an authorized asset verbatim without altering or inventing SVG substitutes."""
    if license_status not in AUTHORIZED_LICENSES:
        return {
            "sourceUrl": source_url,
            "assetType": "image",
            "usageLocation": usage_location,
            "licenseStatus": "ASSET_RIGHTS_BLOCKED",
            "downloadStatus": "BLOCKED",
            "evidenceId": evidence_id,
        }
    dest_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_file, dest_file)
    return {
        "sourceUrl": source_url,
        "assetType": "image",
        "contentHash": sha256_file(dest_file),
        "dimensions": image_dimensions(dest_file),
        "mimeType": mimetypes.guess_type(dest_file.name)[0] or "application/octet-stream",
        "usageLocation": usage_location,
        "licenseStatus": license_status,
        "downloadStatus": "REUSED_EXACT",
        "localPath": str(dest_file),
        "relativePath": relative_path,
        "evidenceId": evidence_id,
    }


def write_asset_manifest(manifest: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

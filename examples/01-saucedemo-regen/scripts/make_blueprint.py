from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

out_dir = Path(__file__).resolve().parent.parent
repo_root = out_dir.parent.parent
skill_root = Path(os.environ.get("DEEPCLONER_SKILL_DIR", str(repo_root)))
scripts_dir = skill_root / "scripts"
if str(scripts_dir) not in sys.path:
    sys.path.insert(0, str(scripts_dir))

import blueprint  # noqa: E402


def build_regen_blueprint(target_dir: Path = out_dir) -> Path:
    ev = json.loads((target_dir / "evidence" / "original-evidence.json").read_text("utf-8"))
    bundle_records = []
    for r in ev["records"]:
        nodes = [{"tag": n.get("tag", ""), "role": "", "text": n.get("dataTest", "")} for n in r.get("domTree", [])]
        bundle_records.append({
            "schema": "deepcloner-browser-evidence/v1",
            "url": "http://127.0.0.1:4182" + (r.get("route") or "/"),
            "stateLabel": f"{r.get('device')}:{r.get('state')}",
            "viewport": r.get("viewport", {}),
            "i18n": {
                "htmlLang": r.get("domHierarchy", {}).get("lang") or "en",
                "dir": r.get("domHierarchy", {}).get("dir") or "ltr",
            },
            "observations": {"nodes": nodes},
        })
    bundle_path = target_dir / "evidence" / "original-bundle.json"
    bundle_path.write_text(
        json.dumps({"format": "deepcloner-evidence-bundle/v1", "records": bundle_records}, indent=2),
        encoding="utf-8",
    )

    bp_dir = target_dir / "blueprint"
    if bp_dir.exists():
        shutil.rmtree(bp_dir)
    rc = blueprint.main([str(bundle_path), "--out", str(bp_dir), "--include-reviewed-labels"])
    if rc != 0:
        raise RuntimeError(f"blueprint.main failed with exit code {rc}")
    shutil.copy2(bp_dir / "diagrams" / "observed-routes.mmd", bp_dir / "routes.mmd")
    return bp_dir


if __name__ == "__main__":
    build_regen_blueprint()
    print("Blueprint generated successfully")

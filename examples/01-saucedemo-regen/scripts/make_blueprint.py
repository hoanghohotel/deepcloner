import json
import shutil
import subprocess
from pathlib import Path

out_dir = Path(r"C:\Users\Administrator\Downloads\deepcloner-bench\examples\01-saucedemo-regen")
ev = json.loads((out_dir / "evidence" / "original-evidence.json").read_text("utf-8"))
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
bundle_path = out_dir / "evidence" / "original-bundle.json"
bundle_path.write_text(json.dumps({"format": "deepcloner-evidence-bundle/v1", "records": bundle_records}, indent=2), encoding="utf-8")

bp_dir = out_dir / "blueprint"
if bp_dir.exists():
    shutil.rmtree(bp_dir)
subprocess.run(
    [
        r"C:\Users\Administrator\Downloads\deepcloner-repo\.venv\Scripts\python.exe",
        r"C:\Users\Administrator\Downloads\deepcloner-isolated-run\.agent\skills\deepcloner\scripts\blueprint.py",
        str(bundle_path),
        "--out",
        str(bp_dir),
        "--include-reviewed-labels",
    ],
    check=True,
)
shutil.copy2(bp_dir / "diagrams" / "observed-routes.mmd", bp_dir / "routes.mmd")
print("Blueprint generated successfully")

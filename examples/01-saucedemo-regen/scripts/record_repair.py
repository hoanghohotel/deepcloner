import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(os.environ.get("DEEPCLONER_SKILL_DIR", str(Path(__file__).resolve().parents[3]))) / "scripts"))
import visual_repair_loop as vrl

base = Path(__file__).resolve().parent.parent
before = json.loads((base / "COMPONENT_DIFF_REPORT_ITER0.json").read_text("utf-8"))["screens"]
after = json.loads((base / "COMPONENT_DIFF_REPORT.json").read_text("utf-8"))["screens"]

history = vrl.record_repair_iteration(
    [],
    iteration=1,
    screens_before=before,
    screens_after=after,
    repairs_applied=[
        "Removed duplicate inventory_container class from outer [data-test='inventory-container'] wrapper (eliminated 40px vertical shift on desktop and mobile inventory)",
        "Removed unobserved .bm-overlay element from renderHeader() (eliminated grey overlay in desktop menu-open)",
        "Added width:100%;height:100% to img.bm-icon to match 20x20 container box",
        "Fixed literal currency symbol in src/locales/en.json checkout2.{itemTotal,tax,total} templates",
    ],
)
vrl.write_repair_history(history, base / "REPAIR_HISTORY.json")
print(json.dumps(history, indent=2))

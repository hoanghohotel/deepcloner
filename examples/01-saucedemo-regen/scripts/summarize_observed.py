import json
import re
from pathlib import Path

base = Path(r"C:\Users\Administrator\Downloads\deepcloner-bench\examples\01-saucedemo-regen")
d = json.loads((base / "evidence" / "observed-details.json").read_text("utf-8"))
out = base / "evidence" / "observed-summary.txt"

lines = []
for sheet in d.get("stylesheets_text", []):
    if sheet.get("css"):
        css_dir = base / "reconstructed-app" / "src" / "styles"
        css_dir.mkdir(parents=True, exist_ok=True)
        (css_dir / "observed.css").write_text(sheet["css"], encoding="utf-8")
        lines.append(f"Saved observed.css ({len(sheet['css'])} chars)")

for key in ["inventory_html", "menu_open_html", "cart_with_item_html", "checkout1_html", "checkout2_html", "checkout_complete_html", "item_detail_html", "locked_out_html"]:
    lines.append(f"\n==================== {key} ====================")
    lines.append(d.get(key, ""))

out.write_text("\n".join(lines), encoding="utf-8")
print("Wrote observed-summary.txt, size:", out.stat().st_size)

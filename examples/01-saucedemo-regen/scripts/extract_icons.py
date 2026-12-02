import json
import re
from pathlib import Path

base = Path(r"C:\Users\Administrator\Downloads\deepcloner-bench\examples\01-saucedemo-regen")
d = json.loads((base / "evidence" / "observed-details.json").read_text("utf-8"))

menu_html = d["menu_open_html"]
open_m = re.search(r'<img class="bm-icon"[^>]*srcset="([^"]*)"[^>]*src="([^"]*)"', menu_html)
close_m = re.search(r'<img class="bm-cross"[^>]*srcset="([^"]*)"[^>]*src="([^"]*)"', menu_html)
back_m = re.search(r'<img class="back-image"[^>]*src="([^"]*)"', d["cart_html"])
err_m = re.search(r'<svg[^>]*fa-circle-xmark[^>]*>.*?</svg>', d["locked_out_html"], re.S)
close_err_m = re.search(r'<button class="error-button"[^>]*>(.*?)</button>', d["locked_out_html"], re.S)

js = f"""// Exact icon/image URIs observed from live target DOM
export const OPEN_MENU_SRCSET = {json.dumps(open_m.group(1) if open_m else "")};
export const OPEN_MENU_SRC = {json.dumps(open_m.group(2) if open_m else "")};
export const CLOSE_MENU_SRCSET = {json.dumps(close_m.group(1) if close_m else "")};
export const CLOSE_MENU_SRC = {json.dumps(close_m.group(2) if close_m else "")};
export const BACK_IMAGE_SRC = {json.dumps(back_m.group(1) if back_m else "")};
export const ERROR_XMARK_SVG = {json.dumps(err_m.group(0) if err_m else "")};
export const ERROR_CLOSE_SVG = {json.dumps(close_err_m.group(1) if close_err_m else "×")};
"""
(base / "reconstructed-app" / "src" / "data" / "observed_icons.js").write_text(js, encoding="utf-8")
print("Wrote observed_icons.js")

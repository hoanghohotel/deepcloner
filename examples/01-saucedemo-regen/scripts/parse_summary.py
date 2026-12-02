import json
import re
from pathlib import Path

base = Path(r"C:\Users\Administrator\Downloads\deepcloner-bench\examples\01-saucedemo-regen")
d = json.loads((base / "evidence" / "observed-details.json").read_text("utf-8"))

inv = d["inventory_html"]
names = re.findall(r'class="inventory_item_name[^"]*"[^>]*>([^<]+)<', inv)
descs = re.findall(r'class="inventory_item_desc"[^>]*>([^<]+)<', inv)
prices = re.findall(r'class="inventory_item_price"[^>]*>([^<]+)<', inv)
imgs = re.findall(r'<img[^>]*class="inventory_item_img"[^>]*>', inv)
btns = re.findall(r'<button[^>]*data-test="add-to-cart-[^"]*"[^>]*>([^<]+)<', inv)
btn_tests = re.findall(r'data-test="(add-to-cart-[^"]*)"', inv)

print("=== PRODUCTS ===")
for i in range(len(names)):
    print(f"{i+1}. {names[i]} | {prices[i]} | btn={btn_tests[i] if i < len(btn_tests) else ''} | {imgs[i] if i < len(imgs) else ''}")
    print(f"   {descs[i] if i < len(descs) else ''}")

print("\n=== MENU ===")
m = re.search(r'<div class="bm-menu-wrap".*?</nav></div>', d["menu_open_html"], re.S)
print(m.group(0) if m else "no menu")

print("\n=== FOOTER ===")
f = re.search(r'<footer.*?</footer>', inv, re.S)
print(f.group(0) if f else "no footer")

print("\n=== CHECKOUT 1 ===")
c1 = re.search(r'<div id="checkout_info_container".*?</div></div></div>', d["checkout1_html"], re.S)
print(d["checkout1_html"][d["checkout1_html"].find("checkout_info_container"):d["checkout1_html"].find("<footer")])

print("\n=== CHECKOUT 2 ===")
print(d["checkout2_html"][d["checkout2_html"].find("checkout_summary_container"):d["checkout2_html"].find("<footer")])

print("\n=== CHECKOUT COMPLETE ===")
print(d["checkout_complete_html"][d["checkout_complete_html"].find("checkout_complete_container"):d["checkout_complete_html"].find("<footer")])

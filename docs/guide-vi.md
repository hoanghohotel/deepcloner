# DeepCloner v1.3.0 — Hướng dẫn chi tiết (Tiếng Việt)

## 1. DeepCloner làm được gì?
DeepCloner là skill dành cho Codex, Claude Code, Gemini CLI, Cursor, GitHub Copilot và Grok Build. Skill giúp AI khảo sát và tái tạo website dựa trên bằng chứng: route, popup, font, CSS, icon, media, mobile và ảnh đối chiếu. DeepCloner **không đảm bảo giống tuyệt đối**, không vượt CAPTCHA, WAF, đăng nhập, giới hạn tốc độ hoặc các quy định truy cập. Quyền mở trang bằng trình duyệt **không tự động đồng nghĩa** được phép thu thập tự động. Chỉ sử dụng nội dung/tài nguyên nằm trong phạm vi được cấp quyền.

## 2. Yêu cầu môi trường
- Python 3.10 trở lên (khuyên dùng 3.11+); Node.js 20 trở lên.
- Để chạy Playwright: `npm install playwright` và `npx playwright install chromium` trong dự án Node phù hợp.
- Để so ảnh: `python -m pip install Pillow`.
- Chrome hoặc Edge desktop nếu muốn sử dụng extension.
- Chế độ đăng nhập thủ công cần máy có giao diện đồ họa; máy cloud headless không tự hiển thị browser trên máy cá nhân.

## 3. Cài đặt và nâng cấp
Giải nén ZIP, mở terminal tại thư mục có `install.py`:

```bash
python install.py --platform all --project /duong/dan/du-an
python install.py --platform all --project /duong/dan/du-an --force
```

Dòng thứ hai ghi đè các file skill cũ; cần sao lưu nếu đã tự sửa. Muốn cài riêng dùng `--platform cursor`, `copilot`, `grok`, `claude`, `gemini` hoặc `codex`. Installer sao chép `SKILL.md`, các script, references, tài liệu ba ngôn ngữ và extension. Gemini có thêm `.gemini/commands/deepcloner.toml`.

Sau khi cài, thử `/deepcloner https://example.com` trong các agent hỗ trợ slash skill; Codex dùng `$deepcloner https://example.com`. Nếu không tìm thấy, khởi động lại agent hoặc yêu cầu trực tiếp "Use the deepcloner skill for URL ...". Khả năng nhận lệnh phụ thuộc từng phiên bản công cụ.

## 4. Chọn chế độ phát triển
- **Foundation (mặc định):** khảo sát các kiểu trang đại diện, trích xuất design system và tạo nền tảng dễ mở rộng; không tuyên bố đã lấy toàn bộ website.
- **Selective:** chỉ các route được chọn, ví dụ `--mode=selective --routes=/home,/projects`.
- **Full:** khảo sát sâu các route/trạng thái được phép xem trong giới hạn đã đặt; trang chưa quan sát được phải ghi BLOCKED.
- **Extend:** phát triển chức năng mới từ nền tảng; tách rõ phần thực sự quan sát và phần do mình phát triển.

Có thể đặt giới hạn `--max-pages=25 --depth=2` trong yêu cầu cho agent. Đây là tham số hướng dẫn skill, không nhất thiết là tham số CLI của mọi ứng dụng.

## 5. Chọn phương pháp khảo sát
- **Auto:** Playwright khảo sát trang công khai hoặc trang được phép tự động thu thập.
- **Interactive:** mở Chromium có giao diện để tự đăng nhập, AI chỉ khảo sát phần được cho phép.
- **Assisted:** người dùng điều hướng trang trong Chrome/Edge, dùng extension chụp từng route hoặc popup.
- **Offline:** dùng ảnh, JSON, HAR đã được kiểm duyệt và xuất hợp lệ; không buộc crawler truy cập website.

Ví dụ câu lệnh yêu cầu cho AI:

```text
/deepcloner https://example.com --mode=foundation --inspect=assisted
/deepcloner https://example.com --mode=selective --routes=/dashboard,/projects --inspect=interactive
/deepcloner https://example.com --mode=full --inspect=auto
```

`--inspect` là quy ước dành cho skill, chưa phải cú pháp terminal được mọi agent hỗ trợ.

## 6. Kiểm tra tình trạng truy cập

```bash
node scripts/access_assess.mjs https://example.com --out docs/deepcloner/access-report.json
```

Script chỉ mở trang một lần và trả về nhận định sơ bộ: `ACCESSIBLE_PUBLICLY`, `LOGIN_REQUIRED_OR_REDIRECT`, `MANUAL_REVIEW_REQUIRED`, `BLOCKED_OR_RESTRICTED` hoặc `NAVIGATION_FAILED`. Đây là phán đoán kỹ thuật, không xác nhận quyền sử dụng hay độ đầy đủ dữ liệu. Không có thao tác vượt bảo vệ.

## 7. Đăng nhập thủ công

```bash
node scripts/browser_session.mjs https://example.com --auth interactive
node scripts/browser_session.mjs https://example.com --auth resume
```

Browser mở bằng profile riêng ngoài repo (thường là `~/.deepcloner/profiles/<hostname>/chromium`). Người dùng tự điền email/mật khẩu, đăng nhập SSO và xác thực MFA ngay trong cửa sổ browser. Sau đó nhấn Enter trong terminal. Script **không tự xác nhận đăng nhập đã thành công** và không tự quét toàn bộ dashboard. Cookie trong profile rất nhạy cảm: không commit hoặc chia sẻ thư mục này; xóa profile khi không còn sử dụng.

## 8. Cài và dùng Browser Companion Extension (Chrome/Edge)
1. Mở `chrome://extensions` hoặc `edge://extensions`.
2. Bật **Developer mode**, chọn **Load unpacked**.
3. Chọn đúng thư mục `extension/` có file `manifest.json` (từ ZIP hoặc thư mục skill đã cài).
4. Mở website được phép khảo sát và đăng nhập bình thường nếu cần.
5. Mở đúng route muốn lấy. Nếu cần popup, **tự bấm mở popup trước**.
6. Bấm biểu tượng **DeepCloner Companion** trên trình duyệt.
7. Mặc định công cụ chỉ lấy hình học của các thành phần hiển thị, computed styles, danh sách font và metadata URL tài nguyên; **không lấy chữ hiển thị và không chụp ảnh**. Chỉ bật **Include visible text** / **Capture visible screenshot** khi thực sự cần và có quyền.
8. Chọn **Inspect current tab**, xem thông tin tóm tắt, rồi chọn **Export reviewed evidence** và xác nhận.
9. File JSON (và PNG nếu bật ảnh) nằm trong `Downloads/deepcloner-evidence/`. Kiểm tra, che dữ liệu riêng tư trước khi gửi cho AI. Lặp lại cho từng popup/trạng thái/viewport cần khảo sát.

Extension không tự truy cập các route khác, không tự đăng nhập, không gửi dữ liệu lên server và không tải toàn bộ CSS/JS gốc. Query string trong URL tài nguyên bị bỏ; tuy nhiên URL path và các trường được chọn vẫn có thể chứa thông tin nhạy cảm, nên phải xem lại file xuất.

## 9. Khảo sát bằng dữ liệu offline và HAR

```bash
python scripts/import_evidence.py ./capture.json --out docs/deepcloner/import-summary.json
python scripts/import_evidence.py ./sanitized.har --out docs/deepcloner/har-summary.json
```

Lệnh trên tạo **báo cáo metadata đã giới hạn**, không chép nguyên cookie, authorization header, request body hoặc toàn bộ HAR. HAR gốc vẫn có thể chứa dữ liệu đăng nhập; nên dùng chế độ xuất sanitized và kiểm tra trước khi chia sẻ. Nếu chỉ có screenshot, hãy dùng Foundation và đánh dấu CSS/font/JS chính xác là UNKNOWN hoặc INFERRED.

## 10. Chụp trang, so sánh và kiểm tra bằng chứng

```bash
node scripts/capture.mjs https://example.com --out docs/deepcloner/captures --viewport 1440x900
python scripts/visual_diff.py reference.png local.png --out docs/deepcloner/diffs
python scripts/plan.py https://example.com --mode foundation --out docs/deepcloner/run
python scripts/verify.py --run-dir docs/deepcloner/run --mode foundation
```

`capture.mjs` chỉ lấy một trang với giới hạn nội dung, **không** tự mở popup hay khảo sát hết route. `visual_diff.py` so sánh pixel khi hai ảnh cùng kích cỡ, tạo `diff.png`, `overlay.png`, `metrics.json`; con số sai khác không phải thước đo duy nhất. `verify.py` chỉ kiểm tra bằng chứng và trạng thái được khai báo, **chưa đánh giá độc lập chất lượng hình ảnh**. Cần test popup, mobile, chức năng và browser thực tế.

## 11. Khắc phục sự cố
- Thiếu `playwright`: cài package và Chromium binaries trong Node project.
- Không thấy cửa sổ đăng nhập: chạy trên máy có desktop hoặc chuyển Assisted/Offline.
- CAPTCHA/WAF/403: dừng tự động; xin quyền/allowlist chính thức hoặc thu thập thủ công nếu được phép. Không dùng proxy xoay, giả fingerprint hay solver.
- Thiếu popup: mở popup bằng tay trước khi chụp; phần chưa thấy để BLOCKED.
- Extension báo lỗi: kiểm tra đang chọn thư mục chứa trực tiếp `manifest.json`; các trang nội bộ browser có thể không cho capture.
- Tỷ lệ diff cao: kiểm tra font, viewport, nội dung, scroll trước khi sửa CSS.
- Đã có skill cũ: sao lưu rồi dùng `--force` để nâng cấp.
- Phiên hết hạn: người dùng tự đăng nhập lại, không tự động hóa mật khẩu/MFA.

## 12. Quy tắc nghiệm thu và bảo mật
Lưu route inventory, state inventory, manifest tài nguyên, ảnh reference/local/diff, các phần BLOCKED và kết quả test vào `docs/deepcloner/`. Không đánh dấu VERIFIED chỉ vì có screenshot. Trong Full mode phải đối chiếu route, popup, responsive, navigation và chức năng thực tế. Không đưa profile browser, HAR chưa lọc và ảnh chứa thông tin nhạy cảm lên Git hoặc vào AI cloud nếu chưa được kiểm duyệt.


## v1.4.0 — Extension Chrome, Brave, Edge và Firefox

**Tạo bản cài:** chạy `python browser-extension/build.py --out dist/extensions` từ thư mục `deepcloner`. Bốn thư mục giải nén `chrome`, `brave`, `edge`, `firefox` được tạo kèm ZIP tương ứng.

**Chrome:** mở `chrome://extensions`, bật Chế độ nhà phát triển, chọn **Load unpacked**, trỏ đến `dist/extensions/chrome`. **Brave:** làm tương tự ở `brave://extensions` với thư mục `brave`. **Edge:** dùng `edge://extensions` với thư mục `edge`. **Firefox:** mở `about:debugging#/runtime/this-firefox`, chọn **Load Temporary Add-on**, chọn `dist/extensions/firefox/manifest.json`. Firefox tải tạm thời, bản phân phối lâu dài cần ký qua Mozilla.

**Khảo sát:** (1) Mở website hợp lệ và tự đăng nhập. (2) Mở đúng route/popup cần khảo sát. (3) Nhấn biểu tượng extension, chọn Foundation/Selective/Full. (4) Bật dữ liệu text và screenshot nếu thực sự cần — mặc định tắt vì riêng tư. (5) Nhấn **Capture current state**, đặt nhãn nếu cần. (6) Lặp lại sau khi mở popup/tab mới. (7) Nhấn **Review & export**, xem danh sách, xác nhận và tải JSON. (8) Mở JSON, xóa dữ liệu riêng tư trước khi chuyển cho AI; nhấn **Clear all** để xóa dữ liệu lưu trong extension.

**Giới hạn:** extension không tự crawl, không tải CSS/JS gốc, không tự mở popup, không vượt CAPTCHA/WAF. URL loại bỏ query string nhưng dữ liệu nhạy cảm vẫn có thể xuất hiện trong screenshot, nội dung trang hoặc URL path. Có giới hạn 20 trạng thái và 8 MiB trong bộ nhớ extension. Chưa xác nhận hoạt động trên mọi phiên bản trình duyệt thực.


## v1.5.0 — Blueprint và AI web miễn phí

Sau khi người dùng xem xét và lọc bằng chứng JSON, chạy các lệnh bên dưới. Blueprint ghi nhận tuyến trang, trạng thái và ứng viên chức năng; **không chứng minh được cấu trúc backend thật**. Chuyển file và prompt thủ công sang ChatGPT/Claude/Gemini web; không cần API key. Kiểm tra JSON đầu ra và duyệt các giả định trước khi viết code.

```bash
python scripts/blueprint.py reviewed-capture.json --out my-blueprint
python scripts/web_ai_bridge.py my-blueprint/blueprint.json --out ai-tasks
python scripts/validate_ai_output.py --blueprint my-blueprint/blueprint.json --result ai-response.json
```

See `CHANGELOG.md` and `references/blueprints.md`.

## v1.5.1 — Website đa ngôn ngữ (bắt buộc, không hardcode)

Mọi giao diện được sinh ra phải dùng hệ thống i18n: tách văn bản khỏi component, lưu catalog theo locale (`locales/vi.json`, `locales/en.json`, `locales/zh-CN.json`). Không ghi cứng tiếng Việt/Anh/Trung trong JSX, Flutter UI, popup, lỗi xác thực, email hay SEO. Ngôn ngữ của website tham chiếu chỉ là bằng chứng; người dùng chọn ngôn ngữ nguồn, mặc định, dự phòng và mục tiêu. Hệ thống không tự bịa bản dịch.

```bash
python scripts/i18n_catalog.py reviewed-capture.json --out my-i18n --source-locale vi --target-locales en,zh-CN --reviewed-text
python scripts/check_i18n.py --dir my-i18n/locales --source-locale vi
```

Chỉ thêm `--reviewed-text` sau khi đã rà soát quyền sử dụng và dữ liệu nhạy cảm. Bản dịch thiếu được lưu `null` và sẽ khiến kiểm tra FAIL; cần dịch/xác nhận trước khi phát hành. Tài liệu đầy đủ: `references/i18n.md`.

## v1.6.0 — Đa thiết bị thông minh & i18n cấu hình tự do

DeepCloner v1.6.0 đánh giá độc lập từng hồ sơ trình duyệt/thiết bị thay vì giả định thu nhỏ cửa sổ desktop là giống mobile:

- **Quản lý hồ sơ thiết bị (`scripts/device_profiles.py`)**: hỗ trợ `desktop-chromium`, `desktop-firefox`, `desktop-webkit`, `iphone`, `android-phone`, `ipad-portrait`, `ipad-landscape`, `android-tablet`, và gộp bằng chứng thiết bị vật lý đã duyệt với `captureSource` (`emulated` so với `physical`) tách biệt rõ ràng.
- **Nhận diện UI thích ứng (`scripts/adaptive_ui.py`)**: phân loại `RESPONSIVE_WEB_DESIGN`, `ADAPTIVE_DESIGN`, `DYNAMIC_SERVING`, `MOBILE_URLS`, `DEVICE_SPECIFIC_SPA`, `HYBRID`, hoặc `UNKNOWN`, và xuất đủ 7 tệp JSON (`device-profiles.json`, `device-feature-matrix.json`, `route-variants.json`, `layout-strategy.json`, `responsive-breakpoints.json`, `interaction-states.json`, `cross-device-quality.json`).
- **Kiểm thử hình ảnh đa thiết bị (`scripts/cross_device_visual_qa.py`)**: chỉ so sánh ảnh khi khớp `browserProfile`, `viewport`, `locale`, `theme` và `interactionState`; hỗ trợ `ignoreRegions`, ngưỡng `maxDiffRatio` / `maxMeanDiff`, và luôn gắn `functionalE2ERequired: true` + `visualPassIsNotFunctionalPass: true`.
- **Khung i18n cấu hình tự do (`scripts/i18n_scaffold.py`) & Ranh giới phiên bản Free-first (`scripts/edition_boundaries.py`)**: sinh `src/i18n/` và `src/locales/<locale>.json` cho mọi ngôn ngữ cấu hình (ví dụ `fr`, `ja`, `ar`), hỗ trợ RTL, `Intl`, `hreflang`, thông báo xác thực và kiểm tra độ giãn dài bản dịch.

```bash
python scripts/device_profiles.py --locale fr --theme dark --out out/device-profiles.json
python scripts/adaptive_ui.py snapshots.json --out out/multi-device
python scripts/i18n_scaffold.py --out my-app --source-locale fr --default-locale fr --target-locales ja,ar
```


## v2.0.0 — Lõi hợp nhất, MCP Server & Phân tích JS AST chuyên sâu

DeepCloner v2.0.0 bổ sung lõi SQLite cục bộ (`.deepcloner/core.sqlite`), máy trạng thái 17 bước xác thực bằng chứng nguyên tử, kho blob SHA-256, CLI hợp nhất (`scripts/deepcloner_cli.py`), MCP server `stdio` JSON-RPC 2.0 xử lý đồng thời với hủy tiến trình con qua `notifications/cancelled`, khám phá tool `hot-cold` (`discover_tools`), bộ phân tích JS AST chuẩn `@babel/parser@8.1.5` không thực thi mã (`scripts/js_ast_engine.py`), chống DNS rebinding & SSRF trên Playwright, tích hợp tùy chọn `rea-agents@7.0.0` (`scripts/rea_provider.py`), benchmark độc lập `--mode release` (Chromium/Firefox/WebKit + negative control) và tối ưu token theo ngân sách.

```bash
# Cài đặt skill + cấu hình MCP cục bộ cho các AI agent
python universal_installer.py install --platform claude,codex,cursor,gemini --project . --mcp
python universal_installer.py mcp-doctor --platform claude,codex,cursor,gemini --project .

# Chạy CLI hợp nhất và đo hiệu quả giảm token
python scripts/deepcloner_cli.py mcp-doctor --profile hot-cold
python benchmark/run_token_benchmark.py
python benchmark/independent_benchmark.py --mode release
```

Xem thêm [MCP_TOOLS.md](../MCP_TOOLS.md), [ARCHITECTURE.md](../ARCHITECTURE.md), [MIGRATION_GUIDE.md](../MIGRATION_GUIDE.md), [SECURITY_REPORT.md](../SECURITY_REPORT.md) và [AUDIT_REMEDIATION.md](../AUDIT_REMEDIATION.md).

# DeepCloner Universal Installer 1.5.3 — Hướng dẫn tiếng Việt

**Bộ cài 1.5.3** cài **DeepCloner Agent Skill 1.5.3** vào thư mục agent. Nó không tự cài chương trình Codex/Claude/Gemini và không đăng ký plugin marketplace. Không cần API key hay Internet.

## Điều kiện

- Python 3.9+ (ưu tiên 3.11+).
- Đã giải nén toàn bộ ZIP; mở terminal trong thư mục `deepcloner`.
- Có quyền ghi vào thư mục dự án hoặc thư mục người dùng.

## Sử dụng nhanh

```bash
# Phát hiện các agent dựa vào cấu hình dự án và CLI có trong PATH
python universal_installer.py detect --project .

# Xem trước đường dẫn cài, không ghi file
python universal_installer.py install --platform codex,claude,gemini,opencode --project . --dry-run

# Cài vào dự án hiện tại
python universal_installer.py install --platform codex,claude,gemini,opencode --project .

# Kiểm tra các file đã cài
python universal_installer.py doctor --platform codex,claude,gemini,opencode --project .
```

Cài tất cả đường dẫn đã hỗ trợ: `python universal_installer.py install --platform all --project .`. Cài theo tự phát hiện: `python universal_installer.py install --platform detect --project .`. Nếu kết quả phát hiện sai hoặc trống, chọn `--platform` rõ ràng. Dùng `--scope user` để cài trong thư mục người dùng thay vì dự án.

**Nâng cấp:** `python universal_installer.py install --platform claude --project . --force`. Tùy chọn này thay thế toàn bộ thư mục skill cũ; hãy sao lưu nếu đã tự chỉnh sửa. Nếu gặp xung đột mà không có `--force`, bộ cài sẽ dừng thay vì ghi đè.

## Đường dẫn hỗ trợ

- Codex/Amp: `.agents/skills/deepcloner`
- Claude Code: `.claude/skills/deepcloner`
- Gemini CLI: `.gemini/skills/deepcloner`
- OpenCode: `.opencode/skills/deepcloner`
- Cursor: `.cursor/skills/deepcloner`
- GitHub Copilot: `.github/skills/deepcloner`
- Cline: `.cline/skills/deepcloner`
- Windsurf: `.windsurf/skills/deepcloner`
- Qoder: `.qoder/skills/deepcloner`
- Grok: `.grok/skills/deepcloner` (phụ thuộc sản phẩm/phiên bản; cần xác nhận)

`doctor` chỉ kiểm tra file tồn tại; hãy khởi động lại ứng dụng và kiểm tra nó thực sự nhận diện skill. Một số agent nhận skill thông qua lệnh tự nhiên chứ không có slash command. Codex thường dùng `$deepcloner`.

## Khi gặp lỗi

- **No supported agents detected:** chọn `--platform codex` hay tên agent cụ thể.
- **Already exists:** xem trước, sao lưu thay đổi cục bộ rồi dùng `--force`.
- **Permission denied:** chuyển `--project` sang thư mục bạn có quyền ghi; không nên chạy bằng quyền admin vô cớ.
- **Skill chưa hiện:** đóng/mở lại phiên agent, kiểm tra quyền và đường dẫn skill theo phiên bản ứng dụng.
- **Plugin archive invalid:** dùng gói plugin native của nền tảng; bộ cài này tạo *Agent Skills*, không tạo marketplace plugin.

Bộ cài chạy offline, không đọc mật khẩu, cookie, dữ liệu khảo sát hay tự tải dữ liệu lên cloud. Toàn bộ quy tắc i18n, Blueprint và Web AI Bridge giữ nguyên từ v1.5.3.


Bản 1.5.3 giữ lại bản sao `.deepcloner-backup-*` khi nâng cấp. `install.py` dùng cùng cơ chế an toàn, không tự tạo lệnh Gemini slash command. Di chuyển bản sao ra khỏi thư mục phát hiện skill trước khi xóa.

# Kiểm thử GitHub Actions — DeepCloner

Gói v1.5.2-CI bổ sung workflow kiểm thử chính DeepCloner và template cho dự án npm/TypeScript. Không phải v1.6.0 Multi-Device. Giải nén gói, dùng thư mục deepcloner làm gốc repository của skill để CI nhận `.github/workflows/deepcloner-ci.yml`. Workflow chạy unittest, kiểm tra JS, đóng gói extension và test website mẫu trên Chromium/Firefox/WebKit. API extension trong bài test popup được mô phỏng; chưa chứng nhận extension thật.

Với ứng dụng được tạo, yêu cầu agent đọc `references/ci-quality.md`, rồi tích hợp `ci-templates/node-web/` vào gốc dự án (không ghi đè tùy tiện). Cần package-lock, scripts lint/typecheck/test:unit/test:integration/test:i18n/build/start:ci/test:e2e thật; cấu hình Playwright, database test riêng, tài khoản mẫu và test từng chức năng đã duyệt. Đổi tên file ví dụ sau khi sửa; không chạy test trên website gốc hoặc production. Xem README của template để bật Semgrep CE và Lighthouse CI tùy chọn. Các công cụ miễn phí không đồng nghĩa runner private không có phí. Thiết bị mô phỏng không thay thế thiết bị thật.

Chạy local trước, tạo PR, xem báo cáo từng profile, đặt quality-gate làm required check nếu GitHub plan hỗ trợ. Không tuyên bố PASS khi còn test thiếu hoặc bị bỏ qua. Không gửi evidence thật, cookie, HAR, token, ảnh dashboard khách lên GitHub. Kiểm tra staging/production là bước riêng có phê duyệt.

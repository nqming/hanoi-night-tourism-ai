# Báo cáo kiểm thử: 10 ca hệ thống, 10 ca tấn công

Các ca chạy trên máy chủ thật của dự án (mở trên máy cá nhân), gọi API qua HTTP và bấm trên trình duyệt thật, với bản sao tạm của dữ liệu. Không ca nào chạm vào trang Render hay cơ sở dữ liệu Neon.

![Tổng hợp](tong-hop.png)

## Trong thư mục này có gì

| File | Dùng để |
| :--- | :--- |
| `tong-hop.png` | Bảng tổng hợp 20 ca |
| `SYS-01.png` … `ATK-10.png` | Mỗi ca một ảnh: tham số gửi đi, kết quả mong đợi, kết quả chạy thật |
| `*_man-hinh-*.png` | Ảnh màn hình của các ca chạy trên trình duyệt |
| [bang-test-case.md](bang-test-case.md) | Toàn bộ 20 ca dạng bảng chữ, để chép vào báo cáo |
| [ket-qua.json](ket-qua.json) | Kết quả gốc dạng dữ liệu |
| `truoc-khi-sua/` | Ảnh của 7 ca tấn công từng thành công, chạy trên code trước khi sửa |

## Danh sách ca

| Mã | Test case | Loại | Mức |
| :-- | :--- | :--- | :--- |
| SYS-01 | API trả đúng dữ liệu và báo lỗi rõ ràng | Automation test | API |
| SYS-02 | Thêm địa điểm mới, AI gợi ý được ngay | Automation test | API |
| SYS-03 | Người dùng lập, sửa và chia sẻ lịch trình trên web | Automation test | Hệ thống |
| SYS-04 | Khách nước ngoài hỏi trợ lý trên điện thoại | Automation test | Hệ thống |
| SYS-05 | Độ chính xác gợi ý trên 60 câu hỏi thật | AI test | API |
| SYS-06 | Lịch trình AI không phạm ràng buộc với 60 bộ tham số ngẫu nhiên | AI test | API |
| SYS-07 | Trợ lý AI hiểu giờ, tiền, ngôn ngữ và câu hỏi nối tiếp | AI test | API |
| SYS-08 | Trợ lý dùng câu trả lời của mô hình ngôn ngữ giả lập | Mock test | API |
| SYS-09 | Mô hình ngôn ngữ gặp sự cố, trợ lý vẫn trả lời | Mock test | API |
| SYS-10 | Dự báo mưa làm lịch trình đổi sang nơi trong nhà | Mock test | Hệ thống |
| ATK-01 | Vượt quyền và dò khóa quản trị | Broken Authentication / Brute force | API |
| ATK-02 | Chèn lệnh SQL | SQL Injection | API |
| ATK-03 | Chèn mã độc vào trang web | Cross-Site Scripting (XSS) | Hệ thống |
| ATK-04 | Đọc trộm file trên máy chủ | Path Traversal | API |
| ATK-05 | Điều khiển AI bằng câu lệnh cài trong câu hỏi | Prompt Injection | API |
| ATK-06 | Gọi dồn dập làm nghẽn AI | Denial of Service | API |
| ATK-07 | Gửi dữ liệu khổng lồ và dữ liệu dị dạng | Resource exhaustion / Malformed input | API |
| ATK-08 | Trang web lạ mượn trình duyệt của nạn nhân | CSRF / Clickjacking | Hệ thống |
| ATK-09 | Đầu độc dữ liệu để thay đổi gợi ý của AI | Data Poisoning | API |
| ATK-10 | Biến dạng câu hỏi để đánh lừa AI | Adversarial Input / Evasion | API |

## Lỗ hổng tìm được và cách sửa

Lần chạy đầu trên code cũ chỉ đạt 13/20 ca. Bảy ca tấn công thành công ít nhất một bước:

| Ca | Trước khi sửa | Cách sửa |
| :-- | :--- | :--- |
| ATK-01 | Thử 60 khóa quản trị liên tiếp mà không bị chặn | Sai 10 lần thì khóa 10 phút, kể cả khi đoán trúng sau đó |
| ATK-05 | Người dùng chèn được danh sách quán giả vào prompt; mô hình bị lừa thì link lừa đảo và khóa tới tay người dùng | Vô hiệu các thẻ do người dùng gõ; bỏ câu trả lời có link, khóa hoặc chỉ dẫn nội bộ |
| ATK-06 | 200/200 câu hỏi dồn dập đều được xử lý, chiếm máy chủ hơn 14 giây | Mỗi người tối đa 60 lần gọi AI mỗi phút |
| ATK-07 | Số NaN, vô cực, ký tự hỏng gây lỗi 500; gói 20 MB được nhận và gửi trả lại nguyên vẹn | Chặn gói quá 512 KB; dữ liệu sai trả lỗi 422 ngắn gọn |
| ATK-08 | Trang lạ nhúng được ứng dụng vào khung để lừa bấm | Thêm `X-Frame-Options`, `Content-Security-Policy` |
| ATK-09 | Đổi IP giả trong header để gửi 100/100 báo cáo giả (danh sách gợi ý vẫn không đổi) | Không tin header IP do người gửi tự đặt |
| ATK-10 | Ký tự ẩn, chữ Nga giống hệt, chữ dạng rộng làm AI hiểu sai ngân sách và gợi ý quán đắt hơn | Đưa câu hỏi về dạng chữ thường trước khi AI đọc |

ATK-02, ATK-03 và ATK-04 không thành công ngay từ đầu.

## Giới hạn

- Mô hình ngôn ngữ trong SYS-08, SYS-09 và ATK-05 là bản giả lập, vì dự án chạy bản miễn phí, không gọi Claude thật.
- ATK-06 mô phỏng một máy tấn công. Tấn công từ hàng nghìn máy cùng lúc cần lớp bảo vệ ở phía nhà cung cấp máy chủ.
- SYS-05 đo qua API vào ngày chạy, nên câu có chữ “tối nay” phụ thuộc nơi nào mở cửa hôm đó: 57 hoặc 58 trên 60 câu, tùy ngày trong tuần. Bộ 60 câu do người phát triển tự viết.

## Chạy lại

```bash
python tests/test_cases.py
```

Cần Chrome hoặc Edge. Lệnh ghi đè ảnh và bảng trong thư mục này, trừ file README và `truoc-khi-sua/`. Đặt `TEST_DATABASE_URL` trỏ tới một PostgreSQL **trống** để ATK-02 thử trên SQL thật; nếu không, ca này chạy trên file JSON. Lần chạy lưu ở đây dùng PostgreSQL 16.

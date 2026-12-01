# Kết quả Kaggle Pha 2 A+B+C

Bản tích hợp giữ được kết quả nghiệp vụ của cả ba cải tiến. Tìm chuyến trả đúng dữ liệu, gửi lại yêu cầu với cùng key chỉ tạo một booking và trừ ghế một lần, còn luồng tạo mới bỏ được năm truy vấn quan hệ trong lúc khóa chuyến. Cả **60 lượt đo** hoàn tất trong **26 phút 57 giây**, từ 22:16:49 đến 22:43:46 ngày 01/12/2026 (UTC+7), với **88.800 request thành công và 0 lỗi**. Thời gian này tính từ lúc benchmark bắt đầu, sau bước cài đặt và build.

## Điều kiện đo

- Baseline `main` là `01bb488`, có cùng mã backend với Pha 1 `fd6b5f3`. Bản A+B+C là `e89697c`. Hai bản chạy trong cùng phiên Kaggle với 4 CPU logic, OpenJDK 21.0.12.1, PostgreSQL 16.15 và connection pool 10. [Manifest và hash artifact](manifest.json)
- Mỗi kịch bản chạy với 10 và 20 worker, lặp 3 lần, luân phiên thứ tự `main` và A+B+C. Mỗi lượt khởi động backend và phục hồi cùng snapshot PostgreSQL. Script Python gửi số request cố định, warm-up trước khi bắt đầu tính p95 và RPS. [Notebook](../../../phase2/integration/busbooking-phase2-abc-kaggle.ipynb)
- 88.800 request trong cửa sổ đo gồm 48.000 GET và 40.800 POST. Bài tìm chuyến có hai bộ lọc trả lần lượt 286 chuyến theo ngày và 40 chuyến theo tuyến. Khi phân trang, bản gộp trả 20 chuyến đầu để đối chiếu với kết quả đầy đủ của `main`. [Số liệu từng lượt](summary.csv)

## Kết quả `main` và bản gộp

Mỗi ô ghi trung vị của ba lượt. Chỉ số p95 tính trên toàn bộ request của kịch bản ở mức worker tương ứng. RPS là số request thành công mỗi giây. Xem thống kê tách theo loại request và khoảng min–max trong [bảng so sánh](comparison.csv).

| Kịch bản | p95 10 worker (ms) | RPS 10 worker | p95 20 worker (ms) | RPS 20 worker |
|---|---:|---:|---:|---:|
| Tìm chuyến, trả đầy đủ | 116,77 → 73,05 (−37,4%) | 134,41 → 232,07 (+72,7%) | 232,88 → 169,39 (−27,3%) | 130,42 → 222,24 (+70,4%) |
| Tìm chuyến, xem trang đầu | 117,76 → 52,53 (−55,4%) | 130,90 → 310,35 (+137,1%) | 235,76 → 109,80 (−53,4%) | 129,76 → 314,81 (+142,6%) |
| Tạo booking không key, tải tập trung | 255,16 → 193,26 (−24,3%) | 113,01 → 137,23 (+21,4%) | 334,24 → 299,78 (−10,3%) | 114,93 → 132,00 (+14,9%) |
| Đặt vé có gửi lại | 189,87 → 162,32 (−14,5%) | 125,64 → 143,61 (+14,3%) | 288,31 → 251,58 (−12,7%) | 133,02 → 152,45 (+14,6%) |
| Tìm chuyến xen kẽ đặt vé có gửi lại | 130,04 → 122,82 (−5,6%) | 154,30 → 256,61 (+66,3%) | 275,21 → 217,13 (−21,1%) | 150,66 → 269,12 (+78,6%) |

Kết quả tìm chuyến đầy đủ khớp từng trường. Trang đầu của bản gộp đúng 20 chuyến theo giờ khởi hành và ID. Trong mỗi lượt retry và tải hỗn hợp, `main` tạo 1.200 booking cho 1.000 ý định, còn bản gộp tạo đúng 1.000 và trả 200 phản hồi đọc lại. Cả 100 cặp gửi đồng thời mỗi lượt đều có thời gian xử lý chồng nhau, và hai phản hồi của mỗi cặp trên bản gộp có cùng ID booking. Khi chạy hỗn hợp ở 10 worker, p95 riêng của đặt vé giảm khoảng 5% với khoảng min–max giữa hai bản còn chồng nhau. [Đối soát và chỉ số từng lượt](summary.csv)

## So với các benchmark riêng

| Cải tiến | Kết quả đo riêng | Kết quả bản gộp |
|---|---|---|
| **A · Tìm chuyến** | Pha 1 trả đầy đủ so với A3 trả trang đầu. Ở 10 và 20 người dùng, p95 giảm **73–75%** khi lọc theo ngày và **74–80%** khi lọc theo tuyến. [Báo cáo A](../phase2-a-20261124T190521Z/README.md) | Cùng hai loại bộ lọc, p95 giảm **57–59%** khi lọc theo ngày và **40–42%** khi lọc theo tuyến. Hai bộ lọc chạy xen kẽ đạt **2,37–2,43 lần** thông lượng của `main`. |
| **B · Gửi lại yêu cầu đặt vé** | Booking trùng và ghế trừ thừa giảm **200 → 0** mỗi lượt. Ở 20 người dùng, p95 của nhóm request gắn nhãn gửi lại giảm **13,8%**. [Báo cáo B](../phase2-b-20261118T154839Z/README.md) | Cùng kết quả **200 → 0** trong cả lượt retry riêng và tải hỗn hợp. Ở 20 worker, p95 của nhóm gắn nhãn gửi lại trong lượt retry riêng giảm **28,7%**, từ **285,63 xuống 203,64 ms**. [Số liệu nhóm gửi lại](retry-tagged.csv) |
| **C · Tạo booking không key, tải tập trung** | Tổng SQL giảm **11 → 7 lệnh/booking** và truy vấn quan hệ giảm **5 → 0**. p95 giảm **12–23%**, RPS tăng **13–16%**. [Báo cáo C](../phase2-c-20261126T010717Z/README.md) | Lặp lại đúng mức giảm **11 → 7 lệnh SQL** và **5 → 0 truy vấn quan hệ** mỗi booking. p95 giảm **10–24%**, RPS tăng **15–21%**. [Bảng so sánh](comparison.csv) |

`retry-tagged.csv` tính p95 từng lượt trên 200 request có nhãn `sequential` hoặc `concurrent` trong log của kịch bản `retry`, rồi lấy trung vị ba lượt để so hai bản.

Các tỷ lệ trong mỗi cột đều tính trên baseline của chính phiên đó. Benchmark riêng dùng Locust và có cách phân phối tải, dữ liệu hoặc số request khác với benchmark tích hợp. So sánh giữa các phiên cho thấy lợi ích vẫn xuất hiện trên bản gộp. Mức chênh giữa các tỷ lệ cần được kiểm tra bằng phép đo trực tiếp trong cùng phiên để quy cho việc tích hợp.

## Phạm vi kết luận

- GET kiểm tra trang đầu và trả đầy đủ. Phép đo trực tiếp A3 so với bản tích hợp và hiệu năng phân trang sâu nằm ngoài lượt đo này.
- POST có key mới được kiểm tra trong kịch bản retry và hỗn hợp. Phép đo riêng B so với B+C với key mới và không retry vẫn nằm trong kế hoạch hồi quy. [Kế hoạch Pha 2](../../../../docs/BusBooking_KeHoach_Pha2.md)
- Luồng tạo booking của bản gộp được đo khi tải dồn vào cùng chuyến. Số liệu CPU và chờ khóa, cùng cấu hình tải phân tán, nằm trong báo cáo riêng của C.

# Bus Booking System - Nền tảng đặt vé xe khách trực tuyến

## 1. Tổng quan đề tài

### 1.1. Bối cảnh

Hiện nay, nhu cầu di chuyển bằng xe khách rất phổ biến. Tuy nhiên, việc quản lý thông tin chuyến xe, lịch trình, số ghế còn trống và đặt vé vẫn có thể gặp nhiều bất tiện nếu được thực hiện thông qua các phương thức thủ công (phương thức truyền thống).

Về phía khách hàng, khó khăn trong việc tìm kiếm chuyến xe phù hợp và kiểm tra tình trạng ghế có thể mất nhiều thời gian, mất thời gian đi lại đến quầy để đặt vé.

Về phía nhà xe, việc quản lý chuyến xe, số lượng vé và thông tin hành khách cần đảm bảo tính chính xác, đặc biệt khi có nhiều yêu cầu đặt vé cùng lúc.

Vì vậy, hệ thống quản lý đặt vé xe khách trực tuyến được xây dựng nhằm cung cấp một nền tảng tập trung để người dùng tìm kiếm chuyến xe và thực hiện đặt vé, đồng thời hỗ trợ quản trị viên quản lý các dữ liệu cơ bản của hệ thống.

### 1.2. Vấn đề

Hệ thống tập trung giải quyết các vấn đề chính sau:

* Người dùng khó tìm kiếm và so sánh các chuyến xe phù hợp với nhu cầu di chuyển.
* Thông tin về tuyến đường, thời gian khởi hành, giá vé và số ghế còn trống cần được quản lý tập trung.
* Việc đặt vé thủ công gây khó khăn trong việc quản lý thông tin hành khách và số lượng vé.
* Số lượng ghế còn trống cần được cập nhật sau khi có booking.
* Người dùng cần có khả năng theo dõi các booking đã thực hiện.
* Quản trị viên cần có khả năng quản lý dữ liệu của hệ thống.

## 2. Chức năng và phạm vi pha 1

| Đối tượng | Chức năng chính |
|---|---|
| **Khách** | Tìm kiếm/xem chuyến xe, xem địa điểm, đăng ký và xác minh email bằng OTP |
| **USER** | Đăng nhập, cập nhật hồ sơ, đặt vé, xem lịch sử và hủy booking của mình |
| **ADMIN** | Quản lý nhà xe, phương tiện, địa điểm, tuyến đường, chuyến xe và tra cứu booking |
| **SUPER_ADMIN** | Có quyền của ADMIN và được nâng/hạ vai trò `USER` ↔ `ADMIN` |


## 3. Kiến trúc, công nghệ và tổ chức mã nguồn

BusBooking là **modular monolith**, kết hợp **Layered Architecture** với **Ports và Adapters**. Controller tiếp nhận HTTP; Business xử lý nghiệp vụ qua các interface (*ports*); adapter hiện thực truy cập dữ liệu, bảo mật và gửi email.

```mermaid
flowchart LR
    Client[Client / Postman] --> Security[Spring Security]
    Security --> API[Controller / DTO]
    API --> Business[Business Services]
    Business --> Domain[Domain]
    Business --> Ports[Outbound Ports]
    Adapter[Infrastructure Adapters] -.->|implements| Ports
    Adapter --> DB[(PostgreSQL)]
    Adapter --> SMTP[SMTP / Mailpit]
```

```text
src/main/java/com/example/busbooking/
├── api/           # Controllers, DTOs, mappers, validation
├── business/      # Services, commands, ports, results
├── domain/        # Models, enums, business exceptions
├── data/          # JPA entities, repositories, adapters, mappers
├── security/      # JWT, BCrypt, HMAC OTP, rate limiting
├── notification/  # SMTP email adapter
├── config/        # Cấu hình ứng dụng
└── exception/     # Chuẩn hóa lỗi HTTP
```

| Thành phần | Công nghệ và cách sử dụng |
|---|---|
| Backend | **Java 21, Spring Boot**, build/chạy bằng Maven Wrapper |
| Database | **PostgreSQL + Spring Data JPA**; **Flyway V1–V16** quản lý phiên bản schema |
| Bảo mật | **Spring Security, JWT, BCrypt**, email OTP; phân quyền theo vai trò |
| Tích hợp | **SMTP** gửi OTP; **Mailpit** hỗ trợ kiểm tra email khi phát triển |
| API và kiểm thử | REST/JSON, Springdoc OpenAPI/Swagger, JUnit, Mockito, Locust |
| Môi trường | Có thể dùng Docker cho PostgreSQL/Mailpit; cách chạy container phụ thuộc cấu hình repository |

## 4. Cấu hình và chạy nhanh (có thể xem chi tiết tại [Running Guide](docs/06-running-guide.md))

**Cần có:** JDK 21, PostgreSQL, SMTP (có thể dùng Mailpit) và source code chứa `pom.xml`, `mvnw.cmd`.

1. Chuẩn bị database PostgreSQL và SMTP; xác nhận địa chỉ/cổng đang sử dụng.
2. Cấu hình biến môi trường `DB_URL`, `DB_USERNAME`, `DB_PASSWORD`, `JWT_SECRET`, `EMAIL_OTP_SECRET` và `SMTP_*` theo [Running Guide](docs/06-running-guide.md). Hai secret phải độc lập; **Spring Boot chạy trực tiếp không tự đọc `.env`**.
3. Từ thư mục gốc repository, chạy:

   ```powershell
   $env:SPRING_PROFILES_ACTIVE = "dev"
   .\mvnw.cmd spring-boot:run
   ```

Khi kết nối database thành công, **Flyway kiểm tra/áp dụng các migration** khi ứng dụng khởi động. Với cấu hình local cổng `8085`, mở [Swagger UI](http://localhost:8085/swagger-ui/index.html) để thử API. Repository có `compose.yaml` cho PostgreSQL, backend và Mailpit; backend publish cổng `8086`. Xem cổng, bootstrap và hạn chế SMTP của profile `dev` tại [Running Guide](docs/06-running-guide.md).

## 5. API và kiểm thử

- Tài liệu api đầy đủ: [thiết kế API](docs/04-api-design.md); Swagger cung cấp đặc tả tại `http://localhost:8085/v3/api-docs` khi backend chạy và docs được bật.
- **File api json:** [api json file](docs/openapi.json)

- **Kiểm thử tự động:** JUnit/Mockito và integration test; chạy `.\mvnw.cmd test` sau khi cấu hình **database test riêng** như Running Guide.
- **Load test Pha 1 (Kaggle CPU, Locust):** tại 20 người dùng ảo, snapshot CSV ghi GET **2.834 request / 48,01 RPS**, POST **2.789 / 47,21 RPS**; console cuối lượt ghi tương ứng **2.864 / 48,05 RPS** và **2.816 / 47,16 RPS**. Cả hai nguồn ghi 0 lỗi; nguyên nhân chênh lệch và mốc thống kê chuẩn **chưa xác minh**. Đây là *baseline thử nghiệm*, không phải giới hạn hiệu năng của hệ thống. Xem [kết quả kiểm thử tải](load-tests/README.md).

## 6. Tài liệu chi tiết và bàn giao Pha 2

| Tài liệu | Nội dung |
|---|---|
| [1 Tổng quan và yêu cầu hệ thống](docs/01-overview-and-requirements.md) | Yêu cầu, actors, nghiệp vụ |
| [2 Thiết kế database](docs/02-database-design.md) | ERD, ràng buộc, Flyway migrations |
| [3 Kiến trúc hệ thống (pha 1)](docs/03-system-architecture.md) | Thành phần, kiến trúc và hướng phụ thuộc |
| [4 Thiết kế API](docs/04-api-design.md) | Các API, phân quyền và hợp đồng |
| [5 Tổ chức mã nguồn](docs/05-source-code-design.md) | Tổ chức packages, services, ports và adapters |
| [6 Hướng dẫn chạy](docs/06-running-guide.md) | Cấu hình, khởi chạy, kiểm tra và xử lý lỗi |
| [7 Kết quả kiểm thử tải](load-tests/README.md) | Kết quả baseline Locust, CSV và console |
| [8 Hướng dẫn kiểm thử tải](load-tests/scripts/load_testing.md) | Hướng dẫn chạy Locust, tạo fixture và phân tích kết quả |
| [9 Đối chứng Pha 2B](load-tests/phase2/b/README.md) | Notebook Kaggle và đối soát booking khi gửi lại request |
| [10 Kết quả tích hợp Pha 2 A+B+C](load-tests/results/phase2/phase2-abc-results-20261201T151640-745003Z/README.md) | Kết quả Kaggle của bản gộp và đối chiếu với benchmark riêng của A, B và C |

> **Lưu ý:** Không commit `.env`, mật khẩu, JWT/OTP secret hay dữ liệu cá nhân thật. Khi thay đổi database, tạo migration Flyway mới thay vì sửa migration đã áp dụng.


## 7. Cải tiến hệ thống pha 2

Ở Pha 1, hệ thống đọc và trả dư dữ liệu khi tìm chuyến, có thể tạo vé trùng khi ứng dụng gửi lại yêu cầu, và thực hiện thêm truy vấn trong lúc khóa chuyến. Pha 2 thực hiện cải tiến A thêm chỉ mục, phân trang và chỉ lấy dữ liệu cần hiển thị. Cải tiến B dùng mã yêu cầu để nhận biết lần đặt đã xử lý. Cải tiến C chỉ đọc thông tin cần để tạo vé trong lúc giữ khóa.

Kết quả của mỗi cải tiến được đối chiếu với Pha 1 (baseline) chạy trong cùng phiên kiểm thử.[Báo cáo chi tiết Pha 2](docs/08-bao-cao-cai-tien-kien-truc-pha-2.md)

### 7.1. Đọc và trả dư dữ liệu khi tìm chuyến – Cải tiến A

#### Vấn đề hệ thống gặp phải

1. Trong bài đo Pha 1, tìm theo ngày hoặc theo ngày kèm tuyến phải quét toàn bộ bảng chuyến.
2. API trả toàn bộ danh sách dù người dùng chỉ cần xem vài chuyến đầu.
3. Truy vấn đọc nhiều trường hơn mức cần để hiển thị danh sách.

> Ví dụ, bạn chỉ muốn xem 20 chuyến đầu trong một ngày có 286 chuyến. Pha 1 vẫn quét cả bảng, đọc thêm các cột ngoài phần danh sách và gửi về đủ 286 chuyến.

Trong [lượt tìm chuyến theo ngày của Pha 1](load-tests/results/phase2/phase2-a-20261124T120538Z/trace/P1/plans.csv#L5), PostgreSQL quét toàn bộ bảng `trips` (`Seq Scan trips`) vì chưa có index phù hợp cho bộ lọc theo ngày khởi hành. Trong 53.412 chuyến được kiểm tra, [286](load-tests/results/phase2/phase2-a-20261124T120538Z/trace/P1/date-only-trip-scan.json#L14) chuyến khớp ngày và [53.126](load-tests/results/phase2/phase2-a-20261124T120538Z/trace/P1/date-only-trip-scan.json#L17) chuyến bị loại. Truy vấn đọc 36 cột, gồm cả thông tin liên hệ của nhà xe. Vì chưa phân trang, API gửi đủ [286 chuyến khớp ngày](load-tests/results/phase2/phase2-a-20261124T120538Z/trace/P1/response_ids.json#L50) về ứng dụng dù người dùng chỉ cần xem 20 chuyến đầu.

#### Cải tiến

1. A1 – Thêm index theo thời gian khởi hành và tuyến để PostgreSQL tìm nhanh nhóm chuyến phù hợp.
2. A2 – Phân trang tại PostgreSQL theo `page` và `size`. Ví dụ, `page=0&size=20` chỉ trả 20 chuyến đầu để ứng dụng tải đúng trang đang xem.
3. A3 – Dùng projection để truy vấn trực tiếp các cột cần hiển thị như giờ khởi hành, giá vé và số ghế trống.

Ba thay đổi giúp hệ thống bớt dữ liệu phải tra cứu, xử lý và gửi đi để người dùng thấy danh sách chuyến sớm hơn.

#### Kết quả so sánh

Mô phỏng 10 người dùng gửi liên tục `GET /api/trips` trên dữ liệu 53.412 chuyến. Ngày được lọc có 286 chuyến phù hợp. Mỗi cấu hình chạy ba lượt, mỗi lượt làm nóng 60 giây rồi đo trong 120 giây. A1 so với Pha 1 khi cùng trả đầy đủ, A2 so trả đầy đủ với trang đầu 20 chuyến trên cùng bản, còn A3 so với A2 khi cùng trả đầy đủ. p95 và RPS là trung vị của ba lượt.

| Cải tiến | Chỉ số | Trước | Sau | Thay đổi |
|---|---|---:|---:|---:|
| A1 · Pha 1 → bản có chỉ mục | p95 (ms) | 71,58 | **42,27** | **Giảm 41,0%** |
| A2 · Trả đầy đủ → trang đầu | Số chuyến mỗi phản hồi | 286 | **20** | **Giảm 266 chuyến** |
| A2 · Trả đầy đủ → trang đầu | Dung lượng phản hồi (byte) | 128.406 | **8.966** | **Giảm 93,0%** |
| A2 · Trả đầy đủ → trang đầu | p95 (ms) | 47,61 | **22,99** | **Giảm 51,7%** |
| A3 · A2 → A3, cùng trả đủ 286 chuyến | Số cột dữ liệu đọc cho mỗi chuyến | 36 | **14** | **Giảm 22 cột** |
| A3 · A2 → A3, cùng trả đủ 286 chuyến | p95 (ms) | 47,61 | **32,11** | **Giảm 32,5%** |
| Tổng thể A · Pha 1 trả đủ → A3 trả trang đầu | p95 (ms) | 76,56 | **20,64** | **Giảm 73,0%** |
| Tổng thể A · Pha 1 trả đủ → A3 trả trang đầu | RPS | 178,2 | **702,0** | **Gấp 3,9 lần** |

[Kết quả đo A1](load-tests/results/phase2/phase2-a-20261124T120538Z/README.md) · [Kết quả đo A2 và A3](load-tests/results/phase2/phase2-a-20261124T190521Z/README.md)

### 7.2. Đặt vé trùng khi gửi lại yêu cầu – Cải tiến B

#### Vấn đề hệ thống gặp phải

Nếu mất phản hồi sau khi đặt vé thành công, gửi lại yêu cầu có thể tạo booking trùng và trừ ghế lần nữa.

> Ví dụ, bạn mua một vé khi xe còn 3 ghế. Mạng ngắt sau khi hệ thống lưu vé, nên ứng dụng gửi lại yêu cầu. Pha 1 có thể tạo tổng cộng 2 booking và làm số ghế trống giảm từ 3 xuống 1.

Ở [lần mua `B-00030` trong bài đo Pha 1](load-tests/results/phase2/phase2-b-20261118T154839Z/01_retry_P1/intent_results.csv#L31), ứng dụng gửi yêu cầu hai lần cho cùng một lượt mua một vé. Hệ thống coi lần gửi lại là lượt mua mới nên tạo hai booking và trừ hai ghế, thừa một ghế so với yêu cầu ban đầu.

#### Cải tiến

Dùng `Idempotency-Key` làm mã cho mỗi lần đặt vé. Ràng buộc duy nhất theo người mua và mã bảo đảm chỉ một yêu cầu được tạo vé, kể cả khi hai yêu cầu đến cùng lúc. Khi gửi lại cùng mã và nội dung, ứng dụng nhận booking đã lưu.

Nhờ vậy, người dùng có thể thử lại khi mất phản hồi mà một lần mua vẫn chỉ tạo một booking và trừ ghế một lần.

#### Kết quả so sánh

Mô phỏng 20 người dùng gửi `POST /api/bookings` trên 1.000 chuyến, mỗi chuyến có 4 ghế. Mỗi bản chạy ba lượt cho từng kịch bản. Kịch bản đầu gửi 1.000 yêu cầu mua một vé. Kịch bản còn lại gửi thêm 200 yêu cầu cùng mã, gồm 100 yêu cầu gửi sau và 100 yêu cầu gửi đồng thời với lần gửi đầu. Bảng đối chiếu booking, số ghế bị trừ thừa và trung vị p95 của ba lượt.

| Chỉ số | Pha 1 | Pha 2B | Thay đổi |
|---|---:|---:|---:|
| Booking được tạo trong lượt có gửi lại | 1.200 | **1.000** | **Giảm 200 booking** |
| Booking trùng | 200 | **0** | **Giảm 200 booking** |
| Ghế bị trừ thừa | 200 | **0** | **Giảm 200 ghế** |
| p95 của nhóm yêu cầu gửi lại (ms) | 206,94 | **178,47** | **Giảm 13,8%** |
| p95 của lượt chỉ gửi một lần (ms) | 209,01 | 222,92 | Tăng 6,7% |

Lần đặt đầu tiên có thêm bước lưu mã yêu cầu và kết quả để hệ thống có thể trả lại khi người dùng gửi lại. [Kết quả kiểm thử Pha 2B](load-tests/results/phase2/phase2-b-20261118T154839Z/README.md)

### 7.3. Truy vấn dư trong lúc khóa chuyến để tạo vé – Cải tiến C

#### Vấn đề hệ thống gặp phải

Luồng tạo vé đọc thêm dữ liệu tuyến, địa điểm, xe và nhà xe trong lúc khóa chuyến, khiến các yêu cầu đặt cùng chuyến phải chờ lâu hơn.

> Ví dụ, An và Bình cùng đặt một chuyến vẫn còn đủ ghế. Khi hệ thống đang giữ khóa để xử lý vé của An và đọc thêm thông tin tuyến, xe, yêu cầu của Bình phải chờ mới được kiểm tra ghế.

Trong [bản ghi SQL của lượt đặt 4.000 vé ở Pha 1](load-tests/results/phase2/phase2-c-20261126T010717Z/01_u20_concentrated_P1/sql.csv#L2-L11), hệ thống thực hiện 20.000 lượt đọc tuyến, điểm đi, điểm đến, xe và nhà xe, tức 5 truy vấn đọc thêm mỗi booking. Các lượt đọc này diễn ra trong lúc giữ khóa chuyến, khiến những yêu cầu đặt cùng chuyến phải chờ thêm.

#### Cải tiến

Khóa dòng chuyến (row lock) và chỉ lấy mã chuyến, trạng thái, giá vé và số ghế trống để tạo snapshot dùng khi đặt vé. Hệ thống trừ ghế và lưu booking trong cùng một transaction, nên hai thay đổi cùng thành công hoặc cùng được hoàn tác.

Cách này giảm công việc trong lúc giữ khóa để xử lý nhanh hơn khi nhiều người đặt cùng chuyến, đồng thời vẫn kiểm soát đúng số ghế còn trống.

#### Kết quả so sánh

Mô phỏng 20 người dùng gửi 4.000 yêu cầu mua một vé trên 100 chuyến, mỗi chuyến có 40 ghế. Các yêu cầu được gom theo chuyến để tạo tải tập trung và bỏ `Idempotency-Key` để đo riêng luồng tạo vé. Mỗi bản chạy ba lượt với cùng dữ liệu ban đầu. Bảng so số lệnh SQL mỗi booking và trung vị p95, RPS của ba lượt.

| Chỉ số | Pha 1 | Pha 2C | Thay đổi |
|---|---:|---:|---:|
| Truy vấn đọc thêm thông tin tuyến, địa điểm, xe và nhà xe mỗi booking | 5 | **0** | **Giảm 5 truy vấn** |
| Tổng số lệnh SQL mỗi booking | 11 | **7** | **Giảm 4 lệnh** |
| p95 tạo vé (ms) | 203,0 | **178,1** | **Giảm 12,3%** |
| RPS | 205,6 | **237,8** | **Tăng 15,7%** |

Đối soát xác nhận số ghế trống cộng số ghế đã đặt khớp với sức chứa của từng chuyến thử nghiệm. [Kết quả kiểm thử Pha 2C](load-tests/results/phase2/phase2-c-20261126T010717Z/README.md)

### 7.4. Kết quả hệ thống sau ba cải tiến

Pha 1 và bản gộp A+B+C chạy năm kịch bản trong bảng trên cùng phiên Kaggle, ở mức 10 và 20 luồng gửi yêu cầu. Mỗi cấu hình lặp ba lượt, khôi phục dữ liệu ban đầu và làm nóng hệ thống trước khi đo. Trong kịch bản xem trang đầu và tải hỗn hợp, Pha 1 trả toàn bộ danh sách, còn Pha 2 trả 20 chuyến đầu. Hai bản xử lý tổng cộng 88.800 yêu cầu thành công qua 60 lượt, với 0 lỗi. Bảng ghi trung vị ba lượt ở mức 20 luồng và phần trăm thay đổi so với Pha 1.

| Kịch bản | p95 Pha 1 (ms) | p95 Pha 2 (ms) | RPS Pha 1 | RPS Pha 2 |
|---|---:|---:|---:|---:|
| Tìm chuyến, trả đầy đủ | 232,88 | **169,39 (−27,3%)** | 130,42 | **222,24 (+70,4%)** |
| Tìm chuyến, xem trang đầu | 235,76 | **109,80 (−53,4%)** | 129,76 | **314,81 (+142,6%)** |
| Nhiều yêu cầu đặt cùng chuyến, không dùng mã chống đặt trùng | 334,24 | **299,78 (−10,3%)** | 114,93 | **132,00 (+14,9%)** |
| Đặt vé có gửi lại yêu cầu | 288,31 | **251,58 (−12,7%)** | 133,02 | **152,45 (+14,6%)** |
| Tìm chuyến xen kẽ đặt vé có gửi lại | 275,21 | **217,13 (−21,1%)** | 150,66 | **269,12 (+78,6%)** |

Khi cả hai bản trả đầy đủ, dữ liệu chuyến khớp từng trường. Ở cả hai kịch bản có gửi lại, số booking trùng và số ghế bị trừ thừa đều **giảm từ 200 xuống 0 mỗi lượt**. [Kết quả và đối soát bản tích hợp](load-tests/results/phase2/phase2-abc-results-20261201T151640-745003Z/README.md)

### 7.5. Tổng quan kiến trúc sau cải tiến

Hệ thống gồm một ứng dụng Spring Boot tổ chức theo mô hình modular monolith và một cơ sở dữ liệu PostgreSQL dùng chung. Trong ứng dụng, luồng tìm chuyến đọc dữ liệu phục vụ hiển thị. Luồng đặt vé kiểm tra xem yêu cầu đã được xử lý chưa nếu có mã yêu cầu. Với lần đặt mới, hệ thống kiểm tra ghế, cập nhật số ghế còn trống và lưu booking trong cùng một giao dịch.

```mermaid
flowchart LR
    Client[Người dùng / Ứng dụng] --> API
    subgraph App[Ứng dụng Spring Boot]
        API[API / Spring Security]
        API --> Search[Tìm chuyến]
        Search --> Page[Lọc chuyến và trả kết quả]
        API --> Booking[Đặt vé]
        Booking --> Check{Đã đặt với mã này?}
        Check -->|Có| Replay[Đọc lại kết quả đặt vé]
        Check -->|Chưa có hoặc không gửi mã| Create[Kiểm tra ghế, trừ ghế và lưu booking]
    end
    Page --> DB[(PostgreSQL)]
    Replay --> DB
    Create --> DB
```

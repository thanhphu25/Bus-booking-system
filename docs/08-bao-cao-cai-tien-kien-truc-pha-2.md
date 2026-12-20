# BusBooking | Báo cáo cải tiến kiến trúc từ Pha 1 đến Pha 2

- **Pha 1** xây dựng backend tìm chuyến và đặt vé trên một ứng dụng Spring Boot và một cơ sở dữ liệu PostgreSQL. [Đề bài](2026.md)
- **Pha 2** tối ưu đường đọc tìm chuyến, chống đặt vé trùng khi gửi lại yêu cầu và giảm số truy vấn trong lúc khóa chuyến. [Kế hoạch Pha 2](BusBooking_KeHoach_Pha2.md) · [Kết quả tích hợp](../load-tests/results/phase2/phase2-abc-results-20261201T151640-745003Z/README.md)

## 1. Kiến trúc và các luồng chính ở Pha 1

- **Mốc baseline** là commit `fd6b5f3` (`fd6b5f3026412d2359d70bfad681fc0773c8bcae`). Ứng dụng tổ chức theo kiến trúc **modular monolith** trên Java 21 và Spring Boot. [Thiết kế kiến trúc](03-system-architecture.md)
- **Người dùng** có thể tìm hoặc xem chuyến và đăng ký tài khoản. Sau khi đăng nhập, họ có thể đặt vé, xem lịch sử và hủy vé của mình. Quản trị viên quản lý danh mục, chuyến và tra cứu vé. [Tổng quan nghiệp vụ](01-overview-and-requirements.md)
- **Dữ liệu** tài khoản, nhà xe, địa điểm, phương tiện, tuyến, chuyến và booking được lưu trên PostgreSQL. Flyway quản lý schema qua V1–V16. [Thiết kế dữ liệu](02-database-design.md)

```mermaid
flowchart LR
    Client["Client REST/JSON"] --> Security["Spring Security"]
    subgraph App["Spring Boot · modular monolith Pha 1"]
        Security --> API["Controller và DTO"]
        API --> Business["Business service"]
        Business --> Domain["Domain model và quy tắc nghiệp vụ"]
        Business --> Ports["Repository, security và notification ports"]
        Ports --> Data["Persistence adapters · JPA/JDBC"]
        Ports --> Email["SMTP adapter"]
    end
    Data --> DB[("PostgreSQL · Flyway V1–V16")]
    Email --> SMTP["SMTP / Mailpit"]
```

- **Phân lớp** giúp tách nghiệp vụ khỏi chi tiết hạ tầng. Business khai báo port, adapter hiện thực port bằng JPA, JDBC hoặc SMTP. Các mũi tên trong sơ đồ thể hiện luồng gọi khi chạy. [Tổ chức mã nguồn](05-source-code-design.md)
- **Xác thực và phân quyền** do Spring Security xử lý qua JWT trên các API cần đăng nhập. [Thiết kế API](04-api-design.md)

### Luồng xử lý API

- **Tìm chuyến** · `GET /api/trips`
  - Luồng gọi đi từ `TripController` đến `TripService`, rồi qua port `TripRepository` tới adapter. Adapter dùng `JOIN FETCH` để lấy `TripEntity` cùng tuyến, điểm đi, điểm đến, xe và nhà xe. [Controller tìm chuyến Pha 1](https://github.com/thanhphu25/Bus-booking-system/blob/fd6b5f3026412d2359d70bfad681fc0773c8bcae/src/main/java/com/example/busbooking/api/controller/TripController.java)
  - API lọc theo điểm đi, điểm đến và ngày khởi hành. Ngày `D` tương ứng khoảng `[D 00:00, D+1 00:00)`.
  - Toàn bộ kết quả được sắp theo giờ khởi hành, chuyển từ entity sang domain `Trip`, rồi sang DTO và JSON. [Truy vấn Trip Pha 1](https://github.com/thanhphu25/Bus-booking-system/blob/fd6b5f3026412d2359d70bfad681fc0773c8bcae/src/main/java/com/example/busbooking/data/repository/SpringDataTripRepository.java)
- **Xem chi tiết** · `GET /api/trips/{tripId}`. Dùng cùng service và repository port. `findDetailedById` truy vấn theo ID và nạp các quan hệ của chuyến.
- **Tạo vé** · `POST /api/bookings`
  - Sau xác thực JWT và kiểm tra đầu vào, `BookingService.create` mở transaction. Repository khóa dòng `trips` bằng khóa bi quan rồi mapper dựng `Trip` chi tiết.
  - Service kiểm tra trạng thái `SCHEDULED` và số ghế, trừ ghế có điều kiện, tính tiền theo giá chuyến và lưu booking `CONFIRMED`.
  - API trả `201` khi thành công. Lỗi lưu booking làm rollback cả cập nhật ghế. [BookingService Pha 1](https://github.com/thanhphu25/Bus-booking-system/blob/fd6b5f3026412d2359d70bfad681fc0773c8bcae/src/main/java/com/example/busbooking/business/service/BookingService.java)
- **Hủy vé** · `DELETE /api/bookings/{bookingId}`. Service khóa booking, kiểm tra quyền và trạng thái, rồi khóa chuyến và kiểm tra sức chứa xe trước khi hoàn ghế và chuyển booking sang `CANCELLED`.

### Số đo baseline ban đầu

- **Điều kiện đo** gồm 20 người dùng ảo, chạy 60 giây có tăng tải dần và nghỉ 0,2–0,6 giây giữa các request. [Báo cáo tải Pha 1](../load-tests/README.md)
- **GET** dùng 5 chuyến, trộn yêu cầu danh sách và chi tiết theo tỷ lệ 3:1. [GET CSV](../load-tests/results/busbooking_baseline/baseline_summary.csv)
- **POST** dùng 1.000 chuyến, mỗi chuyến 4 ghế, với một tài khoản test dùng chung. [POST CSV](../load-tests/results/busbooking_baseline/booking_summary.csv)
- **Chỉ số** lấy từ snapshot CSV. p95 là phân vị 95 của độ trễ. RPS là số request mỗi giây.

| Kịch bản | Request | RPS | p95 | Lỗi Locust |
|---|---:|---:|---:|---:|
| GET danh sách và chi tiết chuyến | 2.834 | 48,01 | 6 ms | 0 |
| POST tạo vé | 2.789 | 47,21 | 25 ms | 0 |

- **Đối soát ghế** ghi nhận 0 chuyến lệch cân bằng ghế sau lượt POST. [Đối soát ghế baseline](../load-tests/results/busbooking_baseline/booking_manifest.json)
- **Giới hạn số liệu** gồm hai điểm. Manifest có hash JAR nhưng thiếu commit dùng để build. Số request trong CSV khác số cuối lượt trên console. [Manifest baseline](../load-tests/results/busbooking_baseline/manifest.json)
- **Cơ sở tính mức cải thiện** là số đo Pha 1 được build lại và chạy trong cùng phiên với từng bản cải tiến. Bảng trên dùng để tham chiếu hiện trạng ban đầu.

## 2. Vấn đề đặt ra và hướng cải tiến

- **A · Tìm chuyến đọc và trả dư dữ liệu**
  - **Bằng chứng.** Pha 1 trả toàn bộ kết quả và nạp entity qua `JOIN FETCH`. V16 hoãn bốn index truy vấn danh mục. Trên 53.412 chuyến, bộ lọc tuyến và ngày vẫn quét bảng (`Seq Scan`) và truy cập 667 buffer dù trả 0 dòng. [V16](../src/main/resources/db/migration/V16__defer_optional_catalog_indexes.sql) · [Trace P1/A1](../load-tests/results/phase2/phase2-a-20261124T120538Z/trace_summary.csv)
  - **Hướng cải tiến.** Dùng index để giảm lượng dữ liệu PostgreSQL đọc, phân trang để giới hạn số dòng và projection để chỉ lấy các cột cần hiển thị. Ba thay đổi phù hợp với nhu cầu xem một phần kết quả trước khi chọn chuyến.
- **B · Gửi lại một lần mua có thể tạo nhiều vé**
  - **Bằng chứng.** Nếu phản hồi thất lạc sau khi server đã lưu vé, lần gửi lại được Pha 1 xử lý như một lần mua mới khi còn ghế. Bài đo 1.000 ý định mua với 200 request gửi thêm ghi nhận 1.200 booking. [Đối soát P1/B](../load-tests/results/phase2/phase2-b-20261118T154839Z/README.md)
  - **Hướng cải tiến.** Dùng key theo người mua để nhận diện lần mua. Ràng buộc duy nhất trong PostgreSQL phân xử các request đồng thời. Cùng một transaction lưu key, kết quả đặt vé và thay đổi số ghế.
- **C · Tạo vé đọc thêm quan hệ trong vùng khóa**
  - **Bằng chứng.** Sau khi khóa Trip, mapper chạy năm `SELECT` để đọc tuyến, hai địa điểm, xe và nhà xe. Quyết định đặt vé chỉ cần ID, trạng thái, giá và số ghế. [SQL Pha 1](../load-tests/results/phase2/phase2-c-20261126T010717Z/01_u20_concentrated_P1/sql.csv)
  - **Hướng cải tiến.** Tách port và snapshot cho tạo vé. Adapter chỉ đọc dữ liệu cần từ dòng Trip đã khóa. Giao dịch tiếp tục dùng khóa và cập nhật ghế có điều kiện để chống bán vượt ghế.

### Tiêu chí tính đúng đắn và phạm vi triển khai

- **Cân bằng ghế.** Số ghế khả dụng phải từ 0 trở lên. Trong fixture, số ghế khả dụng cộng số vé còn hiệu lực phải bằng sức chứa. [Báo cáo Pha 1](../load-tests/README.md)
- **Một booking cho một lần mua.** Các request cùng người mua, key và payload phải trả về cùng một booking. Pha 1 có thể giữ đúng cân bằng ghế dù trừ hai ghế cho cùng một lần mua, nên cần đối soát theo từng ý định mua. [Đối soát Pha 2B](../load-tests/results/phase2/phase2-b-20261118T154839Z/summary.csv)
- **Cùng cấu hình triển khai.** PostgreSQL đã có dữ liệu tìm chuyến và có thể commit các thay đổi khi đặt vé trong cùng transaction. Dùng chung mô hình triển khai giúp phép so sánh tập trung vào truy vấn, lượng dữ liệu trả về và hành vi khi gửi lại. [Phạm vi thiết kế Pha 2](BusBooking_KeHoach_Pha2.md)

## 3. Cải tiến A · Mô hình đọc riêng cho tìm chuyến

### A1 · Index theo bộ lọc thực tế

- **Thiết kế.** V18 thêm B-tree `idx_trips_departure_time_route_id` trên `(departure_time, route_id)`. Đặt `departure_time` trước để phục vụ cả lọc theo ngày lẫn lọc ngày kèm tuyến. Khi có tuyến, PostgreSQL có thể đối chiếu `route_id` trong index. [Migration V18](../src/main/resources/db/migration/V18__add_trip_search_index.sql)
- **Kết quả.** P1 và A1 dùng cùng truy vấn và trả cùng tập kết quả. Với tuyến có 40 chuyến ở mức 10 người dùng ảo, p95 giảm **48,31 → 14,15 ms** và RPS tăng **268,3 → 1.025,1**. Query plan chuyển từ `Seq Scan` sang `Index Scan`, giảm số buffer từ **667 → 167**. [Bảng đo P1/A1](../load-tests/results/phase2/phase2-a-20261124T120538Z/aggregate.csv)
- **Đánh đổi.** Index tốn thêm dung lượng và cần cập nhật khi ghi dữ liệu liên quan. PostgreSQL có thể bỏ qua index nếu chọn generic plan. Trong mẫu duy nhất không có bộ lọc, A1 duyệt toàn bộ index và thời gian SQL tăng **423,5 → 491,3 ms**. Bài đo tải tập trung vào các truy vấn có lọc. [Query plan và giới hạn của A1](../load-tests/results/phase2/phase2-a-20261124T120538Z/README.md)

### A2 · Phân trang tại PostgreSQL

- **Hợp đồng API.** `GET /api/trips` trả đầy đủ nếu bỏ cả `page` và `size`. Khi chỉ truyền một tham số, API dùng `page=0` hoặc `size=20` cho tham số còn thiếu. Trang bắt đầu từ 0, `size` nằm trong khoảng 1–100 và đầu vào ngoài giới hạn trả `400`. [TripSearchService](../src/main/java/com/example/busbooking/business/service/TripSearchService.java)
- **Cách truy vấn.** PostgreSQL giới hạn số dòng theo trang. Kết quả sắp theo `departureTime` rồi `id` để phân định chuyến trùng giờ. Adapter trả mảng rỗng nếu offset vượt giới hạn `int` của JPA. API giữ định dạng mảng JSON và truy vấn không cần đếm tổng. [TripSearchQueryAdapter](../src/main/java/com/example/busbooking/data/adapter/TripSearchQueryAdapter.java)
- **Kết quả.** Trong A2 ở mức 10 người dùng ảo, lọc theo ngày và lấy trang đầu giảm **286 → 20 chuyến**, **128.406 → 8.966 byte mỗi phản hồi** và p95 từ **47,61 → 22,99 ms**. Với tuyến 40 chuyến, p95 giảm khoảng **7,2%** vì số dòng cắt bớt ít hơn và số buffer PostgreSQL đọc giữ nguyên. [Số liệu phân trang và query plan](../load-tests/results/phase2/phase2-a-20261124T190521Z/README.md)
- **Đánh đổi.** Client cần yêu cầu phân trang để hưởng lợi. Offset lớn có thể buộc PostgreSQL bỏ qua nhiều dòng, và dữ liệu thay đổi giữa hai lần gọi có thể làm dịch chuyển kết quả giữa các trang.

### A3 · Query port và projection

- **Thiết kế.** `TripSearchService` gọi `TripSearchQuery` để nhận `TripSearchResult`. Projection JPQL giảm số cột được chọn từ **36 → 14** và dựng record trực tiếp với đủ trường JSON. Các luồng xem chi tiết và thao tác Trip khác dùng `TripService` hoặc `TripRepository` theo nhu cầu. [Query port](../src/main/java/com/example/busbooking/business/port/query/TripSearchQuery.java) · [Projection JPQL](../src/main/java/com/example/busbooking/data/repository/SpringDataTripRepository.java)
- **Tác động của projection.** Với cùng index, bộ lọc, thứ tự và chế độ phân trang, p95 ở 10 người dùng giảm **32,5%** khi trả đủ 286 chuyến và **10,2%** khi trả trang đầu. Khi kết quả rỗng, khoảng đo của hai bản còn chồng nhau. [Đối chứng A2/A3](../load-tests/results/phase2/phase2-a-20261124T190521Z/README.md)
- **Tác động của cả A1–A3.** Trên hai bộ lọc nhiều kết quả, p95 giảm khoảng **73–80%** khi so Pha 1 trả đủ với A3 trả trang đầu. Mức này bao gồm cả lợi ích của việc trả ít dòng hơn. [Kết quả tổng hợp A](../load-tests/results/phase2/phase2-a-20261124T190521Z/aggregate.csv)
- **Bảo trì và kiểm thử.** Khi thêm trường vào kết quả tìm chuyến, cần cập nhật projection và mapper DTO. Integration test kiểm tra thứ tự các chuyến trùng giờ, tham số phân trang, số dòng được đọc và nội dung JSON so với API chi tiết. [Kiểm thử tìm chuyến](../src/test/java/com/example/busbooking/integration/TripBookingIntegrationTest.java)

## 4. Cải tiến B · Idempotency bền vững cho đặt vé

### Nhận diện lần mua và xử lý đồng thời

- **Key thuộc phạm vi người mua.** Client gửi `Idempotency-Key` khi tạo vé và dùng lại key cho cùng lần mua. Key dài 1–128 ký tự ASCII, gồm chữ, số và `._:-`. V17 lưu key trong `booking_idempotency_keys` với khóa chính `(user_id, idempotency_key)` và liên kết tới booking. [BookingController](../src/main/java/com/example/busbooking/api/controller/BookingController.java) · [Migration V17](../src/main/resources/db/migration/V17__create_booking_idempotency_keys.sql)
- **Fingerprint nhận diện nội dung.** Server tính fingerprint từ `tripId`, `passengerName`, `passengerPhone` và `quantity` sau khi kiểm tra đầu vào. Thứ tự các trường JSON không ảnh hưởng đến so khớp. [BookingService](../src/main/java/com/example/busbooking/business/service/BookingService.java)
- **Request giành được key** dùng `INSERT … ON CONFLICT DO NOTHING` trong transaction `READ COMMITTED`. Nó tạo booking, trừ ghế và gắn `booking_id` với key trước commit. Rollback hủy cả key lẫn thay đổi booking và ghế, để request khác có thể giành lại key. [Adapter giành và lưu key](../src/main/java/com/example/busbooking/data/adapter/BookingIdempotencyRepositoryAdapter.java)
- **Request gặp key đã dùng** chạy một câu `SELECT` mới để thấy dữ liệu vừa commit. Nếu fingerprint khớp, nó đọc booking hiện có và bỏ qua bước khóa Trip, trừ ghế. [Kiểm thử đồng thời, rollback và timeout](../src/test/java/com/example/busbooking/integration/TripBookingIntegrationTest.java)

| Tình huống `POST /api/bookings` | Hành vi |
|---|---|
| Thiếu key hoặc dùng key mới, đặt vé thành công | `201 Created`. Mỗi POST thiếu key được xử lý như một yêu cầu tạo mới. |
| Cùng user, key và payload | `200 OK`, cùng `bookingId` và trạng thái hiện tại, kể cả khi vé đã bị hủy. |
| Cùng user và key nhưng khác payload | `409 IDEMPOTENCY_KEY_REUSED`, phân biệt với `409 INSUFFICIENT_SEATS`. |
| Hai user dùng cùng chuỗi key | Mỗi user có một key trong phạm vi của mình. |
| Key sai định dạng hoặc hết thời gian chờ giành key | Tương ứng `400` hoặc `503 BOOKING_CLAIM_TIMEOUT`. Với `503`, client có thể gửi lại bằng cùng key. |

[Hợp đồng OpenAPI](openapi.json) · [Ánh xạ lỗi HTTP](../src/main/java/com/example/busbooking/exception/GlobalExceptionHandler.java)

### Kết quả và đánh đổi

- **Đúng một booking cho mỗi lần mua.** Trong mỗi lượt thử 1.000 ý định mua một vé và 200 request gửi lại, số booking tạo mới và số ghế bị trừ cùng giảm **1.200 → 1.000**. Bản B có **200 phản hồi `200`** đọc lại kết quả. Hai phản hồi trong mỗi cặp đồng thời có cùng ID.
- **Độ trễ khi gửi lại.** Ở 20 người dùng ảo, p95 của nhóm request gắn nhãn gửi lại giảm **206,94 → 178,47 ms**. Trong một cặp đồng thời, request gắn nhãn gửi lại vẫn có thể giành key và nhận `201`. [Tổng hợp P1/B](../load-tests/results/phase2/phase2-b-20261118T154839Z/README.md)
- **Chi phí tạo lần đầu.** Với key mới và không gửi lại, p95 tăng **209,01 → 222,92 ms** (+6,7%), RPS giảm **145,02 → 141,48** và SQL tăng **11 → 14 lệnh/request**. Ba lệnh bổ sung dùng để giành key, gắn kết quả và đọc mức cô lập qua `SHOW TRANSACTION ISOLATION LEVEL` trong môi trường đo. [CSV tổng hợp B](../load-tests/results/phase2/phase2-b-20261118T154839Z/aggregate.csv)
- **Lưu trữ và chờ.** Key chưa có TTL nên cần lưu dài hạn. Request trùng có thể chờ giao dịch đang giữ key. Đây là chi phí để client đọc lại kết quả nếu mất phản hồi. [Vòng đời key trong schema](../src/main/resources/db/migration/V17__create_booking_idempotency_keys.sql)

## 5. Cải tiến C · Snapshot Trip trong transaction tạo vé

- **Khóa và lấy snapshot.** `BookingService` gọi `TripBookingRepository.lockForBooking`. Adapter khóa dòng `trips` như trước rồi đọc `id`, `status`, `price` và `availableSeats` từ entity gốc để dựng `BookingTripSnapshot` cho transaction đang giữ khóa. [TripBookingRepositoryAdapter](../src/main/java/com/example/busbooking/data/adapter/TripBookingRepositoryAdapter.java) · [BookingTripSnapshot](../src/main/java/com/example/busbooking/business/port/repository/BookingTripSnapshot.java)
- **Kiểm tra và ghi dữ liệu.** Service kiểm tra chuyến và số ghế, gọi `reserveSeats` để trừ ghế có điều kiện rồi lưu booking trong cùng transaction. Adapter giữ các quan hệ lazy ở trạng thái chưa tải, nên đường tạo vé bỏ qua mapper chi tiết. [Kiểm thử SQL đường tạo vé](../src/test/java/com/example/busbooking/integration/BookingCreateSqlIntegrationTest.java)
- **Hủy vé.** Luồng hủy dùng `TripRepository` để đọc sức chứa xe trước khi hoàn ghế. [BookingService](../src/main/java/com/example/busbooking/business/service/BookingService.java)

| Công việc trong đường tạo vé | Pha 1 | Pha 2C |
|---|---:|---:|
| `SELECT` khóa dòng Trip | 1 | 1 |
| `SELECT` quan hệ sau khi khóa | 5 | 0 |
| `UPDATE trips` và `INSERT bookings` | 2 | 2 |
| `SELECT` xác thực JWT | 1 | 1 |
| Lệnh khác được ghi nhận trong phép đo | 2 | 3 |
| **Tổng SQL trên mỗi booking** | **11** | **7** |

- **Cách đọc số SQL.** C bỏ năm truy vấn đọc một tuyến, hai địa điểm, một xe và một nhà xe. JAR đối chứng có cả phần B, nhưng request trong bài đo không gửi key nên không truy cập bảng idempotency. Bản C ghi nhận thêm `SHOW TRANSACTION ISOLATION LEVEL`, đưa tổng số lệnh từ **11 → 7**. [Báo cáo SQL P1/C](../load-tests/results/phase2/phase2-c-20261126T010717Z/README.md)
- **Tác động trong vùng khóa.** Ít truy vấn hơn đồng nghĩa với ít lượt trao đổi với DB và ít công dựng dữ liệu. Thời gian chạy `SELECT` khóa gồm cả chờ lẫn thực thi, vì vậy số liệu này chưa cho biết chính xác thời gian giữ khóa.
- **Hiệu năng.** Với tải tập trung theo chuyến, p95 giảm **165,7 → 127,5 ms** ở 10 người dùng và **203,0 → 178,1 ms** ở 20 người dùng. RPS tăng **12,9–15,7%** với tải tập trung. CPU PostgreSQL mỗi booking giảm **14–27%** trên các cấu hình đã đo. [So sánh P1/C](../load-tests/results/phase2/phase2-c-20261126T010717Z/comparison.csv)
- **Tính đúng đắn.** Cả 18 cặp P1/C khớp theo ý định mua, mã HTTP và tập trường JSON. [Đối soát tương đương](../load-tests/results/phase2/phase2-c-20261126T010717Z/equivalence.csv)
- **Đánh đổi và giới hạn.** Luồng tạo vé có thêm port và kiểu snapshot cần bảo trì. Các giao dịch trên cùng chuyến vẫn tuần tự tại điểm tranh chấp khóa. Với tải phân tán, khoảng đo p95 còn chồng nhau. Với tải tập trung ở 10 người dùng, trung vị độ trễ p50 tăng **22,56 → 27,41 ms** dù p95 giảm.

## 6. Kiến trúc cuối cùng và kết quả tích hợp

- **Triển khai.** Một ứng dụng Spring Boot phục vụ các module tài khoản, danh mục, quản trị, gửi email và đặt vé. Các luồng đọc và ghi dùng chung PostgreSQL. [Kiến trúc nền](03-system-architecture.md) · [Kế hoạch tích hợp](BusBooking_KeHoach_Pha2.md)
- **Đường đọc.** Tìm chuyến dùng query port và projection riêng để lấy dữ liệu hiển thị. Xem chi tiết vẫn truy vấn qua `TripRepository`. [TripSearchService](../src/main/java/com/example/busbooking/business/service/TripSearchService.java)
- **Đường ghi.** POST có key đi qua bước giành key hoặc đọc lại kết quả. POST có key mới và POST không key cùng dùng snapshot để kiểm tra ghế, cập nhật số ghế và lưu booking trong một transaction PostgreSQL. [BookingService](../src/main/java/com/example/busbooking/business/service/BookingService.java)

```mermaid
flowchart TB
    Client["Client REST/JSON"] --> Security["Spring Security / JWT"]
    subgraph App["Spring Boot · modular monolith Pha 2"]
        Security --> TC["TripController"]
        Security --> BC["BookingController"]
        TC -->|"Tìm chuyến"| TS["TripSearchService"]
        TS --> QA["TripSearchQuery → adapter projection"]
        TC -->|"Xem chi tiết"| Detail["TripService → TripRepository"]
        BC -->|"POST tạo vé"| BS["BookingService · một transaction tạo vé"]
        BC -->|"Xem, lịch sử, hủy"| Existing["BookingService → repository theo use case"]
        BS -->|"Có key"| Key["BookingIdempotencyRepository → JDBC adapter"]
        BS -->|"Tạo mới"| Snapshot["TripBookingRepository → khóa Trip, snapshot và trừ ghế"]
        BS -->|"Đọc lại hoặc lưu mới"| Bookings["BookingRepository → JPA adapter"]
    end
    QA --> DB[("PostgreSQL · V17 bảng key · V18 index tìm chuyến")]
    Detail --> DB
    Existing --> DB
    Key --> DB
    Snapshot --> DB
    Bookings --> DB
```

### Kiểm chứng bản gộp trên Kaggle

- **Phiên bản.** Baseline `01bb488` có cùng `src/main` và `pom.xml` với `fd6b5f3`. Bản A+B+C được đo tại `e89697c`. [Manifest](../load-tests/results/phase2/phase2-abc-results-20261201T151640-745003Z/manifest.json)
- **Điều kiện đo.** Hai bản chạy cùng một phiên Kaggle với 4 CPU logic, Java 21, PostgreSQL 16.15 và pool 10 kết nối. Mỗi cấu hình chạy ba lượt, luân phiên thứ tự hai bản, khôi phục dữ liệu và làm nóng hệ thống trước khi đo. [Notebook tích hợp](../load-tests/phase2/integration/busbooking-phase2-abc-kaggle.ipynb)
- **Quy mô.** Tổng cộng **60 lượt, 88.800 request thành công và 0 lỗi**.
- **Cách đọc bảng.** Các ô lấy trung vị ba lượt theo chiều **baseline → A+B+C**. p95 tính trên mọi request của kịch bản. Kịch bản xem trang đầu và tải hỗn hợp dùng GET trả đủ ở baseline và GET trả 20 chuyến ở bản gộp. Kịch bản trả đầy đủ so sánh cùng nội dung. [CSV so sánh](../load-tests/results/phase2/phase2-abc-results-20261201T151640-745003Z/comparison.csv)

| Kịch bản | p95 ở 10 worker (ms) | RPS ở 10 worker | p95 ở 20 worker (ms) | RPS ở 20 worker |
|---|---:|---:|---:|---:|
| Tìm chuyến, trả đầy đủ | 116,77 → 73,05 | 134,41 → 232,07 | 232,88 → 169,39 | 130,42 → 222,24 |
| Tìm chuyến, xem trang đầu | 117,76 → 52,53 | 130,90 → 310,35 | 235,76 → 109,80 | 129,76 → 314,81 |
| Tạo vé không key, tải tập trung | 255,16 → 193,26 | 113,01 → 137,23 | 334,24 → 299,78 | 114,93 → 132,00 |
| Đặt vé có gửi lại | 189,87 → 162,32 | 125,64 → 143,61 | 288,31 → 251,58 | 133,02 → 152,45 |
| Tìm chuyến xen kẽ đặt vé có gửi lại | 130,04 → 122,82 | 154,30 → 256,61 | 275,21 → 217,13 | 150,66 → 269,12 |

### Đối soát kết quả

- **Tìm chuyến.** GET trả đầy đủ khớp từng trường giữa hai bản. GET phân trang trả đúng 20 chuyến đầu theo giờ khởi hành và ID.
- **Gửi lại yêu cầu.** Số booking trùng và số ghế bị trừ thừa giảm **200 → 0** trong mỗi lượt có gửi lại, kể cả khi xen kẽ tìm chuyến.
- **Tạo vé không key.** Bản gộp lặp lại mức giảm **11 → 7 lệnh SQL/booking** và **5 → 0 `SELECT` quan hệ**. [Đối soát từng lượt](../load-tests/results/phase2/phase2-abc-results-20261201T151640-745003Z/summary.csv)

### Giới hạn phép đo

- **Tải hỗn hợp ở 10 worker.** p95 của riêng nhóm đặt vé giảm khoảng 5%, nhưng khoảng min–max của hai bản còn chồng nhau. [Báo cáo tích hợp](../load-tests/results/phase2/phase2-abc-results-20261201T151640-745003Z/README.md)
- **So sánh giữa các phiên.** Kết luận áp dụng cho dữ liệu thử nghiệm và hai mức tải đã chạy. Các bài đo riêng và tích hợp khác nhau về cách tạo tải, dữ liệu hoặc số request. Mỗi mức cải thiện được tính theo baseline của chính phiên đó.
- **Phép đo còn thiếu** gồm chi phí khi mọi request đều dùng key mới trên bản gộp, hiệu năng ở trang sâu và thời gian giữ khóa đo trực tiếp. [Phạm vi benchmark A+B+C](../load-tests/results/phase2/phase2-abc-results-20261201T151640-745003Z/README.md)

## 7. Kết luận

- **A · Tìm chuyến** giảm lượng dữ liệu cần đọc và trả về. Lợi ích rõ nhất khi người dùng chỉ xem trang đầu của tập kết quả lớn. [Đo riêng A](../load-tests/results/phase2/phase2-a-20261124T190521Z/README.md)
- **B · Đặt vé có gửi lại** trả về cùng một booking cho một lần mua, với chi phí SQL và độ trễ cao hơn khi lần đầu dùng key. [Đo riêng B](../load-tests/results/phase2/phase2-b-20261118T154839Z/README.md)
- **C · Tạo vé** giảm số truy vấn trong vùng khóa, cải thiện p95 và RPS khi tải dồn vào cùng chuyến, đồng thời giữ kiểm tra ghế trong transaction. [Đo riêng C](../load-tests/results/phase2/phase2-c-20261126T010717Z/README.md)
- **Bản tích hợp** xác nhận cả ba cải tiến hoạt động cùng nhau trên mô hình một ứng dụng Spring Boot và một PostgreSQL. [Đo tích hợp](../load-tests/results/phase2/phase2-abc-results-20261201T151640-745003Z/README.md)

# Đọc bản ghi MQTT trong Wireshark

Mở mqtt_publish.pcapng. Các số khung bên dưới tính theo tệp đã xuất. Tệp chứa 800 khung PUBLISH của sáu phiên ứng dụng. Mỗi khung chứa một bản tin. Có 412 bản tin nhiệt độ và 388 phản hồi. Một phiên có 24 bản tin nhiệt độ và không có phản hồi tương ứng trong tệp. Năm phiên còn lại có số bản tin hai chiều bằng nhau. Chênh lệch 24 bản tin không đủ để kết luận rằng mạng làm mất 24 gói.

## Kiểm tra một cặp cảnh báo

Dán bộ lọc `frame.number == 57 || frame.number == 58`. Chọn từng dòng và mở các mục IPv4, TCP và MQ Telemetry Transport Protocol. Xem chuỗi JSON trong Message hoặc khung byte ở bên phải.

| Trường | Khung 57 | Khung 58 |
|---|---|---|
| IP nguồn → đích | 192.168.56.101 → 192.168.56.1 | 192.168.56.1 → 192.168.56.101 |
| Cổng TCP nguồn → đích | 44719 → 1883 | 1883 → 44719 |
| Độ dài khung | 262 byte | 154 byte |
| MQTT | PUBLISH, QoS 0 | PUBLISH, QoS 0 |
| Topic | motor/temperature | motor/ack |
| Sequence trong JSON | 16 | 16 |
| Nội dung chính | 80 s, 1.501 vòng/phút, 73,75 °C, COOLING_FAULT | alarm = 1 |

Hai bản tin có cùng session `3025607e70a7409e9f2ae9af891d567f` và sequence 16. Hai trường này ghép phản hồi với đúng mẫu, kể cả khi các lượt chạy dùng lại số thứ tự. Ở phiên này chu kỳ gửi là 5 giây nên mẫu 16 ứng với giây 80. Trạng thái COOLING_FAULT do bộ mô phỏng tạo. Giá trị alarm = 1 cho biết Digital Twin đã bật cảnh báo.

Byte đầu MQTT là 0x30 ở cả hai khung. Bốn bit cao mang giá trị 3 (PUBLISH), DUP và RETAIN bằng 0, QoS bằng 0. Phản hồi trên motor/ack do ứng dụng tạo. TCP ACK xác nhận byte ở tầng vận chuyển, còn MQTT PUBACK là xác nhận giao thức cho QoS 1. Trường sequence trong JSON độc lập với số thứ tự TCP.

## Bộ lọc đối chiếu

| Bộ lọc | Ý nghĩa |
|---|---|
| `mqtt.msgtype == 3` | Các bản tin PUBLISH |
| `mqtt.topic == "motor/temperature"` | Dữ liệu động cơ Ubuntu gửi tới broker |
| `mqtt.topic == "motor/ack"` | Phản hồi broker chuyển về Ubuntu |
| `mqtt.msgtype == 1` | Kiểm tra CONNECT, không có trong bản xuất |

Tệp chỉ lưu các khung đã lọc. Để đánh giá truyền lại TCP cần dùng bản bắt đầy đủ ở máy thí nghiệm. Khoảng cách giữa hai khung trên Windows chỉ phản ánh thời gian quan sát tại đó. Dùng nhật ký Ubuntu để đo RTT của ứng dụng.

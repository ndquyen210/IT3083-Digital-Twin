# IT3083 | Digital Twin giám sát quá nhiệt động cơ

Ubuntu mô phỏng động cơ. Windows chạy Mosquitto và Digital Twin. Mỗi giây, Ubuntu gửi một mẫu qua MQTT và đo thời gian chờ phản hồi từ ứng dụng Windows.

## 1. Chuẩn bị

Giải nén vào D:\IT3083_DigitalTwin trên Windows. Chép hai tệp motor_simulator.py và motor_disconnect.py vào ~/DigitalTwin trên Ubuntu. Dùng Python 3.11 hoặc 3.12, Windows có Mosquitto cùng mosquitto_passwd, Ubuntu có python3-venv và iproute2. Wireshark chỉ cần để đọc bản ghi.

| Máy | Địa chỉ | Vai trò |
|---|---|---|
| Windows | 192.168.56.1/24 | Broker TCP 1883 và giao diện đồ thị qua 127.0.0.1 |
| Ubuntu VirtualBox | 192.168.56.101/24 | Giao diện Host-only enp0s8 gửi dữ liệu |

Trên Ubuntu chạy `ip route get 192.168.56.1` để kiểm tra đường đi qua enp0s8. Nếu đổi IP Windows, sửa listener tương ứng và BROKER trong cả hai chương trình Ubuntu. Nếu đổi tên giao diện, sửa tên trong motor_disconnect.py. Chỉ dùng mạng lab riêng vì kết nối này không mã hóa. Nếu cần mở tường lửa, giới hạn TCP 1883 cho IP máy ảo.

## 2. Khởi động Mosquitto trên Windows

Nếu broker đã chạy theo cấu hình trên, dùng tài khoản hiện có và chuyển sang bước 3. Khi cài mới, mở PowerShell và chạy từng dòng bên dưới. Lệnh tạo cấu hình riêng trong thư mục bài thực hành để giữ nguyên tệp mật khẩu của hệ thống. Nhập mật khẩu mới cho quyen và dùng lại khi chạy hai ứng dụng.

```powershell
Set-Location D:\IT3083_DigitalTwin
if (!(Test-Path .\lab.passwd)) { & "C:\Program Files\mosquitto\mosquitto_passwd.exe" -c .\lab.passwd quyen }
Get-Content .\mosquitto.conf | ForEach-Object { $_ -replace '^password_file .*$', 'password_file lab.passwd' } | Set-Content -Encoding ascii .\lab.conf
& "C:\Program Files\mosquitto\mosquitto.exe" -c .\lab.conf -v
```

Giữ cửa sổ mở. Nếu cổng đang bận, kiểm tra broker đã chạy bằng `Get-NetTCPConnection -LocalPort 1883 -State Listen`. Không gửi kèm lab.passwd hoặc mật khẩu cá nhân.

## 3. Mở Digital Twin trong PowerShell thứ hai

```powershell
Set-Location D:\IT3083_DigitalTwin
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe digital_twin.py
```

Nhập mật khẩu MQTT. Chờ cửa sổ đồ thị mở và ứng dụng đăng ký nhận dữ liệu trước khi chạy Ubuntu. Các lần sau chỉ cần vào thư mục và chạy dòng cuối.

## 4. Chạy mô phỏng thường trên Ubuntu

```bash
cd ~/DigitalTwin
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'paho-mqtt>=2.0,<3'
python motor_simulator.py
```

Nhập mật khẩu MQTT. Chờ mô phỏng 120 giây và thêm 10 giây để nhận phản hồi. Lần chạy mặc định tạo 120 mẫu từ 0 đến 119. Hệ số làm mát giảm từ 4 xuống 1 trong khoảng 60 ≤ t < 90 giây. Bước tích phân là 0,05 giây. Digital Twin bật cảnh báo khi nhiệt độ mô phỏng cao hơn dự báo ít nhất 7 °C trong ba mẫu liên tiếp. Với chu kỳ 1 giây và dữ liệu đầy đủ, mẫu 67 vượt ngưỡng và mẫu 69 bật cảnh báo.

## 5. Thử gián đoạn mạng trên Ubuntu

Chỉ chạy trên máy ảo lab có giao diện riêng. Script thay thế hàng đợi gốc trên enp0s8. Nếu giao diện đang có cấu hình tùy chỉnh cần giữ, hãy dùng máy ảo thử nghiệm khác. Giữ broker và đồ thị hoạt động. Trong cùng Terminal đã kích hoạt môi trường, chạy từng dòng.

```bash
tc qdisc show dev enp0s8
sudo -v
python motor_disconnect.py
```

Chương trình dùng sudo -n nên cần xác thực sudo trước. Từ giây 65 đến trước giây 75, netem loại 100% gói đi từ Ubuntu rồi đưa mức loại về 0%. Phép thử này không đảm bảo phiên TCP bị đóng. Khi kết thúc hoặc bị dừng, kiểm tra bằng `tc qdisc show dev enp0s8`. Nếu còn netem do phép thử tạo, chạy `sudo tc qdisc del dev enp0s8 root` để bỏ hàng đợi thử nghiệm. Kiểm tra lại trước khi chạy lượt đối chứng.

## 6. Đọc kết quả

- Windows ghi ket_qua_*.csv bên cạnh digital_twin.py. Tách theo Session khi chạy nhiều lượt trong cùng cửa sổ. Đối chiếu từng Sequence, tránh cộng dồn các phiên.
- Ubuntu ghi ack_*.csv ở thư mục chạy. RTT_ms đo từ lúc gửi mẫu đến lúc nhận phản hồi ứng dụng. Fault_to_ACK_ms chỉ ghi ở phản hồi cảnh báo đầu tiên sau khi sự cố bắt đầu. Hai đại lượng này dùng đồng hồ đơn điệu trên Ubuntu.
- Results/ket_qua_5_phien.csv là số liệu Windows đã đo. Phiên cuối có mã bắt đầu bằng 0e193965, nhận đủ 120 mẫu. Thời gian mô phỏng của mẫu không cho biết giờ Windows nhận. Lượt gián đoạn trong báo cáo có thời gian từ sự cố đến ACK là 18.890,37 ms theo Terminal Ubuntu. Kết quả chạy lại có thể khác.
- Xem [phân tích Wireshark](Wireshark/Phan_tich.md). Bản ghi đã lọc thuộc nhiều lượt thử và không bao gồm phiên gián đoạn nêu trên.

Nếu Ubuntu không nhận ACK, kiểm tra IP, mật khẩu, cổng 1883 và trạng thái đăng ký của Digital Twin. Đóng đồ thị sau khi Ubuntu kết thúc. Dừng broker thủ công bằng Ctrl+C nếu chính bạn khởi động nó cho bài thử.

# IT3083 | Digital Twin giám sát quá nhiệt và điều khiển giảm tải động cơ

Dự án mô phỏng động cơ trên Ubuntu và chạy bản sao số trên Windows. Người dùng có thể quan sát nhiệt độ khi hệ thống làm mát gặp sự cố, đo thời gian phản hồi qua MQTT và thử điều khiển ngược bằng OPC UA.

**Kết quả thực nghiệm ngày 18/12/2026.** Cùng chu kỳ gửi 1 giây, nhiệt độ cao nhất giảm từ 82,13 °C xuống 64,43 °C khi áp dụng giảm tải. Hai lượt đều ghi nhận 120/120 mẫu. Đây là kết quả của mô hình nhiệt giả lập, mỗi phương án một lượt.

[Kho GitHub](https://github.com/ndquyen210/IT3083-Digital-Twin) · [Chạy thử](#demo) · [Thử nghiệm mạng](#network) · [Đọc CSV](#csv) · [Xử lý lỗi](#errors)

[Video phát lại](Results/comparison_realtime/demo.mp4) · [So sánh thời gian thực](Results/comparison_realtime/summary.csv) · [Các chu kỳ gửi, tăng tốc 5 lần](Results/lab_20261219_034808_618680/experiments.png)

## Chạy nhanh trên một máy

Dùng Python 3.10–3.12. Từ thư mục dự án trên Ubuntu, tạo môi trường một lần rồi chạy thử.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python lab.py --mode compare
```

Trên Windows dùng `.venv\Scripts\python.exe` sau khi cài đặt ở mục 3. Chế độ local tự mở aMQTT trên cổng ngẫu nhiên của 127.0.0.1, khởi động hai tiến trình riêng và dừng broker sau mỗi lượt. Không cần mật khẩu cho lượt local. Chế độ OPC UA mở thêm máy chủ cục bộ để nhận lệnh. Chỉ dùng cấu hình mô phỏng này trong lab riêng.

| Lệnh | Mục đích |
|---|---|
| `python lab.py --mode base --live` | Xem trực tiếp phiên giám sát 120 giây trên máy có giao diện đồ họa. Chờ cửa sổ tự đóng. |
| `python lab.py --mode opc` | Chạy riêng phiên giảm tải 120 giây |
| `python lab.py --mode compare` | Chạy lần lượt hai phiên để so sánh, khoảng 4 phút |
| `python lab.py --mode intervals --repeat 3` | Chạy 5 chu kỳ gửi, mỗi chu kỳ 3 lượt |
| `python lab.py --mode compare --speedup 5` | Kiểm tra nhanh ở tốc độ gấp 5. Không dùng thời gian thực của lượt này để kết luận về mạng. |

Mỗi lệnh tạo thư mục riêng dưới `Results/lab_*`. Mở `comparison.png` và `summary.csv` để xem từng phiên, `statistics.csv` cho trung bình và độ lệch chuẩn mẫu theo cấu hình. Cột sd trống khi chỉ có một quan sát. `Matched` kiểm tra đủ số thứ tự và trạng thái của từng ACK. Tệp `experiments.png` so sánh các mức khi chạy thử nghiệm một yếu tố. Mỗi thư mục con chứa CSV, log hai phía và ảnh đồ thị. Khi xem trực tiếp, RTT được chuyển trong mẫu tiếp theo. CSV phía động cơ chứa RTT chính xác của từng ACK. Trạng thái quá hạn xuất hiện khi không nhận dữ liệu lâu hơn max(2 giây, 2,5 chu kỳ) trước mẫu cuối.

Để tạo video phát lại từ một cặp phiên hoàn chỉnh, thay đường dẫn bên dưới bằng thư mục mà lệnh compare in ra. Video hiển thị bốn mẫu mỗi giây.

```bash
python demo_video.py Results/comparison_realtime
python analyze.py Results/comparison_realtime
```

Các mục tiếp theo mô tả cách triển khai hai máy. Trên mỗi máy có thể đổi `--broker`, `--port`, `--user`, `--out` và `--url` cho OPC UA. Hai đầu phải dùng chung URL OPC UA. Mật khẩu MQTT nhập qua lời nhắc hoặc biến môi trường MQTT_PASSWORD. Không bật chế độ điều khiển trên mạng công cộng. Máy chủ thử nghiệm cho phép ghi không mã hóa. Nếu Ubuntu thiếu giao diện Matplotlib, cài python3-tk và chạy từ phiên desktop, hoặc bỏ --live để lưu ảnh.

## 1. Chọn kịch bản

| Mục tiêu | Windows chạy trước | Ubuntu chạy sau |
|---|---|---|
| Đối chứng, chỉ giám sát | `digital_twin.py` | `motor_simulator.py` |
| Giả lập gián đoạn đường truyền 10 giây | `digital_twin.py` | `motor_disconnect.py` |
| Điều khiển tự động | `digital_twin_opcua.py` | `motor_opcua.py` |

Mỗi lần chỉ mở một cặp chương trình. Hai bản Windows cùng đăng ký một chủ đề có thể cùng trả ACK. Khi chuyển kịch bản, chờ Ubuntu kết thúc, đóng đồ thị cũ và giữ nguyên Mosquitto.

- `mosquitto.conf` chứa cấu hình broker. Tệp mật khẩu do người chạy tự tạo.
- `requirements.txt` liệt kê thư viện cho bản MQTT. Danh sách đã bao gồm asyncua, aMQTT và thư viện xuất video.
- `Results/ket_qua_5_phien.csv` lưu năm phiên MQTT. Tách dữ liệu theo cột `Session` trước khi tính.
- [Phân tích Wireshark](Wireshark/Phan_tich.md) hướng dẫn đọc [bản ghi MQTT](Wireshark/mqtt_publish.pcapng).
- Nếu thiếu hai tệp có đuôi `_opcua.py`, vẫn có thể chạy hai kịch bản đầu. Kiểm tra đủ hai tệp trước khi chạy phiên điều khiển.

## 2. Kiến trúc và địa chỉ mạng

| Luồng | Nguồn → đích | Dữ liệu |
|---|---|---|
| MQTT PUBLISH | Ubuntu → Mosquitto Windows, TCP 1883 | `motor/temperature` gửi mã phiên, số mẫu, thời gian, tốc độ, nhiệt độ và trạng thái |
| MQTT phản hồi | Digital Twin → Mosquitto → Ubuntu | `motor/ack` mang `session`, `sequence`, `alarm` |
| OPC UA | Windows → Ubuntu, TCP 4840 | Ghi biến Boolean `ReduceLoad` để giảm tải hoặc khôi phục |

Windows dùng Ethernet Host-only `192.168.56.1/24`. Mosquitto lắng nghe trên địa chỉ này và `127.0.0.1` cho ứng dụng Windows. Ubuntu dùng `192.168.56.101/24` trên `enp0s8`. Có thể dùng thêm một card NAT để tải thư viện.

Trong VirtualBox, khi máy ảo đã tắt, mở **Settings → Network**, bật một card **Host-only Adapter** và chọn mạng tương ứng. Sau khi khởi động Ubuntu, kiểm tra địa chỉ và đường đi.

```bash
ip -br address
ip route get 192.168.56.1
ping -c 4 192.168.56.1
```

Đường đi dự kiến có `dev enp0s8` và `src 192.168.56.101`. Trên PowerShell có thể kiểm tra địa chỉ Windows bằng `Get-NetIPAddress -AddressFamily IPv4`.

**Khi địa chỉ máy khác cấu hình mẫu**

- Nếu đổi IP Windows, sửa dòng `listener` tương ứng trong `mosquitto.conf` và biến `BROKER` trong các tệp `motor_*.py`. Giữ `127.0.0.1` trên Windows khi broker cùng máy.
- Nếu đổi IP Ubuntu, đặt cùng URL trên hai máy trước khi khởi chạy. Ví dụ với IP mẫu, PowerShell dùng `$env:TWIN_URL="opc.tcp://192.168.56.101:4840/motor/"` và Ubuntu dùng `export TWIN_URL="opc.tcp://192.168.56.101:4840/motor/"`.
- Nếu tên card thay đổi, cập nhật `motor_disconnect.py` và các lệnh `tc` trong mục 6.

Chỉ chạy trên mạng lab cách ly. MQTT dùng mật khẩu qua TCP không mã hóa. Máy chủ OPC UA của mô hình cho phép ghi biến điều khiển mà không yêu cầu chứng chỉ. Không kết nối chương trình với thiết bị thật, không chuyển tiếp các cổng này ra Internet. Chỉ cho phép lưu lượng giữa hai IP lab khi cấu hình tường lửa.

## 3. Chuẩn bị môi trường một lần

### Windows

Cài Python 3.11 hoặc 3.12 và Mosquitto có kèm `mosquitto_passwd.exe`. Có thể tải mã nguồn qua **Code → Download ZIP**, giải nén và đặt các tệp ở `D:\DigitalTwin`. Đảm bảo mở thư mục nhìn thấy trực tiếp `README.md`, `mosquitto.conf` và các tệp Python. Các lệnh Windows bên dưới dùng **PowerShell**.

```powershell
Set-Location D:\DigitalTwin
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install asyncua
.\.venv\Scripts\python.exe -c "import matplotlib, paho.mqtt.client; from asyncua.sync import Client; print('Windows OK')"
```

Nếu đã có môi trường cài đủ thư viện, dùng trình Python của môi trường đó thay cho `.\.venv\Scripts\python.exe` trong các lệnh bên dưới.

### Ubuntu

Tạo thư mục bằng `mkdir -p ~/DigitalTwin`. Chép `motor_simulator.py`, `motor_disconnect.py`, `network_lab.py` và `motor_opcua.py` vào đó, ví dụ qua thư mục chia sẻ VirtualBox. Không chép môi trường Python từ Windows.

```bash
cd ~/DigitalTwin
ls -lh motor*.py
python3 --version
sudo apt update
sudo apt install python3-venv python3-tk iproute2
python3 -m venv venv
source venv/bin/activate
python -m pip install 'paho-mqtt>=2,<3' asyncua
python -c "import paho.mqtt.client; from asyncua.sync import Server; print('Ubuntu OK')"
```

Khi mở Terminal mới, chỉ cần vào `~/DigitalTwin` và chạy lại `source venv/bin/activate`. Nếu môi trường đã có tên `.venv`, dùng `source .venv/bin/activate`.

## 4. Khởi động Mosquitto trên Windows

Nếu đã có broker đang chạy với tài khoản `quyen` và đúng hai địa chỉ lắng nghe, chuyển đến mục 5. Nếu đã cấu hình broker trước đây nhưng đang tắt, khởi động bằng lệnh sau trong PowerShell.

```powershell
Set-Location "C:\Program Files\mosquitto"
.\mosquitto.exe -c .\mosquitto.conf -v
```

**Nếu cài mới**, dùng phương án bên dưới thay cho lệnh trên. Các lệnh tạo cấu hình riêng cho bài lab trong thư mục dự án. Chọn một mật khẩu riêng khi được hỏi. Tên người dùng mặc định trong mã nguồn là `quyen`.

```powershell
Set-Location D:\DigitalTwin
$mosq = "C:\Program Files\mosquitto"
if (!(Test-Path .\lab.passwd)) {
    & "$mosq\mosquitto_passwd.exe" -c .\lab.passwd quyen
}
Get-Content .\mosquitto.conf |
    ForEach-Object { $_ -replace '^password_file .*$', 'password_file D:\DigitalTwin\lab.passwd' } |
    Set-Content -Encoding ascii .\lab.conf
& "$mosq\mosquitto.exe" -c .\lab.conf -v
```

Nếu dự án nằm ở thư mục khác, thay cả đường dẫn trong dòng `password_file`. Giữ cửa sổ mở khi thấy broker báo `running`. Không đưa `lab.passwd`, `passwd`, mật khẩu thật, môi trường ảo hoặc bản bắt gói thô chứa thông tin đăng nhập lên GitHub.

<a id="demo"></a>

## 5. Chạy hai lượt để so sánh

Trước khi so sánh, chạy `tc qdisc show dev enp0s8` trên Ubuntu và kiểm tra không còn cấu hình gây trễ hoặc mất gói của lần thử trước. Để riêng hai lượt và ghi lại tên CSV ngay khi chương trình thông báo.

### Lượt 1 · Đối chứng

**PowerShell thứ hai trên Windows**

```powershell
Set-Location D:\DigitalTwin
.\.venv\Scripts\python.exe .\digital_twin.py
```

Nhập mật khẩu MQTT. Chờ đồ thị và dòng `MQTT READY` trước khi phát mẫu.

**Terminal Ubuntu**

```bash
cd ~/DigitalTwin
source venv/bin/activate
python motor_simulator.py
```

Nhập cùng mật khẩu. Chờ 120 giây mô phỏng và 10 giây nhận phản hồi còn lại. Đợi dấu nhắc Terminal trở lại rồi đóng đồ thị Windows. Giữ nguyên broker.

### Lượt 2 · Giảm tải tự động qua OPC UA

**PowerShell thứ hai trên Windows**

```powershell
Set-Location D:\DigitalTwin
.\.venv\Scripts\python.exe .\digital_twin_opcua.py
```

**Terminal Ubuntu**, sau khi Windows sẵn sàng nhận dữ liệu

```bash
cd ~/DigitalTwin
source venv/bin/activate
python motor_opcua.py
```

Ubuntu khởi động OPC UA Server khi chạy chương trình động cơ. Windows chỉ mở kết nối OPC UA khi cần đổi tải. Vì vậy, việc đồ thị mở trước máy chủ OPC UA là bình thường.

### Dấu hiệu cần quan sát

| Giây mô phỏng | Quan sát trong lượt có điều khiển |
|---|---|
| 0–59 | Hai đường nhiệt gần trùng nhau. Tải định mức 1.500 vòng/phút, 120 W. |
| 60 | Hệ số thoát nhiệt giảm từ 4 xuống 1 W/K. |
| 67–69 | Sai lệch đạt ít nhất 7 °C trong ba mẫu liên tiếp. Windows yêu cầu giảm tải ở giây 69. |
| 70 | Ubuntu báo 900 vòng/phút và 40 W. Nhiệt độ tăng chậm lại. |
| 90 | Hệ thống làm mát trở lại bình thường. Nhiệt độ đạt đỉnh 64,43 °C. |
| 92 | Cảnh báo tắt, động cơ vẫn chạy ở tải thấp. |
| 96–97 | Windows yêu cầu khôi phục ở giây 96. Mẫu giây 97 xác nhận 1.500 vòng/phút và 120 W. |
| 119 | Mẫu cuối ghi 55,24 °C. Chương trình hoàn thành ở giây 120. |

Các mốc trên lấy từ một lượt thực nghiệm. Thuật toán quyết định theo dữ liệu. Chương trình không đặt sẵn thời điểm giảm tải ở giây 70 hay khôi phục ở giây 97.

### Cách bộ điều khiển quyết định

Nguồn tính nhiệt độ bằng phương pháp Euler với bước 0,05 giây. Ở mỗi bước, `T_mới = T + 0,05 × [P − H × (T − 25)] / 80`. Bản sao số dùng P = 120 W và H = 4 W/K làm tham chiếu. Sai lệch bằng nhiệt độ mô phỏng trừ nhiệt độ tham chiếu.

Khi có cảnh báo, Windows ghi `True` vào biến `ReduceLoad` thuộc không gian tên `urn:it3083:simulator`. Định danh nút là `Reduce_<session>`. Ubuntu đọc biến ở đầu mỗi chu kỳ. Lệnh khôi phục `False` chỉ được gửi khi đang giảm tải, cảnh báo đã tắt, trạng thái làm mát là `NORMAL`, nhiệt độ ≤ 58 °C và sai lệch ≤ 3 °C.

Kiểm tra cả dòng `OPC UA da ghi` trên Windows và tốc độ, công suất trong mẫu kế tiếp. ACK trên MQTT mang trạng thái cảnh báo. Việc động cơ đã áp dụng lệnh được xác nhận qua dữ liệu tải trả về.

<a id="network"></a>

## 6. Tái hiện các phép thử mạng

Dùng cặp chương trình MQTT ở lượt 1, trừ kịch bản E. Mỗi lần chỉ thay đổi một yếu tố. Ghi cấu hình, thời điểm và tên tệp kết quả. Chỉ thao tác trên card Host-only dành riêng cho máy ảo lab. Các lệnh thay hàng đợi gốc có thể làm mất cấu hình tùy chỉnh. Nếu card đang có cấu hình khác cần giữ, hãy dùng máy ảo thử nghiệm riêng.

### Chạy từng nhóm thử nghiệm

Giữ Digital Twin ở chế độ đồ họa trên Windows để nhận nhiều phiên. Trên Ubuntu kiểm tra tên card và hàng đợi bằng `tc qdisc show dev enp0s8`. Chỉ dùng card riêng của lab. Bổ sung `--dry-run` để in danh sách lệnh mà không thay đổi mạng. Có thể thêm `--repeat 3` để lặp ba lần.

```bash
python network_lab.py interval
python network_lab.py delay --interface enp0s8
python network_lab.py loss --interface enp0s8
python network_lab.py outage --interface enp0s8
```

Nhóm interval dùng chu kỳ 0,1 / 0,5 / 1 / 2 / 5 giây. Nhóm delay dùng chu kỳ 0,5 giây với mức 0 / 100 / 500 / 1000 / 1500 ms. Nhóm loss dùng chu kỳ 1 giây và mức 0 / 1 / 5 / 10%. Nhóm outage loại 100% gói chiều gửi từ giây 65 tới trước giây 75. Đây là cấu hình loại gói, không khẳng định TCP bị đóng. Chạy riêng một lượt bằng `python motor_simulator.py --interval 0.5` hoặc `sudo -v` rồi `python motor_disconnect.py --interface enp0s8`.

Chương trình yêu cầu quyền sudo cho tc, sử dụng qdisc add với handle 3083: và dọn trong finally. Nếu đã có qdisc tùy chỉnh, chương trình dừng khi không thể thêm. Không xóa hàng đợi có sẵn. Nếu tiến trình bị buộc dừng, kiểm tra lại bằng tc và chỉ gỡ hàng đợi do phiên này tạo khi còn handle 3083:. Đo tỷ lệ loại thực bằng bộ đếm `tc -s qdisc show dev enp0s8` trong lúc chạy. Tệp tc_<session>.log ghi bộ đếm lúc bắt đầu và kết thúc. Cột Loss_pct ghi tỷ lệ cấu hình.

Chép CSV của hai máy vào cùng thư mục riêng cho từng nhóm rồi chạy `python analyze.py đường_dẫn_thư_mục`. Chương trình ghép theo Session. CSV ACK cũ thiếu Session không được ghép tự động. Hãy kiểm tra cột Matched và số mẫu trước khi dùng các thống kê. Đồ thị RTT phản ánh cả xử lý ứng dụng.

<a id="csv"></a>

## 7. Đọc kết quả và đối chiếu báo cáo

Windows ghi `ket_qua_*.csv` hoặc `ket_qua_opcua_*.csv` cạnh tệp Python. Ubuntu ghi `ack_*.csv` hoặc `ack_opcua_*.csv` tại thư mục chạy. Một biểu đồ Windows có thể tiếp nhận nhiều phiên. Mẫu bắt đầu ở 0 và kết thúc ở 119 khi chu kỳ là 1 giây.

| Cột | Cách hiểu |
|---|---|
| Session, Sequence | Mã phiên và số thứ tự. Tách phiên trước khi kiểm tra mẫu thiếu hay trùng. |
| Time_s | Thời gian mô phỏng của mẫu, không phải giờ Windows nhận bản tin. |
| Actual_C, Predicted_C, Error_C | Nhiệt độ động cơ mô phỏng, nhiệt độ tham chiếu và hiệu hai giá trị. |
| First_cross_s, First_alarm_s | Thời điểm mẫu đầu tiên vượt ngưỡng và mẫu đầu tiên kích hoạt cảnh báo. |
| Alarm_minus_60_s | Thời gian mô phỏng từ đầu sự cố đến mẫu báo lỗi. |
| Requested_reduced, Reduced | Trạng thái tải mong muốn và trạng thái Ubuntu báo về. Giá trị 1 biểu thị giảm tải. |
| Speed_RPM, Power_W | Tốc độ và công suất sinh nhiệt quy ước. |
| RTT_ms | Thời gian Ubuntu chờ phản hồi ứng dụng của từng mẫu, gồm cả xử lý. |
| Fault_to_ACK_ms | Khoảng thời gian thực đo trên Ubuntu từ sự cố đến ACK cảnh báo đầu tiên. |

Trong PowerShell, xem các mẫu chuyển trạng thái của phiên OPC UA cuối cùng.

```powershell
Set-Location D:\DigitalTwin
$file = Get-ChildItem -File ket_qua_opcua_*.csv | Sort-Object LastWriteTime -Descending | Select-Object -First 1
$rows = @(Import-Csv $file.FullName)
$session = $rows[-1].Session
$run = @($rows | Where-Object { $_.Session -eq $session })
$run | Where-Object { [int]$_.Sequence -in 67,69,70,90,92,96,97,119 } |
    Format-Table Sequence,Actual_C,Alarm,Requested_reduced,Reduced,Speed_RPM,Power_W
$run | Sort-Object { [double]$_.Actual_C } -Descending | Select-Object -First 1 Sequence,Actual_C
($run.Sequence | Sort-Object -Unique).Count
```

Trong Ubuntu, xem dòng ACK cảnh báo đầu tiên của lượt điều khiển mới nhất.

```bash
latest=$(ls -t ack_opcua_*.csv | head -n 1)
awk -F, 'NR==1 || $5+0>0' "$latest"
```

| Chỉ tiêu | Đối chứng | Giảm tải qua OPC UA |
|---|---:|---:|
| Mã phiên rút gọn | 23658e03 | 96d2966a |
| Nhiệt độ cao nhất | 82,13 °C | 64,43 °C |
| Thời gian cảnh báo | 49 s | 23 s |
| Nhiệt độ mẫu cuối | 61,35 °C | 55,24 °C |

Bảng dùng hai nhật ký riêng của ngày 18/12/2026, `ket_qua_20261218_175559_182239.csv` và `ket_qua_opcua_20261218_223310_184491.csv`. Tệp năm phiên MQTT không chứa hai lượt này. Có thể tái hiện bằng hai lượt tại mục 5. Khoảng cách một mẫu giữa yêu cầu và xác nhận không đo riêng độ trễ OPC UA.

## 8. Quan sát bằng Wireshark

Trên Windows, chọn card có IP 192.168.56.1. Bắt gói trước khi chạy Ubuntu. Nhập từng bộ lọc vào ô **Display filter**.

| Bộ lọc | Nội dung |
|---|---|
| `mqtt.topic == "motor/temperature"` | Mẫu động cơ gửi tới broker |
| `mqtt.topic == "motor/ack"` | Phản hồi ứng dụng gửi về Ubuntu |
| `tcp.port == 4840` | Lưu lượng OPC UA ở thời điểm yêu cầu đổi tải |
| `tcp.analysis.retransmission` | Các đoạn TCP Wireshark đánh dấu truyền lại trong bản bắt đầy đủ |

Bản ghi MQTT kèm dự án có 800 khung PUBLISH, gồm 412 bản tin nhiệt độ và 388 phản hồi. Kiểm tra khung 57 và 58 bằng `frame.number == 57 || frame.number == 58`. Hai khung có cùng phiên và mẫu 16. Bản ghi này không chứa giao dịch OPC UA. Muốn quan sát lệnh điều khiển, bắt riêng lượt 2. Không công khai bản bắt thô có thể chứa thông tin xác thực.

<a id="errors"></a>

## 9. Xử lý lỗi và kết thúc

| Hiện tượng | Cách kiểm tra |
|---|---|
| PowerShell báo lỗi khi dùng cd /d | Dùng `Set-Location D:\DigitalTwin`. Cú pháp `cd /d` dành cho CMD. |
| Không tìm thấy tệp Python | Chạy `Get-Location` và `Get-ChildItem *.py` trên Windows hoặc `pwd` và `ls *.py` trên Ubuntu. |
| Thiếu paho hoặc asyncua | Chạy `python -m pip show paho-mqtt asyncua` bằng đúng Python của môi trường dùng để chạy. |
| Mosquitto báo cổng bận | Chạy `Get-NetTCPConnection -LocalPort 1883 -State Listen`. Tránh mở thêm broker khi đã có dịch vụ chạy đúng cấu hình. |
| Không nhận dữ liệu hoặc ACK | Kiểm tra mật khẩu, IP broker, card Host-only, cổng 1883 và đúng cặp chương trình. |
| Có cảnh báo nhưng tốc độ không giảm | Khi Ubuntu đang chạy phiên OPC UA, kiểm tra `Test-NetConnection 192.168.56.101 -Port 4840` trên Windows. Kiểm tra TWIN_URL và dòng lỗi ghi lệnh. |
| Cảnh báo đã tắt nhưng vẫn 900 RPM | Kiểm tra cả ba điều kiện khôi phục tải tại mục 5. |
| Ubuntu báo sudo cần mật khẩu | Chạy `sudo -v` ở cùng Terminal trước khi mở motor_disconnect.py. |

Chờ Ubuntu nhận nốt ACK, đóng cửa sổ đồ thị rồi dùng Ctrl+C ở cửa sổ Mosquitto nếu bạn đã khởi động broker thủ công. Kiểm tra lại hàng đợi mạng sau khi thử netem. Lưu từng cặp CSV cùng mã phiên và thông số thử nghiệm.

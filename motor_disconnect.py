import time
import subprocess
import json
import random
import getpass
import threading
import csv
import uuid
import paho.mqtt.client as mqtt

# 1. Cau hinh MQTT
BROKER = "192.168.56.1"
PORT = 1883
TOPIC = "motor/temperature"
ACK_TOPIC = "motor/ack"
USERNAME = "quyen"
PASSWORD = getpass.getpass("Mat khau MQTT: ")

# 2. Thong so dong co
RPM = 1500
T = 25.0
Ta = 25.0
P = 120.0
C = 80.0
dt = 0.05
SEND_INTERVAL = 1.0
DURATION = 120
# Ham dieu khien ket noi mang
def set_loss(percent):
    subprocess.run([
        "sudo", "-n", "tc", "qdisc", "replace",
        "dev", "enp0s8", "root", "netem",
        "loss", f"{percent}%"
    ], check=True)
# 3. Bien do thoi gian
connected = threading.Event()
session = uuid.uuid4().hex
sent_times = {}
fault_start = None
alarm_received = False
lock = threading.Lock()
# 4. Tao file CSV
filename = time.strftime("ack_%Y%m%d_%H%M%S.csv")
file = open(filename, "w", newline="", encoding="utf-8")
writer = csv.writer(file)

writer.writerow([
    "Sequence", "Time_s", "RTT_ms",
    "Alarm", "Fault_to_ACK_ms"
])
file.flush()

# 5. Ket noi MQTT
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        client.subscribe(ACK_TOPIC)
    else:
        print("Loi ket noi:", reason_code)

def on_subscribe(client, userdata, mid, reasons, properties):
    if all(not r.is_failure for r in reasons):
        connected.set()

# 6. Nhan phan hoi tu Digital Twin
def on_message(client, userdata, msg):
    global alarm_received

    now = time.monotonic()

    try:
        ack = json.loads(msg.payload.decode())

        if ack["session"] != session:
            return

        seq = int(ack["sequence"])
        alarm = int(ack["alarm"])

        with lock:
            sent = sent_times.pop(seq, None)
            fault = fault_start

        if sent is None:
            return

        rtt = (now - sent) * 1000
        response = ""

        if alarm == 1 and fault is not None and not alarm_received:
            response = round((now - fault) * 1000, 2)
            alarm_received = True

            print(f"\nThoi gian tu su co den ACK canh bao: "
                  f"{response} ms\n")

        writer.writerow([
            seq, round(seq * SEND_INTERVAL, 3), round(rtt, 2),
            alarm, response
        ])
        file.flush()

        print(f"ACK {seq} | RTT = {rtt:.2f} ms")

    except (ValueError, KeyError, TypeError):
        print("Phan hoi khong hop le")

# 7. Khoi tao MQTT
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.username_pw_set(USERNAME, PASSWORD)
client.on_connect = on_connect
client.on_subscribe = on_subscribe
client.on_message = on_message

client.connect(BROKER, PORT, 60)
client.loop_start()

try:
    if not connected.wait(10):
        raise SystemExit("Khong ket noi duoc MQTT hoac ACK")

    print("Ket noi MQTT thanh cong!")

    # 8. Mo phong dong co
    start = time.monotonic()
    sequence = 0

    while sequence < round(DURATION / SEND_INTERVAL):
        t = round(sequence * SEND_INTERVAL, 3)
                # Ngat mang tai giay 65
        if t == 65:
            set_loss(100)
            print("NGAT MANG TAI GIAY 65")

        # Khoi phuc mang tai giay 75
        if t == 75:
            set_loss(0)
            print("KHOI PHUC MANG TAI GIAY 75")
        speed = RPM + random.randint(-10, 10)

        if 60 <= t < 90:
            H = 1.0
            status = "COOLING_FAULT"
        else:
            H = 4.0
            status = "NORMAL"

        data = {
            "session": session,
            "sequence": sequence,
            "time": t,
            "timestamp": time.time(),
            "speed": speed,
            "temperature": round(T, 2),
            "status": status
        }

        payload = json.dumps(data)

        with lock:
            now = time.monotonic()
            sent_times[sequence] = now

            if t == 60:
                fault_start = now
                print("BAT DAU SU CO LAM MAT")

            sent_times.pop(sequence - 120, None)

        result = client.publish(TOPIC, payload)

        if result.rc == mqtt.MQTT_ERR_SUCCESS:
            print(f"t={t}s | {speed} RPM | "
                  f"T={T:.2f} C | {status}")
        else:
            print("Loi gui:", result.rc)
            with lock:
                sent_times.pop(sequence, None)

               # Tinh nhiet do voi buoc thoi gian co dinh
        steps = round(SEND_INTERVAL / dt)

        for _ in range(steps):
            T = T + (P - H * (T - Ta)) / C * dt

        sequence += 1

        time.sleep(max(
            0, start + sequence * SEND_INTERVAL
            - time.monotonic()
        ))

    print("HOAN THANH MO PHONG 120 GIAY")
    time.sleep(10)  # Cho nhan cac ACK con lai

except KeyboardInterrupt:
    print("Dung mo phong")

finally:
    try:
        set_loss(0)
        print("DA KHOI PHUC MANG")
    except subprocess.CalledProcessError:
        print("CAN KIEM TRA LAI MANG")

    client.disconnect()
    client.loop_stop()
    file.close()

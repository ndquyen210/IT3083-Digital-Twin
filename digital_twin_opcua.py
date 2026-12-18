# IT3083 • Chỉ dùng cho mô phỏng trong mạng Host-only cách ly.
import os
from asyncua import ua
URL = os.getenv("TWIN_URL", "opc.tcp://192.168.56.101:4840/motor/")
URI = "urn:it3083:simulator"
from asyncua.sync import Client
from concurrent.futures import ThreadPoolExecutor
import time

def write_load(sid, reduce, created):
    try:
        with Client(URL, timeout=3) as opc:
            ns = opc.get_namespace_index(URI)
            node = opc.get_node(ua.NodeId("Reduce_" + sid, ns))
            if time.monotonic() - created > 4:
                return
            node.write_value(reduce, ua.VariantType.Boolean)
            if node.read_value() != reduce:
                raise RuntimeError("Sai gia tri doc lai")
            print("OPC UA da ghi:", "GIAM TAI" if reduce else "KHOI PHUC")
    except Exception as exc:
        print("Loi OPC UA, kiem tra IP va cong 4840:", exc)

def target(model, reduced, actual, error, status):
    if model.alarm:
        return True
    if reduced and status == "NORMAL" and actual <= 58 and error <= 3:
        return False
    return reduced

import csv
import getpass
import json
import math
import queue
from datetime import datetime
from pathlib import Path

BROKER, PORT = "127.0.0.1", 1883
TOPIC, ACK_TOPIC = "motor/temperature", "motor/ack"
USERNAME = "quyen"
Ta, P, C, H = 25.0, 120.0, 80.0, 4.0
DT = 0.05  # Bước Euler của Ubuntu, độc lập với chu kỳ MQTT.
DURATION = 120

def predict(t):
    # Nghiệm rời rạc của mô hình làm mát bình thường, T(0) = Ta.
    steps = round(t / DT)
    if t < 0 or abs(steps * DT - t) > 1e-6:
        raise ValueError("Thoi gian khong khop buoc 0.05 s")
    return Ta + P / H * (1 - (1 - H * DT / C) ** steps)

class Twin:
    def __init__(self):
        self.last = -1
        self.count = self.total_bytes = self.samples = 0
        self.alarm = False
        self.first = self.trigger = None

    def accept(self, seq, t, actual, size):
        if seq <= self.last:
            return None
        pred = predict(t)
        error = actual - pred
        if seq != self.last + 1:
            self.count = 0
        self.last = seq
        self.count = self.count + 1 if error >= 7 else 0
        self.alarm = self.count >= 3
        if self.count and self.first is None:
            self.first = t
        if self.alarm and self.trigger is None:
            self.trigger = t
        if 0 <= t < DURATION:
            self.total_bytes += size
            self.samples += 1
        return pred, error

def main():
    import paho.mqtt.client as mqtt
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(USERNAME, getpass.getpass("Mat khau MQTT: "))
    pool = ThreadPoolExecutor(max_workers=1)
    pending = {}
    events = queue.Queue()
    sessions = {}
    path = Path(__file__).resolve().parent / datetime.now().strftime("ket_qua_opcua_%Y%m%d_%H%M%S_%f.csv")
    print("File CSV:", path)
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Sequence","Time_s","Speed_RPM","Actual_C","Predicted_C",
                         "Error_C","Alarm","Session","Payload_bytes","Received_unique",
                         "Payload_total_bytes","First_cross_s","First_alarm_s","Alarm_minus_60_s","Reduced","Power_W","Requested_reduced"])
        f.flush()

        def on_connect(client, userdata, flags, reason_code, properties):
            if reason_code == 0:
                client.subscribe(TOPIC)
            else:
                print("Loi ket noi:", reason_code)

        def on_subscribe(client, userdata, mid, reasons, properties):
            print("Loi dang ky" if any(r.is_failure for r in reasons) else "San sang nhan du lieu!")

        def on_message(client, userdata, msg):
            try:
                data = json.loads(msg.payload)
                sid = data["session"]
                reduced = data.get("reduced")
                if type(reduced) is not bool or not isinstance(sid, str) or len(sid) != 32:
                    return
                power = float(data["power_w"])
                seq, t = int(data["sequence"]), float(data["time"])
                rpm, actual = int(data["speed"]), float(data["temperature"])
                if not isinstance(sid, str) or not math.isfinite(actual) or not math.isfinite(t):
                    raise ValueError("Gia tri khong hop le")
                if sid not in sessions:
                    sessions[sid] = Twin()
                model = sessions[sid]
                old = model.alarm
                result = model.accept(seq, t, actual, len(msg.payload))
                if result is None:
                    return
                pred, error = result
            except (KeyError, ValueError, TypeError, OverflowError) as exc:
                print("Du lieu khong hop le:", exc)
                return
            ack = {"session": sid, "sequence": seq, "alarm": int(model.alarm)}
            info = client.publish(ACK_TOPIC, json.dumps(ack))
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                print("Loi gui ACK:", info.rc)
            if model.alarm and not old:
                print(f"CANH BAO QUA NHIET tai {t:.2f} s")
            desired = target(model, reduced, actual, error, data.get("status"))
            if desired != reduced and (sid not in pending or pending[sid].done()):
                pending[sid] = pool.submit(write_load, sid, desired, time.monotonic())
            delay = round(model.trigger - 60, 3) if model.trigger is not None else ""
            writer.writerow([seq,t,rpm,actual,round(pred,2),round(error,6),int(model.alarm),
                             sid,len(msg.payload),model.samples,model.total_bytes,
                             model.first,model.trigger,delay,int(reduced),power,int(desired)])
            f.flush()
            events.put((sid,t,rpm,actual,pred,error,model.alarm))
            print(f"t={t:.1f}s | RPM={rpm} | Do={actual:.2f} | Du kien={pred:.2f} | Lech={error:.2f} | ACK={seq}")

        client.on_connect = on_connect
        client.on_subscribe = on_subscribe
        client.on_message = on_message
        fig, ax = plt.subplots(figsize=(11,6))
        line1, = ax.plot([], [], "r-", lw=2, label="Nhiệt độ đo được")
        line2, = ax.plot([], [], "b--", lw=2, label="Nhiệt độ Digital Twin")
        ax.set(xlim=(0,120), ylim=(20,100), xlabel="Thời gian (s)", ylabel="Nhiệt độ (°C)")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper left")
        title = ax.set_title("DIGITAL TWIN - Đang chờ dữ liệu", fontsize=12)
        times, actuals, preds = [], [], []
        plot_session = None

        def update(frame):
            nonlocal plot_session
            while True:
                try:
                    sid,t,rpm,actual,pred,error,alarm = events.get_nowait()
                except queue.Empty:
                    break
                if sid != plot_session:
                    times.clear()
                    actuals.clear()
                    preds.clear()
                    plot_session = sid
                times.append(t)
                actuals.append(actual)
                preds.append(pred)
                status = "CẢNH BÁO QUÁ NHIỆT" if alarm else "CHƯA CÓ CẢNH BÁO"
                status += " | ĐANG GIẢM TẢI" if rpm == 900 else " | TẢI ĐỊNH MỨC"
                title.set_text(f"DIGITAL TWIN - {status}\nTốc độ: {rpm} RPM | Nhiệt độ: {actual:.2f} °C | Sai lệch: {error:.2f} °C")
                title.set_color("red" if alarm else "green")
            line1.set_data(times, actuals)
            line2.set_data(times, preds)
            if times and times[-1] > 120:
                ax.set_xlim(0, times[-1]+5)

        fig.tight_layout(rect=[0,0,1,0.92])
        ani = FuncAnimation(fig, update, interval=200, cache_frame_data=False)
        client.connect(BROKER, PORT, 60)
        client.loop_start()
        try:
            plt.show()
        finally:
            client.disconnect()
            client.loop_stop()
            pool.shutdown(wait=True)
            for sid, model in sessions.items():
                print(sid, "So mau nhan:", model.samples, "Vuot nguong:", model.first,
                      "Canh bao:", model.trigger, "Payload nhan (byte):", model.total_bytes)

if __name__ == "__main__":
    main()

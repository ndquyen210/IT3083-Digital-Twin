"""Digital Twin Windows - IT3083. Chạy bằng python digital_twin.py"""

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


def connection_state(connected, age, interval, complete):
    if not connected:
        return "Mất kết nối MQTT"
    if complete:
        return "Đã nhận mẫu cuối"
    if age > max(2, 2.5 * interval):
        return "Dữ liệu quá hạn"
    return "Đang nhận"


def main(opc=False):
    import argparse
    import os
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    import paho.mqtt.client as mqtt

    p = argparse.ArgumentParser()
    p.add_argument("--broker", default=BROKER)
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--user", default=USERNAME)
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    p.add_argument("--headless", action="store_true")
    p.add_argument("--auto-close", action="store_true")
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument(
        "--url", default=os.getenv("TWIN_URL", "opc.tcp://192.168.56.101:4840/motor/")
    )
    args = p.parse_args()
    if opc:
        import digital_twin_opcua as control

        control.URL = args.url
    if args.headless:
        import matplotlib

        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation

    args.out.mkdir(parents=True, exist_ok=True)
    prefix = "ket_qua_opcua_" if opc else "ket_qua_"
    path = args.out / datetime.now().strftime(prefix + "%Y%m%d_%H%M%S_%f.csv")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if args.user:
        client.username_pw_set(
            args.user, os.getenv("MQTT_PASSWORD") or getpass.getpass("MQTT: ")
        )
    events = queue.Queue()
    sessions, pending = {}, {}
    online = threading.Event()
    finished = threading.Event()
    fig, axes = plt.subplots(
        3, 1, figsize=(11, 7), sharex=True, height_ratios=[2, 1, 1]
    )
    fig.subplots_adjust(top=0.85, bottom=0.1, hspace=0.23, left=0.09, right=0.97)
    title = fig.suptitle("Digital Twin • Chờ dữ liệu", fontsize=13)
    for ax, label in zip(axes, ["Nhiệt độ (°C)", "Sai lệch (°C)", "RTT (ms)"]):
        ax.set(xlim=(0, 120), ylabel=label)
        ax.grid(alpha=0.18)
        ax.axvspan(60, 90, color="#f59e0b", alpha=0.1)
    axes[0].set_ylim(20, 100)
    axes[1].set_ylim(-10, 35)
    axes[1].axhline(7, linestyle="--", color="#b83225", label="Ngưỡng 7 °C")
    axes[2].set_xlabel("Thời gian mô phỏng (s)")
    lines = [
        axes[0].plot([], [], color="#d34932", label="Động cơ")[0],
        axes[0].plot([], [], "--", color="#176bbe", label="Dự kiến")[0],
        axes[1].plot([], [], color="#8054ae")[0],
        axes[2].plot([], [], color="#088575", label="ACK gần nhất tại lúc gửi")[0],
    ]
    for ax in axes:
        ax.legend(loc="upper left", fontsize=9)
    history = []

    def update(_):
        changed = False
        while True:
            try:
                row = events.get_nowait()
            except queue.Empty:
                break
            if history and row[0] != history[-1][0]:
                history.clear()
            history.append(row)
            changed = True
        if not history:
            if args.auto_close and time.monotonic() - started > args.timeout:
                plt.close(fig)
            title.set_text(
                "Digital Twin • "
                + ("Chờ dữ liệu" if online.is_set() else "MQTT chưa kết nối")
            )
            return
        (
            sid,
            t,
            actual,
            pred,
            error,
            rtt,
            rpm,
            alarm,
            reduced,
            stamp,
            interval,
            complete,
            n,
        ) = history[-1]
        state = connection_state(
            online.is_set(), time.monotonic() - stamp, interval, complete
        )
        status = "QUÁ NHIỆT" if alarm else "Chưa có cảnh báo"
        if reduced:
            status += " • Giảm tải"
        title.set_text(
            f"{state}   |   {status}   |   {n} mẫu\n"
            f"{rpm} RPM    •    {actual:.2f} °C    •    Sai lệch {error:.2f} °C"
        )
        title.set_color(
            "#b83225" if alarm or state.startswith(("Mất", "Dữ")) else "#155358"
        )
        if args.auto_close and (
            finished.is_set() or time.monotonic() - started > args.timeout
        ):
            plt.close(fig)
        if changed:
            for col, line in enumerate(lines, 2):
                line.set_data([r[1] for r in history], [r[col] for r in history])
            axes[2].relim()
            axes[2].autoscale_view(scalex=False)
            axes[2].set_ylim(
                bottom=0,
                top=max(
                    1,
                    max((r[5] for r in history if math.isfinite(r[5])), default=0)
                    * 1.1,
                ),
            )

    with path.open("x", newline="", encoding="utf8") as f, ThreadPoolExecutor(
        1
    ) as pool:
        writer = csv.writer(f)
        writer.writerow(
            "Sequence Time_s Speed_RPM Actual_C Predicted_C Error_C Alarm Session Payload_bytes Received_unique Payload_total_bytes First_cross_s First_alarm_s Alarm_minus_60_s Reduced Power_W Requested_reduced Last_RTT_ms Interval_s Speedup Mode".split()
        )

        def connect(c, u, flags, reason, props):
            if reason == 0:
                c.subscribe(TOPIC)

        def subscribed(c, u, mid, reasons, props):
            if all(not r.is_failure for r in reasons):
                online.set()
                print("MQTT READY", flush=True)

        def message(c, u, msg):
            try:
                d = json.loads(msg.payload)
                sid, seq = d["session"], int(d["sequence"])
                t, actual, rpm = (
                    float(d["time"]),
                    float(d["temperature"]),
                    int(d["speed"]),
                )
                interval, speed = float(d.get("interval", 1)), float(
                    d.get("speedup", 1)
                )
                rtt = float(d["rtt_ms"]) if d.get("rtt_ms") is not None else math.nan
                if (
                    not isinstance(sid, str)
                    or not sid
                    or seq < 0
                    or not 0 <= t < 120
                    or not math.isfinite(actual)
                    or not 0.05 <= interval <= 120
                    or not 1 <= speed <= 50
                    or (d.get("rtt_ms") is not None and not math.isfinite(rtt))
                ):
                    return
                reduced = d.get("reduced", False)
                if opc and (
                    len(sid) != 32
                    or type(d.get("reduced")) is not bool
                    or "power_w" not in d
                ):
                    return
                model = sessions.setdefault(sid, Twin())
                result = model.accept(seq, t, actual, len(msg.payload))
                if not result:
                    return
                pred, error = result
            except (ValueError, KeyError, TypeError, OverflowError) as exc:
                print("Mẫu lỗi", exc)
                return
            c.publish(
                ACK_TOPIC,
                json.dumps(dict(session=sid, sequence=seq, alarm=int(model.alarm))),
            )
            desired = reduced
            if opc:
                desired = control.target(model, reduced, actual, error, d.get("status"))
                if desired != reduced and (sid not in pending or pending[sid].done()):
                    pending[sid] = pool.submit(
                        control.write_load, sid, desired, time.monotonic()
                    )
            writer.writerow(
                [
                    seq,
                    t,
                    rpm,
                    actual,
                    round(pred, 2),
                    round(error, 6),
                    int(model.alarm),
                    sid,
                    len(msg.payload),
                    model.samples,
                    model.total_bytes,
                    model.first,
                    model.trigger,
                    round(model.trigger - 60, 3) if model.trigger is not None else "",
                    int(bool(reduced)),
                    d.get("power_w", 120),
                    int(bool(desired)),
                    d.get("rtt_ms"),
                    interval,
                    speed,
                    "OPC UA" if opc else "MQTT",
                ]
            )
            f.flush()
            last = t + interval >= 119.99999
            events.put(
                (
                    sid,
                    t,
                    actual,
                    pred,
                    error,
                    rtt,
                    rpm,
                    model.alarm,
                    reduced,
                    time.monotonic(),
                    interval / speed,
                    last,
                    model.samples,
                )
            )
            if model.trigger == t:
                print("CẢNH BÁO", t, flush=True)
            if last:
                finished.set()

        client.on_connect, client.on_subscribe, client.on_message = (
            connect,
            subscribed,
            message,
        )
        client.on_disconnect = lambda *_: online.clear()
        client.connect(args.broker, args.port, 60)
        started = time.monotonic()
        client.loop_start()
        try:
            if args.headless:
                if not finished.wait(args.timeout):
                    raise TimeoutError("Không nhận mẫu cuối, xem CSV để kiểm tra")
                time.sleep(0.3)
                update(None)
                fig.savefig(path.with_suffix(".png"), dpi=125)
            else:
                animation = FuncAnimation(
                    fig, update, interval=200, cache_frame_data=False
                )
                plt.show()
                if args.auto_close:
                    if not finished.is_set():
                        raise RuntimeError("Phiên bị đóng trước mẫu cuối")
                    fig.savefig(path.with_suffix(".png"), dpi=125)
        finally:
            client.disconnect()
            client.loop_stop()
            plt.close(fig)
            print("CSV", path)


if __name__ == "__main__":
    main()

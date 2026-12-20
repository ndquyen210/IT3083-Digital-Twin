"""Motor publisher. All clock measurements use the sender's monotonic clock."""

import argparse
import csv
import getpass
import json
import os
import random
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import paho.mqtt.client as mqtt


def advance(temp, t, interval, reduced=False):
    power = 40 if reduced else 120
    h = 1 if 60 <= t < 90 else 4
    for _ in range(round(interval / 0.05)):
        temp += (power - h * (temp - 25)) / 80 * 0.05
    return temp


@contextmanager
def load_node(url, sid):
    if not url:
        yield None
        return
    from asyncua import ua
    from asyncua.sync import Server

    server = Server()
    try:
        server.set_endpoint(url)
        server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
        ns = server.register_namespace("urn:it3083:simulator")
        node = server.nodes.objects.add_variable(
            ua.NodeId("Reduce_" + sid, ns), "ReduceLoad", False
        )
        node.set_writable()
        server.start()
        yield node
    finally:
        server.stop()


@contextmanager
def network(args):
    # Never replace an existing custom qdisc. Only delete the handle we added.
    if not args.interface:
        yield lambda loss: None
        return
    base = ["sudo", "-n", "tc", "qdisc"]
    dev = ["dev", args.interface, "root", "handle", "3083:"]

    def change(loss, action="change"):
        subprocess.run(
            base
            + [action]
            + dev
            + ["netem", "delay", f"{args.delay}ms", "loss", f"{loss}%"],
            check=True,
        )

    def snapshot():
        if hasattr(args, "counter_log"):
            with args.counter_log.open("a", encoding="utf8") as stream:
                print(time.time(), file=stream, flush=True)
                subprocess.run(
                    ["tc", "-s", "qdisc", "show", "dev", args.interface],
                    stdout=stream,
                    check=False,
                )

    change(args.loss, "add")
    try:
        snapshot()
        try:
            yield change
        finally:
            snapshot()
    finally:
        subprocess.run(base + ["del"] + dev, check=True)


def run(args, node, change, sid, file):
    writer = csv.writer(file)
    writer.writerow(
        [
            "Sequence",
            "Time_s",
            "RTT_ms",
            "Alarm",
            "Fault_to_ACK_ms",
            "Session",
            "Interval_s",
            "Speedup",
            "Delay_ms",
            "Loss_pct",
            "Outage",
            "Expected",
        ]
    )
    ready = threading.Event()
    lock = threading.Lock()
    sent = {}
    fault = last_rtt = None
    warned = False
    received = 0
    count = round(120 / args.interval)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if args.user:
        client.username_pw_set(
            args.user, os.getenv("MQTT_PASSWORD") or getpass.getpass("MQTT: ")
        )

    def on_connect(c, userdata, flags, reason, properties):
        if reason == 0:
            c.subscribe("motor/ack")

    def subscribed(c, userdata, mid, reasons, properties):
        if all(not r.is_failure for r in reasons):
            ready.set()

    def on_message(c, userdata, msg):
        nonlocal warned, last_rtt, received
        now = time.monotonic()
        try:
            data = json.loads(msg.payload)
            if data["session"] != sid or data["alarm"] not in (0, 1):
                return
            seq = int(data["sequence"])
        except (ValueError, KeyError, TypeError, OverflowError):
            return
        with lock:
            when = sent.pop(seq, None)
            if when is None:
                return
            last_rtt = round((now - when) * 1000, 3)
            response = ""
            if data["alarm"] and fault is not None and not warned:
                response = round((now - fault) * 1000, 3)
                warned = True
                print("Fault_to_ACK_ms", response)
            received += 1
            writer.writerow(
                [
                    seq,
                    round(seq * args.interval, 3),
                    last_rtt,
                    int(data["alarm"]),
                    response,
                    sid,
                    args.interval,
                    args.speedup,
                    args.delay,
                    args.loss,
                    int(args.outage),
                    count,
                ]
            )
            file.flush()

    client.on_connect = on_connect
    client.on_subscribe = subscribed
    client.on_message = on_message
    client.on_disconnect = lambda *_: ready.clear()
    client.connect(args.broker, args.port, 60)
    client.loop_start()
    try:
        if not ready.wait(10):
            raise RuntimeError("MQTT chưa sẵn sàng")
        temp = 25.0
        start = time.monotonic()
        for seq in range(count):
            t = round(seq * args.interval, 3)
            if args.outage and t in (65, 75):
                change(100 if t == 65 else 0)
            reduced = bool(node and node.read_value())
            rpm = 900 if reduced else (1500 if node else random.randint(1490, 1510))
            with lock:
                data = dict(
                    session=sid,
                    sequence=seq,
                    time=t,
                    timestamp=time.time(),
                    speed=rpm,
                    temperature=round(temp, 2),
                    interval=args.interval,
                    speedup=args.speedup,
                    rtt_ms=last_rtt,
                    status="COOLING_FAULT" if 60 <= t < 90 else "NORMAL",
                )
                if node:
                    data.update(reduced=reduced, power_w=40 if reduced else 120)
                sent[seq] = time.monotonic()
                if t == 60:
                    fault = sent[seq]
            info = client.publish("motor/temperature", json.dumps(data))
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                with lock:
                    sent.pop(seq, None)
                print("MQTT publish failed", seq, info.rc)
            print(f"{t:g}s | {rpm} RPM | {temp:.2f} °C | {data['status']}")
            temp = advance(temp, t, args.interval, reduced)
            time.sleep(
                max(
                    0,
                    start + (seq + 1) * args.interval / args.speedup - time.monotonic(),
                )
            )
        deadline = time.monotonic() + max(10, args.delay / 500 + 5)
        while sent and time.monotonic() < deadline:
            time.sleep(0.05)
        print(f"ACK {received}/{count}")
        if not received:
            raise RuntimeError("Không nhận được ACK nào")
    finally:
        client.disconnect()
        client.loop_stop()


def main(opc=False, outage=False):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--broker", default="192.168.56.1")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--user", default="quyen")
    p.add_argument("--out", type=Path, default=Path.cwd())
    p.add_argument("--interval", type=float, choices=[0.1, 0.5, 1, 2, 5], default=1.0)
    p.add_argument("--speedup", type=int, choices=range(1, 51), default=1)
    p.add_argument(
        "--url", default=os.getenv("TWIN_URL", "opc.tcp://192.168.56.101:4840/motor/")
    )
    p.add_argument("--interface")
    p.add_argument("--delay", type=int, default=0)
    p.add_argument("--loss", type=float, default=0)
    p.set_defaults(outage=outage)
    args = p.parse_args()
    if (outage or args.delay or args.loss) and not args.interface:
        p.error("Cần --interface của mạng lab riêng")
    if args.interface and (
        args.speedup != 1 or not 0 <= args.loss <= 100 or not 0 <= args.delay <= 5000
    ):
        p.error("netem yêu cầu tốc độ thực, loss 0–100%, delay 0–5000 ms")
    if outage and (args.interval != 1 or args.loss or args.delay):
        p.error("Kịch bản gián đoạn yêu cầu chu kỳ 1 s và không thêm trễ/mất gói khác")
    sid = uuid.uuid4().hex
    args.out.mkdir(parents=True, exist_ok=True)
    name = (
        ("ack_opcua_" if opc else "ack_")
        + time.strftime("%Y%m%d_%H%M%S_")
        + sid[:8]
        + ".csv"
    )
    args.counter_log = args.out / ("tc_" + sid + ".log")
    with load_node(args.url if opc else None, sid) as node, network(args) as change:
        with (args.out / name).open("x", newline="", encoding="utf8") as file:
            run(args, node, change, sid, file)


if __name__ == "__main__":
    main()

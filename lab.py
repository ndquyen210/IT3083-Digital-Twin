"""Local isolated MQTT demo, optional OPC UA and repeatable comparisons."""

import argparse
import asyncio
import os
import sys
import socket
import signal
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def trial(out, opc, interval, speed, live=False):
    from amqtt.broker import Broker

    out.mkdir(parents=True)
    mqtt_port = port()
    broker = Broker(
        {
            "listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{mqtt_port}"}},
            "plugins": {
                "amqtt.plugins.authentication.AnonymousAuthPlugin": {
                    "allow_anonymous": True
                }
            },
        }
    )
    await broker.start()
    children = []
    try:
        args = [
            "--broker",
            "127.0.0.1",
            "--port",
            str(mqtt_port),
            "--user",
            "",
            "--out",
            str(out),
            "--url",
            f"opc.tcp://127.0.0.1:{port()}/motor/",
        ]

        async def launch(name, *extra):
            with (out / (name + ".log")).open("w") as log:
                child = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-u",
                    str(ROOT / (name + ".py")),
                    *args,
                    *extra,
                    stdout=log,
                    stderr=asyncio.subprocess.STDOUT,
                    env=dict(
                        os.environ,
                        MPLCONFIGDIR=str(out.parent / ".mpl"),
                        PYTHONUTF8="1",
                    ),
                )
                children.append(child)
                return child

        name = "digital_twin_opcua" if opc else "digital_twin"
        twin = await launch(
            name,
            "--auto-close" if live else "--headless",
            "--timeout",
            str(int(120 / speed) + 35),
        )
        for _ in range(300):
            if "MQTT READY" in (out / (name + ".log")).read_text(encoding="utf8"):
                break
            if twin.returncode is not None:
                raise RuntimeError((out / (name + ".log")).read_text(encoding="utf8"))
            await asyncio.sleep(0.1)
        else:
            raise TimeoutError("Twin startup")
        motor = await launch(
            "motor_opcua" if opc else "motor_simulator",
            "--interval",
            str(interval),
            "--speedup",
            str(speed),
        )
        codes = await asyncio.wait_for(
            asyncio.gather(motor.wait(), twin.wait()), 120 / speed + 55
        )
        if any(codes):
            raise RuntimeError(f"Xem log tại {out}: {codes}")
    finally:
        for child in children:
            if child.returncode is None:
                child.terminate()
                await child.wait()
        await broker.shutdown()


async def main():
    if sys.platform != "win32":
        asyncio.get_running_loop().add_signal_handler(
            signal.SIGTERM, asyncio.current_task().cancel
        )
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--mode", choices=["base", "opc", "compare", "intervals"], default="compare"
    )
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--speedup", type=int, choices=range(1, 51), default=1)
    p.add_argument("--out", type=Path, default=ROOT / "Results")
    p.add_argument("--live", action="store_true")
    a = p.parse_args()
    if a.repeat < 1:
        p.error("--repeat >= 1")
    out = a.out.resolve() / datetime.now().strftime("lab_%Y%m%d_%H%M%S_%f")
    print(out, flush=True)
    cases = {
        "base": [(False, 1)],
        "opc": [(True, 1)],
        "compare": [(False, 1), (True, 1)],
        "intervals": [(False, i) for i in (0.1, 0.5, 1, 2, 5)],
    }
    for i in range(a.repeat):
        for opc, interval in cases[a.mode]:
            folder = out / f"{i+1:02}_{'opc' if opc else 'base'}_{interval}s"
            print(folder.name, flush=True)
            await trial(folder, opc, interval, a.speedup, a.live)
    from analyze import summarize

    results = summarize(out)
    if len(results) != a.repeat * len(cases[a.mode]) or not all(
        r["Matched"] for r in results
    ):
        raise RuntimeError("Thiếu dữ liệu hoặc ACK sai, kiểm tra summary.csv")
    if (
        a.mode in ("compare", "opc")
        and sum(r["Reduced_samples"] > 0 for r in results) != a.repeat
    ):
        raise RuntimeError("Chưa xác nhận giảm tải qua OPC UA")


if __name__ == "__main__":
    asyncio.run(main())

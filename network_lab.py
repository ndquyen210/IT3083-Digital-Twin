"""Run on Ubuntu with a dedicated Host-only interface and a live remote Twin."""

import argparse
import getpass
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def cases(group):
    if group == "interval":
        return [
            ("motor_simulator.py", ["--interval", str(x)]) for x in (0.1, 0.5, 1, 2, 5)
        ]
    if group == "delay":
        return [
            ("motor_simulator.py", ["--interval", "0.5", "--delay", str(x)])
            for x in (0, 100, 500, 1000, 1500)
        ]
    if group == "loss":
        return [("motor_simulator.py", ["--loss", str(x)]) for x in (0, 1, 5, 10)]
    return [("motor_disconnect.py", [])]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("group", choices=["interval", "delay", "loss", "outage"])
    p.add_argument("--interface")
    p.add_argument("--broker", default="192.168.56.1")
    p.add_argument("--user", default="quyen")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    if a.repeat < 1 or (a.group != "interval" and not a.interface):
        p.error("Cần --repeat dương và --interface riêng khi dùng netem")
    out = Path("Results") / datetime.now().strftime(a.group + "_%Y%m%d_%H%M%S")
    env = os.environ.copy()
    if not a.dry_run and a.user and not env.get("MQTT_PASSWORD"):
        env["MQTT_PASSWORD"] = getpass.getpass("MQTT: ")
    for _ in range(a.repeat):
        for script, flags in cases(a.group):
            cmd = [
                sys.executable,
                str(Path(__file__).with_name(script)),
                "--out",
                str(out),
                "--user",
                a.user,
                "--broker",
                a.broker,
                *flags,
            ]
            if a.group != "interval":
                cmd.extend(["--interface", a.interface])
            print(*cmd, flush=True)
            if not a.dry_run:
                if a.group != "interval":
                    subprocess.run(["sudo", "-v"], check=True)
                subprocess.run(cmd, env=env, check=True)


if __name__ == "__main__":
    main()

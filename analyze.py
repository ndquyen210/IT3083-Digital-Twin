"""Join telemetry and application ACKs by session, never by filename."""

import csv
import statistics
from collections import defaultdict
from pathlib import Path


def read(root, pattern):
    groups = defaultdict(list)
    for path in sorted(root.rglob(pattern)):
        with path.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                if row.get("Session"):
                    groups[row["Session"]].append(row)
    return groups


def save(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def metrics(sid, rows, acks):
    rows.sort(key=lambda r: int(r["Sequence"]))
    first = rows[0]
    config = acks[0] if acks else {}
    interval = float(
        first.get("Interval_s")
        or (float(rows[1]["Time_s"]) - float(first["Time_s"]) if len(rows) > 1 else 1)
    )
    expected = round(120 / interval)
    measured = {int(r["Sequence"]): r["Alarm"] for r in rows}
    replies = {int(r["Sequence"]): r["Alarm"] for r in acks}
    valid = (
        len(rows) == len(acks) == expected
        and set(measured) == set(range(expected))
        and replies == measured
    )
    start = next((float(r["Time_s"]) for r in rows if r["Alarm"] == "1"), None)
    end = next(
        (
            float(r["Time_s"])
            for r in rows
            if start is not None and float(r["Time_s"]) > start and r["Alarm"] == "0"
        ),
        None,
    )
    rtts = [float(r["RTT_ms"]) for r in acks]
    peak = max(rows, key=lambda r: float(r["Actual_C"]))
    opc = any(
        r.get("Requested_reduced") == "1" or r.get("Reduced") == "1" for r in rows
    )
    return dict(
        Session=sid,
        Mode=first.get("Mode") or ("OPC UA" if opc else "MQTT"),
        Interval_s=interval,
        Speedup=first.get("Speedup", 1),
        Delay_ms=config.get("Delay_ms", ""),
        Loss_pct=config.get("Loss_pct", ""),
        Outage=config.get("Outage", ""),
        Samples=len(measured),
        Expected=expected,
        ACK=len(replies),
        Matched=valid,
        Peak_C=peak["Actual_C"],
        Peak_s=peak["Time_s"],
        Final_C=rows[-1]["Actual_C"],
        Alarm_s=start,
        Clear_s=end,
        Alarm_duration_s=round(end - start, 3) if end is not None else None,
        Detection_s=round(start - 60, 3) if start is not None else None,
        Mean_RTT_ms=round(statistics.mean(rtts), 3) if rtts else None,
        Fault_to_ACK_ms=next(
            (r["Fault_to_ACK_ms"] for r in acks if r["Fault_to_ACK_ms"]), None
        ),
        Reduced_samples=sum(r.get("Reduced") == "1" for r in rows),
        Payload_kbit_per_sim_s=round(
            sum(int(r["Payload_bytes"]) for r in rows) * 8 / 120000, 4
        ),
    )


def summarize(root):
    groups = read(root, "ket_qua_*.csv")
    acks = read(root, "ack_*.csv")
    if not groups:
        raise ValueError("Không tìm thấy ket_qua_*.csv")
    rows = [metrics(sid, v, acks[sid]) for sid, v in groups.items()]
    save(root / "summary.csv", rows)
    by_case = defaultdict(list)
    keys = ["Mode", "Interval_s", "Speedup", "Delay_ms", "Loss_pct", "Outage"]
    for r in rows:
        by_case[tuple(r[k] for k in keys)].append(r)
        print(
            r["Mode"],
            r["Samples"],
            "mẫu, đỉnh",
            r["Peak_C"],
            "°C, ACK khớp:",
            r["Matched"],
        )
    stats = []
    for key, runs in by_case.items():
        s = dict(zip(keys, key))
        s["Runs"] = len(runs)
        s["Matched_runs"] = sum(r["Matched"] for r in runs)
        for field in [
            "Peak_C",
            "Detection_s",
            "Alarm_duration_s",
            "Mean_RTT_ms",
            "Fault_to_ACK_ms",
            "Payload_kbit_per_sim_s",
        ]:
            values = [float(r[field]) for r in runs if r[field] is not None]
            s[field + "_n"] = len(values)
            s[field + "_mean"] = round(statistics.mean(values), 4) if values else None
            s[field + "_sd"] = (
                round(statistics.stdev(values), 4) if len(values) > 1 else None
            )
        stats.append(s)
    save(root / "statistics.csv", stats)
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 1, figsize=(11, 7), layout="constrained")
    for r in rows:
        records = groups[r["Session"]]
        label = f"{r['Mode']} · {r['Interval_s']:g} s · {r['Session'][:5]}"
        axes[0].plot(
            [float(v["Time_s"]) for v in records],
            [float(v["Actual_C"]) for v in records],
            label=label,
        )
        ack = sorted(acks[r["Session"]], key=lambda v: int(v["Sequence"]))
        axes[1].plot(
            [float(v["Time_s"]) for v in ack], [float(v["RTT_ms"]) for v in ack]
        )
    for ax, unit in zip(axes, ["Nhiệt độ (°C)", "RTT ứng dụng (ms)"]):
        ax.set(xlim=(0, 120), ylabel=unit)
        ax.grid(alpha=0.2)
        ax.axvspan(60, 90, color="#ffb02e", alpha=0.14)
    axes[0].legend(fontsize=8, ncol=3)
    axes[0].set_title("Nhiệt độ và phản hồi MQTT   •   Vùng cam đánh dấu sự cố làm mát")
    axes[1].set_xlabel("Thời gian mô phỏng (s)")
    fig.savefig(root / "comparison.png", dpi=140)
    plt.close(fig)
    if len(stats) > 1:
        keys = ["Interval_s", "Delay_ms", "Loss_pct", "Outage"]
        varying = next((k for k in keys if len({r[k] for r in stats}) > 1), None)
        if varying and all(r[varying] != "" for r in stats):
            stats.sort(key=lambda r: float(r[varying]))
            names = {
                "Interval_s": "Chu kỳ gửi (s)",
                "Delay_ms": "Trễ thêm (ms)",
                "Loss_pct": "Tỷ lệ loại (%)",
                "Outage": "Gián đoạn (0/1)",
            }
            fields = (
                [
                    ("Detection_s", "Phát hiện (s mô phỏng)"),
                    ("Payload_kbit_per_sim_s", "Payload (kbit/s mô phỏng)"),
                ]
                if varying == "Interval_s"
                else [
                    ("Fault_to_ACK_ms", "Sự cố đến ACK (ms)"),
                    ("Mean_RTT_ms", "RTT trung bình (ms)"),
                ]
            )
            fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
            for ax, (field, label) in zip(axes, fields):
                values = [r[field + "_mean"] for r in stats]
                bars = ax.bar(
                    range(len(values)),
                    [v if v is not None else float("nan") for v in values],
                    color="#137c78",
                )
                ax.set_xticks(range(len(values)), [r[varying] for r in stats])
                ax.set(xlabel=names[varying], title=label)
                ax.margins(y=0.15)
                ax.bar_label(bars, fmt="%.2f", padding=3)
            fig.savefig(root / "experiments.png", dpi=140)
            plt.close(fig)
    return rows


if __name__ == "__main__":
    import sys

    summarize(Path(sys.argv[1]))

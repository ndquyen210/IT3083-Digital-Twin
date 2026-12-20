"""Make an annotated replay from a complete one-second lab comparison."""

import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager
import imageio_ffmpeg
from analyze import read

navy = "#102942"
blue = "#087971"
red = "#c74e2c"
grey = "#526779"


def render(root):
    groups = read(root, "ket_qua_*.csv")
    base, opc = [
        next(
            v
            for v in groups.values()
            if len(v) == 120
            and any(r["Reduced"] == "1" for r in v) == flag
            and all(float(r["Time_s"]) == j for j, r in enumerate(v))
        )
        for flag in [False, True]
    ]
    fonts = {}

    def font(size, bold):
        if (size, bold) not in fonts:
            path = font_manager.findfont(
                font_manager.FontProperties(
                    family="DejaVu Sans", weight="bold" if bold else "normal"
                )
            )
            fonts[size, bold] = ImageFont.truetype(path, size)
        return fonts[size, bold]

    def frame(i):
        img = Image.new("RGB", (1280, 720), "#f2f6f9")
        draw = ImageDraw.Draw(img)

        def label(x, y, s, size=20, color=navy, bold=False, anchor="la"):
            draw.text((x, y), s, fill=color, font=font(size, bold), anchor=anchor)

        draw.rectangle((0, 0, 1280, 110), fill=navy)
        label(
            48,
            18,
            "IT3083    /    DIGITAL TWIN     •     PHÁT LẠI DỮ LIỆU MQTT",
            17,
            "#9bdfdc",
            True,
        )
        label(48, 47, "Giảm tải có giúp động cơ bớt nóng?", 32, "white", True)
        label(1220, 40, f"{i:03d} s", 36, "white", True, "ra")
        for x, rows, color, name in [
            (48, base, red, "Chỉ giám sát"),
            (652, opc, blue, "Điều khiển OPC UA"),
        ]:
            r = rows[i]
            draw.rounded_rectangle((x, 132, x + 580, 249), 16, "white")
            label(x + 22, 147, name, 21, color, True)
            label(x + 22, 179, f"{float(r['Actual_C']):.2f} °C", 36, color, True)
            label(
                x + 550,
                149,
                f"{int(float(r['Power_W']))} W   •   {r['Speed_RPM']} RPM",
                19,
                grey,
                False,
                "ra",
            )
            label(
                x + 550,
                191,
                "QUÁ NHIỆT" if r["Alarm"] == "1" else "Chưa có cảnh báo",
                20,
                red if r["Alarm"] == "1" else grey,
                True,
                "ra",
            )
        draw.rounded_rectangle((48, 267, 1232, 591), 16, "white")
        X = lambda t: 128 + t * 8.9
        Y = lambda temp: 551 - (temp - 20) * 3.65
        draw.rectangle((X(60), 286, X(90), 551), fill="#fef0d7")
        label(X(75), 289, "Sự cố làm mát", 17, "#995a0b", True, "ma")
        for n in (20, 40, 60, 80):
            draw.line((128, Y(n), X(120), Y(n)), fill="#dbe3ec")
            label(116, Y(n), f"{n}°", 16, grey, False, "rm")
        for n in range(0, 121, 15):
            label(X(n), 558, str(n) + " s", 15, grey, False, "ma")
        for rows, field, color in [
            (base, "Predicted_C", grey),
            (base, "Actual_C", red),
            (opc, "Actual_C", blue),
        ]:
            points = [
                (X(t), Y(float(row[field]))) for t, row in enumerate(rows[: i + 1])
            ]
            if i:
                draw.line(points, fill=color, width=4, joint="curve")
            x, y = points[-1]
            draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=color)
        if i < 60:
            msg = "Hai động cơ cùng chạy ở 120 W. Đường xám là nhiệt độ dự kiến."
        elif i < 69:
            msg = "Tản nhiệt giảm. Cảnh báo cần 3 mẫu liên tiếp lệch ít nhất 7 °C."
        elif i < 90:
            msg = "Khi có cảnh báo, Digital Twin yêu cầu động cơ thứ hai giảm tải qua OPC UA."
        elif i < 119:
            msg = "Làm mát đã phục hồi. Bộ điều khiển chờ động cơ nguội trước khi tăng tải."
        else:
            peaks = [max(float(r["Actual_C"]) for r in rows) for rows in (base, opc)]
            msg = f"Nhiệt độ đỉnh giảm {peaks[0]-peaks[1]:.2f} °C trong cặp thử nghiệm này."
        label(48, 612, msg, 23, navy, True)
        label(
            48,
            661,
            "Mô hình nhiệt giả lập    /    Hai phiên độc lập    /    Mỗi mẫu cách nhau 1 giây mô phỏng",
            18,
            grey,
        )
        return img.tobytes()

    writer = imageio_ffmpeg.write_frames(
        str(root / "demo.mp4"), (1280, 720), fps=4, codec="libx264", quality=8
    )
    writer.send(None)
    try:
        for i in range(120):
            data = frame(i)
            for _ in range(16 if i == 119 else 1):
                writer.send(data)
    finally:
        writer.close()


if __name__ == "__main__":
    render(Path(sys.argv[1]))

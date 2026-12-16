"""Opens the board camera and green RGB lamp. Q or Esc closes the PC preview."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import tkinter as tk

from ai_robot import Robot
from PIL import Image, ImageTk

PORT = "COM9"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=PORT)
    parser.add_argument("--model", default="auto")
    parser.add_argument("--transport", choices=("usb", "wifi"), default="usb")
    parser.add_argument("--format", choices=("auto", "jpeg", "rgb565"), default="auto")
    parser.add_argument("--byte-order", choices=("auto", "big", "little"), default="auto")
    parser.add_argument("--channel-order", choices=("rgb", "bgr"), default="rgb")
    parser.add_argument("--white-balance", metavar=("R", "G", "B"), type=float, nargs=3, default=(1, 1, 1))
    options = parser.parse_args()
    with Robot(port=options.port, timeout=10) as robot:
        info = robot.get_info()
        if not info["capabilities"].get("camera") or info["builtin_led"]["pin"] != 48:
            raise RuntimeError("本例程需要 CAM 固件及 GPIO48 板载 RGB")
        robot.camera.set(model=options.model, format=options.format, byte_order=options.byte_order,
                         channel_order=options.channel_order, white_balance=options.white_balance)
        robot.led.color("green", brightness=8)
        source = robot.camera.stream() if options.transport == "wifi" else nullcontext(robot.camera)
        with source as camera:
            preview(camera, options.transport)


def preview(camera, transport):
    window = tk.Tk()
    window.title("ESP32-S3 CAM | Q / Esc")
    canvas = tk.Label(window)
    canvas.pack()
    failures = []

    def update():
        nonlocal pending
        if not pending.done():
            window.after(10, update)
            return
        try:
            photo = pending.result()
            pending = worker.submit(camera.capture)
            frame = photo.frame
            with Image.frombytes("RGB", (frame.width, frame.height), frame.pixels) as image:
                with image.resize((640, 480)) as scaled:
                    canvas.image = ImageTk.PhotoImage(scaled)
            canvas.configure(image=canvas.image)
            model = photo.sensor_model or f"PID {photo.sensor_pid:#06x}"
            link = "Wi-Fi" if transport == "wifi" else "USB"
            window.title(
                f"ESP32-S3 CAM | {link} | {model.upper()} {photo.pixel_format.upper()} "
                f"{frame.width}x{frame.height} | Q / Esc"
            )
            window.after(10, update)
        except Exception as error:
            failures.append(error)
            window.destroy()

    window.bind("<Escape>", lambda event: window.destroy())
    window.bind("<KeyPress-q>", lambda event: window.destroy())
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="camera-preview") as worker:
        pending = worker.submit(camera.capture)
        window.after(0, update)
        try:
            window.mainloop()
        finally:
            pending.cancel()
    if failures:
        raise failures[0]


if __name__ == "__main__":
    main()

"""Share the latest ESP32 camera frame in a browser on localhost."""

import argparse
from collections import deque
from contextlib import closing
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address
import json
from pathlib import Path
from statistics import median
import struct
from threading import Condition, Event, Thread
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from zlib import compress, crc32


FPS_LIMITS = {"max": 0, **{str(rate): rate for rate in (5, 10, 15, 20, 25, 30)}}

PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>本地相机预览</title>
<style>
body{background:#10161d;color:#eaf1f7;font:16px system-ui,sans-serif;margin:0}
main{max-width:760px;margin:5vh auto;padding:0 18px}
h1{font-size:1.6rem}footer{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap;margin-top:12px}
.controls{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
figure{margin:0;background:#080c10;border:1px solid #2b3946;border-radius:10px;overflow:hidden;aspect-ratio:4/3}
img{display:block;width:100%;height:100%;object-fit:contain}img[hidden]{display:none}
button,select{background:#253c50;color:inherit;border:1px solid #71869b;border-radius:6px;padding:8px 12px;font:inherit}
</style>
<main>
<h1>本地相机预览</h1>
<figure><img alt="ESP32 实时相机画面" hidden></figure>
<footer><span role="status">正在连接相机</span><div class="controls">
<label for="fps">预览帧率</label>
<select id="fps"><!--fps-options--></select>
<button type="button">暂停</button>
</div></footer>
</main>
<script>
const picture=document.querySelector('img'), caption=document.querySelector('[role=status]'), toggle=document.querySelector('button');
const rate=document.querySelector('#fps');
const fpsPreference='camera-preview-fps';
try {
  const preferred=localStorage.getItem(fpsPreference);
  if (Array.from(rate.options).some(option=>option.value===preferred)) rate.value=preferred;
} catch(error) {}
let running=true, state=null, retry;
function report() {
  if (!running) caption.textContent='已暂停';
  else if (!state || !state.width || state.error) caption.textContent=state?.error||'正在连接相机';
  else caption.textContent=state.width+'×'+state.height+' '+state.frame_format+
    ' · 来帧 '+state.fps.toFixed(1)+' 帧/秒';
}
toggle.onclick=()=>{
  running=!running;
  toggle.textContent=running?'暂停':'继续';
  updateImage();
  report();
};
rate.onchange=()=>{
  try { localStorage.setItem(fpsPreference,rate.value); } catch(error) {}
  if (running) updateImage();
};
async function updateStatus() {
  const previous=state;
  try {
    const reply=await fetch('/api/status',{cache:'no-store'});
    state=reply.ok?await reply.json():null;
  } catch(error) { state=null; }
  if (previous?.error && state?.width && !state.error && running) updateImage();
  report();
  setTimeout(updateStatus,1000);
}
function updateImage() {
  clearTimeout(retry);
  if (document.hidden) picture.removeAttribute('src');
  else picture.src=running?'/stream?fps='+rate.value:'/frame';
}
picture.onload=()=>{picture.hidden=false;};
picture.onerror=()=>{
  if(running&&!document.hidden) retry=setTimeout(updateImage,1000);
};
document.addEventListener('visibilitychange',updateImage);
updateStatus();
updateImage();
</script></html>""".replace("<!--fps-options-->", "".join(
    f'<option value="{value}">{limit} 帧/秒</option>' if limit
    else '<option value="max">最高（跟随来帧）</option>'
    for value, limit in FPS_LIMITS.items()
)).encode("utf-8")


def rgb565_to_rgb(raw, green_gain):
    rgb = bytearray(len(raw) * 3 // 2)
    for pixel, offset in enumerate(range(0, len(raw), 2)):
        word = raw[offset] << 8 | raw[offset + 1]
        red, green, blue = word >> 11, (word >> 5) & 63, word & 31
        start = pixel * 3
        rgb[start] = (red << 3) | (red >> 2)
        rgb[start + 1] = min(255, round(((green << 2) | (green >> 4)) * green_gain))
        rgb[start + 2] = (blue << 3) | (blue >> 2)
    return rgb


def png_chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc32(kind + payload))


def encode_png(width, height, rgb):
    stride = width * 3
    rows = b"".join(b"\x00" + rgb[start:start + stride] for start in range(0, stride * height, stride))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header) + png_chunk(b"IDAT", compress(rows, 1)) + png_chunk(b"IEND", b"")


def read_rgb565(response, width, height, *, photo=False):
    if response.status != 200:
        detail = response.read(100).decode("utf-8", errors="replace")
        raise RuntimeError(f"CAM 返回 HTTP {response.status}，{detail}")
    length = width * height * 2
    size_header = "X-Camera-Bytes" if photo else "Content-Length"
    if (response.getheader("X-Camera-Width") != str(width)
            or response.getheader("X-Camera-Height") != str(height)
            or response.getheader(size_header) != str(length)
            or response.getheader("X-Camera-Stride") != str(width * 2)
            or response.getheader("X-Camera-Format") != "rgb565"
            or response.getheader("X-Camera-Byte-Order") != "big"):
        raise RuntimeError("CAM 帧头无效")
    raw = response.read(length + 1)
    if len(raw) != length or crc32(raw) != int(response.getheader("X-Camera-Crc32", "-1")):
        raise RuntimeError("CAM 帧校验失败")
    return raw


def wifi_frames(ip, gain, stop, size="160x120"):
    path = "/frame?size=320x240" if size == "320x240" else "/frame"
    width, height = map(int, size.split("x"))
    with closing(HTTPConnection(ip, timeout=6)) as camera:
        while not stop.is_set():
            requested = monotonic()
            camera.request("GET", path)
            frame = camera.getresponse()
            headers_received = monotonic()
            raw = read_rgb565(frame, width, height)
            body_received = monotonic()
            rgb = rgb565_to_rgb(raw, gain)
            yield width, height, rgb, {
                "headers": (headers_received - requested) * 1000,
                "frame_body": (body_received - headers_received) * 1000,
                "validation_and_decode": (monotonic() - body_received) * 1000,
                "frame_age_at_board": int(frame.getheader("X-Camera-Age-Ms", "0")),
            }

def save_photo(ip, size, gain, output):
    width, height = map(int, size.split("x"))
    with closing(HTTPConnection(ip, timeout=45)) as camera:
        camera.request("GET", "/photo?size=" + size)
        raw = read_rgb565(camera.getresponse(), width, height, photo=True)
    with output.open("xb") as file:
        file.write(encode_png(width, height, rgb565_to_rgb(raw, gain)))
    print(f"{width}×{height} PNG: {output.resolve()}", flush=True)


def usb_frames(port, gain, stop):
    from ai_robot import Robot

    with Robot(port=port, timeout=10) as camera:
        camera.camera.set(format="rgb565", white_balance=(1.0, gain, 1.0))
        while not stop.is_set():
            requested = monotonic()
            shot = camera.camera.capture()
            yield shot.frame.width, shot.frame.height, shot.frame.pixels, {
                "usb_capture_and_decode": (monotonic() - requested) * 1000,
            }


def wifi_jpeg_frames(camera, stop):
    with camera:
        while not stop.is_set():
            jpeg = camera.read_jpeg(timeout=0.25)
            if jpeg is not None:
                yield 320, 240, jpeg, {}


def wifi_rgb565_stream(camera, stop):
    with camera:
        while not stop.is_set():
            frame = camera.read(timeout=0.25)
            if frame is not None:
                yield frame.width, frame.height, frame.pixels, {}


def cached_frames(port, stop):
    tag = ""
    with closing(HTTPConnection("127.0.0.1", port, timeout=4)) as upstream:
        while not stop.is_set():
            started = monotonic()
            upstream.request("GET", "/frame.png", headers={"If-None-Match": tag})
            result = upstream.getresponse()
            if result.status == 304:
                result.read()
                stop.wait(0.08)
                continue
            size = int(result.getheader("Content-Length", "0"))
            if result.status != 200 or not 33 <= size <= 320 * 240 * 4:
                raise RuntimeError(f"原本地预览暂不可用（HTTP {result.status}）")
            png = result.read(size)
            if len(png) != size or png[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
                raise RuntimeError("原本地预览的 PNG 帧无效")
            width, height = struct.unpack(">II", png[16:24])
            if not 0 < width <= 320 or not 0 < height <= 240:
                raise RuntimeError("原本地预览的帧尺寸无效")
            tag = result.getheader("ETag", "")
            yield width, height, png, {"read_local_png": (monotonic() - started) * 1000}
            stop.wait(0.08)


class Preview:
    def __init__(self, source, mime="image/png"):
        self.source = source
        self.mime = mime
        self.changed = Condition()
        self.arrivals = deque(maxlen=60)
        self.timings = deque(maxlen=30)
        self.frame = b""
        self.width = self.height = self.sequence = 0
        self.error = ""

    def publish(self, width, height, rgb, timings):
        started = monotonic()
        data = encode_png(width, height, rgb)
        self.publish_encoded(width, height, data, {**timings, "png_encode": (monotonic() - started) * 1000})

    def publish_encoded(self, width, height, data, timings):
        with self.changed:
            self.width, self.height, self.frame = width, height, data
            self.sequence += 1
            self.arrivals.append(monotonic())
            self.timings.append(timings)
            self.error = ""
            self.changed.notify_all()

    def failed(self, error):
        with self.changed:
            self.error = str(error)
            self.arrivals.clear()
            self.timings.clear()
            self.changed.notify_all()

    def status(self):
        with self.changed:
            now = monotonic()
            recent = [timestamp for timestamp in self.arrivals if now - timestamp <= 5]
            rate = (len(recent) - 1) / (recent[-1] - recent[0]) if len(recent) > 1 and recent[-1] > recent[0] else 0.0
            timings = {key: round(median(sample[key] for sample in self.timings), 2)
                       for key in self.timings[-1]} if self.timings else {}
            is_png = self.mime == "image/png"
            return {"source": self.source, "width": self.width, "height": self.height,
                    "fps": round(rate, 2), "sequence": self.sequence, "frame_bytes": len(self.frame),
                    "frame_format": "PNG" if is_png else "JPEG", "png_bytes": len(self.frame) if is_png else 0,
                    "timing_samples": len(self.timings), "median_ms": timings, "error": self.error}


def capture(publish, report_error, frames, stop):
    while not stop.is_set():
        try:
            for width, height, rgb, timings in frames():
                publish(width, height, rgb, timings)
        except Exception as error:
            report_error(error)
            stop.wait(1)


class PreviewHandler(BaseHTTPRequestHandler):
    def send_headers(self, code, kind, length=None, tag=None):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; connect-src 'self'; img-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        if tag is not None:
            self.send_header("ETag", tag)
        self.end_headers()

    def respond(self, code, kind, body=b"", tag=None):
        self.send_headers(code, kind, len(body), tag)
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def stream(self, preview, fps_limit):
        self.connection.settimeout(4)
        interval = 1 / fps_limit if fps_limit else 0
        next_frame = 0
        try:
            self.send_headers(200, "multipart/x-mixed-replace; boundary=camera-frame")
            sequence = 0
            while True:
                with preview.changed:
                    ready = preview.changed.wait_for(
                        lambda: preview.sequence > sequence and not preview.error, timeout=8)
                    if not ready:
                        break
                    remaining = next_frame - monotonic()
                    if remaining > 0 and preview.changed.wait_for(lambda: bool(preview.error), timeout=remaining):
                        continue
                    data, sequence = preview.frame, preview.sequence
                now = monotonic()
                next_frame += interval
                if next_frame <= now:
                    next_frame = now + interval
                part = (f"--camera-frame\r\nContent-Type: {preview.mime}\r\n"
                        f"Content-Length: {len(data)}\r\nX-Frame-Sequence: {sequence}\r\n\r\n").encode("ascii")
                self.wfile.write(part + data + b"\r\n")
            self.wfile.write(b"--camera-frame--\r\n")
        except OSError:
            pass

    def do_GET(self):
        port = self.server.server_port
        url = urlsplit(self.path)
        path = url.path
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return self.respond(403, "text/plain", b"Forbidden")
        if path != "/" and self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            return self.respond(403, "text/plain", b"Forbidden")
        if path == "/":
            return self.respond(200, "text/html; charset=utf-8", PAGE)
        preview = self.server.preview
        if path == "/api/status":
            data = json.dumps(preview.status(), ensure_ascii=False).encode("utf-8")
            return self.respond(200, "application/json; charset=utf-8", data)
        if path == "/stream":
            rates = parse_qs(url.query, keep_blank_values=True).get("fps", ["max"])
            if len(rates) != 1 or rates[0] not in FPS_LIMITS:
                return self.respond(400, "text/plain", b"Unsupported preview FPS")
            return self.stream(preview, FPS_LIMITS[rates[0]])
        if path == "/frame" or (path == "/frame.png" and preview.mime == "image/png"):
            with preview.changed:
                data, sequence, error = preview.frame, preview.sequence, preview.error
            if error or not data:
                return self.respond(503, "text/plain", b"No frame")
            tag = f'"{sequence}"'
            if self.headers.get("If-None-Match") == tag:
                return self.respond(304, preview.mime, tag=tag)
            return self.respond(200, preview.mime, data, tag=tag)
        self.respond(404, "text/plain", b"Not found")

    def log_message(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--camera-ip", type=IPv4Address, help="CAM 板已配网的 IPv4")
    source.add_argument("--usb", metavar="COM", help="串口，例如 COM11。需要当前项目 ai_robot SDK")
    source.add_argument("--upstream-port", type=int, help="复用已经启动的本地预览端口，避免第二次访问相机")
    parser.add_argument("--port", type=int, default=8765, help="本机 HTTP 端口，默认 8765")
    parser.add_argument("--format", choices=("rgb565", "rgb565-stream", "jpeg"), default="rgb565",
                        help="Wi-Fi 预览源。两个长连接选项需要当前分布式 ai_robot SDK")
    parser.add_argument("--green-gain", type=float, help="RGB565 绿色通道增益，默认 0.94")
    parser.add_argument("--size", choices=("160x120", "320x240"),
                        help="Wi-Fi 取帧尺寸，RGB565 默认 160x120，JPEG 固定 320x240")
    parser.add_argument("--photo", choices=("320x240", "640x480", "800x600", "1024x768", "1600x1200"),
                        help="拍一张照片并退出，需要 --camera-ip 和 --output")
    parser.add_argument("--output", type=Path, help="新建 PNG 文件路径")
    args = parser.parse_args()
    gain = 0.94 if args.green_gain is None else args.green_gain
    if not 1 <= args.port <= 65535 or not 0.25 <= gain <= 4:
        parser.error("端口范围为 1～65535，绿色增益范围为 0.25～4")
    if args.upstream_port is not None and (not 1 <= args.upstream_port <= 65535 or args.upstream_port == args.port):
        parser.error("原预览端口须有效，并且与输出端口不同")
    if args.size == "320x240" and not args.camera_ip:
        parser.error("--size 320x240 需要 --camera-ip")
    jpeg = args.format == "jpeg"
    streaming = args.format != "rgb565"
    if streaming and (not args.camera_ip or args.photo):
        parser.error("长连接预览需要 --camera-ip，拍照下载仍用原有 --photo")
    if jpeg and (args.size == "160x120" or args.green_gain is not None):
        parser.error("JPEG 直通使用 320×240 原始画面，绿色增益适用于 RGB565")
    if args.photo:
        if not args.camera_ip or args.output is None:
            parser.error("--photo 需要 --camera-ip 和 --output")
        if args.output.exists():
            parser.error("输出文件已存在，请换一个名称")
        save_photo(str(args.camera_ip), args.photo, gain, args.output)
        return
    if args.output is not None:
        parser.error("--output 需要 --photo")
    stop = Event()
    if args.camera_ip:
        label = f"Wi-Fi {args.camera_ip}"
        if streaming:
            try:
                from ai_robot import BoardCameraFeed
            except ImportError:
                parser.error("长连接需要安装当前分布式 SDK")
            if not hasattr(BoardCameraFeed, "read_jpeg"):
                parser.error("长连接需要安装当前分布式 SDK")
            if jpeg:
                frames = lambda: wifi_jpeg_frames(BoardCameraFeed(args.camera_ip, format="jpeg"), stop)
            else:
                frames = lambda: wifi_rgb565_stream(BoardCameraFeed(
                    args.camera_ip, format="rgb565", rgb565_size=args.size or "160x120",
                    white_balance=(1, gain, 1),
                ), stop)
        else:
            frames = lambda: wifi_frames(str(args.camera_ip), gain, stop, args.size or "160x120")
    elif args.usb:
        label = f"USB {args.usb}"
        frames = lambda: usb_frames(args.usb, gain, stop)
    else:
        label = f"本地相机端口 {args.upstream_port}"
        frames = lambda: cached_frames(args.upstream_port, stop)
    with ThreadingHTTPServer(("127.0.0.1", args.port), PreviewHandler) as server:
        server.preview = Preview(label, "image/jpeg" if jpeg else "image/png")
        publish = server.preview.publish_encoded if jpeg or args.upstream_port else server.preview.publish
        worker = Thread(target=capture, args=(publish, server.preview.failed, frames, stop), daemon=True)
        worker.start()
        print(f"http://127.0.0.1:{args.port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            worker.join(timeout=12)


if __name__ == "__main__":
    main()

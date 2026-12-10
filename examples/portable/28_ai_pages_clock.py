"""--run会保存网络/时钟和新页面程序，自动提问并播报；旧程序备份到报告目录。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
from queue import Empty, Full, Queue
import threading
from time import monotonic, sleep
from unicodedata import east_asian_width

from ai_robot import Program, Robot, VoiceClient

PORT = "COM4"
AUDIO = dict(bclk=42, ws=41, din=21, dout=40, sd=39, mic_channel="left", volume=20)
SCREEN = dict(panel="st7735s_128x160", SCL=4, SDA=5, CS=15, DC=7,
              RES=6, BLK=16, rotation=1, invert=False, brightness=60)
QUESTIONS = (
    "请用不超过两句话解释LED为什么需要限流电阻，适合小学生。",
    "请用不超过两句话说明Wi-Fi连接和互联网连接有什么区别。",
)


def build_program():
    flow = Program()
    flow.display.set(**SCREEN)
    flow.variables.integer("elapsed", start=0, step=1, interval=1)
    for name, title in (("question", "输入问题"), ("thinking", "AI正在思考"),
                        ("answer", "AI回答播放"), ("status", "网络与时间")):
        def page(p, title=title, hidden=name == "thinking", status=name == "status"):
            p.display.fill("black")
            p.display.text(title, x=4, y=0, color="cyan")
            p.display.text("自动连接已保存Wi-Fi\n联网后自动校时\n累计运行秒数如下" if status else "准备就绪", x=4, y=20)
            if not hidden:
                p.display.value("elapsed", x=4, y=76, width=140, height=16, color="yellow")
            p.display.clock(x=4, y=96, width=140, height=32, format="datetime")
        flow.pages.define(name, page)
    flow.pages.show("status")
    return flow


def screen_text(text):
    """Keep dynamic body text within three 16-pixel rows and192 UTF8 bytes."""
    rows, row, width = [], "", 0
    for char in text.replace("\r", "").replace("\t", " "):
        pixels = 12 if east_asian_width(char) in "WFA" else 7
        if char == "\n" or width + pixels > 150:
            rows.append(row)
            row, width = "", 0
            if len(rows) == 3:
                break
            if char == "\n":
                continue
        row += char
        width += pixels
    if len(rows) < 3:
        rows.append(row)
    return "\n".join(rows) or " "


def run(options, *, robot_factory=Robot, voice_factory=VoiceClient):
    folder = Path(options.report_dir)
    folder.mkdir(parents=True, exist_ok=True)
    credentials = json.loads(Path(options.ai_config).read_text(encoding="utf-8-sig"))
    network = json.loads(Path(options.wifi_config).read_text(encoding="utf-8-sig"))
    client = voice_factory(credentials["url"], credentials["device_id"], credentials["token"], timeout=45)
    report = {"started": datetime.now().isoformat(), "samples": [], "events": [], "jobs": [],
              "questions": list(QUESTIONS), "physical_confirmation": "pending"}
    started = monotonic()
    previous_elapsed = -1
    cancel = threading.Event()
    active_worker = None

    def save():
        (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    with robot_factory(port=options.port, timeout=4) as robot:
        report["firmware"] = robot.get_info()["firmware_version"]
        report["boot_id"] = robot.get_info()["boot_id"]
        for capability in ("standalone_interactive_program", "program_clock", "network_clock"):
            if robot.get_info()["capabilities"].get(capability) is not True:
                raise ValueError(f"请先安装支持{capability}的教学固件")
        if robot.program.info()["saved"]:
            previous = robot.program.download()
            (folder / "previous_program.json").write_text(json.dumps(previous, ensure_ascii=False, indent=2), encoding="utf-8")
        flow = build_program()
        report["wifi"] = robot.wifi.provision(network["ssid"], network["password"], progress=False)
        if report["wifi"]["state"] != "connected" or not report["wifi"]["saved"]:
            raise RuntimeError("板端Wi-Fi尚未连接并保存，本次未继续AI测试")
        robot.clock.configure(enabled=True, timezone_minutes=480, server="ntp.aliyun.com")
        robot.program.save(flow, loop=False, autostart=True)
        robot.audio.set(**AUDIO)
        robot.start()
        robot.program.start(interactive=True)
        report["saved_program"] = robot.program.download()
        print("联动开始：输入页→思考页→回答页→状态页；秒数来自板端同一elapsed变量。", flush=True)

        def sample():
            nonlocal previous_elapsed
            info, clock = robot.program.info(), robot.clock.status()
            elapsed = info["variables"]["elapsed"]
            if not info["running"] or not info["interactive"] or info["error"] or elapsed < previous_elapsed:
                raise RuntimeError("Program中断或运行秒数倒退，停止联动")
            previous_elapsed = elapsed
            value = dict(wall=round(monotonic() - started, 3), page=info["page"], elapsed=elapsed,
                         clock=clock, audio=robot.audio.info())
            report["samples"].append(value)
            save()
            return value

        def show(page, text):
            robot.program.set_page_text(page, 2, screen_text(text))
            robot.program.show_page(page)
            point = sample()  # Next RPC also commits the scheduled frame.
            report["events"].append(dict(page=page, text=text, elapsed=point["elapsed"]))
            print(f"[{page} | {point['elapsed']}秒] {text}", flush=True)

        try:
            show("status", "Wi-Fi已保存\n正在等待网络校时")
            deadline = monotonic() + 35
            while not robot.clock.status()["valid"] and monotonic() < deadline:
                sample()
                sleep(1)
            report["clock_before_ai"] = robot.clock.status()
            for question_number, question in enumerate(QUESTIONS, 1):
                # Simulate keyboard input while the real board counter keeps running.
                for stop in range(6, len(question) + 6, 6):
                    show("question", question[:stop])
                    sleep(0.3)
                show("thinking", "正在提交问题\n计时仍在后台继续")
                before_hidden = sample()["elapsed"]
                events = Queue(maxsize=2)
                job = {"question": question, "segments": []}
                report["jobs"].append(job)

                def publish(event):
                    while not cancel.is_set():
                        try:
                            events.put(event, timeout=0.1)
                            return
                        except Full:
                            continue

                def worker():
                    try:
                        if cancel.is_set():
                            return
                        job_id = client.submit_text(question)  # Exactly one POST per question.
                        job["job_id"] = job_id  # Retain a late POST result even during cleanup.
                        if cancel.is_set():
                            return
                        publish(("job", job_id, None))
                        def segment(index, text, clip):
                            acknowledged = threading.Event()
                            publish(("segment", (index, text, clip), acknowledged))
                            while not acknowledged.wait(0.1):
                                if cancel.is_set():
                                    raise RuntimeError("已停止本地播报")
                        reply = client.wait_job(job_id, audio=False, on_segment=segment, cancel_event=cancel)
                        publish(("done", reply, None))
                    except Exception as failure:
                        publish(("error", failure, None))

                thread = threading.Thread(target=worker, name="ai-pages-worker")
                active_worker = thread
                thread.start()
                while True:
                    try:
                        kind, payload, acknowledged = events.get(timeout=0.4)
                    except Empty:
                        sample()
                        continue
                    if kind == "job":
                        job["job_id"] = payload
                        show("thinking", "AI已接收\n正在生成文字和语音")
                    elif kind == "segment":
                        index, text, clip = payload
                        # Even a cached AI response must leave the variable
                        # hidden long enough to observe one real board tick.
                        hidden = sample()["elapsed"]
                        hidden_deadline = monotonic() + 2.5
                        while hidden <= before_hidden and monotonic() < hidden_deadline:
                            sleep(0.1)
                            hidden = sample()["elapsed"]
                        if hidden <= before_hidden:
                            raise RuntimeError("思考页隐藏期间，板端运行秒数没有继续增长")
                        if "hidden_counter_progressed" not in job:
                            job["hidden_counter_progressed"] = True
                            job["hidden_from"], job["hidden_to"] = before_hidden, hidden
                        clip.to_wav(folder / f"reply_{question_number}_{index}.wav")
                        show("answer", text)
                        before_play = sample()["elapsed"]
                        result = robot.audio.play(clip)
                        after_play = sample()["elapsed"]
                        job["segments"].append(dict(index=index, text=text, pcm_bytes=len(clip.pcm),
                            duration=clip.duration_seconds, before=before_play, after=after_play,
                            written_bytes=result["bytes"]))
                        acknowledged.set()
                    elif kind == "error":
                        raise payload
                    elif kind == "done":
                        job["answer"] = payload.answer_text
                        job["hidden_to_return_seconds"] = sample()["elapsed"] - before_hidden
                        break
                    save()
                thread.join()
                active_worker = None
                show("status", "Wi-Fi已连接并保存\nAI回答完成\n数字为累计运行秒数")
                for _ in range(3):
                    sleep(1)
                    sample()
            report["program_unchanged_during_run"] = robot.program.download() == report["saved_program"]
            report["clock_final"] = robot.clock.status()
            report["wifi_final"] = robot.wifi.status()
            report["same_boot"] = robot.get_info()["boot_id"] == report["boot_id"]
            report["counter_progressed"] = previous_elapsed > report["samples"][0]["elapsed"]
            report["passed"] = (report["program_unchanged_during_run"] and report["clock_final"]["valid"]
                                and report["same_boot"] and report["counter_progressed"]
                                and all(job["segments"] and job.get("hidden_counter_progressed") for job in report["jobs"]))
            save()
            print("联动结束，页面程序/Wi-Fi/时钟配置已保存。复位后显示状态页，联网自动校时。", flush=True)
        finally:
            cancel.set()
            if active_worker is not None:
                try:
                    robot.program.stop()
                except Exception:
                    pass
                # An in-flight POST cannot be recalled. Wait for its outcome
                # before returning, so a later run cannot overlap this worker.
                active_worker.join()
            save()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--port", default=PORT)
    parser.add_argument("--ai-config")
    parser.add_argument("--wifi-config", help="本机JSON，含ssid/password；不会写入报告")
    parser.add_argument("--report-dir", default="output/ai_pages_clock")
    options = parser.parse_args()
    if not options.run:
        print(json.dumps(build_program().to_dict(), ensure_ascii=False, indent=2))
        return
    if not options.ai_config or not options.wifi_config:
        parser.error("--run需要--ai-config和--wifi-config")
    run(options)


if __name__ == "__main__":
    main()

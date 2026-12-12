"""本地 USB 音频手测；填实际接线后加 --run，录音/播放会实际使用麦克风或功放。"""
import argparse

from ai_robot import AudioClip, Robot

PORT = "COM4"  # 音频接在从机上，但音频流目前需它自己的 USB，不能经过无线节点。
TEST = "record"  # record / tone / echo / file
BCLK = None     # 麦克风 SCK 和功放 BCLK；按实际接线填写。
WS = None       # 麦克风 WS 和功放 LRC。
DIN = None      # 麦克风 SD 数据输出接 ESP32 的引脚；仅播放可填 -1。
DOUT = None     # 功放 DIN 数据输入接 ESP32 的引脚；仅录音可填 -1。
SD = None       # 功放 SD/EN 引脚；没有软件关断线须明确填 -1，不是麦克风的数据 SD。
MIC_CHANNEL = "left"  # INMP441 的 L/R 接法决定 left / right。
SAVE_WAV = None       # 例如 "audio_test.wav"；默认不保存录音。
PLAY_WAV = None       # TEST="file" 时填写16kHz/单声道/16bit PCM WAV路径。


def validate(test):
    if test not in ("record", "tone", "echo", "file"):
        raise ValueError("TEST 请选择 record/tone/echo/file")
    values = {"bclk": BCLK, "ws": WS, "din": DIN, "dout": DOUT, "sd": SD}
    if any(type(v) is not int for v in values.values()):
        raise ValueError("请先填写文件顶部 BCLK/WS/DIN/DOUT/SD；不用的数据线或关断线明确填 -1")
    if any(not 0 <= v <= 48 for v in (BCLK, WS)) or any(not -1 <= v <= 48 for v in (DIN, DOUT, SD)):
        raise ValueError("时钟引脚为0～48，数据/关断引脚为-1或0～48")
    pins = [v for v in values.values() if v >= 0]
    if len(pins) != len(set(pins)):
        raise ValueError("音频信号引脚不能互相重复；与已有屏幕等外设的占用由固件检查")
    if test in ("record", "echo") and DIN < 0:
        raise ValueError("录音需要 DIN 麦克风数据引脚")
    if test in ("tone", "echo", "file") and DOUT < 0:
        raise ValueError("播放需要 DOUT 功放数据引脚")
    if DOUT < 0 and SD >= 0:
        raise ValueError("未启用功放时，SD 关断引脚也需填 -1")
    if MIC_CHANNEL not in ("left", "right"):
        raise ValueError("MIC_CHANNEL 请选择 left/right")
    if test == "file" and not PLAY_WAV:
        raise ValueError("请先填写 PLAY_WAV")
    return values


def main(port=PORT, test=TEST, run=False):
    if not run:
        print("未连接设备。填写本文件顶部的实际引脚后，加 --run 开始测试。")
        print("可选 --test record/tone/echo/file；功放需匹配供电、扬声器并共地。")
        return
    values = validate(test)  # 接线未填写时，在打开串口前停止。
    clip = AudioClip.from_wav(PLAY_WAV) if test == "file" else None
    with Robot(port=port, timeout=4) as robot:
        if robot.get_status()["maintenance"]:
            raise RuntimeError("设备处于维护模式，请先明确退出维护再运行音频手测")
        try:
            robot.audio.set(**values, mic_channel=MIC_CHANNEL, volume=20)
            robot.start()
            if test in ("record", "echo"):
                print("开始录音2秒，请对着麦克风说话。", flush=True)
                clip = robot.audio.record(seconds=2)
                print("音频元数据：", clip.to_wire(), "电平：", clip.levels)
                if SAVE_WAV:
                    clip.to_wav(SAVE_WAV)
                    print("已保存：", SAVE_WAV)
            if test == "tone":
                clip = AudioClip.tone(frequency=440, seconds=1, volume=0.1)
            if test in ("tone", "echo", "file"):
                print("开始播放，音量20%。", flush=True)
                print("播放回执：", robot.audio.play(clip))
        finally:
            try:
                robot.audio.release()
            finally:
                # 只退出维护；start() 会按先前的set请求再次初始化音频。
                robot.maintenance.exit()
    print("音频会话已关闭；电平和回执需结合实际录音/听感确认。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=PORT)
    parser.add_argument("--test", choices=("record", "tone", "echo", "file"), default=TEST)
    parser.add_argument("--run", action="store_true", help="填写实际引脚后开始测试")
    args = parser.parse_args()
    main(args.port, args.test, args.run)

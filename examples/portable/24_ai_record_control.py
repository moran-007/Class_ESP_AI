"""运行后实际采集麦克风：第一轮取消，第二轮上传网关并显示文字，无需功放。"""
from getpass import GetPassWarning, getpass
import os
import warnings

from ai_robot import Robot, RobotError

PORT = "AUTO"
SERVER = os.getenv("AI_MAKER_VOICE_URL", "https://voice.bsnlch.xyz")
DEVICE_ID = os.getenv("AI_MAKER_DEVICE_ID", "")
AUDIO_PINS = {"bclk": 42, "ws": 41, "din": 21, "dout": -1, "sd": -1}
# INMP441：SCK接bclk，WS接ws，SD接din；L/R接GND，模块供电并共地。
MAX_SECONDS = 20
CANCEL_AFTER_SECONDS = 1
RECORD_SECONDS = 3


def main():
    device_id = DEVICE_ID or input("服务器注册的设备 ID：").strip()
    token = os.getenv("AI_MAKER_DEVICE_TOKEN")
    if not token:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            token = getpass("设备 Token：")

    with Robot(port=PORT) as robot:
        robot.ai.set(SERVER, device_id, token)
        robot.audio.set(**AUDIO_PINS)
        robot.start()

        print("第一次采集会自动取消，不上传。", flush=True)
        robot.ai.start_recording(max_seconds=MAX_SECONDS, play=False)
        robot.wait(CANCEL_AFTER_SECONDS)
        print("已取消并丢弃录音：", robot.ai.cancel_recording(), flush=True)

        print(f"请说话，第二次录音 {RECORD_SECONDS} 秒后上传…", flush=True)
        robot.ai.start_recording(max_seconds=MAX_SECONDS, play=False)
        robot.wait(RECORD_SECONDS)
        reply = robot.ai.finish_recording(play=False, progress=False, on_text=print)
        if reply is not None:
            print("任务号：", reply.job_id)
            print("识别：", reply.recognized_text)
            print("完整回答：", reply.answer_text)


if __name__ == "__main__":
    try:
        main()
    except GetPassWarning:
        raise SystemExit("请在能隐藏输入的系统终端运行。") from None
    except KeyboardInterrupt:
        raise SystemExit("已停止本地录音/等待并关闭连接；已提交任务可能继续运行。") from None
    except (RobotError, ValueError, OSError) as failure:
        raise SystemExit(str(failure)) from None

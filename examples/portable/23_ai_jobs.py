"""提交一次文字任务，超时后按原任务号和最后处理段号继续等待。"""
from getpass import GetPassWarning, getpass
import os
import warnings

from ai_robot import RobotError, VoiceClient, VoiceError

SERVER = os.getenv("AI_MAKER_VOICE_URL", "https://voice.bsnlch.xyz")
DEVICE_ID = os.getenv("AI_MAKER_DEVICE_ID", "")
QUESTION = "用小学生能理解的话解释舵机怎样转动。"
TIMEOUT = 90
JOB_ID = os.getenv("AI_MAKER_JOB_ID", "")  # 填已有任务号时不再提交问题。
AFTER_SEGMENT = -1  # 恢复已有任务时，填最后已处理的段号；-1 从首段开始。


def main():
    device_id = DEVICE_ID or input("服务器注册的设备 ID：").strip()
    token = os.getenv("AI_MAKER_DEVICE_TOKEN")
    if not token:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            token = getpass("设备 Token：")
    voice = VoiceClient(SERVER, device_id, token, timeout=TIMEOUT)
    job_id = JOB_ID.strip() or voice.submit_text(QUESTION)
    print("任务号：", job_id, flush=True)
    last_segment = AFTER_SEGMENT if JOB_ID.strip() else -1

    def show_text(text):
        nonlocal last_segment
        print(text, flush=True)
        last_segment += 1

    while True:
        try:
            state = voice.get_job(job_id)  # 只查询一次，不重新提交。
            print("任务状态：", state["status"], "已就绪段数：", state["segment_count"], flush=True)
            reply = voice.wait_job(job_id, progress=True, on_text=show_text,
                                   after_segment=last_segment)
            print("完整回答：", reply.answer_text)
            return
        except VoiceError as failure:
            if failure.code != "timeout":
                raise
            print("本地等待超时，服务器任务可能仍在运行。", flush=True)
            print("任务号：", job_id, "最后处理段号：", last_segment, flush=True)
            if input("按 Enter 继续读取原任务，输入 q 退出：").strip().lower() == "q":
                return


if __name__ == "__main__":
    try:
        main()
    except GetPassWarning:
        raise SystemExit("请在能隐藏输入的系统终端运行。") from None
    except KeyboardInterrupt:
        raise SystemExit("已停止本地等待；保留任务号和最后处理段号可在稍后继续读取。") from None
    except (RobotError, ValueError, OSError) as failure:
        raise SystemExit(str(failure)) from None

"""会改变从机屏幕：主机 USB 输入文字，无线显示；退出释放屏幕，默认页依原设置。"""
import argparse
import math

from ai_robot import Robot, UnsupportedCapability

MASTER_PORT = "COM5"             # COM4 是从机，无需同时打开它的控制会话。
PORTRAIT_ROTATION = 0             # 按本屏安装方向选择：0/2 为竖屏，可自行改。
LANDSCAPE_ROTATION = 3            # 本屏横屏用 3；1/3 为横屏，可自行改。
MESSAGE = "1234\n9999"           # 初次显示；也可改成中文，\n 表示换行。
X, Y = 4, 12
TEXT_COLOR = "cyan"
BACKGROUND = "black"


def message_text(value):
    """输入框和 --text 中的字面量 \\n 也转换成换行；不解码其他转义。"""
    text = value.replace("\\n", "\n")
    if not 1 <= len(text.encode("utf-8")) <= 192 or any(
        (ord(c) < 32 and c != "\n") or 127 <= ord(c) <= 159 for c in text
    ):
        raise ValueError("文字须为 1～192 个 UTF-8 字节，只允许换行控制字符")
    return text


def show_text(slave, message):
    text = message_text(message)  # 先检查输入，再擦掉上一条文字。
    slave.display.clear(BACKGROUND)
    receipt = slave.display.text(text, x=X, y=Y, color=TEXT_COLOR)
    print("已发送文字：\n" + text, flush=True)
    print("从机回执：", receipt, flush=True)
    return receipt


def rotate_screen(slave, value, message):
    receipt = slave.display.rotation(value)
    print("方向：", receipt["rotation"], "画布：", receipt["width"], "×", receipt["height"],
          "（旋转已清屏，重新绘制上一条文字）", flush=True)
    show_text(slave, message)


def main(port=MASTER_PORT, text=MESSAGE, hold=None, rotation=None):
    text = message_text(text)
    if hold is not None and (not math.isfinite(hold) or hold < 0):
        raise ValueError("--hold 必须是大于等于 0 的有限秒数")
    if rotation is not None and (type(rotation) is not int or not 0 <= rotation <= 3):
        raise ValueError("rotation 必须为 0～3 的整数")
    with Robot(port=port, timeout=4) as master:
        state = master.wireless.status()
        if state["role"] not in ("master", "slave") or not state["configured"] or not state["ready"]:
            raise RuntimeError("无线未就绪；先保存配对并用 42_unified_wireless_roles.py 设置角色")
        if master.get_status()["maintenance"]:
            raise RuntimeError("主机处于维护模式，请先通过本机 USB 显式退出维护")
        print("主机：", port, "角色：", state["role"], "承载：", state["mode"],
              "对端：", state["peer"], flush=True)
        # 复用已保存的 MAC/IP 和配对码，不重新配网、配对或修改角色。
        with master.从机() as slave:
            status = slave.get_status()
            if status["maintenance"] or not status.get("display", {}).get("configured"):
                raise RuntimeError("请先通过从机本地 USB 退出维护并保存正确的屏幕接线")
            print("从机屏幕：", status["display"]["panel"],
                  status["display"]["width"], "×", status["display"]["height"], flush=True)
            slave.display.begin()
            if rotation is None:
                show_text(slave, text)
            else:
                rotate_screen(slave, rotation, text)
            print(r"继续输入新文字，\n 换行；/q 退出。保持本程序运行即可观察屏幕。", flush=True)
            print(f"/p 竖屏{PORTRAIT_ROTATION}，/l 横屏{LANDSCAPE_ROTATION}，/r0～/r3 方向，/r 查询；切换会清屏并重绘上一条文字。", flush=True)
            print("回执表示指令被接受，实际文字请观察从机屏幕。", flush=True)
            if hold is not None:
                master.wait(hold)
            else:
                while True:
                    value = input("发送文字> ")
                    if value.strip().lower() in ("/q", "/quit"):
                        break
                    if not value:
                        continue
                    try:
                        command = value.strip().lower()
                        rotations = {"/p": PORTRAIT_ROTATION, "/l": LANDSCAPE_ROTATION,
                                     "/r0": 0, "/r1": 1, "/r2": 2, "/r3": 3}
                        if command in rotations:
                            rotate_screen(slave, rotations[command], text)
                        elif command == "/r":
                            screen = slave.get_status()["display"]
                            print("当前方向：", screen.get("rotation", "旧固件未提供"),
                                  "画布：", screen["width"], "×", screen["height"], flush=True)
                        else:
                            new_text = message_text(value)
                            show_text(slave, new_text)
                            text = new_text
                    except (ValueError, UnsupportedCapability) as error:
                        print(error, flush=True)
    print("控制会话已关闭并释放屏幕；默认页是否恢复由原设置决定，本次文字没有固化。", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=MASTER_PORT, help="主机 USB 端口，默认 COM5")
    parser.add_argument("--text", default=MESSAGE, help=r"初次显示文字，支持 \n 换行")
    parser.add_argument("--hold", type=float, default=None,
                        help="显示指定秒数后退出；省略时持续交互")
    parser.add_argument("--rotation", type=int, choices=range(4), default=None,
                        help="初始方向：0/2 竖屏，1/3 横屏；省略时保留配置方向")
    options = parser.parse_args()
    try:
        main(options.port, options.text, options.hold, options.rotation)
    except (KeyboardInterrupt, EOFError):
        print("\n已结束交互并关闭会话；默认页是否恢复由原设置决定。")

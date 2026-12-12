"""默认亮青色灯2秒；显式加 --wifi 才输入并保存Wi-Fi，不写入源码。"""
import argparse
from getpass import GetPassWarning, getpass
import warnings

from ai_robot import Robot, RobotError

PORT = "COM5"


def main(port=PORT, configure_wifi=False):
    # 先收集可选信息，再打开控制会话；默认不询问或更改网络。
    if configure_wifi:
        ssid = input("Wi-Fi名称：").strip()
        if not ssid:
            raise ValueError("Wi-Fi名称不能为空")
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Wi-Fi密码（输入不显示）：")
    with Robot(port=port) as robot:
        if configure_wifi:
            status = robot.setwifi(ssid, password)
            print("配网：", status["provisioning"], "IP：", status["ip"] or "未取得")
        robot.led.set(red=0, green=8, blue=8)  # 青色用RGB通道值，不作为颜色名。
        robot.wait(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=PORT, help="USB端口，默认COM5")
    parser.add_argument("--wifi", action="store_true", help="显式输入并保存Wi-Fi配置")
    options = parser.parse_args()
    try:
        main(options.port, options.wifi)
    except GetPassWarning:
        raise SystemExit("请在能隐藏密码输入的系统终端运行 --wifi。") from None
    except KeyboardInterrupt:
        raise SystemExit("已停止并关闭控制会话。") from None
    except (RobotError, ValueError, OSError) as failure:
        raise SystemExit(str(failure)) from None

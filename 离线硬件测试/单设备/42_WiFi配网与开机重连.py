"""给开发板保存 2.4 GHz 局域网配置。通过 USB 输入密码，取得 IPv4 且
保存成功后固化重连检查。重新上电后由板端自行联网，超时亮红灯。
"""

from getpass import GetPassWarning, getpass
from warnings import catch_warnings, simplefilter

from ai_robot import Program, Robot

PORT = "COM5"
SSID = ""  # 可填自己的测试网络名称，也可运行时输入。
LINK_TIMEOUT = 25
RESULT_SECONDS = 6

ssid = SSID or input("2.4 GHz Wi-Fi 名称：")
with catch_warnings():
    # 终端无法隐藏输入时终止，避免密码出现在终端。
    simplefilter("error", GetPassWarning)
    password = getpass("Wi-Fi 密码（开放网络留空）：")
flow = Program()
flow.test.network("wifi", timeout=LINK_TIMEOUT)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    status = robot.wifi.provision(ssid, password)
    if (status["provisioning"] != "saved" or status["state"] != "connected"
            or status["ssid"] != ssid or not status["ip"]):
        raise RuntimeError("配网未成功保存，本次没有写入 Program。")
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

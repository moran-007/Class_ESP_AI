"""开发板已配网，且同一局域网有可用的 NTP 服务。通过 USB 写入服务器和时区
并读回核对。重启后板端收到有效 SNTP 时间亮绿灯，超时亮红灯。
"""

from ai_robot import Program, Robot

PORT = "COM5"
NTP_SERVER = ""  # 填本地 NTP 的 IPv4 或主机名，也可运行时输入。
TIMEZONE_MINUTES = 480
SYNC_TIMEOUT = 30
RESULT_SECONDS = 8

server = NTP_SERVER or input("局域网 NTP 服务器地址：").strip()
if not server:
    raise SystemExit("请填写本地 NTP 服务器。")

flow = Program()
flow.test.network("clock", timeout=SYNC_TIMEOUT)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上已有的网络时钟设置。
    robot.clock.configure(enabled=True, timezone_minutes=TIMEZONE_MINUTES, server=server)
    config = robot.clock.status()
    if not config["saved"] or not config["enabled"] or config["server"] != server:
        raise RuntimeError("校时服务器读回异常。")
    if config["timezone_minutes"] != TIMEZONE_MINUTES:
        raise RuntimeError("时区读回不一致。")
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

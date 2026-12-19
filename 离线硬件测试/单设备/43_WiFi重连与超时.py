"""使用板上已经保存的 Wi-Fi。在测试热点打开时上电，拿到 IPv4 后亮绿灯。
关闭该测试热点再上电，超过等待时间应亮红灯。测试后可重新打开热点。
"""

from ai_robot import Program, Robot

PORT = "COM5"
LINK_TIMEOUT = 15
RESULT_SECONDS = 8

flow = Program()
flow.led.color("blue", brightness=8)
flow.test.network("wifi", timeout=LINK_TIMEOUT)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    status = robot.wifi.status()
    if not status["saved"]:
        raise SystemExit("本板没有已保存的 Wi-Fi，请先完成配网。")
    print("本次检查已保存的 Wi-Fi，当前状态", status["state"])
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

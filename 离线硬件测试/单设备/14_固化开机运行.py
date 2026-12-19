"""只用一块开发板验证定时启动与读回。

保存时比对板上读回的流程。断开电脑，重新用 USB 电源供电后，板载灯亮两次并停止。
"""

from ai_robot import Program, Robot

PORT = "COM5"
COLOR, BRIGHTNESS = "green", 8
BLINKS = 2
ON_SECONDS, OFF_SECONDS = 0.4, 0.4
AUTOSTART = True

flow = Program()
for _ in range(BLINKS):
    flow.led.color(COLOR, brightness=BRIGHTNESS)
    flow.wait(ON_SECONDS)
    flow.led.off()
    flow.wait(OFF_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    robot.program.save(flow, loop=False, autostart=AUTOSTART)
    saved = robot.program.download()
    if saved["program"] != flow.to_dict() or saved["enabled"] != AUTOSTART or saved["loop"]:
        raise RuntimeError("板端读回的程序或启动策略与写入不一致")
    print("固化读回一致。重新上电观察板载灯。")

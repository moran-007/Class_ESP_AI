"""只接开发板。先保存黄色灯测试流程并保持开机关闭，通过 USB 实际试跑、
停止后再启用自启。重新上电时，板端应独立重跑同一个亮灯流程。
"""

from ai_robot import Program, Robot

PORT = "COM5"
COLOR = "yellow"
BRIGHTNESS = 8
ON_SECONDS = 4
TRIAL_SECONDS = 2

flow = Program()
flow.led.color(COLOR, brightness=BRIGHTNESS)
flow.wait(ON_SECONDS)
flow.led.off()

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program。
    robot.program.save(flow, autostart=False)
    if robot.program.info()["enabled"]:
        raise RuntimeError("试跑前，开机自启应处于关闭状态。")
    robot.program.start()
    robot.wait(TRIAL_SECONDS)
    robot.program.stop()
    robot.program.enable()
    if not robot.program.info()["enabled"]:
        raise RuntimeError("开机自启没有启用。")
    print("试跑完成并已启用开机自启，重新上电观察。")

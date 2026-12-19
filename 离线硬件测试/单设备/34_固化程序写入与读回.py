"""将双色灯序列写入板端 Program，再下载核对指令和开机设置。
仅接开发板即可。重新上电时先亮蓝灯、再亮绿灯，最后熄灭。
"""

from ai_robot import Program, Robot

PORT = "COM5"
FIRST_COLOR, SECOND_COLOR = "blue", "green"
FIRST_SECONDS, SECOND_SECONDS = 1, 3
BRIGHTNESS = 8

flow = Program()
flow.led.color(FIRST_COLOR, brightness=BRIGHTNESS)
flow.wait(FIRST_SECONDS)
flow.led.color(SECOND_COLOR, brightness=BRIGHTNESS)
flow.wait(SECOND_SECONDS)
flow.led.off()

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    robot.program.save(flow, autostart=True)
    saved = robot.program.download()
    if saved["program"] != flow.to_dict() or not saved["enabled"] or saved["loop"]:
        raise RuntimeError("刚写入的 Program 或启动策略与读回内容不一致。")
    print("Program 指令和开机策略读回一致。")

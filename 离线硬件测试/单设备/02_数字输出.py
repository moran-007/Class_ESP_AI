"""数字回读。GPIO12 经 1 kΩ 电阻接 GPIO2，两个脚只接这根回路线。

重启后依次输出低、高电平。输入两次都读对时板载 RGB 亮绿灯，否则亮红灯。
"""

from ai_robot import Program, Robot

PORT = "COM5"
OUTPUT_PIN, READ_PIN = 12, 2
READ_MODE = "input_pulldown"
LEVELS = (0, 1)
SETTLE_SECONDS = 0.05
PASS_COLOR, FAIL_COLOR = "green", "red"
BRIGHTNESS = 8
HOLD_SECONDS = 0.7
AUTOSTART = True

flow = Program()
flow.digital.set(OUTPUT_PIN, "output")
flow.digital.set(READ_PIN, READ_MODE)
flow.variables.integer("matched")
flow.variables.set("matched", 0)
for level in LEVELS:
    flow.digital.write(OUTPUT_PIN, level)
    flow.wait(SETTLE_SECONDS)
    flow.when_digital(READ_PIN, level, then=Program().variables.add("matched", 1))

flow.digital.write(OUTPUT_PIN, 0)
flow.when_variable(
    "matched", "==", len(LEVELS),
    then=Program().led.color(PASS_COLOR, brightness=BRIGHTNESS),
    otherwise=Program().led.color(FAIL_COLOR, brightness=BRIGHTNESS),
)
flow.wait(HOLD_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))

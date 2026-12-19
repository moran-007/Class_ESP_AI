"""先读设备信息和测试脚，再固化上拉输入测试。

默认测试 GPIO2。重启后引脚悬空时板载 RGB 亮绿灯，用导线把测试脚接到 GND 时亮红灯。
"""

from ai_robot import Program, Robot

PORT = "COM5"
PIN = 2
INPUT_MODE = "input_pullup"
EXPECTED_IDLE = 1
IDLE_COLOR, ACTIVE_COLOR = "green", "red"
BRIGHTNESS = 8
POLL_SECONDS = 0.15
AUTOSTART = True

flow = Program()
flow.digital.set(PIN, INPUT_MODE)
flow.when_digital(
    PIN, EXPECTED_IDLE,
    then=Program().led.color(IDLE_COLOR, brightness=BRIGHTNESS),
    otherwise=Program().led.color(ACTIVE_COLOR, brightness=BRIGHTNESS),
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    info = robot.get_info()
    print(info["firmware_family"], info["firmware_version"], info["board_profile"])
    for pin in robot.list_pins():
        if pin["pin"] == PIN:
            print("测试脚", pin)
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))

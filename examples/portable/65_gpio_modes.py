"""只运行选定模式，输出模式会驱动 GPIO。修改 MODE 前断电并按对应注释接线。"""
from ai_robot import Robot

PORT = "AUTO"
PIN = 4
MODE = "pullup"

with Robot(port=PORT) as robot:
    robot.start()
    if MODE == "pullup":
        # 按钮接在 PIN 与 GND 之间，按下是 0。
        robot.digital.set(PIN, pull="up")
    elif MODE == "pulldown":
        # 按钮接在 PIN 与 3.3V 之间，按下是 1。
        robot.digital.set(PIN, pull="down")
    elif MODE == "output":
        # PIN 经限流电阻和 LED 接 GND，初始输出 0。
        robot.digital.set(PIN, "output", initial=0)
        robot.digital.write(PIN, 1)
    elif MODE == "open_drain":
        # PIN 经 4.7 kΩ 电阻上拉到 3.3V，测试点用万用表观察。
        robot.digital.set(PIN, "output_open_drain")
        robot.wait(1)
        robot.digital.write(PIN, 0)
    else:
        raise ValueError(f"未知模式 {MODE!r}")

    for _ in range(5):
        print("GPIO 指令或输入值", robot.digital.read(PIN))
        robot.wait(0.2)
    robot.digital.release(PIN)

"""测距会触发传感器。US-100 用 3.3V 并拔掉跳帽，5V 模块的 ECHO 须先降压。"""
from ai_robot import Robot

PORT = "AUTO"
TRIGGER_PIN = 4
ECHO_PIN = 47  # N16R8 示例，确认该脚可用且为 3.3V 逻辑。
# 模块与开发板共地，模块的 TRIG 端加 10 kΩ 到 GND 保持空闲低电平。

with Robot(port=PORT) as robot:
    robot.start()
    for _ in range(10):
        distance = robot.ultrasonic.measure_cm(TRIGGER_PIN, ECHO_PIN)
        if distance is None:
            print("未收到完整回波")
        else:
            print(f"距离约 {distance:.1f} cm")
        robot.wait(0.1)

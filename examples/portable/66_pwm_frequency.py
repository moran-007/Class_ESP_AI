"""输出 PWM。断电后将外接 LED 串限流电阻接至所选 GPIO 和 GND。"""
from ai_robot import Robot

PORT = "AUTO"
PWM_PIN = 4  # 核对实际引出和当前占用。
PWM_HZ = 25_000

with Robot(port=PORT) as robot:
    robot.start()
    timing = robot.pwm.set(PWM_PIN, frequency=PWM_HZ)
    print("板端频率 Hz", timing["frequency_hz"], "分辨率 bit", timing["resolution_bits"])
    try:
        robot.pwm.write(PWM_PIN, 30.5)
        robot.wait(1)
        robot.pwm.set_pulse_us(PWM_PIN, 8)
        robot.wait(1)
    finally:
        robot.gpio.release(PWM_PIN)

"""默认只显示用法。--read 读手转编码器，--motor 会短时驱动低压实验电机。"""
import argparse
from time import monotonic

from ai_robot import Robot

PORT = "AUTO"
PHASE_A, PHASE_B = 6, 7
PWM_PIN, DIRECTION_PIN = 4, 5
COUNTS_PER_REV = 48  # 填写输出轴一圈的四倍频计数，核对减速比。
TARGET_RPM = 60
MAX_DUTY = 25
INTERVAL = 0.2


def drive(robot):
    # 对应 PWM 高有效、独立方向脚的 3.3V 逻辑驱动。PWM 信号须外接下拉。
    robot.digital.set(DIRECTION_PIN, "output", initial=1)
    robot.pwm.set(PWM_PIN)
    previous_count = robot.encoder.read()
    previous_time = monotonic()
    stalled = 0
    try:
        robot.pwm.write(PWM_PIN, 12)
        for _ in range(12):
            robot.wait(INTERVAL)
            count = robot.encoder.read()
            now = monotonic()
            delta = count - previous_count
            elapsed = now - previous_time
            previous_count, previous_time = count, now
            stalled = stalled + 1 if delta == 0 else 0
            if delta < 0 or stalled >= 3 or elapsed > 0.6:
                raise RuntimeError("反馈为反向、停转或采样超时，停止驱动")
            rpm = 60 * delta / (COUNTS_PER_REV * elapsed)
            duty = min(MAX_DUTY, max(0, round(12 + 0.2 * (TARGET_RPM - rpm))))
            robot.pwm.write(PWM_PIN, duty)
            print(f"速度 {rpm:.1f} rpm，占空比指令 {duty}%")
    finally:
        robot.pwm.write(PWM_PIN, 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--read", action="store_true")
    actions.add_argument("--motor", action="store_true")
    parser.add_argument("--port", default=PORT)
    args = parser.parse_args()
    if not (args.read or args.motor):
        parser.print_help()
        return

    with Robot(port=args.port) as robot:
        robot.start()
        robot.encoder.set(PHASE_A, PHASE_B)
        if args.motor:
            drive(robot)
        else:
            for _ in range(20):
                print(robot.encoder.read())
                robot.wait(INTERVAL)


if __name__ == "__main__":
    main()

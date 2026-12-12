"""默认只打印说明；--run 会实际测试所选引脚，先接好对应外设并填写参数。"""
import argparse
from contextlib import nullcontext

from ai_robot import Robot

PORT = "COM5"
USE_WIRELESS = False          # True：通过本机控制已配对从机，复用板上配对。
TEST = "digital_output"       # digital_output / input / adc / pwm / servo
DIGITAL_OUTPUT_PIN = None     # 接外部LED及限流电阻；不自动选择空闲引脚。
INPUT_PIN = None              # 按钮另一端接GND；测试使用input_pullup。
ADC_PIN = None                # 模拟输入不能超出板端允许电压；无线仅支持ADC1。
PWM_PIN = None                # 外部LED及限流电阻；PWM不是DAC模拟电压。
SERVO_NAME = None             # 仅本地：已通过本地USB保存的舵机映射名字。
# 舵机需独立匹配供电并共地，先卸下连杆；本例只发90°，不创建/修改映射。

TESTS = ("digital_output", "input", "adc", "pwm", "servo")


def main(port=PORT, test=TEST, wireless=USE_WIRELESS, run=False):
    if not run:
        print("未打开串口。先修改顶部对应引脚或SERVO_NAME，接线后加 --run。")
        print("--test 可选：", ", ".join(TESTS), "；--wireless 使用已配对从机。")
        print("不保存接线、不清数据；被保留/占用的引脚会明确报错，不自动换脚。")
        return
    if test not in TESTS:
        raise ValueError("未知TEST，请从TESTS中选择")
    pins = {"digital_output": DIGITAL_OUTPUT_PIN, "input": INPUT_PIN,
            "adc": ADC_PIN, "pwm": PWM_PIN}
    if test == "servo":
        if wireless:
            raise ValueError("无线白名单不含舵机；servo只能在本地USB测试")
        if not isinstance(SERVO_NAME, str) or not SERVO_NAME.strip():
            raise ValueError("先填写SERVO_NAME，并通过本地USB事先保存对应舵机映射")
    else:
        pin = pins[test]
        if type(pin) is not int or not 0 <= pin <= 48:
            raise ValueError("先填写所选测试对应的PIN（0～48整数），不会自动使用默认脚")
    with Robot(port=port, timeout=4) as master:
        if master.get_status()["maintenance"]:
            raise RuntimeError("本机处于维护模式；请先通过本机USB显式准备，再运行测试")
        with (master.从机() if wireless else nullcontext(master)) as target:
            if target.get_status()["maintenance"]:
                raise RuntimeError("目标处于维护模式；请先通过目标本地USB显式准备")
            if test == "digital_output":
                target.digital.set(pin, "output")
                for _ in range(2):
                    print("高电平：", target.digital.write(pin, 1))
                    master.wait(0.5)
                    print("低电平：", target.digital.write(pin, 0))
                    master.wait(0.5)
            elif test == "input":
                target.digital.set(pin, "input_pullup")
                for _ in range(5):
                    print("数字输入：", target.digital.read(pin), "（按下通常为0）")
                    master.wait(0.5)
            elif test == "adc":
                target.analog.set(pin)
                for _ in range(3):
                    print("ADC原始值：", target.analog.read(pin), "（不是校准电压）")
                    master.wait(0.5)
            elif test == "pwm":
                target.pwm.set(pin)
                print("PWM 25%：", target.pwm.write(pin, 25))
                master.wait(2)
                print("PWM 0%：", target.pwm.write(pin, 0))
            else:
                print("舵机90°：", target.servo.move(SERVO_NAME, 90))
                master.wait(2)
                target.servo.release(SERVO_NAME)
    print("测试结束，控制会话已关闭；实际电气、灯光或动作请自行观察。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="接好外设并填写参数后实际运行")
    parser.add_argument("--port", default=PORT, help="本机USB端口")
    parser.add_argument("--test", choices=TESTS, default=TEST, help="每次仅测试一项")
    parser.add_argument("--wireless", action="store_true", default=USE_WIRELESS,
                        help="通过已配对的无线节点测试；不支持servo")
    args = parser.parse_args()
    main(args.port, args.test, args.wireless, args.run)

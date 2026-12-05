"""会驱动从机外接 GPIO；先按 TEST 接好 LED/按钮/电位器，再运行。"""
from ai_robot import Robot

MASTER_COM = "COM5"  # 连接烧有 master 固件的板。
TEST = "digital"  # digital / button / adc / pwm，每次只测一项。
LED_PIN = 12
BUTTON_PIN = 2
ADC_PIN = 1  # 无线首测使用 ADC1：GPIO1/2/4～10，避开已占用脚。
PWM_PIN = 17
SAMPLES = 25

if TEST not in ("digital", "button", "adc", "pwm"):
    raise ValueError("TEST 只能为 digital、button、adc 或 pwm")

with Robot(port=MASTER_COM) as master:
    if master.get_status().get("maintenance"):
        raise RuntimeError("主机处于维护模式；先通过其 USB 显式调用 robot.start()，关闭后再重试")
    print("主机无线状态：", master.wireless.status())
    with master.wireless.node() as slave:
        print("从机身份：", slave.get_info())
        if slave.get_status().get("maintenance"):
            raise RuntimeError("从机处于维护模式；先通过其 USB 显式调用 robot.start()，关闭后再重试")
        if TEST == "digital":
            slave.digital.set(LED_PIN, "output")
            for _ in range(3):
                slave.digital.write(LED_PIN, 1)
                print("LED 高电平指令已应答；请观察实际灯光")
                master.wait(0.5)
                slave.digital.write(LED_PIN, 0)
                master.wait(0.5)
        elif TEST == "button":
            slave.digital.set(BUTTON_PIN, "input_pullup")
            slave.digital.set(LED_PIN, "output")
            for _ in range(SAMPLES):
                pressed = slave.digital.read(BUTTON_PIN) == 0
                slave.digital.write(LED_PIN, int(pressed))
                print("按钮按下：", pressed)
                master.wait(0.2)
        elif TEST == "adc":
            slave.analog.set(ADC_PIN)
            for _ in range(SAMPLES):
                print("从机 ADC 原始值（0～4095）：", slave.analog.read(ADC_PIN))
                master.wait(0.2)
        else:
            slave.pwm.set(PWM_PIN)
            for duty in (0, 25, 50, 75, 100, 0):
                slave.pwm.write(PWM_PIN, duty)
                print("PWM 占空比指令：", duty, "%（不是 DAC 电压）")
                master.wait(0.5)
        slave.stop()  # 释放从机 GPIO/PWM；退出上下文还会关闭从机会话。

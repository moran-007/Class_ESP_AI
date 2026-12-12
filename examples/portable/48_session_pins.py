"""运行会在GPIO4输出高低电平；按实际接线修改PIN，不使用屏幕、不移动舵机。"""
from ai_robot import Robot, DeviceError

PORT = "AUTO"
PIN = 4


def expect_conflict(action):
    try:
        action()
    except DeviceError as error:
        if error.code != "RESOURCE_CONFLICT":
            raise
        print("预期的引脚冲突：", error)
    else:
        raise RuntimeError("预期的引脚冲突没有发生")


with Robot(port=PORT) as robot:
    if not robot.get_info()["capabilities"].get("session_pin_claims"):
        raise RuntimeError("本例需要SDK0.12.0.dev6及支持session_pin_claims的多设备固件0.11.0-dev.7")
    robot.start()
    robot.digital.set(PIN, "output")
    robot.digital.write(PIN, 1)
    robot.wait(0.2)

    expect_conflict(lambda: robot.servo.set(PIN, name="demo"))
    robot.digital.write(PIN, 0)  # 冲突未停止或抢走原GPIO，仍可写。
    print("原GPIO仍可写；历史屏幕接线未占用本次程序的引脚")

    robot.digital.release(PIN)
    robot.servo.set(PIN, name="demo")  # 只声明，不发送移动脉冲。
    expect_conflict(lambda: robot.digital.set(PIN, "output"))
    print("同一脚已由本次舵机声明占用；结束后释放临时声明")

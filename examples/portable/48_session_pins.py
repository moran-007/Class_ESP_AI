"""会话引脚示例：默认只说明；填空闲引脚并加 --run 后会实际输出高低电平。"""
import argparse

from ai_robot import Robot, DeviceError

PORT = "COM5"
PIN = None  # 填本板实际空闲 GPIO；示例不会选择、覆盖已有接线。


def expect_conflict(action):
    try:
        action()
    except DeviceError as error:
        if error.code != "RESOURCE_CONFLICT":
            raise
        print("预期的引脚冲突：", error)
    else:
        raise RuntimeError("预期的引脚冲突没有发生")


def main(port=PORT, pin=PIN, run=False):
    if not run:
        print("未连接设备。填写 PIN 或传 --pin，再加 --run 演示本会话引脚声明。")
        print("示例先输出高低电平，再仅声明舵机映射，不发送移动脉冲。")
        return
    if type(pin) is not int or not 0 <= pin <= 48:
        raise ValueError("请通过 PIN 或 --pin 指定 0～48 的实际空闲 GPIO")
    with Robot(port=port) as robot:
        if not robot.get_info()["capabilities"].get("session_pin_claims"):
            raise RuntimeError("本例需要 SDK0.13.0.dev3 及支持 session_pin_claims 的统一固件0.12.0-dev.2")
        robot.start()
        robot.digital.set(pin, "output")
        robot.digital.write(pin, 1)
        robot.wait(0.2)
        expect_conflict(lambda: robot.servo.set(pin, name="demo"))
        robot.digital.write(pin, 0)
        print("冲突未停止或抢走原GPIO，仍可写；保存的外设定义不占用本次未使用的引脚。")
        robot.digital.release(pin)
        robot.servo.set(pin, name="demo")
        expect_conflict(lambda: robot.digital.set(pin, "output"))
        print("本会话舵机声明已占脚；结束后释放临时声明，保存配置保持。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=PORT)
    parser.add_argument("--pin", type=int, default=PIN, help="实际空闲 GPIO")
    parser.add_argument("--run", action="store_true", help="明确执行引脚输出")
    args = parser.parse_args()
    main(args.port, args.pin, args.run)

"""会闪烁从机外接 LED：GPIO12 → 限流电阻 → LED → GND；两模式通用。"""
from ai_robot import Robot

MASTER_PORT = "AUTO"
SLAVE_ADDRESS = "02:00:00:00:00:02"  # 已配对的从机 MAC 或 IP，由 32 查询。
LED_PIN = 12  # 改为从机实际空闲 GPIO；板载 RGB 请用 35/36，无需接线。


def main(port=MASTER_PORT, address=SLAVE_ADDRESS, pin=LED_PIN):
    with Robot(port=port) as master:
        state = master.wireless.status()
        if state["mode"] not in ("espnow", "lan") or state["peer"].lower() != address.lower():
            raise ValueError("从机地址与配对不符，请先运行 34_wireless_pair.py 并复位")
        if master.get_status()["maintenance"]:
            raise ValueError("主机仍处维护模式，请先运行 34_wireless_pair.py 完成准备")
        with master.wireless.node() as slave:
            if slave.get_status()["maintenance"]:
                raise ValueError("从机仍处维护模式，请先运行 34_wireless_pair.py 完成准备")
            slave.digital.set(pin, "output")
            for _ in range(3):
                slave.digital.write(pin, 1)
                master.wait(0.5)
                slave.digital.write(pin, 0)
                master.wait(0.5)
    print("闪灯指令已应答；请观察从机外接 LED。结束后 GPIO 由会话关闭释放。")


if __name__ == "__main__":
    main()

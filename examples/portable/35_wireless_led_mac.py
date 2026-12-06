"""会闪烁从机板载 RGB 灯；先运行 34 配对并复位两板，无需接线。"""
from ai_robot import Robot

MASTER_PORT = "AUTO"  # 电脑只接主机；多个串口时填写主机 COM。
SLAVE_MAC = "02:00:00:00:00:02"  # 只需改成从机 MAC，由 32 查询。


def main(port=MASTER_PORT, slave_mac=SLAVE_MAC):
    with Robot(port=port) as master:
        master.NOW(slave_mac, channel=master.wireless.status()["channel"])
        if master.get_status()["maintenance"]:
            raise ValueError("主机仍处维护模式，请先运行 34_wireless_pair.py 完成准备")
        with master.从机(1) as slave:
            if slave.get_status()["maintenance"]:
                raise ValueError("从机仍处维护模式，请先运行 34_wireless_pair.py 完成准备")
            for _ in range(3):
                slave.led.set(red=0, green=8, blue=0)
                master.wait(0.5)
                slave.led.off()
                master.wait(0.5)
    print("闪灯指令已应答；请观察从机板载绿灯是否闪烁三次。")


if __name__ == "__main__":
    main()

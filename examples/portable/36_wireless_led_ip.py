'''
Author: 陌
Date: 2026-12-05 16:27:05
LastEditors: 陌
LastEditTime: 2026-12-05 19:04:09
'''
"""会闪烁从机板载 RGB 灯；两板先连接路由器、运行 34 配对并复位。"""
from ai_robot import Robot

MASTER_PORT = "com5"  # 电脑只接主机；多个串口时填写主机 COM。
SLAVE_IP = "192.168.3.247"  # 只需改成从机 IP，由 32/33 查询。


def main(port=MASTER_PORT, slave_ip=SLAVE_IP):
    with Robot(port=port) as master:
        master.ip1(slave_ip, port=master.wireless.status()["port"])
        if master.get_status()["maintenance"]:
            raise ValueError("主机仍处维护模式，请先运行 34_wireless_pair.py 完成准备")
        with master.从机(1) as slave:
            if slave.get_status()["maintenance"]:
                raise ValueError("从机仍处维护模式，请先运行 34_wireless_pair.py 完成准备")
            for _ in range(3):
                slave.led.set(red=0, green=0, blue=8)
                master.wait(0.5)
                slave.led.off()
                master.wait(0.5)
    print("闪灯指令已应答；请观察从机板载蓝灯是否闪烁三次。")


if __name__ == "__main__":
    main()

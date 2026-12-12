"""双 USB 局域网简写配对：两板先配网，本次只应用第 1 组，关闭后手动复位。"""
from ai_robot import Robot

MASTER_PORT = "COM5"
SLAVE_PORT = "COM6"
SECOND_IP = ""  # 可填以后第 2 台从机的 IP；只预设，本轮不配对或控制它。


def main(master_port=MASTER_PORT, slave_port=SLAVE_PORT, second_ip=SECOND_IP):
    if master_port.strip().lower() == slave_port.strip().lower():
        raise ValueError("主机与从机需要两个不同的 COM 端口")
    with Robot(port=master_port) as master, Robot(port=slave_port) as slave:
        master_unified = master.get_info()["capabilities"].get("wireless_runtime_role") is True
        slave_unified = slave.get_info()["capabilities"].get("wireless_runtime_role") is True
        if ((not master_unified and master.wireless.status()["role"] != "master")
                or (not slave_unified and slave.wireless.status()["role"] != "slave")):
            raise ValueError("请确认两个 COM 对应 master 和 slave 固件")
        master_ip, slave_ip = master.ip(), slave.ip()
        if not master_ip or not slave_ip:
            raise ValueError("先用 33 给两板配网；当前为 ESP-NOW 时先按说明切换 LAN 并复位")
        print("主机 IP：", master_ip, "；从机 IP：", slave_ip)
        master.ip1(slave_ip)  # 也可写 master.ip1("从机 IP")。
        slave.ip1(master_ip)
        if second_ip:
            master.ip2(second_ip)  # ip3(...) 到 ip16(...) 同理。
        slave.配对码(master.配对码())
        try:
            print("主机：", master.配对(1, **({"role": "master"} if master_unified else {})))
            print("从机：", slave.配对(1, **({"role": "slave"} if slave_unified else {})))
        except Exception:
            print("配对未完成，可能仅一板保存；处理错误后重新运行本文件。")
            raise
        master.start()
        slave.start()
    print("请手动 RESET 两板，再运行 36_wireless_led_ip.py。")


if __name__ == "__main__":
    main()

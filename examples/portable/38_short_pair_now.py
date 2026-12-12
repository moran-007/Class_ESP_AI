"""双 USB 简写配对：保存双方配置、退出维护；关闭后手动复位，不发灯光动作。"""
from ai_robot import Robot

MASTER_PORT = "COM5"
SLAVE_PORT = "COM6"


def main(master_port=MASTER_PORT, slave_port=SLAVE_PORT):
    if master_port.strip().lower() == slave_port.strip().lower():
        raise ValueError("主机与从机需要两个不同的 COM 端口")
    with Robot(port=master_port) as master, Robot(port=slave_port) as slave:
        master_unified = master.get_info()["capabilities"].get("wireless_runtime_role") is True
        slave_unified = slave.get_info()["capabilities"].get("wireless_runtime_role") is True
        if ((not master_unified and master.wireless.status()["role"] != "master")
                or (not slave_unified and slave.wireless.status()["role"] != "slave")):
            raise ValueError("请确认两个 COM 对应 master 和 slave 固件")
        master.NOW(slave.mac())  # 也可写 master.NOW("从机 MAC")。
        slave.NOW(master.mac())
        slave.配对码(master.配对码())  # 两端使用同一个自动生成的码，不打印。
        try:
            print("主机：", master.配对(**({"role": "master"} if master_unified else {})))
            print("从机：", slave.配对(**({"role": "slave"} if slave_unified else {})))
        except Exception:
            print("配对未完成，可能仅一板保存；处理错误后重新运行本文件。")
            raise
        master.start()
        slave.start()
    print("请手动 RESET 两板，再运行 35_wireless_led_mac.py。")


if __name__ == "__main__":
    main()

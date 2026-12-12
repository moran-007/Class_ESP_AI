'''
Author: 陌
Date: 2026-12-05 16:25:45
LastEditors: 陌
LastEditTime: 2026-12-05 20:22:13
'''
"""双 USB 配对：占用会话停止旧输出，退出维护；保留映射，不转动舵机。

仅一主一从；从机的 USB 控制和无线控制不能同时进行。
保存后关闭会话，手动 RESET 两板；下次灯光测试只连接主机 USB。
"""
import secrets

from ai_robot import Robot

MASTER_PORT = "COM5"
SLAVE_PORT = "COM4"
MODE = "espnow"  # espnow / lan；LAN 先用 33_wireless_wifi_ip.py 联网。
CHANNEL = 6
UDP_PORT = 8765


def main(master_port=MASTER_PORT, slave_port=SLAVE_PORT, mode=MODE,
         channel=CHANNEL, port=UDP_PORT):
    if not all(isinstance(value, str) and value.strip() for value in (master_port, slave_port)):
        raise ValueError("请明确填写主机和从机的两个不同 COM 端口")
    if master_port.strip().casefold() == slave_port.strip().casefold():
        raise ValueError("主机与从机不能使用同一个 COM 端口")
    if mode not in ("espnow", "lan"):
        raise ValueError("MODE 只能为 espnow 或 lan")
    if type(channel) is not int or not 1 <= channel <= 13:
        raise ValueError("CHANNEL 必须为 1～13 的整数")
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("UDP_PORT 必须为 1024～65535 的整数")

    with Robot(port=master_port.strip()) as master, Robot(port=slave_port.strip()) as slave:
        master_state, slave_state = master.wireless.status(), slave.wireless.status()
        master_unified = master.get_info()["capabilities"].get("wireless_runtime_role") is True
        slave_unified = slave.get_info()["capabilities"].get("wireless_runtime_role") is True
        if ((not master_unified and master_state["role"] != "master")
                or (not slave_unified and slave_state["role"] != "slave")):
            raise RuntimeError("端口角色不符：MASTER_PORT 必须连接 master，SLAVE_PORT 必须连接 slave")
        if mode == "espnow":
            master_address, slave_address = master_state["mac"], slave_state["mac"]
        else:
            if any(state["mode"] == "espnow" for state in (master_state, slave_state)):
                raise RuntimeError("当前 ESP-NOW 模式不能配网。先用 31_wireless_lan_setup.py "
                                   "保存实际/规划 IP 的 LAN 配置并手动复位，再用 33_wireless_wifi_ip.py 联网")
            master_wifi, slave_wifi = master.wifi.status(), slave.wifi.status()
            if any(state.get("state") != "connected" or not state.get("ip")
                   for state in (master_wifi, slave_wifi)):
                raise RuntimeError("两板都需先联网；请分别运行 33_wireless_wifi_ip.py，取得实际 IP 后再配对")
            master_address, slave_address = master_wifi["ip"], slave_wifi["ip"]

        key = secrets.token_hex(16)  # 仅在内存中给两板使用，不打印或写入文件。
        try:
            master_saved = master.wireless.configure(
                mode=mode, peer=slave_address, key=key, channel=channel, port=port,
                **({"role": "master"} if master_unified else {}))
            slave_saved = slave.wireless.configure(
                mode=mode, peer=master_address, key=key, channel=channel, port=port,
                **({"role": "slave"} if slave_unified else {}))
        except BaseException:
            print("配对未完成：可能只有一板保存，重新运行双板配对后再手动复位。")
            raise
        finally:
            del key
        print("主机地址：", master_address, "配对保存：", master_saved)
        print("从机地址：", slave_address, "配对保存：", slave_saved)
        # 两板配对保存成功后才显式退出维护；原屏幕/舵机接线映射保持不变。
        master.start()
        slave.start()

    print("USB 会话已关闭。请手动 RESET 两板；下次运行灯光测试时只连接主机 USB。")
    return {"master": master_saved, "slave": slave_saved}


if __name__ == "__main__":
    main()

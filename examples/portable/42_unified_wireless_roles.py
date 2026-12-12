"""双 USB 复用已保存配对：维护中设置主从角色，无需复位；不发屏幕、灯或舵机动作。"""
from ai_robot import Robot

MASTER_PORT = "COM5"
SLAVE_PORT = "COM4"


def main(master_port=MASTER_PORT, slave_port=SLAVE_PORT):
    if not all(isinstance(value, str) and value.strip() for value in (master_port, slave_port)):
        raise ValueError("请填写两个不同的 COM 端口")
    if master_port.strip().casefold() == slave_port.strip().casefold():
        raise ValueError("主机与从机需要两个不同的 COM 端口")
    with Robot(port=master_port.strip()) as master, Robot(port=slave_port.strip()) as slave:
        boards = (("master", master), ("slave", slave))
        for role, robot in boards:
            caps = robot.get_info()["capabilities"]
            if caps.get("wireless_unified") is not True or caps.get("wireless_runtime_role") is not True:
                raise RuntimeError("两板需要相同的 0.12.0-dev.0 或以上统一无线固件 BIN")
            state = robot.wireless.status()
            if not state["configured"]:
                raise RuntimeError("尚未保存配对；LAN 先运行 33_wireless_wifi_ip.py 联网，"
                                   "再运行 39_short_pair_lan.py 配对；ESP-NOW 可用 38_short_pair_now.py")
            print(role, "当前角色：", state["role"], "配对模式：", state["mode"])
        results = {}
        for role, robot in boards:
            robot.maintenance.enter()
            results[role] = robot.wireless.set_role(role)
            robot.start()
            print(role, "角色已保存并生效：", results[role])
    print("两个 USB 会话已明确关闭；已有配对已保留，无需 RESET。")
    return results


if __name__ == "__main__":
    main()

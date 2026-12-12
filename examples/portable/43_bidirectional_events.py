"""双 USB 会话同时互查身份并发送命名事件；不发屏幕、灯或舵机动作。"""
import time

from ai_robot import Robot

MASTER_PORT = "COM5"
SLAVE_PORT = "COM4"
EVENT_NAME = "lesson.message"


def main(master_port=MASTER_PORT, slave_port=SLAVE_PORT):
    if not all(isinstance(value, str) and value.strip() for value in (master_port, slave_port)):
        raise ValueError("请填写两个不同的 COM 端口")
    if master_port.strip().casefold() == slave_port.strip().casefold():
        raise ValueError("两板需要两个不同的 COM 端口")
    received = {"master": False, "slave": False}
    with Robot(port=master_port.strip()) as master, Robot(port=slave_port.strip()) as slave:
        boards = (("master", master, "slave"), ("slave", slave, "master"))
        states = {}
        for label, robot, _ in boards:
            caps = robot.get_info()["capabilities"]
            if any(caps.get(name) is not True for name in
                   ("wireless_unified", "wireless_bidirectional", "wireless_events")):
                raise RuntimeError("两板都需要相同的统一无线固件 BIN（支持双向请求和事件）")
            states[label] = robot.wireless.status()
            if (states[label]["role"] not in ("master", "slave")
                    or not states[label]["configured"] or not states[label]["ready"]):
                raise RuntimeError("无线尚未就绪；先保存配对，再运行 42_unified_wireless_roles.py 设置角色")
        for label, robot, peer in boards:
            # 两端本地 USB 控制租约仍有效；此查询不另开远端控制会话。
            info = robot.wireless.request("device.info")
            print(label, "收到对端身份：", info.get("firmware_version", ""),
                  "角色（对端 USB 状态）：", states[peer]["role"],
                  "同 BIN 能力：", info.get("capabilities", {}))
        for label, robot, _ in boards:
            print(label, "发送回执：", robot.wireless.emit(EVENT_NAME, {"from": label}))
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not all(received.values()):
            for label, robot, peer in boards:
                inbox = robot.wireless.events(limit=4)
                if inbox["dropped"]:
                    print(label, "队列累计丢弃：", inbox["dropped"])
                for event in inbox["events"]:
                    # link.connected 等系统事件也在 inbox；只处理本课的消息。
                    if event["name"] == EVENT_NAME and event["data"].get("from") == peer:
                        received[label] = True
                        print(label, "收到对端事件：", event)
            if not all(received.values()):
                master.wait(min(.05, max(0.0, deadline - time.monotonic())))
        print("3 秒内应用事件接收情况：", received)
    print("两个 USB 会话已明确关闭。发送回执不等于送达，接收记录不等于实物确认。")
    return received


if __name__ == "__main__":
    main()

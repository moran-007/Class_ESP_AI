"""教学功能只读检查：不打开控制会话，不改配网、接线、页面或保存Program。"""
import argparse

from ai_robot import Robot, UnsupportedCapability

PORTS = ("COM5", "COM4")


def summary(data, names):
    return {name: data[name] for name in names if name in data}


def check(port):
    with Robot(port=port, read_only=True, timeout=4) as robot:
        info = robot.get_info()
        caps = info.get("capabilities", {})
        print("\n设备：", port, "固件：", info.get("firmware_version"))
        print("声明能力：", ", ".join(sorted(k for k, v in caps.items() if v is True)))
        status = robot.get_status()
        print("运行状态：", summary(status, ("maintenance", "storage_fault", "config_revision", "session_active")))
        print("屏幕：", status.get("display", {}))
        print("可查询引脚数量：", len(robot.list_pins()))
        config = robot.config.get()
        print("保存配置：", {"revision": config["revision"], "modules": sorted(config["config"])})
        if "session_config" in config:
            print("本次声明：", config["session_config"], "；保存参数不等于当前占脚")
        queries = (
            ("音频", robot.audio.info, ("configured", "active", "recording", "playing", "format", "sample_rate")),
            ("页面", robot.pages.info, ("saved", "width", "height", "page_ids", "startup_enabled")),
            ("Program", robot.program.info, ("saved", "enabled", "running", "loop", "schema_version")),
            ("Wi-Fi", robot.wifi.status, ("connected", "provisioning", "saved", "ip")),
            ("网络时间", robot.clock.status, ("enabled", "valid", "source", "local", "sync_pending")),
            ("无线", robot.wireless.status, ("role", "mode", "configured", "ready", "peer_connected")),
        )
        for name, query, fields in queries:
            try:
                print(name + "：", summary(query(), fields))
            except UnsupportedCapability:
                print(name + "：此固件未声明能力，跳过")
    print(port, "查询完成；返回状态不等于外设实物确认。")


def main(ports=PORTS):
    for port in ports:
        check(port)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ports", nargs="+", default=PORTS, help="要查询的USB端口，例如 COM5 COM4")
    options = parser.parse_args()
    main(options.ports)

"""默认只读查询本板身份；两块 USB 板同时连接时，把 PORT 改成实际 COM 口。"""
from ai_robot import Robot

PORT = "AUTO"  # AUTO 仅接受唯一 USB 串口；双板分别填写各自 COM 口。
SHOW_ON_SCREEN = False


def main(port=PORT, show_on_screen=SHOW_ON_SCREEN):
    if show_on_screen:
        print("屏幕显示将临时独占 USB 控制会话并停止原输出；勿与从机控制并行。")
        print("15 秒后退出并恢复已启用的原默认页面；不会修改屏幕接线。")
    with Robot(port=port, read_only=not show_on_screen) as robot:
        info = robot.get_info()
        link = robot.wireless.status()
        print("角色：", link.get("role", "disabled"))
        print("STA MAC：", link.get("mac", ""))
        print("无线模式：", link.get("mode", "off"), "；对方：", link.get("peer", ""))
        print("固件：", info.get("firmware_version", ""), "；本次启动：", info.get("boot_id", ""))
        ip = ""
        if info.get("capabilities", {}).get("wifi_provisioning") is True:
            wifi = robot.wifi.status()
            ip = wifi.get("ip", "") if wifi.get("state") == "connected" else ""
            print("路由器 IP：", ip or "未连接/尚未取得 IP")
        elif link.get("mode") == "espnow":
            print("当前 ESP-NOW 模式暂停路由器 Wi-Fi，本板没有路由器 IP。")
        else:
            print("本固件未提供路由器 Wi-Fi 查询能力。")
        if show_on_screen:
            status = robot.get_status()
            if not status.get("display", {}).get("configured"):
                raise RuntimeError("本板没有保存屏幕接线；请先按实际接线配置屏幕，再启用显示。")
            if status.get("maintenance"):
                raise RuntimeError("本板处于维护模式；请先通过 USB 显式退出维护，再运行屏幕显示。")
            robot.display.begin()
            robot.display.fill("black")
            robot.display.text(
                f"Role: {link.get('role', 'disabled')}\nMAC:\n{link.get('mac', '')}"
                f"\nIP:\n{ip or 'none'}\nFW: {info.get('firmware_version', '')}", x=4, y=4,
            )
            robot.wait(15)


if __name__ == "__main__":
    main()

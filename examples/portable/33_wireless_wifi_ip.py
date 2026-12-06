'''
Author: 陌
Date: 2026-12-05 16:25:50
LastEditors: 陌
LastEditTime: 2026-12-05 20:22:41
'''
"""配置本板 Wi-Fi 并打印新 IP；密码隐藏输入，不写入电脑文件。"""
from getpass import GetPassWarning, getpass
import warnings

from ai_robot import Robot

PORT = "com4"  # 双板同时接 USB 时填写本板 COM 口。
WIFI_NAME = None  # None 时询问；也可在此填网络名称。
WIFI_PASSWORD = None  # None 时隐藏输入；空字符串表示开放网络。
SHOW_ON_SCREEN = False


def main(port=PORT, wifi_name=WIFI_NAME, wifi_password=WIFI_PASSWORD,
         show_on_screen=SHOW_ON_SCREEN):
    with Robot(port=port, read_only=True) as robot:
        if robot.get_info().get("capabilities", {}).get("wifi_provisioning") is not True:
            raise RuntimeError("本板未启用路由器 Wi-Fi 能力；ESP-NOW 模式会暂停配网，请勿在此改配对。")
    name = input("Wi-Fi 名称：") if wifi_name is None else wifi_name
    password = wifi_password
    if password is None:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Wi-Fi 密码（开放网络直接回车）：")
    print("配网将临时独占本板 USB 控制会话并停止原输出；勿与从机控制并行。")
    if show_on_screen:
        print("使用已保存的屏幕接线显示 IP 15 秒；退出后恢复已启用的原默认页面。")
    with Robot(port=port) as robot:
        if robot.get_info().get("capabilities", {}).get("wifi_provisioning") is not True:
            raise RuntimeError("本板当前不能配网；未修改无线模式或配对。")
        if show_on_screen:
            status = robot.get_status()
            if not status.get("display", {}).get("configured"):
                raise RuntimeError("本板没有保存屏幕接线；请先按实际接线配置屏幕。")
            if status.get("maintenance"):
                raise RuntimeError("本板处于维护模式；请先通过 USB 显式退出维护，再启用屏幕。")
        result = robot.setwifi(name, password, progress=False)
        if (result.get("provisioning") != "saved" or result.get("state") != "connected"
                or not result.get("ip")):
            raise RuntimeError(
                "本次配网未确认成功："
                f"provisioning={result.get('provisioning')}, state={result.get('state')}, "
                f"error={result.get('error', '')}。原网络的旧 IP 不代表本次成功。"
            )
        ip = result["ip"]
        print("配网成功并已保存；Wi-Fi：", result.get("ssid", name), "；本板 IP：", ip)
        if show_on_screen:
            ssid = result.get("ssid", name)
            ssid_lines = "\n".join(ssid[index:index + 8] for index in range(0, len(ssid), 8))
            robot.display.begin()
            robot.display.fill("black")
            robot.display.text(f"SSID:\n{ssid_lines}\nIP:\n{ip}", x=4, y=4)
            robot.wait(15)


if __name__ == "__main__":
    main()

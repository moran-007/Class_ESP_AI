"""默认只读查询；改ACTION='restore'才清课程数据并重启。"""
from ai_robot import Robot

PORT = "AUTO"
ACTION = "info"
KEEP_WIFI = False
BOOT_ORIGINAL = False


def main():
    if ACTION not in ("info", "restore"):
        raise ValueError("ACTION只能是info或restore")
    with Robot(port=PORT, read_only=ACTION == "info") as robot:
        info = robot.get_info()
        capabilities = info.get("capabilities", {})
        print("当前固件：", info.get("firmware_version", "unknown"))
        if ACTION == "info":
            print("支持恢复课程默认数据：", capabilities.get("restore_defaults") is True)
            print("支持选择原始教学镜像：", capabilities.get("recovery_boot") is True)
            print("镜像选择能力不代表原始0.8.0镜像已预装，执行时固件还会验证。")
            print("当前只查询。改ACTION='restore'后才会清理Program、页面、接线配置和默认Wi-Fi。")
            return

        # 默认清除课程NVS及Wi-Fi并重启当前版本。
        # KEEP_WIFI=True仅保留已保存的网络。
        # BOOT_ORIGINAL=True额外选择预装并验证的ota1原始0.8.0镜像。
        result = robot.restore_defaults(keep_wifi=KEEP_WIFI, boot_original=BOOT_ORIGINAL)
        print(result)
        # 成功回执后SDK已关闭连接；不能继续用robot发命令。
    print("已收到重启回执，USB连接已关闭。设备重启后请重新运行info查询。")
    if BOOT_ORIGINAL:
        print("原0.8.0没有新恢复API；回到当前factory应用需要本地USB恢复流程。")


if __name__ == "__main__":
    main()

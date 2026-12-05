"""局域网配对；默认只查状态，configure 后复位，再选 wifi 保存路由器网络。"""
import os

from ai_robot import Robot

COM_PORT = "COM5"  # 主板和从板分别运行一次，两块板不使用 AUTO。
ACTION = "status"  # status / configure / wifi
PEER_IP = "192.168.1.102"  # 改为另一块板的 IPv4；建议路由器固定 DHCP 租约。
UDP_PORT = 8765  # 两端相同；路由器需允许无线终端互访。
PAIR_KEY = os.environ.get("AI_MAKER_PAIR_KEY", "")
WIFI_NAME = os.environ.get("AI_MAKER_WIFI_NAME", "")
WIFI_PASSWORD = os.environ.get("AI_MAKER_WIFI_PASSWORD", "")

if ACTION not in ("status", "configure", "wifi"):
    raise ValueError("ACTION 只能为 status、configure 或 wifi")

with Robot(port=COM_PORT, read_only=ACTION == "status") as robot:
    if ACTION == "configure":
        if not PAIR_KEY:
            raise ValueError("先设置环境变量 AI_MAKER_PAIR_KEY；两块板使用同一个密钥")
        print(robot.wireless.configure(
            mode="lan", peer=PEER_IP, key=PAIR_KEY,
            channel=6, port=UDP_PORT,
        ))
        print("配置已保存。关闭连接后手动复位，再选 ACTION='wifi' 配网。")
    elif ACTION == "wifi":
        if not WIFI_NAME:
            raise ValueError("先设置环境变量 AI_MAKER_WIFI_NAME 和 AI_MAKER_WIFI_PASSWORD")
        robot.setwifi(WIFI_NAME, WIFI_PASSWORD, progress=False)
        print("本板 IPv4：", robot.wifi.status().get("ip", ""))
    print(robot.wireless.status())  # 不回显密钥或网络密码。

"""ESP-NOW 配对；默认只查状态，configure 仅保存配置，手动复位后生效。"""
import os

from ai_robot import Robot

COM_PORT = "COM5"  # 本次连接的板；主板和从板分别运行一次。
ACTION = "status"  # status / configure
PEER_MAC = "02:00:00:00:00:02"  # 改为另一块板 wireless.status() 的 MAC。
CHANNEL = 6  # 两块板必须相同，范围 1～13。
UDP_PORT = 8765  # ESP-NOW 不用 UDP，保留统一配置字段。
PAIR_KEY = os.environ.get("AI_MAKER_PAIR_KEY", "")  # 两端共用的 32 位十六进制密钥。

if ACTION not in ("status", "configure"):
    raise ValueError("ACTION 只能为 status 或 configure")

with Robot(port=COM_PORT, read_only=ACTION == "status") as robot:
    print(robot.wireless.status())  # 不包含配对密钥。
    if ACTION == "configure":
        if not PAIR_KEY:
            raise ValueError("先设置环境变量 AI_MAKER_PAIR_KEY；两块板使用同一个密钥")
        result = robot.wireless.configure(
            mode="espnow", peer=PEER_MAC, key=PAIR_KEY,
            channel=CHANNEL, port=UDP_PORT,
        )
        print(result)
        print("配置已保存。关闭连接后手动复位本板，再查询状态。")

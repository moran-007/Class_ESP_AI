"""保存或查询 CAM 固件的脱机网页预览设置。"""

import argparse
import json

from ai_robot import Robot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="AUTO")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--enable", action="store_true", help="打开脱机网页")
    action.add_argument("--disable", action="store_true", help="关闭脱机网页")
    args = parser.parse_args()
    read_only = not (args.enable or args.disable)
    with Robot(port=args.port, read_only=read_only, timeout=10) as robot:
        status = robot.camera.web_status() if read_only else robot.camera.configure_web(enabled=args.enable)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    if status["enabled"] and status["ip"]:
        print(f'在同一局域网的浏览器打开 http://{status["ip"]}/')


if __name__ == "__main__":
    main()

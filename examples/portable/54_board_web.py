"""查询并配置通用固件的板载网页。修改相机接线或型号预设时进入维护模式。"""

import argparse
from getpass import getpass
import json
from pathlib import Path

from ai_robot import Robot, UnsupportedCapability


def widget(value):
    kind, separator, label = value.partition("=")
    if not separator or kind not in ("status", "camera", "program") or not label:
        raise argparse.ArgumentTypeError("使用 status=设备状态、camera=相机画面或 program=板端程序")
    return {"type": kind, "label": label}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="AUTO", help="USB 串口，默认自动识别")
    parser.add_argument("--camera", choices=("none", "n16r8-cam", "external"), help="保存相机板型")
    parser.add_argument("--pins-json", type=Path, help="external 板型自定义 GPIO 的 JSON 文件")
    parser.add_argument("--sensor", choices=("auto", "ov3660"), help="保存本板的相机型号预设")
    parser.add_argument("--web", choices=("on", "off"), help="允许或关闭板载网页")
    authorization = parser.add_mutually_exclusive_group()
    authorization.add_argument("--edit-token", action="store_true", help="在终端隐蔽输入网页管理令牌")
    authorization.add_argument("--clear-token", action="store_true", help="清除令牌并关闭网页修改权限")
    parser.add_argument("--title", help="网页标题")
    parser.add_argument("--widget", type=widget, action="append", help="按顺序指定组件，可重复使用")
    args = parser.parse_args()
    if args.pins_json is not None and args.camera != "external":
        parser.error("--pins-json 需要 --camera external")
    pins = None if args.pins_json is None else json.loads(args.pins_json.read_text(encoding="utf-8-sig"))
    token = "" if args.clear_token else None
    if args.edit_token:
        token = getpass("网页管理令牌（16～64 个 ASCII 字母、数字、下划线或连字符）：")
        if not token:
            parser.error("令牌不能为空。如需清除，请使用 --clear-token")
    update_web = args.web is not None or token is not None
    update_layout = args.title is not None or args.widget is not None

    if args.camera is not None or args.sensor is not None or update_web or update_layout:
        with Robot(port=args.port, timeout=10) as robot:
            if args.sensor is not None and not robot.get_info()["capabilities"].get("camera_sensor_config"):
                raise UnsupportedCapability("保存相机型号预设需要 0.12.0-dev.12 或更新的通用固件")
            if args.camera is not None or args.sensor is not None:
                maintenance_started = not robot.get_status()["maintenance"]
                if maintenance_started:
                    robot.maintenance.enter()
                try:
                    if args.camera is not None:
                        robot.camera.configure_board(profile=args.camera, pins=pins)
                    if args.sensor is not None:
                        robot.camera.configure_sensor(model=args.sensor)
                finally:
                    if maintenance_started:
                        robot.maintenance.exit()
            if update_web:
                enabled = robot.web.status()["enabled"] if args.web is None else args.web == "on"
                robot.web.configure(enabled=enabled, token=token)
            if update_layout:
                layout = robot.web.dashboard()
                robot.web.set_dashboard(title=layout["title"] if args.title is None else args.title,
                                        widgets=layout["widgets"] if args.widget is None else args.widget)

    with Robot(port=args.port, read_only=True, timeout=10) as robot:
        status = robot.web.status()
        result = {"web": status, "camera": robot.camera.board_config(), "dashboard": robot.web.dashboard()}
        if robot.get_info()["capabilities"].get("camera_sensor_config"):
            result["camera_sensor"] = robot.camera.sensor_config()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if status["enabled"] and status["ip"]:
        print(f'在同一局域网的浏览器打开 http://{status["ip"]}/')


if __name__ == "__main__":
    main()

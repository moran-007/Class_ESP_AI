"""给通用 N16R8 板外接 DVP 镜头。按实物逐项修改 GPIO 并确认供电、共地。
通过 USB 写入并读回接线。之后上电按该接线取 RGB565，成功亮绿灯。
"""

from contextlib import ExitStack

from ai_robot import Program, Robot

PORT = "COM5"
MODEL = "auto"  # 使用已确认的 OV3660 时可填 "ov3660"。
PINS = {
    "xclk": 15, "pclk": 13, "sda": 4, "scl": 5, "vsync": 6, "href": 7,
    "d0": 11, "d1": 9, "d2": 8, "d3": 10, "d4": 12, "d5": 18, "d6": 17, "d7": 16,
    "pwdn": -1, "reset": -1,
}
RESULT_SECONDS = 6

flow = Program()
flow.test.camera(format="rgb565")
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 这一步会替换掉电保存的镜头接线和型号预设。
    with ExitStack() as maintenance:
        robot.maintenance.enter()
        maintenance.callback(robot.maintenance.exit)
        robot.camera.configure_board(profile="external", pins=PINS)
        robot.camera.configure_sensor(model=MODEL)
    config = robot.camera.board_config()
    if config["profile"] != "external" or config["pins"] != PINS or config.get("error"):
        raise RuntimeError(f"外接相机引脚读回不一致：{config}")
    if robot.camera.sensor_config()["model"] != MODEL:
        raise RuntimeError("相机型号预设读回不一致。")
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

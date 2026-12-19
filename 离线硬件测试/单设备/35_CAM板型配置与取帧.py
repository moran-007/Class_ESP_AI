"""N16R8 CAM 断电接好板载镜头。通过 USB 保存并读回板型和型号预设。
每次上电按预设取一帧 RGB565，有效帧亮绿灯。默认自动识别镜头型号。
"""

from contextlib import ExitStack

from ai_robot import Program, Robot

PORT = "COM5"
PROFILE = "n16r8-cam"
MODEL = "auto"  # 使用已确认的 OV3660 时可填 "ov3660"。
RESULT_SECONDS = 6

flow = Program()
flow.test.camera(format="rgb565")
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会写入本机相机预设。在普通无相机板上运行其他项目。
    with ExitStack() as maintenance:
        robot.maintenance.enter()
        maintenance.callback(robot.maintenance.exit)
        robot.camera.configure_board(profile=PROFILE)
        robot.camera.configure_sensor(model=MODEL)
    config = robot.camera.board_config()
    if config["profile"] != PROFILE or config.get("error"):
        raise RuntimeError(f"相机预设读回异常：{config}")
    if robot.camera.sensor_config()["model"] != MODEL:
        raise RuntimeError("相机型号预设读回不一致。")
    print("已保存相机引脚", config["pins"])
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

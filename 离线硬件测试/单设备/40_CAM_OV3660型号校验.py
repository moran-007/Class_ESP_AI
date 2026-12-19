"""安装 OV3660 并先保存与 PCB 一致的相机接线。本例通过 USB 写入并读回
型号预设。重启取图时，镜头 PID 匹配且 JPEG 有效才亮绿灯。
"""

from contextlib import ExitStack

from ai_robot import Program, Robot

PORT = "COM5"
SENSOR_MODEL = "ov3660"
EXPECTED_PID = 0x3660
RESULT_SECONDS = 6

flow = Program()
flow.test.camera(format="jpeg", sensor_pid=EXPECTED_PID)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    if robot.camera.board_config()["profile"] == "none":
        raise SystemExit("请先按硬件接线保存相机板型。")
    # 这一步会修改掉电保存的型号预设。
    with ExitStack() as maintenance:
        robot.maintenance.enter()
        maintenance.callback(robot.maintenance.exit)
        robot.camera.configure_sensor(model=SENSOR_MODEL)
    if robot.camera.sensor_config()["model"] != SENSOR_MODEL:
        raise RuntimeError("相机型号预设读回不一致。")
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

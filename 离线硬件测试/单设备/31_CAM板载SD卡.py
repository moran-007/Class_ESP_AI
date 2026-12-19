"""在已保存 n16r8-cam 预设的 CAM 板上，将卡插入板载卡槽再上电。
一位 SDMMC 用 PCB 上固定的 CLK39、CMD38、D0=40。首扇区读取通过亮绿灯。
"""

from ai_robot import Program, Robot

PORT = "COM5"
RESULT_SECONDS = 6

flow = Program()
flow.test.sd("onboard")
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    if robot.camera.board_config()["profile"] != "n16r8-cam":
        raise SystemExit("请先为这块 CAM 板保存 n16r8-cam 相机预设。")
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

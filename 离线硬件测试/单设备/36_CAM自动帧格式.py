"""安装已正确配置的板载或外接 DVP 镜头。板端上电后自动选择取帧格式，
取得有效图像亮绿灯。可用只读 USB 的 Program 测试回执查看实际格式。
"""

from ai_robot import Program, Robot

PORT = "COM5"
FORMAT = "auto"
RESULT_SECONDS = 6

flow = Program()
flow.test.camera(format=FORMAT)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

"""将支持原生 JPEG 的镜头接到已配置的 CAM 或 DVP 接口。
板端上电后请求 JPEG，通过帧格式检查时亮绿灯，失败时查看测试回执。
"""

from ai_robot import Program, Robot

PORT = "COM5"
FORMAT = "jpeg"
EXPECTED_PID = 0  # 0 接受任意镜头，已知 PID 时可填对应数值。
RESULT_SECONDS = 6

flow = Program()
flow.test.camera(format=FORMAT, sensor_pid=EXPECTED_PID)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

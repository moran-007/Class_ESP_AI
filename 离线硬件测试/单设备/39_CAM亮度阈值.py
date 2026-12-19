"""接好并配置镜头。启动时对着亮处，平均亮度达到门槛后亮绿灯。
遮住镜头再上电应亮红灯。回执 value 可用于调整门槛。
"""

from ai_robot import Program, Robot

PORT = "COM5"
MIN_LUMA = 35  # 0～255，按现场照明调整。
RESULT_SECONDS = 6

flow = Program()
flow.test.camera(format="rgb565", min_luma=MIN_LUMA)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

"""停用开机默认页；保留已保存的页面和屏幕接线。"""
from ai_robot import Robot

PORT = "AUTO"

with Robot(port=PORT) as robot:
    robot.start()
    robot.pages.startup(enabled=False)
    print("已停用默认页，之后退出Python不再自动恢复页面。")

"""显示板上已保存的页面；修改PAGE切换home或status，不重新上传。"""
from ai_robot import Robot

PORT = "AUTO"

PAGE = "home"
with Robot(port=PORT) as robot:
    robot.start()
    robot.pages.show(PAGE)
    robot.wait(5)

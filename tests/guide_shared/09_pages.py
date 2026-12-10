"""上传160×128示例页，不启用开机显示；其他尺寸先用编辑器布局。"""
from pathlib import Path
from ai_robot import Robot
from _board import PORT, SCREEN

PROJECT = Path(__file__).resolve().parents[2] / 'examples/pages/page_demo.json'
with Robot(port=PORT) as robot:
    robot.display.set(**SCREEN)
    robot.start()
    robot.pages.upload(PROJECT)
    robot.pages.show('home')
    robot.pages.text('status', 'Python更新成功')
    print(robot.pages.info())
    robot.wait(5)

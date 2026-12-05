"""上传 160×128 示例页，运行会替换板上页面项目。"""
from pathlib import Path

from ai_robot import Robot

PORT = "AUTO"
PROJECT = Path(__file__).resolve().parent / "../../examples/pages/page_demo.json"
SAMPLE_PAGE = {
    "schema_version": 1, "width": 160, "height": 128,
    "pages": [
        {"id": "home", "background": 0, "widgets": [
            {"id": "title", "type": "text", "x": 8, "y": 8, "text": "AI小创客", "color": 2047},
            {"id": "status", "type": "text", "x": 8, "y": 34, "text": "准备就绪", "color": 65535},
            {"id": "bar", "type": "rect", "x": 8, "y": 56, "width": 144, "height": 16, "color": 2016, "filled": True},
        ]},
        {"id": "status", "background": 2113, "widgets": [
            {"id": "status", "type": "text", "x": 8, "y": 36, "text": "等待Python更新", "color": 65504},
        ]},
    ],
    "images": [],
}

with Robot(port=PORT) as robot:
    robot.display.set(panel="st7735s_128x160", sck=4, mosi=5, cs=15, dc=7, rst=6, backlight=16, rotation=1)
    robot.start()
    robot.pages.upload(PROJECT if PROJECT.is_file() else SAMPLE_PAGE)
    robot.pages.show('home')
    robot.pages.text('status', 'Python更新成功')
    print(robot.pages.info())
    robot.wait(5)

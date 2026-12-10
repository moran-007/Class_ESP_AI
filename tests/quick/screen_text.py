'''
Author: 陌
Date: 2026-11-08 21:30:18
LastEditors: 陌
LastEditTime: 2026-11-14 18:46:10
'''
from ai_robot import Program, Robot

PORT = "COM5"

program = Program()
program.display.set(
    panel="st7735s_128x160",
    SCL=4, SDA=5, CS=15, DC=7, RES=6, BLK=16,
    rotation=1
)

for title in ("屏幕测试", "屏幕测试2"):
    program.display.fill("black")  # Program用fill代替clear
    program.display.text("AI Maker", x=8, y=8, color="cyan")
    program.display.text(title + "\n你好，创客！", x=8, y=28)
    program.display.rect(
        8, 68, 105, 28,
        color=(155, 88, 99), filled=True
    )
    program.display.line(8, 108, 112, 108, color="yellow")
    program.wait(30)  # 保存为板端等待步骤，不在电脑上等待

with Robot(port=PORT) as robot:
    robot.program.save(program, loop=True, autostart=True)

print("已固化。按RESET或重新接电，两页画面将每30秒切换。")
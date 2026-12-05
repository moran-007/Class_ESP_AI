"""默认仅打印模型；ACTION='save' 会备份并替换板上固化程序，不立即执行。"""
from datetime import datetime, timezone
import json
from pathlib import Path

from ai_robot import Program, Robot

PORT = "AUTO"
ACTION = "model"  # model：只看模型；save：保存并启用下次开机执行。


def page1(page):
    page.display.fill("black")
    page.display.text("第1页：运行秒数", x=8, y=8, color="cyan")
    page.display.value("count", x=8, y=40, width=140, height=20)


def page2(page):
    page.display.fill("blue")
    page.display.text("第2页：静态页面", x=8, y=8)
    page.display.text("计数仍在后台继续", x=8, y=40)


def page3(page):
    page.display.fill("black")
    page.display.text("第3页：同一个变量", x=8, y=8, color="yellow")
    page.display.value("count", x=8, y=40, width=140, height=20, color="green")


def build_program():
    flow = Program()
    # 按实际屏幕和接线修改；本例旋转后的画布为160×128。
    flow.display.set(panel="st7735s_128x160", SCL=4, SDA=5,
                     CS=15, DC=7, RES=6, BLK=16, rotation=1)
    flow.variables.integer("count", start=0, step=1, interval=1)
    flow.pages.define(1, page1)
    flow.pages.define(2, page2)
    flow.pages.define(3, page3)
    # 页面函数已经成为布局数据；这里生成将来由板端运行的主流程。
    for page_number in (1, 2, 3):
        flow.pages.show(page_number)
        flow.wait(3)
    return flow


def main():
    flow = build_program()
    if ACTION == "model":
        print(json.dumps(flow.to_dict(), ensure_ascii=False, indent=2))
        return
    if ACTION != "save":
        raise ValueError("ACTION 只能是 model 或 save")
    with Robot(port=PORT) as robot:
        if robot.get_info()["capabilities"].get("standalone_page_program") is not True:
            raise ValueError("请先经USB安装支持固化页面的0.9.0教学固件")
        if robot.program.info()["saved"]:
            previous = robot.program.download()
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backup = Path(f"program-before-pages-{stamp}.json")
            backup.write_text(json.dumps(previous, ensure_ascii=False, indent=2), encoding="utf-8")
            print("之前的固化程序已备份：", backup.resolve())
        print(robot.program.save(flow, loop=True, autostart=True))
    print("保存完成。重新上电后每3秒切换一页，计数跨页继续；重启从0开始。")


if __name__ == "__main__":
    main()

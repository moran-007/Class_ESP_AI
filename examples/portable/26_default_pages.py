"""默认只打印预置页模型；ACTION='save'会备份并替换固化程序，不立即执行。"""
from datetime import datetime, timezone
import json
from pathlib import Path

from ai_robot import Program, Robot

PORT = "AUTO"
ACTION = "model"


def my_page2(page):
    page.display.fill("black")
    page.display.text("自定义第2页", x=8, y=8, color="cyan")
    page.display.text("替换默认状态页", x=8, y=40)


def my_page4(page):
    page.display.fill("black")
    page.display.text("新增第4页", x=8, y=8, color="yellow")
    page.display.value("count", x=8, y=40, width=140, height=20)


def build_program():
    flow = Program()
    flow.display.set(panel="st7735s_128x160", SCL=4, SDA=5,
                     CS=15, DC=7, RES=6, BLK=16, rotation=1)
    flow.variables.integer("count", start=0, step=1, interval=1)
    flow.pages.defaults(variable="count", title="我的机器人", status="准备就绪")
    flow.pages.define(2, my_page2, replace=True)
    flow.pages.define(4, my_page4)
    for page_number in (1, 2, 3, 4):
        flow.pages.show(page_number)
        flow.wait(2)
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
            backup = Path(f"program-before-defaults-{stamp}.json")
            backup.write_text(json.dumps(previous, ensure_ascii=False, indent=2), encoding="utf-8")
            print("之前的固化程序已备份：", backup.resolve())
        print(robot.program.save(flow, loop=True, autostart=True))
    print("已保存。重新上电后循环调用默认页、替换页和新增页。")


if __name__ == "__main__":
    main()

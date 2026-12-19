"""只接开发板。默认备份旧 Program，再安装一次蓝灯开机流程。
需找回旧流程时把 ACTION 改为 restore，读回核对后按备份的启动策略执行。
"""

import json
from pathlib import Path

from ai_robot import Program, Robot

PORT = "COM5"
ACTION = "install"  # install 或 restore。
BACKUP = Path.home() / "ai_maker_program_backup.json"
COLOR = "blue"
BRIGHTNESS = 8
ON_SECONDS = 4

if ACTION == "install":
    flow = Program()
    flow.led.color(COLOR, brightness=BRIGHTNESS)
    flow.wait(ON_SECONDS)
    flow.led.off()
    auto, loop = True, False
elif ACTION == "restore":
    backup = json.loads(BACKUP.read_text(encoding="utf-8"))
    flow = Program.from_dict(backup["program"])
    auto, loop = backup["enabled"], backup["loop"]
else:
    raise ValueError("ACTION 须为 install 或 restore。")

with Robot(port=PORT) as robot:
    if ACTION == "install" and robot.program.info()["saved"]:
        with BACKUP.open("x", encoding="utf-8") as file:
            json.dump(robot.program.download(), file, ensure_ascii=False, indent=2)
        print("旧程序备份", BACKUP)
    # 替换当前 Program。install 模式会在有旧程序时先备份。
    robot.program.save(flow, autostart=auto, loop=loop)
    saved = robot.program.download()
    if saved["program"] != flow.to_dict() or saved["enabled"] != auto or saved["loop"] != loop:
        raise RuntimeError("Program 恢复或写入后，读回内容不一致。")
    print("Program 读回一致，开机自启", saved["enabled"])

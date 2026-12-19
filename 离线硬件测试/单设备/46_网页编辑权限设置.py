"""给自己的板载网页设置管理令牌，运行时隐蔽输入。本例核对已启用编辑权限，
重启后固化流程检查网页服务。同一局域网在页面打开编辑模式核对权限。
"""

from getpass import GetPassWarning, getpass
from warnings import catch_warnings, simplefilter

from ai_robot import Program, Robot

PORT = "COM5"
LINK_TIMEOUT = 25
RESULT_SECONDS = 6

with catch_warnings():
    simplefilter("error", GetPassWarning)
    token = getpass("新网页管理令牌（16～64 个英文字母、数字、下划线或连字符）：")
if not token:
    raise SystemExit("令牌须非空，本次没有向设备写入设置。")

flow = Program()
flow.test.network("web", timeout=LINK_TIMEOUT)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 新令牌将替换板载网页的现有令牌。回执只读取权限状态。
    robot.web.configure(enabled=True, token=token)
    status = robot.web.status()
    if not status["enabled"] or not status["editable"]:
        raise RuntimeError("网页编辑权限未启用。")
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

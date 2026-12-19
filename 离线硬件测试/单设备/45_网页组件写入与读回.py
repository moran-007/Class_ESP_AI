"""已配网的开发板。通过 USB 更新并读回网页标题和组件顺序。
重启时板内检查网页服务；绿灯后，在同一局域网打开页面核对保存的布局。
"""

from ai_robot import Program, Robot

PORT = "COM5"
TITLE = "单板离线测试"
WIDGETS = [
    {"type": "status", "label": "本板状态"},
    {"type": "program", "label": "固化流程"},
]
LINK_TIMEOUT = 25
RESULT_SECONDS = 6

flow = Program()
flow.test.network("web", timeout=LINK_TIMEOUT)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会写入板载网页开关和布局。
    robot.web.configure(enabled=True)
    robot.web.set_dashboard(title=TITLE, widgets=WIDGETS)
    if robot.web.dashboard() != {"title": TITLE, "widgets": WIDGETS}:
        raise RuntimeError("网页布局读回不一致。")
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

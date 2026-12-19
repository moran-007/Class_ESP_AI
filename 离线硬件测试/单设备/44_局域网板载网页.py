"""开发板已保存可用的 Wi-Fi。本例开启板载网页并保存开机检查。
重启后板端网页服务可用时亮绿灯。同一局域网可打开开发板 IPv4 验证页面。
"""

from ai_robot import Program, Robot

PORT = "COM5"
LINK_TIMEOUT = 25
RESULT_SECONDS = 6

flow = Program()
flow.test.network("web", timeout=LINK_TIMEOUT)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 网页开关会掉电保存。省略令牌可保留现有编辑设置。
    robot.web.configure(enabled=True)
    status = robot.web.status()
    if not status["enabled"]:
        raise RuntimeError("板载网页开关读回异常。")
    if status["ip"]:
        print(f"网页地址 http://{status['ip']}，重启后以路由器分配的地址为准。")
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))

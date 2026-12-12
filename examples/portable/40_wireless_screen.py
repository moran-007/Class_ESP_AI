"""会切换从机屏幕和文字；复用已保存页面/接线，退出后释放控制，不覆盖保存内容。"""
from ai_robot import Robot

MASTER_PORT = "COM5"
SLAVE_IP = None  # None复用板上当前配对；填IP时显式核对该目标，不重新配对。
PAGE_IDS = ("home", "status")
TEXT_WIDGET = "status"  # 两页都已有的文字控件 ID。
MESSAGE = "主机发来的文字"
PAUSE_SECONDS = 3
HOLD_SECONDS = 20  # 最后一屏停留时间；Ctrl+C 可提前结束。


def main(port=MASTER_PORT, slave_ip=SLAVE_IP, pages=PAGE_IDS,
         widget=TEXT_WIDGET, message=MESSAGE, pause=PAUSE_SECONDS, hold=HOLD_SECONDS):
    with Robot(port=port, timeout=4) as master:
        if slave_ip is not None:
            master.ip1(slave_ip, port=master.wireless.status()["port"])
        if master.get_status()["maintenance"]:
            raise ValueError("主机在维护模式，请先通过本机 USB 显式准备")
        with (master.从机(1) if slave_ip is not None else master.从机()) as slave:
            status = slave.get_status()
            if status["maintenance"]:
                raise ValueError("从机在维护模式，请先通过从机 USB 显式准备")
            screen = status["display"]
            saved = slave.pages.info()
            if (screen["width"], screen["height"]) == (saved["width"], saved["height"]):
                available = saved["page_ids"]
                if any(page not in available for page in pages):
                    raise ValueError(f"从机保存的页面为 {available}，请按实际情况修改 PAGE_IDS")
                for page in pages:
                    print("切换页面：", slave.pages.show(page))
                    print("发送页面文字：", slave.pages.text(widget, message))
                    master.wait(pause)
            else:
                print(f"保存页为{saved['width']}×{saved['height']}，屏幕为"
                      f"{screen['width']}×{screen['height']}；跳过保存页切换，继续直接显示文字。")
            slave.display.begin()
            slave.display.clear("black")
            print("直接发送文字：", slave.display.text(message, x=4, y=12, color="cyan"))
            master.wait(hold)
    print("无线屏幕指令已应答；请观察从机屏幕，回执不等于实物确认。")


if __name__ == "__main__":
    main()

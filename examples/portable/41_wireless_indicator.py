"""保存两板专用连接灯并退出维护：默认 RGB 互通绿常亮、信息交互蓝闪、失联熄灭。

先完成双板配对；默认自定义颜色需两板均支持 wireless_indicator_colors（dev.6起）。
颜色名同 led.color：red/green/blue/yellow/white/off，按 BRIGHTNESS 生成通道值；
也可填 (红, 绿, 蓝) 元组，每项整数 0～32，等同 led.set 的绝对值，不再缩放。
这里复用颜色解析，不调用 led.color/set 发临时灯光动作。两色均设 None 可使用
原 wireless_indicator 固件的绿/蓝默认值，不发送新颜色字段。
RGB 启用后独占板载灯；普通 led 操作前须先配置 off。GPIO 也会独占所选
引脚：高电平点亮，外接 LED 经限流电阻接 GND；不要使用已有外设占用的脚。
GPIO 灯只用亮灭和闪烁表示状态，不显示 RGB 颜色。
两板上电后独立探测，退出电脑后仍检测；旧对端无 ProbeAck 时保持离线。
进入维护会停止原输出，保留已有屏幕接线、页面和 Program，不改写它们。
"""

from ai_robot import Robot, UnsupportedCapability

MASTER_PORT = "COM5"
SLAVE_PORT = "COM4"
INDICATOR = "rgb"  # rgb / gpio / off；off 释放连接灯占用。
INDICATOR_PIN = 12  # 仅 gpio 模式使用，改为本板实际空闲 GPIO。
BRIGHTNESS = 8  # 仅 rgb 模式使用，整数 1～32。
CONNECTED_COLOR = "green"  # 持续互通颜色；也可填 (0, 8, 0)。
TRAFFIC_COLOR = "blue"  # 信息交互闪烁颜色；也可填 (0, 0, 8)。


def main(master_port=MASTER_PORT, slave_port=SLAVE_PORT, indicator=INDICATOR,
         indicator_pin=INDICATOR_PIN, brightness=BRIGHTNESS,
         connected_color=CONNECTED_COLOR, traffic_color=TRAFFIC_COLOR):
    if not all(isinstance(value, str) and value.strip()
               and value.strip().casefold() != "auto" for value in (master_port, slave_port)):
        raise ValueError("请明确填写主机和从机的两个不同 COM 端口，不能使用 AUTO")
    if master_port.strip().casefold() == slave_port.strip().casefold():
        raise ValueError("主机与从机不能使用同一个 COM 端口")
    if indicator not in ("off", "rgb", "gpio"):
        raise ValueError("INDICATOR 必须为 rgb、gpio 或 off")
    options = {"mode": indicator}
    if indicator == "rgb":
        if type(brightness) is not int or not 1 <= brightness <= 32:
            raise ValueError("BRIGHTNESS 必须为 1～32 的整数")
        options["brightness"] = brightness
        options.update(connected_color=connected_color, traffic_color=traffic_color)
    elif indicator == "gpio":
        if type(indicator_pin) is not int or not 0 <= indicator_pin <= 48:
            raise ValueError("INDICATOR_PIN 必须为 0～48 的整数，并由固件检查占用与保留脚")
        options["pin"] = indicator_pin

    with Robot(port=master_port.strip()) as master, Robot(port=slave_port.strip()) as slave:
        master_state, slave_state = master.wireless.status(), slave.wireless.status()
        if master_state["role"] != "master" or slave_state["role"] != "slave":
            raise RuntimeError("端口角色不符：MASTER_PORT 必须连接 master，SLAVE_PORT 必须连接 slave")
        capabilities = [board.get_info().get("capabilities", {}) for board in (master, slave)]
        if any(value.get("wireless_indicator") is not True for value in capabilities):
            raise UnsupportedCapability("请先将两板均升级到支持 wireless_indicator 的专用固件")
        if indicator == "rgb" and (connected_color is not None or traffic_color is not None):
            if any(value.get("wireless_indicator_colors") is not True for value in capabilities):
                raise UnsupportedCapability("自定义颜色需两板均支持 wireless_indicator_colors；请升级两板专用固件")
        try:
            master.maintenance.enter()
            slave.maintenance.enter()
            master_saved = master.wireless.configure_indicator(**options)
            slave_saved = slave.wireless.configure_indicator(**options)
        except BaseException:
            print("连接灯配置未完成，可能只有一板保存；已进入维护的板保持维护。"
                  "处理错误后重新运行本文件，不自动回滚或启动。")
            raise

        print("主机连接灯保存：", master_saved)
        print("从机连接灯保存：", slave_saved)
        # 仅两板保存都成功后显式退出维护；无需 RESET，不改屏幕或 Program。
        master.start()
        slave.start()
        print("主机无线状态：", master.wireless.status())
        print("从机无线状态：", slave.wireless.status())

    print("USB 会话已关闭，无需复位。两板保持供电，退出电脑后仍独立检测连接；"
          "刚退出维护时可能尚未收到探测回执，请观察连接灯。")
    return {"master": master_saved, "slave": slave_saved}


if __name__ == "__main__":
    main()

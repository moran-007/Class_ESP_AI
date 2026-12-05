# 代码内配置版短示例

示例直接导入 `ai_robot`。串口设置写在文件开头的 `PORT`，默认 `"AUTO"`。有多个 USB 串口时填实际端口，如 `"COM5"`。复制任意一项到自己的目录，用已安装 SDK 的 Python 运行即可。[安装方法](../../docs/跨电脑安装与直接导入_V0.5.md)

在完整工程内，可双击 `运行示例.cmd` 选择一项，或用项目 `.venv/Scripts/python.exe` 运行单个文件。图像和 Turtle 使用 `[drawing]` 扩展，Turtle 还需要 Tcl/Tk。

| 文件 | 所需设备与效果 |
|---|---|
| `01_info.py` | 只需USB；打印设备、状态、保存配置和GPIO能力/占用 |
| `02_rgb.py` | 只需USB；板载RGB先黄后自定义颜色 |
| `03_led.py` | 外接LED与限流电阻；按本文件GPIO亮灭 |
| `04_button_led.py` | 按钮接button GPIO/GND，LED接led GPIO；按下亮、松开灭，持续15秒 |
| `05_adc.py` | 合规3.3V域模拟信号接adc GPIO并共地；读取原始计数 |
| `06_pwm.py` | LED与限流电阻接pwm GPIO/GND；1kHz占空比调光 |
| `07_servo.py` | 舵机信号按本文件pin，匹配的独立电源并共地；保存校准后立即发送90°，首次卸下连杆 |
| `08_screen.py` | 按本文件参数接ST7735S/ST7789；中文、矩形与线段 |
| `09_pages.py` | 用 160×128 示例页替换板上页面包。单独复制脚本时使用内置页面。 |
| `10_turtle.py` | 标准库Turtle电脑画图，点击发送才连接并配置屏幕 |
| `11_image.py` | Pillow绘制圆形并等比适配整屏，显示10秒 |
| `12_multi_parts.py` | 无with：屏幕+SG90+按钮+RGB，同一次连接，try/finally关闭 |
| `13_display_fps.py` | 位置参数设置IO，发送10帧图片并测电脑端完成速度；不是面板扫描率 |
| `14_turtle_top_setup.py` | 开头Robot/set/start，之后绘图，finish复用同一连接，关窗统一关闭 |

使用 SDK 0.9.0 和教学固件 0.8.0。屏幕丝印别名和位置参数顺序见 [set 与刷新帧率说明](../../docs/set接口_丝印对照与刷新帧率.md)。

每次只运行一项。03～09、11的运行表示已完成接线；会退出维护并使用相关输出。关闭会话停止临时输出；启用默认页时恢复该页。舵机信号释放不等于切断电源。当前保存的屏幕/舵机映射仍占用对应引脚，普通GPIO若冲突会报错，需先检查 `list_pins()`。

想集中管理接线时，使用 [统一配置版](../guide_shared/README.md)。AI 按键录音见 [AI 测试](../ai/README.md)。[代码内配置说明](../../docs/代码内配置与最小示例.md) · [SDK 函数手册](../../docs/SDK函数说明与示例_V0.6.md)

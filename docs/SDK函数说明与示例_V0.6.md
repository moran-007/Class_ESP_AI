# Class_ESP_AI SDK 库参考手册

本手册按用途组织 `ai_robot` 的公开入口、设备对象、数据类型与错误，记录方法签名、返回值、能力条件和可复制示例。配线、安装与完整操作流程见 [开发指南](开发指南.md)。

版本基准为本分支源码 SDK `0.18.0+distributed.2` 和 N16R8 通用固件源码 `0.12.0-dev.21`。文中的旧版本号标注能力引入、兼容接口或当时的测试版本。使用某一板端功能前，以 `robot.get_info()["capabilities"]` 的回报判断可用性。SDK 导入名为 `ai_robot`。 [dev.20 预发布](https://github.com/moran-007/Class_ESP_AI/releases/tag/firmware-0.12.0-dev.20)

目录采用「功能类别 → 接口、类或专题」的组织方式。 [Python 标准库参考目录](https://docs.python.org/zh-cn/3/library/index.html)

电脑摄像头和静态图片的 USB 屏幕巡检组合使用现有 `Vision` 模型资源、`Robot.display` 和会话映射，脚本需要屏幕板声明 `session_pin_claims`。 [巡检参数与接线](../tests/modules/pc_vision_screen/README.md)

## 通用总线、编码器与 CAM 反馈

| 接口 | 参数、返回与前提 |
|---|---|
| `robot.i2c.set(sda, scl, *, frequency=100000)` | 10 kHz～400 kHz，需 `i2c` 能力。声明会话 GPIO 并返回 `configured`、`physical_verified`。 |
| `robot.i2c.transfer(address, *, write=b"", read=0)` | 7 位地址 `0x08..0x77`，`write` 为 `bytes` 或 `bytearray`，`read` 为长度，各最多 64 字节。返回 `bytes`。 |
| `robot.spi.set(sck, miso, mosi, cs, *, frequency=1000000, mode=0)` | 10 kHz～8 MHz，模式 0～3，MSB 优先，CS 低有效；需 `spi`。 |
| `robot.spi.transfer(data)` | 1～64 字节，每次事务返回收到的同长度 `bytes`。 |
| `robot.uart.set(tx, rx, *, baudrate=9600)` | 9600～1000000 baud，8N1，需 `uart`。 |
| `robot.uart.write(data)` / `read(size=64)` | 每次 1～64 字节，写返回本次接受的字节数，读返回当前已有数据。写入缓冲不足报 `DEVICE_BUSY`。 |
| `robot.encoder.set(a, b, *, filter_ns=1000)` | `0..10000` ns 毛刺过滤，0 关闭；需 `encoder`。A/B 两相四倍频，A 领先 B 为正。 |
| `robot.encoder.read()` / `clear()` | 返回有符号整数计数，或返回 `cleared` 回执。速度按单位时间计数及每圈总计数计算。 |
| `i2c/spi/uart/encoder.release()` | 返回 `released`。重复释放可成功，清理失败应重试。 |
| `read_camera_frame(host, *, port=80, timeout=6.0)` | 显式局域网 IPv4、端口 1～65535、总网络时限 `(0, 30]` 秒。读取已有 CAM 固件的单帧 JPEG，返回 `Frame`，图像解码需要 Pillow。 |
| `VisionGate(label_map, *, stable_frames=3, max_age=1.0)` | 声明类别到应用值的字符串映射及新鲜度要求。`update(frame, result)` 通过时返回映射值，否则返回 `None`；`reset()` 清除连续样本状态。该对象只评估结果，不发送硬件命令。 |

GPIO 编号和参数为整数。SDK 校验失败抛 `ValueError`，缺少固件能力抛 `UnsupportedCapability`。板端资源冲突、非法操作或驱动故障抛 `DeviceError`。CAM 超时为 `RequestTimeout`，网络 I/O 为 `ConnectionLostError`，非法 HTTP 帧为 `ProtocolError`。参考 [接线、示例与归档无线流程](开发指南.md#通用通信到自主反馈本地扩展)。

普通电脑可用[一条安装指令](跨电脑安装与直接导入_V0.5.md)同时安装SDK、十二课堂和全部Python依赖，允许系统Python全局安装，导入方式和下列API不变；无需先拉取仓库或使用本项目环境。

## 分类目录

- [概述与调用约定](#概述与调用约定)
  - [安装、连接及组合顺序](#安装连接及组合顺序) — 环境安装和外设调用顺序
  - [推荐命名与兼容别名](#推荐命名与兼容别名) — 常用动作的新旧名称
- [设备会话与传输](#设备会话与传输)
  - [Robot — 连接与设备会话](#robot--连接与设备会话) — 构造、只读、查询、心跳和关闭
  - [异常及传输扩展](#异常及传输扩展) — USB 传输接口和异常处理
- [引脚、执行器与显示接口](#引脚执行器与显示接口)
  - [Robot.digital、Robot.analog 与 Robot.pwm](#robotdigitalrobotanalog-与-robotpwm) — 数字、模拟输入及 PWM 参数
  - [Robot.servo 与 Robot.led](#robotservo-与-robotled) — 舵机位置与 RGB 颜色
  - [Robot.motor、Robot.stepper 与 Robot.esc](#robotmotorrobotstepper-与-robotesc) — 三类执行器的信号、状态及停止行为
  - [Robot.display — 屏幕与绘图](#robotdisplay--屏幕与绘图) — 面板、文字、图形、位图和背光
  - [Robot.display.rotation — 运行时方向](#robotdisplayrotation--运行时方向) — 本地及远端方向、尺寸和回执
  - [ai_robot.turtle 与绘图工具](#ai_robotturtle-与绘图工具) — 电脑画布和图片提交
- [多媒体服务](#多媒体服务)
  - [Robot.camera — CAM 板载相机与卡槽](#robotcamera--cam-板载相机与卡槽) — 主机设置、USB 或 Wi-Fi 取帧与脱机网页
  - [ESP32 屏幕接收 CAM](#esp32-屏幕接收-cam) — 接收端设置、状态、帧率和 SPI 测速
  - [Robot.audio — I²S 录音和播放](#robotaudio--i²s-录音和播放) — 音频接线、格式与生命周期
  - [AudioClip — PCM、WAV 与网络音频](#audioclip--pcmwav-与网络音频) — 音频格式、文件及本地和网关数据
- [文件与数据持久化](#文件与数据持久化)
  - [Robot.sd — SDMMC 只读探测](#robotsd--sdmmc-只读探测) — 容量、首扇区与板载卡槽
  - [Robot.sd — 测试文件与媒体显示](#robotsd--测试文件与媒体显示) — 目录、上传、读取、校验及中继显示
  - [Robot.maintenance 与 Robot.config](#robotmaintenance-与-robotconfig) — 维护状态、修订号与保存
  - [Robot.pages — 页面保存和启动页](#robotpages--页面保存和启动页) — 页面包、显示和临时控件文字
- [板端程序与自动执行](#板端程序与自动执行)
  - [Program — 构建板端流程](#program--构建板端流程) — 流程动作、条件和序列化
  - [Robot.program — 保存、控制和查询](#robotprogram--保存控制和查询) — 运行控制和保存状态
  - [固化硬件自检](#program-hardware-test-api) — 脱机测试音频、SD、相机和网络
  - [Robot.program — 同步录制动作](#robotprogram--同步录制动作) — 录制开始、结束和取消
  - [板端持续累加显示](#板端持续累加显示) — 计数器参数与流程约束
  - [固化页面与后台变量](#固化页面与后台变量) — 页面定义、变量条件、流程及持久化
- [网络、网页与设备间通信](#网络网页与设备间通信)
  - [Robot.wifi — USB 配网](#robotwifi--usb-配网) — 连接试用、保存和查询
  - [Robot.clock — 板端网络时间](#robotclock--板端网络时间) — NTP、时区和校时状态
  - [板载网页与相机配置](#板载网页与相机配置) — Robot.web、相机引脚配置与 HTTP 路径
  - [分布式角色、请求和事件](#分布式角色请求和事件) — 角色切换、双向请求与事件
  - [Robot.wireless — 无线主从引脚与屏幕](#robotwireless--无线主从引脚与屏幕) — 配对、编号、远端屏幕和连接灯
    - [无线编号简写](#无线编号简写)
    - [从机屏幕运行时接口](#从机屏幕运行时接口)
    - [持续互通指示](#持续互通指示)
    - [自选连接灯颜色](#自选连接灯颜色)
- [视觉识别、训练与 AI 网关](#视觉识别训练与-ai-网关)
  - [AI 实验室、模型与识别函数](#ai-实验室模型与识别函数) — 实验界面、图像、手势和自训模型
  - [VoiceClient 与 Robot.ai — AI 网关](#voiceclient-与-robotai--ai-网关) — 电脑端文字、音频、任务等待与录音
  - [Robot.ai — 脱机语音助手](#robotai--脱机语音助手) — 板端独立问答的配置及状态
- [公共数据类型与异常](#公共数据类型与异常)
  - [可导入的数据类型](#可导入的数据类型) — 相机、音频、识别和执行结果
  - [异常与处理方式](#异常与处理方式) — 本地校验、设备回执和请求超时
- [测试、示例与验证](#测试示例与验证)
  - [测试位置与验收](#测试位置与验收) — 软件测试、固件版本和实物证据

## 概述与调用约定

使用同一个解释器安装 SDK 和运行示例。首次连接可单独查询设备。旧写法仍可在其兼容条件下使用。

<a id="1-安装连接及组合顺序"></a>

### 安装、连接及组合顺序

使用 Python 3.11 或以上。Windows 可通过 [安装Python环境.cmd](../安装Python环境.cmd) 安装当前分支源码。使用自有虚拟环境时，在仓库根目录运行 `python -m pip install -e ./sdk/python`。旧版 SDK 的 wheel 适用各自的兼容范围。Turtle 窗口还需要 Python 的 Tcl/Tk。 [跨电脑安装](跨电脑安装与直接导入_V0.5.md)

```python
from ai_robot import Robot

with Robot(port="COM5", read_only=True) as robot:
    info = robot.get_info()
    print(info["firmware_version"], info["capabilities"])
```

不强制with，等价管理方式是创建Robot后用try/finally执行close。COM5改为当前电脑实际端口；AUTO只接受唯一USB候选，不扫描探测全部串口。`Robot("COM5")`不是正确缩写，因为第一个位置参数是connection。

声明 `session_pin_claims=true` 的固件采用会话引脚管理。控制会话从空外设声明开始，`display.set()`、`servo.set()` 和 `audio.set()` 为这次运行申请资源。配置冲突先返回 `RESOURCE_CONFLICT`。显式保存使用相应的 `configure()`，旧接线定义可以单独查询。 [规则与迁移](主分支引脚规则同步.md)

推荐顺序仍为 **audio/display/servo.set → robot.start → digital/analog/pwm.set → 动作**；新固件也可先设置普通GPIO，再添加无冲突外设。`start()`必要时退出维护并初始化屏幕/音频，不移动舵机。旧固件没有此能力，SDK沿用先配置映射并保持维护的旧流程，所有外设set仍须放在start前。多外设共用一个Robot。完整示例：[48_session_pins.py](../examples/portable/48_session_pins.py)。

```python
from ai_robot import Robot

robot = Robot(port="COM5")
try:
    robot.audio.set(bclk=42, ws=41, din=21, dout=40, sd=39, volume=20)
    robot.start()
    robot.digital.set(pin=2, mode="input_pullup")
    robot.wait(0.2)
    clip = robot.audio.record(seconds=3)
    clip.to_wav("recording.wav")
    print(clip.levels)
    robot.audio.play(clip)
finally:
    robot.close()
```

示例运行即使用外设，先完成供电、共地、接线并按实际IO修改。麦克风与功放不能直接用GPIO供电。本轮实物收音和听感待用户接线确认；回执成功不等于实物验收。

<a id="091-推荐命名"></a>

### 推荐命名与兼容别名

新名称与原接口共用参数、校验和回执。右栏给出兼容写法。

| 用途 | 推荐调用示例 | 原调用示例 |
|---|---|---|
| 板载 RGB | `robot.led.set_color("yellow")`、`robot.led.set_rgb(red=12)` | `robot.led.color("yellow")`、`robot.led.set(red=12)` |
| PWM | `robot.pwm.set_duty(17, 35)` | `robot.pwm.write(17, 35)` |
| 屏幕绘图 | `robot.display.draw_text("你好", 8, 8)`、`draw_rect(8, 32, 40, 16)`、`draw_line(8, 60, 110, 60)`、`draw_bitmap(0, 0, 1, 1, b"\xf8\x00")`、`draw_image("photo.png")` | `text("你好", 8, 8)`、`rect(8, 32, 40, 16)`、`line(8, 60, 110, 60)`、`bitmap(0, 0, 1, 1, b"\xf8\x00")`、`image("photo.png")` |
| 背光 | `robot.display.set_brightness(40)` | `robot.display.brightness(40)` |
| 页面 | `robot.pages.set_text("status", "就绪")`、`robot.pages.set_startup("home", enabled=True)` | `robot.pages.text("status", "就绪")`、`robot.pages.startup("home", enabled=True)` |
| 板端动作录制 | `robot.program.start_recording()`、`finish_recording()`、`cancel_recording()` | `robot.program.begin()`、`end()`、`cancel()` |
| Wi-Fi | `robot.wifi.provision(ssid, password)`、`list_connected()`、`forget_network()` | `robot.setwifi(ssid, password)`、`listwifi()`、`clearwifi()` |
| AI 凭据 | `ai.set_device_id(device_id)`、`ai.set_token(token)`，可用于 `VoiceClient` 或 `robot.ai` | `ai.AIID(device_id)`、`ai.AItoken(token)` |
| AI 录音 | `robot.ai.start_recording()`、`robot.ai.finish_recording()` | `robot.ai.record_start()`、`robot.ai.record_end()` |

在 `Program` 构建器中，`flow.led.set_color("red")`、`flow.led.set_rgb(red=12)`、`flow.pwm.set_duty(17, 35)`、`flow.display.draw_text("你好", 8, 8)`、`flow.display.draw_rect(8, 32, 40, 16)`、`flow.display.draw_line(8, 60, 110, 60)`、`flow.display.set_brightness(40)` 也生成原有的板端动作。

## 设备会话与传输

通过 `Robot` 打开 USB 会话并获取能力说明。只读连接提供状态查询。控制会话管理即时输出、外设初始化和持久化操作。

<a id="2-robot主接口"></a>

### Robot — 连接与设备会话

`Robot(connection="usb", port="AUTO", *, baudrate=115200, timeout=2.0, transport=None, heartbeat_interval=1.0, read_only=False)`

`port="AUTO"` 需要唯一候选串口。`read_only=True` 用来查询能力、设备状态与已保存的设置，保留进行中的板端流程。默认控制会话可初始化外设和发送动作。`timeout` 为请求等待秒数，`heartbeat_interval=None` 会停用后台心跳。`transport` 用于注入自定义传输，连接由 `Robot` 关闭。原生 USB 的 `baudrate` 参数保留接口兼容。

| 函数 | 返回及说明 |
|---|---|
| `get_info()` | dict：固件家族/版本/boot_id/板级描述/capabilities/limits；会话内重启会报连接失效 |
| `get_status()` | dict：维护、存储、显示、舵机、GPIO、页面、音频运行状态；含commanded/physical_verified边界 |
| `list_pins()` | list[dict]：GPIO能力、reserved、owner；新固件自动分页合并，调用者无需管offset |
| `start()` | 必要时退出维护，初始化本连接set请求的屏幕和音频；返回maintenance、display、audio；不自动录放或移动舵机 |
| `stop()` | 停止运行输出但保留会话/配置；不等于关闭串口，默认页通常等关闭后恢复 |
| `wait(seconds)` | None；等待期间心跳线程保持会话，通信失败会抛异常；非负有限秒数 |
| `close()` | None；结束会话、关闭串口，幂等；停止该会话的输出；适用时恢复已启用默认屏幕页 |

SDK动作不自动重发，通信失败也不自动重连。设备租约6秒；close不是切断舵机或功放电源。长时间运行靠正常心跳而不是每条动作重开串口。

<a id="11-异常及传输扩展"></a>

### 异常及传输扩展

常见异常可直接从 `ai_robot` 导入。`DeviceError` 提供板端错误码、消息和请求编号。`robot.web` 需要 `web_dashboard` 能力，`robot.ai` 提供电脑端问答和板端脱机助手配置。 [异常说明](#异常与处理方式) · [板载网页](#板载网页与相机配置) · [AI 网关](#voiceclient-与-robotai--ai-网关)

```python
from ai_robot import Robot, DeviceError, RequestTimeout

try:
    with Robot(port="COM5") as robot:
        print(robot.get_status())
except DeviceError as error:
    print(error.code, error.message)
except RequestTimeout as error:
    print(error)  # 不自动重复动作。
```

兼容性说明。自 SDK 0.13.0.dev2 起，`SerialTransport.read(0, timeout)` 返回空字节。负长度、布尔值或非法类型在读串口前抛出 `ValueError`。 [串口协议](../protocols/usb-v1.md)

旧classroom.connect便捷入口会把SDK错误转换为易读SystemExit，捕获原始异常时直接用Robot。通常不需要自行操作以下传输接口：

| 传输接口 | 合同 |
|---|---|
| `Transport` | Protocol：write(data:bytes)、read(size:int,timeout:float)->bytes、close()；由Robot串行使用 |
| `SerialTransport(port, baudrate=115200, write_timeout=2.0)` | 立即打开指定串口；实现write/read/close；通常直接让Robot创建 |

常见错误：PIN_RESERVED/RESOURCE_CONFLICT核对list_pins；MAINTENANCE_REQUIRED核对start与即时GPIO设置顺序；CONFIG_REVISION_MISMATCH重新读配置；STORAGE_ERROR保留证据、不自动擦整板；HARDWARE_ERROR需检查driver_ok/cleanup_required，失败的音频释放必须完整release恢复，不能用stop假装修复。

## 引脚、执行器与显示接口

这些对象由 `Robot` 提供，操作前应核对引脚能力及实际占用。用屏幕的有效宽高和旋转值计算绘图坐标。 [引脚与接线](开发指南.md#外设数量与引脚限制)

<a id="3-数字io模拟输入及pwm"></a>

### Robot.digital、Robot.analog 与 Robot.pwm

GPIO 参数使用整数。数字输出值为 0 或 1，按钮状态可用 `int(pressed)` 转换。未启用输出保护的引脚随会话结束释放。ADC 候选 1～20 中仍要排除系统保留脚和其他外设占用。

| 接口 | 参数/返回/前提 |
|---|---|
| `digital.set(pin, mode="input", *, pull=None, initial=None, timeout_ms=None, safe_level=None, debounce_ms=None, edge=None)` | 支持 `input/input_pullup/input_pulldown/output/output_open_drain`。`mode="input"` 时可用 `pull="none"/"up"/"down"` 选择输入偏置。返回 `pin` 和实际 `mode`，启用输出保护时另含 `timeout_ms` 和 `safe_level`。 |
| `digital.setup(...)` | `digital.set` 的别名 |
| `digital.read(pin)` | int0/1；先配置；输出模式读的是最后指令值，不是电压测量 |
| `digital.write(pin, value)` | 返回 `pin`、`value`；值为整数 `0/1`，适用于推挽和开漏。开漏 `0` 拉低，`1` 释放。 |
| `digital.release(pin)` | dict；释放该脚运行模式，不删除外设持久映射 |
| `digital.edges(pin, *, limit=8)` | 取走 1～8 个已接受边沿。dict 含 `pin`、`events`、累计 `dropped`，事件含 `edge`、`level`、`time_ms`。需先配置 `edge`。 |
| `digital.pulse_in(pin, *, level=1, timeout_us=30000)` | 在已声明的数字输入脚上测量完整高／低脉冲。level 为整数 0 或 1，timeout_us 为整数 100～30000。返回整数微秒或 `None`。 |
| `analog.set(pin)` / `analog.setup(pin)` | 配置ADC输入模式；ADC候选1～20，板端再检查保留和占用 |
| `analog.read(pin, *, samples=1, filter="mean", attenuation_db=None)` | 12 位原始计数 0～4095。先用 `analog.set()` 配置。 |
| `analog.read_mv(pin, *, samples=1, filter="mean", attenuation_db=None)` | 使用 ESP32-S3 eFuse 校准，返回整数 mV。 |
| `analog.write(pin, value)` | 抛UnsupportedCapability；当前不提供真正DAC模拟电压输出，不会伪装PWM |
| `pwm.set(pin, *, frequency=None, timeout_ms=None, safe_level=None)` | 默认 1000 Hz、0%。显式频率接受 `50～100000` 的整数 Hz，回执含 `requested_hz`、`frequency_hz`、`resolution_bits`。启用输出保护时，初始占空比按 `safe_level` 配置。 |
| `pwm.write(pin, duty)` / `pwm.set_duty(pin, duty)` | `duty` 为 `0～100` 的有限数值。旧固件使用整数。返回 `pin`、指令值 `duty`、`frequency_hz`。 |
| `pwm.set_pulse_us(pin, pulse_us)` | 写入 `0～20000` 的整数微秒高电平时间，且须不超过当前周期。返回同上，另含 `pulse_us`。 |
| `gpio.setup(pin, mode, *, initial=None, timeout_ms=None, safe_level=None, debounce_ms=None, edge=None)` | 通用入口，支持数字模式和 `pwm`，通过 `mode` 选择上下拉。 |
| `gpio.read(pin)` / `gpio.write(pin, value)` / `gpio.release(pin)` | 兼容旧数字操作，约束同digital |
| `adc.read(...)` / `adc.read_mv(...)` | 参数与对应 `analog` 方法相同。 |

PWM是高低电平占空比，不是直接模拟电压。I²S音频也不是普通PWM。`list_pins`新增digital_input/digital_output/analog_input/analog_output/pwm_output，还要结合reserved和owner判断可用性；GPIO有ADC能力不等于现在可抢占。相关接线和边界见 [IO与音频说明](数字模拟IO与音频测试_V0.5.md)。

<a id="4-舵机板载rgb"></a>

`initial` 仅接受数字输出的整数 `0` 或 `1`，推挽默认 `0`，开漏默认 `1`。开漏外接 3.3V 上拉。使用开漏或 `initial` 需要当前源码 SDK 和声明 `gpio_extended_output=true` 的固件，否则抛 `UnsupportedCapability`。`pull` 会映射为原有模式，因此当前 SDK 可以对旧教学固件使用 `pull`。参数错误抛 `ValueError`，板端保留脚、冲突和配置失败返回 `DeviceError`。新增输出选项用于 USB 实时操作。[GPIO 示例](../examples/portable/65_gpio_modes.py)

- `output_guard=true` 支持逐路 `timeout_ms` 50～6000 和 `safe_level` 0/1。超时或停止后，安全输出锁定并拒绝写入（`OUTPUT_GUARD_LATCHED`）。成功重新配置可解锁，主动释放、维护和新会话接管可释放引脚。PWM 的 0/1 对应 0%/100%。 [输出保护说明](开发指南.md#板端输出超时与安全电平)
- `gpio_input_events=true` 支持 `debounce_ms` 0～1000，`edge` 为 `"rising"`、`"falling"` 或 `"both"`。板端主循环观察变化。边沿队列容量 8，满时覆盖最旧项。脉宽从物理输入读取，等待期间可能暂停主循环的其他工作。 [数字输入与测量说明](开发指南.md#输入消抖边沿和脉宽)
- `adc_sampling=true` 支持 `samples` 1～64、`filter="mean"/"median"` 以及 `attenuation_db` 选 0、2.5、6 或 12，省略采用 12。均值与中值均取整数，遇 0.5 向上舍入。缺校准时回报 `ADC_CALIBRATION_UNAVAILABLE`。两种读取均要求普通输入，带消抖、边沿跟踪和上下拉的输入需先通过 `analog.set()` 重设。 [ADC 使用说明](开发指南.md#模拟读数)

### Robot.ir 与 Robot.ws2812

| 接口 | 参数、前提与返回 |
|---|---|
| `ir.set(pin)` | 独占一个空闲 GPIO，启用一路 IRremote 接收。需固件能力 `ir`。回执含 `configured`、`physical_verified`。 |
| `ir.read()` | 取走一条帧，返回 `{"protocol": str, "address": int, "command": int, "repeat": bool}` 或 `None`。地址和命令为无符号 16 位，协议来自解码库。 |
| `ir.release()` | 清空队列并释放驱动与引脚。成功回执 `released=True`。 |
| `ws2812.set(pin, count, *, brightness=32)` | 声明一路 1～60 颗 800 kHz GRB 外接灯带。全局亮度 0～255，启用时清为空白。需固件能力 `ws2812`。 |
| `ws2812.write(rgb)` | `bytes` 或 `bytearray`，每颗按 R、G、B 顺序共 3 字节，长度必须匹配 count。 |
| `ws2812.fill(red, green, blue)` / `off()` | 全灯同色，各分量为整数 0～255。写入回执含 `written`（像素数）及 `physical_verified=False`。 |
| `ws2812.release()` | 发送黑帧，释放 RMT 与引脚。失败报 `HARDWARE_ERROR` 并留有本次占用，可重试。 |

固件功能限本地实时会话。缺能力抛 `UnsupportedCapability`，参数错误抛 `ValueError` 或由板端返回 `INVALID_ARGUMENT`，共用 GPIO 冲突返回 `RESOURCE_CONFLICT`。 [供电接线与示例](开发指南.md#红外遥控接收和外接-ws2812-灯带) · [分层验证记录](verification.md#输出保护输入采样与红外灯带)

### TRIG/ECHO 测距

| 接口 | 参数/返回/前提 |
|---|---|
| `ultrasonic.measure_cm(trigger_pin, echo_pin, *, timeout_us=30000)` | 两个不同、未占用且实际可用的 GPIO 号。`timeout_us` 为 `1000～30000` 的整数，包含等待和接收。返回估算厘米值 `float`，ECHO 初始为高或未收到完整回波时返回 `None`。 |

需要当前源码 SDK 和 `ultrasonic=true` 教学固件，需要控制会话且已退出维护。SDK 参数错误抛 `ValueError`，固件缺少能力抛 `UnsupportedCapability`，板端错误抛 `DeviceError`，非法回执抛 `ProtocolError`。每次调用后释放两脚，连续触发间隔至少 60 ms。US-100 使用 3.3V 脉冲模式，5V HC-SR04 的 ECHO 需降压。完整接线和限制见 [开发指南](开发指南.md#trigecho-超声波测距)及 [测距示例](../examples/portable/64_ultrasonic.py)。

### Robot.servo 与 Robot.led

| 接口 | 参数及含义 |
|---|---|
| `servo.set(pin, *, name="test", min_angle=30, max_angle=150, min_pulse_us=1000, max_pulse_us=2000)` | SG90课堂短配置；新固件声明本会话映射，只写RAM，先检查冲突、不移动、不改变维护状态；同名替换、其他当前声明保留 |
| `servo.configure(name, pin, *, min_angle=30, max_angle=150, min_pulse_us=500, max_pulse_us=2500)` | 兼容接口；新固件声明本次映射并额外保存该名称参数，保持原维护状态；旧固件保存后保持维护；默认脉宽与set不同 |
| `servo.move(device, angle)` | 逻辑名和整数角度；未声明但存在持久定义的名称在显式move时按需申请，先查冲突；角度在允许范围内；返回commanded，不提供位置反馈 |
| `servo.release(device)` | 撤销该舵机PWM，保留映射，不切断电源、不保证回90° |
| `led.color(name, brightness=16)` | red/green/blue/yellow/white/off；brightness整数0～32 |
| `led.set(*, red=0, green=0, blue=0)` | 每通道整数0～32，按安全课堂亮度限幅；不是0～255 |
| `led.off()` | 板载WS2812熄灯指令；普通GPIO高电平不能代替RGB数据帧 |

最多4个位置舵机，各用不同GPIO/名称；50Hz，角度范围0～180严格递增，脉宽500～2500µs严格递增。脉宽仍按完整0～180度线性映射，min/max_angle仅限制可发角度。独立匹配供电并共地，首次卸下连杆。RGB驱动失败会报告故障，回执不构成光学验收。

### Robot.motor、Robot.stepper 与 Robot.esc

分别要求固件能力 `motor`、`stepper` 和 `esc`，均在本地 USB 控制会话内使用。直流电机最多 2 台，步进和传统 ESC 各 1 台。引脚按用途成组独占，直流电机和 ESC 的 PWM 每路占用一个通用通道。所有整数参数使用 Python `int`，开关参数使用 `bool`。接口返回设备回执字典。

| 接口 | 参数和返回 |
|---|---|
| `motor.set(name, *, pwm_pin, dir_pin=None, in1_pin=None, in2_pin=None, enable_pin=None, enable_active_low=False, frequency=1000, timeout_ms=500, reversal_ms=20)` | 选择 PWM+DIR 或 PWM+IN1/IN2，可配独立 EN/STBY。名称以英文字母开头，最多 24 个 ASCII 字母、数字或下划线。PWM 频率 100～50000 Hz，超时 50～6000 ms，换向间隔 5～1000 ms。配置完成后电机空闲。 |
| `motor.write(name, speed)` | 有符号占空比，整数 -100～100。0 停止并取消换向，非零命令刷新同一路的输出期限。反向命令先撤掉驱动，板端间隔到期再驱动。 |
| `motor.arm(name)` / `motor.stop(name)` | `arm` 将超时锁定恢复为空闲。`stop` 将 PWM 降到零、禁用所配置的 EN/STBY，并取消待换向命令，保留配置。 |
| `motor.status(name)` | 查询 `state`、当前输出 `speed` 和请求值 `requested_speed`。状态为 `idle`、`driving`、`restarting`、`reversing`、`timed_out` 或 `fault`。 |
| `motor.release(name)` | 停止并清理该名称下的整组引脚。 |
| `stepper.set(step_pin, dir_pin, enable_pin, *, enable_active_low=True, max_speed=400, acceleration=400)` | STEP、DIR、EN 三个引脚。`max_speed` 20～2000 步/秒，`acceleration` 10～10000 步/秒²。 |
| `stepper.move(steps)` | 正负方向的相对步数，-200000～200000 内的非零整数。启动异步的板端有限步运动。运动中可用 `status()` 查询。 |
| `stepper.stop()` / `stepper.release()` | `stop` 取消余下步数并禁用驱动，`release` 另清理 STEP、DIR、EN。正常完成也禁用驱动。 |
| `stepper.status()` | 查询 `state`、`requested_steps` 和 `emitted_steps`。已发出步数来自固件记录。 |
| `esc.set(pin, *, idle_us=1000, max_us=2000, arm_ms=2000, timeout_ms=500)` | 一路单向 50 Hz 舵机式 PWM。最低脉宽 900～1500 μs，最高脉宽 1000～2200 μs 且须大于最低值。解锁等待 500～5000 ms，超时 50～6000 ms。 |
| `esc.arm()` / `esc.write(throttle)` | `arm()` 以最低油门开始解锁。检查 `status()["state"] == "armed"` 后，`write` 接受 0～100 的整数百分比。非零油门命令须在期限内续写。 |
| `esc.disarm()` / `esc.release()` | `disarm` 恢复最低油门并清除解锁状态。`release` 停止控制并清理引脚与 PWM。 |
| `esc.status()` | 查询 `state`、`throttle` 和 `pulse_us`。状态为 `disarmed`、`arming`、`armed`、`timed_out` 或 `fault`。 |

直流电机和电调的输出期限由板端定时任务检查，状态查询或会话心跳不续期。`robot.stop()`、会话关闭、租约失效和进入维护均停止运动并尝试释放整组资源。运行状态和 `physical_verified=False` 反映固件侧的进度与回执。步进完成、实际电机转速和电调是否解锁由实物观察确认。

缺少能力抛出 `UnsupportedCapability`，SDK 参数错误抛出 `ValueError`。引脚或 PWM 冲突、驱动错误及超时锁定由固件以 `DeviceError` 报告。清理失败保留引脚占用，可重试对应 `release()`。 [用途、接线与最短示例](开发指南.md#基础机器人运动控制) · [验证记录](verification.md#基础机器人运动控制)

<a id="5-屏幕丝印与图片"></a>

### Robot.display — 屏幕与绘图

支持st7735s_128x160、st7789_240x320、st7789_240x240。坐标按旋转后尺寸，整数且在范围内；文字左上角，12px字体/16px行距，不自动换行。中文受内置字体字库限制，不能假设所有Unicode字符都有字形。

| 接口 | 参数/行为 |
|---|---|
| `display.set(sck=None, mosi=None, cs=None, dc=None, rst=None, backlight=None, *, panel="st7789_240x320", rotation=1, invert=None, brightness=None, fps=None, **labels)` | 前六参数也可按位置传、别名大小写无关；新固件只在本会话声明屏幕，保持原维护状态，随后start初始化 |
| `display.configure(panel="st7789_240x320", *, sck=4, mosi=5, cs=15, dc=7, rst=6, backlight=-1, rotation=1, invert=None, brightness=None)` | 兼容明确配置；新固件先查冲突、声明并保存屏幕参数，保持原维护状态，随后显式begin；旧固件保存后保持维护 |
| `display.unconfigure()` | 新固件删除当前声明和持久屏幕定义，保留舵机，不改变维护、不停无关输出；旧固件在维护中删除 |
| `display.begin()` | 非维护时明确初始化SPI及屏幕、清黑屏；新会话未声明时按持久定义申请，冲突先报RESOURCE_CONFLICT |
| `display.fill(color="black")` / `clear(color="black")` | 清/填整屏；需已begin |
| `display.text(text, x=0, y=0, color="white")` | 1～192个UTF8字节，允许换行，不接受其他控制字符 |
| `display.rect(x, y, width, height, color="white", filled=False)` | 完整在屏内，宽高正数，filled为布尔 |
| `display.line(x0, y0, x1, y1, color="white")` | 两端坐标有效 |
| `display.bitmap(x, y, width, height, pixels)` | pixels为精确w×h×2字节RGB565大端；每块最多384像素 |
| `display.image(image_or_path, fit="contain", background="black")` | Pillow对象/本地文件，适配实际屏幕并分块；contain补边、cover居中裁剪；源图最多1600万像素 |
| `display.brightness(percent)` | 有GPIO背光才可调0～100%；无GPIO背光不提供调光 |
| `display.release()` | 关闭显示/背光/释放SPI，保留映射，维护模式可用 |

颜色支持black/white/red/green/blue/yellow/cyan/magenta、RGB565整数0～65535、或RGB三元组0～255；与板载led.set的0～32不同。set省略IO使用configure参考值，不读取另一块屏幕接线：SCK4/MOSI5/CS15/DC7/RST6/BLK=-1。BLK=-1时亮度只能100；invert默认ST7789=True/ST7735=False。

丝印：SCK/SCL/CLK/SCLK→sck，MOSI/SDA/DIN/SDI→mosi，CS/SS→cs，DC/A0/RS→dc，RST/RES/RESET→rst，BLK/BL/BACKLIGHT→backlight。每个信号只填一次，未知和供电脚名称拒绝；位置顺序不等于排针顺序。详见 [丝印/set/帧率](set接口_丝印对照与刷新帧率.md)。

fps为1～60整数或None，只限制PC display.image的帧开始上限，不设置面板扫描率，不限制text/line/rect/bitmap，不保证达到目标。image返回width/height/chunks/state/physical_verified及transfer_seconds；传输耗时不含图片缩放、限帧等待或实际扫描。图片临时显示不写NVS。

<a id="runtime-display-rotation-api"></a>

<a id="21-运行时屏幕方向sdk0130dev1--固件0120-dev1"></a>

### Robot.display.rotation — 运行时方向

| 接口/状态 | 参数、返回与限制 |
| --- | --- |
| `robot.display.rotation(value)` | value 为整数0～3，非bool；本机需 `display_rotation=True`，先 begin，沿用控制会话/维护保护 |
| `node.display.rotation(value)` | 同一本地接口；两板均需 `display_rotation=True`，且已有 `wireless_display=True` |
| 成功回执 | `state="commanded", physical_verified=False, rotation, width, height, cleared=True`；原地旋转并清黑屏，调用后重画，不进行冷初始化 |
| `get_status()["display"]` | rotation 为当前有效方向，configured_rotation 为保存方向，width/height 为有效尺寸；inactive 时使用保存方向 |

ST7789 240×320型号的0/2为240×320竖屏，1/3为320×240横屏；ST7735S仍支持0/2为128×160、1/3为160×128。相反方向的倒置效果按安装观察。仅运行态，不写NVS/接线/保存页面/Program。成功release、再次begin、关闭会话或租约到期恢复保存方向；旋转清当前页标识/临时覆盖。页面不自动重排，尺寸不符返回 `CONFIG_INVALID`，须匹配实际画布，CRC保持。缺能力 `UnsupportedCapability` 且不发送旋转请求；参数在SDK抛 `ValueError`，原始协议非法字段为 `INVALID_ARGUMENT`，驱动失败 `HARDWARE_ERROR`。回执方向/尺寸/状态等非法时抛 `ProtocolError`，动作可能已执行，需查状态；无线旋转预算1000ms，begin仍1800ms，不自动重试。

最短用法及[44示例](../examples/portable/44_wireless_screen_interactive.py)的 `/p`、`/l`、`/r0`～`/r3`、`/r`、`--rotation` 见[开发指南](开发指南.md#display-runtime-rotation)。顶部 `PORTRAIT_ROTATION=0`、`LANDSCAPE_ROTATION=3` 可改，当前快捷键竖0/横3。默认不要求新能力，选择旋转后重画最后成功文字。当前COM4由用户说明为ST7789 240×320 7针，已另经本地配置保存方向3（revision29），用户确认竖0正常、横3朝向正确；方向1虽为横屏但实物倒置。保留旧160×128页面/Program字节及启用策略，不缩放，不改Program自带映射。保存校准与运行态API不写NVS的合同分开，人工确认不改变回执 `physical_verified=False`，详见[验证记录](verification.md)。

<a id="10-包内turtle和绘图工具"></a>

### ai_robot.turtle 与绘图工具

```python
import turtle
from ai_robot import Robot
from ai_robot.turtle import finish

robot = Robot(port="COM5")
try:
    robot.display.set(panel="st7735s_128x160", SCL=4, SDA=5,
                      CS=15, DC=7, RES=6, BLK=16)
    robot.start()
    screen = turtle.Screen()
    pen = turtle.Turtle()
    pen.circle(60)
    pen.hideturtle()
    finish(screen, robot=robot)
finally:
    robot.close()
```

| 入口 | 说明 |
|---|---|
| `ai_robot.turtle.finish(screen=None, *, robot=None, port=None, **display)` | 真实Turtle窗口加发送/Enter；已有robot则复用，不能同时再传port/IO；关窗接管并关闭整条连接，包括其他输出，即使未发送 |
| `ai_robot.turtle.connect_screen(port="AUTO", **display)` | 包内屏幕上下文辅助，不读工程JSON；set、start后yield Robot，退出关闭 |
| `capture_turtle(screen)` | ai_robot.drawing；捕获可见内部画布，返回调用方负责close的Pillow图；不含按钮/桌面 |
| `send_turtle(robot, screen, **fit_options)` | ai_robot.drawing；直接捕获并调用display.image，不另建/关闭该Robot，不增加按钮 |
| `load_image(image_or_path)` | 返回有界RGBA副本，调用方负责关闭 |
| `fit_image(source, size, fit="contain", background=(0,0,0))` | 返回RGB适配图，目标每边≤320；调用方负责关闭 |
| `rgb565_strips(image)` | 迭代y/rows/RGB565大端bytes，每块≤384像素；高级渲染辅助 |

不传robot的finish在第一次发送时才连接；传已有robot时开头已连接。不能最小化后捕获。已有robot模式发送失败会关闭连接并停用按钮，需关窗修正重跑；自行建连接模式允许修正后手动再点，不自动重发。Turtle在电脑运行，板端只接收像素。

## 多媒体服务

相机和音频设备都通过 `Robot` 的属性访问。导出的 `CameraShot`、`Frame` 和 `AudioClip` 可以直接在电脑程序中处理。

<a id="cam-板载相机与卡槽"></a>

### Robot.camera — CAM 板载相机与卡槽

`robot.camera.capture()` 返回 `CameraShot`，包括解码的 RGB24 `frame`、`pixel_format`、`sensor_pid` 和 `received_bytes`。板载一位卡槽用 `robot.sd.probe_onboard()` 读取首扇区。支持的板型、调用示例、结果、失败语义及限制见[CAM 视觉节点](CAM视觉节点.md)。

| 接口 | 参数与返回 |
| --- | --- |
| `robot.camera.set(*, model="auto", format="auto", byte_order="auto", channel_order="rgb", white_balance=(1,1,1))` | 返回当前主机端的 `CameraSettings`。型号由 PID 核对，RGB565 解码接受字节序和通道顺序覆盖，RGB 增益可用于两种格式。非法参数抛 `ValueError`。 |
| `robot.camera.capture(*, format=None)` | 默认取设置的格式，显式 `format` 只覆盖一次。返回 `CameraShot`，`sensor_model` 提供按 PID 识别的型号。设置的型号不同时抛 `ProtocolError`。 |
| `robot.camera.stream(*, timeout=8.0)` | Wi-Fi 取帧上下文。需要 `camera_wifi` 能力、本地 USB 控制会话及同一可互访局域网。打开时采用当前相机设置，`stream.capture()` 返回 `CameraShot`，退出撤销端点。网络错误为 `ConnectionLostError`，格式或校验错误为 `ProtocolError`。 |
| `robot.camera.web_status()` | 读取脱机网页的 `enabled`、`active`、`ip`、`port`、`error`，支持 USB 只读会话。 |
| `robot.camera.configure_web(*, enabled)` | 通过 USB 控制会话保存布尔开关，返回与 `web_status()` 相同的字段。配置在控制会话释放后生效。错误类型为 `ValueError`（非法参数）、`UnsupportedCapability`（固件无此能力或缺少控制会话）或 `DeviceError`（设备操作失败）。 |

脱机网页需要 `camera_web` 固件能力和已保存的 Wi-Fi。浏览器访问、完整示例和限制见[脱机网页预览](CAM视觉节点.md#脱机网页预览)。

### ESP32 屏幕接收 CAM

需要通用固件 dev.15 的 `camera_display` 能力。方法在接收板调用，串口使用接收板的 COM 号。

| 接口 | 参数与返回 |
| --- | --- |
| `robot.camera.configure_display(*, host, format="jpeg", mirror_x=None, spi_hz=None)` | USB 控制会话保存来源。 `host` 取 CAM 板的普通 IPv4 字符串或 `None`，后者关闭接收。 `format` 取 `jpeg` 或 `rgb565`。dev.16 可传布尔值 `mirror_x` 翻转左右，`None` 沿用保存值。dev.18 可传 `spi_hz` 为 `8000000` 或 `12000000`，`None` 沿用保存值，默认 8 MHz。12 MHz 及 dev.20 新增的 `15000000` 档适用于 ST7789。15 MHz 请求需要 `display_spi_15mhz` 能力。返回保存后的状态，关闭控制会话后才拉帧。 |
| `robot.camera.display_status()` | 可用 `read_only=True`。返回 `enabled`、`active`、`state`、`host`、`format`、`received`、`dropped`、`errors`、`drawn`、`width`、`height`、`last_crc32`、`http_status`、`error`、`physical_verified`。dev.16 另返回 `mirror_x`。dev.18 返回当前档位 `spi_hz` 和累计成功写屏耗时 `draw_total_ms`。dev.19 的 `transport` 显示 `jpeg_stream`、`jpeg_batch` 或 `rgb565`，尚未连通时可为空。 |
| `robot.display.benchmark_spi(spi_hz)` | dev.18 的 USB 控制接口。调用 `display.begin()` 后，按所选时钟写入 6 次全屏 RGB565 本地图样。返回 `width`、`height`、`spi_hz`、`frames`、`write_us`、`state` 和 `physical_verified`。dev.20 增加 15 MHz 请求档及 `actual_spi_hz`，后者由实际 SPI 分频计算。`write_us` 是累计写入时间。测试图样会覆盖当前画面。 |

`received` 记录本轮校验成功的帧，`dropped` 记录来不及解码或刷屏而被替换的帧，`drawn` 记录完成 TFT 写入的帧。状态和错误的枚举见 [相机协议](../protocols/camera-v1.md#esp32-屏幕接收)。输入无效为 `ValueError`，缺固件能力或只读会话下保存为 `UnsupportedCapability`，板端参数、屏幕映射与保存错误为 `DeviceError`。接收端保存实际屏幕映射，连接成功后设备直接在同子网取图。 [最短配置](开发指南.md#esp32-屏幕直连-cam) · [便携例程](../examples/portable/58_camera_display.py)

<a id="7-音频设备接口"></a>

### Robot.audio — I²S 录音和播放

全部使用16kHz、mono、PCM16LE；原生USB流要求固件0.5.0。UART115200构建关闭音频能力。一个共享BCLK/WS总线、独立din/dout、半双工录完再播；没有全双工对讲、压缩解码、重采样、AI识别或TTS。IO是会话映射，不写NVS；进入/退出维护仍会保存维护标志。

| 接口 | 参数/返回/前提 |
|---|---|
| `audio.set(bclk=42, ws=41, din=21, dout=40, sd=39, *, mic_channel="left", volume=20)` | 可位置/命名参数；-1禁用din/dout/sd，至少一数据方向。麦克风单独用dout=-1、sd=-1。volume0～100仅影响播放；新固件原子声明会话映射并保持原维护状态，旧固件仍保持维护 |
| `audio.info()` | 配置、active、driver_ok、cleanup_required、录放标志、计数、PCM元数据 |
| `audio.begin()` | 初始化I²S时钟，默认静音，不录放；通常由start调用；返回started等状态 |
| `audio.record(seconds=3)` | 有限正秒数≤30，按采样数取整，返回AudioClip；错误会尽力stop并保留原异常，不自动重读块 |
| `audio.record_while(keep_recording, *, max_seconds=20)` | 逐块采集，回调返回假值或音频达到上限时结束。`keep_recording` 为无参数的函数，`max_seconds` 为有限正秒数且不超过 30。返回 `AudioClip`，零样本时返回 `None`。回调或录音失败时尽力停止采集并抛出原错误。 |
| `audio.play(clip)` | 必须AudioClip；768字节块、偏移校验、结束排空并静音；返回bytes/samples/duration_seconds/state/physical_verified |
| `audio.play_file(path, *, format="wav")` | 本地PCM WAV，裸PCM须显式format="pcm_s16le" |
| `audio.play_url(url, **options)` | 明确下载成AudioClip再走同一play；参数同load_audio_url，不自动联系AI服务 |
| `audio.stop()` | 结束录放，保留活动I²S总线和映射；不是断电或释放所有时钟 |
| `audio.release()` | 结束I²S硬件，保留本会话映射，之后可begin/start |
| `audio.unconfigure()` | 同时释放硬件与会话映射，让这些GPIO空闲 |

INMP441：BCLK/SCK→bclk，WS→ws，SD数据→din，L/R接地选left、高电平选right。MAX98357A：BCLK→bclk，LRC→ws，DIN→dout，SD/EN关断控制→sd。**两模块SD含义不同**。功放SD=-1不能保证硬件关断。共享时钟仅定义一份，不把I²S当I²C。详见 [接线、测试与格式](数字模拟IO与音频测试_V0.5.md)。

[录音回放示例](../examples/portable/04_audio_echo.py)包含5秒准备时间、一声开始/两声结束提示音与8秒录音。SDK0.10.1本地修复Windows串口逐分片重配造成的慢速，复用最长50ms读取片段；空读不代表整体请求超时，Robot仍按原整体期限等待，无需升级固件。返回样本时长、实际采集耗时和人声听感需分别检查。

示例的 `PLAYBACK_GAIN` 只处理电脑回放副本，默认8倍并限制PCM峰值到14000，原始 `recording.wav` 保留；另存 `recording_playback.wav`。不改变板端麦克风输入增益，`audio.set(volume=...)`只影响输出音量。

<a id="8-audioclip和本地云端一致性"></a>

### AudioClip — PCM、WAV 与网络音频

`AudioClip(pcm, sample_rate=16000, channels=1, sample_width=2, format="pcm_s16le", byte_order="little")` 是不可变音频值；pcm为非空偶数字节，最多960000字节/30秒。元数据必须严格匹配，不自动转格式。WAV头不发送给板端或现有裸PCM服务。

| 接口/属性 | 说明 |
|---|---|
| `pcm` | 原始PCM16LE字节，可送现有16k/16bit/mono数据入口 |
| `samples` / `duration_seconds` | 采样数量/按采样算的时长，不代表传输墙钟时间 |
| `peak` / `rms` | PCM绝对峰值/RMS；不是声压级测量 |
| `levels` | peak/rms/clipped_samples/all_zero/physical_verified；有数据不代表实物听感正确 |
| `AudioClip.from_pcm(source, **metadata)` | bytes或有界本地PCM文件，调用即声明该固定格式 |
| `clip.to_pcm(path=None)` | 返回PCM；指定path时还写文件 |
| `AudioClip.from_wav(source)` | bytes或有界WAV文件；只接受未压缩16k/mono/16bit完整PCM WAV |
| `clip.to_wav(path=None)` | 返回WAV容器；指定path时写文件，默认当前工作目录 |
| `clip.to_wire()` | schema_version/format/sample_rate/channels/sample_width/byte_order/bytes元数据dict，不含整段base64 |
| `AudioClip.from_wire(pcm, metadata)` | 严格校验元数据、版本、长度后构造同格式对象 |
| `AudioClip.tone(frequency=440, seconds=1, volume=.1)` | 生成正弦PCM；频率0～8000之间、时长≤30秒、幅度0～1；不是自动播放 |
| `AudioClip.from_url(url, **options)` | load_audio_url别名 |
| `load_audio_url(url, *, format="wav", sample_rate=None, channels=None, headers=None, timeout=10)` | 显式有界HTTP/HTTPS读取；返回AudioClip；不读取环境密钥、不自动重试 |

裸PCM URL需format="pcm_s16le"，并以参数或响应X-Audio-Sample-Rate/X-Audio-Channels声明16000/1；若提供格式、字节序、bit等头，必须一致。仅audio/L16 MIME不代表小端；本地与线上统一对象，不代表本轮已实现云端识别/聊天/合成任务API。headers可显式传鉴权，跨源重定向不转发Authorization、Cookie、Proxy-Authorization。未知编码、截断/超大内容、错误采样率会拒绝。

```python
from ai_robot import AudioClip, load_audio_url

local = AudioClip.from_wav("recording.wav")
same = AudioClip.from_wire(local.to_pcm(), local.to_wire())
remote = load_audio_url("http://127.0.0.1:8000/recording.wav")
```

本地文件、麦克风与URL都得到同一AudioClip，后续均用audio.play；不把MP3、OGG或WAV头当PCM。例子中的本地HTTP服务须事先明确启动，SDK不会自行启动服务器。

## 文件与数据持久化

`robot.sd` 操作 SD 卡数据，`robot.config` 和 `robot.pages` 管理板端设置及页面包。保存、展示和运行需要查各自的回执。

<!-- sd-integration:api:begin -->

<a id="sdmmc-只读探测-api本次未发布扩展"></a>

### Robot.sd — SDMMC 只读探测

需要本次源码 SDK 及声明 `sd_probe=true` 的教学固件。当前 PCB 以参考项目 `hardware_pins.h` 为准：SD 四位 `CLK1/CMD8/D0=13/D1=2/D2=9/D3=12/CD5`；屏幕使用 `SCLK10/MOSI11/RST7/DC21/CS14/BL6`。完整接线及最短程序见 [SD指南](开发指南.md#sd-卡只读探测本次未发布扩展) 和 [PCB测试配置](SD卡测试与接线.md)。

| 接口 | 参数、返回与行为 |
|---|---|
| `robot.sd.probe(*, clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5, frequency_khz=20000)` | 控制会话内单次探测；六根总线 GPIO 须为互异、有效且非保留的整数，CD同样互异，实际未接检测时才允许 `cd=-1`；频率为整数400～20000kHz，固定四位。卡检测低有效；卡初始化后用DMA内存读第0扇区、算CRC32并释放引脚；返回下述报告，不写卡、不挂载文件系统、不保存配置。 |
| `robot.sd.status()` | 无参数；读取上次缓存报告，不刷新CD或操作GPIO，可用于只读Robot。 |
| `robot.sd.release()` | 无参数；控制会话内重试释放SDMMC和遗留GPIO，成功返回更新报告；失败抛 `DeviceError(code="HARDWARE_ERROR")`并保留故障占用，可查询status，不能复用相关引脚。 |

三者返回字典：`tested:bool`、`present:bool|None`、`initialized/read_ok/cleanup_ok/pins_claimed:bool`、`card_type`、`capacity_bytes:uint64`、`sector_size:uint32`、`sector0_crc32:uint32`、`error:str`、`pins`、`frequency_khz`、`bus_width=4`、`filesystem_mounted:bool`、`physical_verified=False`。probe结果的 `filesystem_mounted=False`，本轮文件扩展的挂载状态可为True，卸载成功为False。容量指物理卡，不能当成FAT可用空间；CRC32未与已知值比较时不能当成整卡内容验收。无卡或底层读失败通过报告的 `error` 表示，必须 `read_ok and cleanup_ok` 才算本次自动探测通过。

缺能力抛 `UnsupportedCapability`；SDK非法参数抛 `ValueError`；无效回执抛 `ProtocolError`；板端非法参数、会话、维护或占用问题返回 `DeviceError`，冲突不改已有配置。报告故障码为 `NO_CARD/SD_HOST_FAILED/SD_SLOT_FAILED/SD_INIT_FAILED/DMA_ALLOCATION_FAILED/SD_READ_FAILED/SD_CLEANUP_FAILED`。同步探测可能持续数秒，示例的 `timeout=15`只是SDK等待上限，IDF同步调用没有本项目统一总deadline。超时不表示取消，板端可能仍在执行；status是缓存，旧报告不能证明本轮完成或未执行，动作不自动重试。只读连接不能执行probe/release，动作录制及保存Program也不包含SD指令。

可复制程序：[30_sd_probe.py](../examples/portable/30_sd_probe.py)；命令行硬件检查：[05_sd.py](../tests/hardware/05_sd.py)。文件接口需要 `sd_files=true`。探测接口保持只读。 [测试文件与媒体显示](#robotsd--测试文件与媒体显示)格式化和热插拔服务仍未提供。探测的实现、自动化检查与实物确认分别见 [验证记录](verification.md#sdmmc-只读探测本次未发布扩展)，历史只读结果不推广为本轮写卡或显示通过。
<!-- sd-integration:api:end -->

<a id="sd-测试文件-api-与媒体显示本次未发布扩展"></a>

### Robot.sd — 测试文件与媒体显示

同时需要本轮源码SDK与固件 `sd_files=true`。默认GPIO为 `CLK1/CMD8/D0=13/D1=2/D2=9/D3=12/CD5`，固定4位、20MHz；TFT为 `SCLK10/MOSI11/RST7/DC21/CS14/BL6`，面板ST7789 240×320、rotation=1。完整最短代码见 [开发指南](开发指南.md#sd-文件写入与媒体显示本次未发布扩展)，逐板接线及复用边界见 [引脚说明](PCB引脚占用与复用说明.md)。

| 接口 | 参数、返回与行为 |
|---|---|
| `robot.sd.mount(*, clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5, frequency_khz=20000)` | 参数规则同probe；成功后保持文件系统挂载和引脚声明，返回SD状态报告，检查 `filesystem_mounted`，不是用probe的首扇区 `read_ok` 代替挂载判断。失败不格式化。 |
| `robot.sd.create_test_directory(name=None)` | 新建 `/ai_maker_test/<name>`，返回 `{"path":目录路径}`；省略名称由SDK生成32位UUID十六进制名称，显式名称为16～32个小写十六进制字符；已存在即拒绝。本会话只向自己新建的目录写文件。 |
| `robot.sd.write_bytes(path, data)` | data为bytes，最多1MiB；只接受本会话新目录内合法ASCII文件名，以独占新建方式创建，不覆盖。最多768字节/块有序上传，提交验证长度与CRC32；返回 `path/bytes/size/crc32` 字典。 |
| `robot.sd.write_text(path, text)` | 将str按UTF-8编码，不加BOM、不转换换行；其余同write_bytes，返回同结构。字节上限不是字符数上限。 |
| `robot.sd.read_bytes(path)` | 读取合法测试命名空间路径，返回字节内容；不开放任意整卡路径。 |
| `robot.sd.read_text(path)` | 读取并按UTF-8解码，返回文字；文件名仍用ASCII，内容可用中文。 |
| `robot.sd.list_files(directory)` | 列出合法测试命名空间目录，返回 `[{"name":名称,"size":字节数,"directory":bool}, ...]`，分页每次8项、总上限256项；读取旧测试目录不授予对其写入权限。 |
| `robot.sd.abort_upload()` | 关闭尚未提交的上传并保留部分文件，不删除；返回 `path/bytes/size`。没有活动上传时为 `path=""/bytes=0/size=0`。 |
| `robot.sd.status()` / `release()` | status仍为无GPIO副作用的缓存查询；挂载时 `filesystem_mounted=True`，probe结束及卸载成功为False。release需要控制会话，成功卸载/清理，失败保留软件声明。 |

文件路径限定 `/ai_maker_test/<name>/<filename>`；filename为1～64个ASCII字符，首字符为字母或数字，后续仅字母、数字、下划线、点和横线，禁止 `..`、多层子目录和其他整卡路径。文件操作都要求当前控制会话；只有status允许只读Robot。上传失败会abort关闭句柄并保留部分文件，不删除、不自动重发；再次执行使用新目录和新文件名。无能力/参数/回执问题分别抛 `UnsupportedCapability`、`ValueError`、`ProtocolError`；板端会话、路径、已存在文件、读写、长度/CRC32及清理错误通过 `DeviceError`报告，原文件不被覆盖。

同一次挂载最多创建8个新目录，读取/列表文件上限为1MiB，目录列表总上限256项。挂载状态下 `filesystem_mounted=True/pins_claimed=True/cleanup_ok=True`可以同时成立：cleanup_ok表示没有清理故障，不表示已释放。`read_text()`使用严格UTF-8，非法编码抛 `UnicodeDecodeError`。常见板端错误为 `SD_NOT_MOUNTED`、`NO_CARD`、`FILE_EXISTS`、`FILE_NOT_FOUND`、`SD_DIRECTORY_LIMIT`、`SD_UPLOAD_ACTIVE/SD_UPLOAD_REQUIRED`、`SD_OFFSET_MISMATCH`、`SD_SIZE_MISMATCH`、`SD_CRC_MISMATCH`、`SD_IO_ERROR`；挂载阶段另可能报告 `SD_MOUNT_FAILED`，具体状态见SD报告error。

文件操作/清理通过CD首次观察到拔卡后锁存 `NO_CARD`，卡重新插入也拒绝继续旧挂载；先成功 `release()`再 `mount()`建立新的SD挂载生命周期，旧目录不会因此恢复写授权。文件系统、主机、GPIO分阶段清理，失败保留owner，清理重试不复用已消费的旧卡上下文；release同步耗时同样补偿租约。此机制不保证识别未被观察到的瞬间拔插，不保证热插拔无损或掉电恢复；异常时可能留部分文件，不自动删除或重发。status是缓存，不能用其旧报告证明卡当前仍在槽内。

示例 [31_sd_media.py](../examples/portable/31_sd_media.py) 与 [06_sd_media.py](../tests/hardware/06_sd_media.py)在卡中保存BMP/TXT/WAV，读回SHA256比较后，通过电脑解码和现有 `display.bitmap/text` 显示图片、中文文字、音频名称/大小/时长；不依赖Pillow，不进行Codec声音播放，也不是脱机媒体执行。数据保留在新测试目录。没有删除/格式化/1位或SPI切换/任意GPIO复用/固化SD指令。软件实现、自动化、目标编译、板端与人工显示分开记录，结果以各分支记录为准，见 [验证记录](verification.md)；`physical_verified=False`保留。

媒体演示辅助函数位于 `ai_robot.sd_media`，直接导入模块不会连接设备或写卡：

| 辅助函数 | 参数、返回与限制 |
|---|---|
| `test_assets()` | 无参数，返回 `{文件名:bytes}`：64×48彩色 `test.bmp`、中文UTF-8 `notice.txt`、0.4秒/16000Hz/单声道PCM16 `tone.wav`，内容在内存生成，不保存本机素材。 |
| `decode_test_bmp(payload)` | payload为bytes，返回 `(width,height,RGB565大端字节)`。只接受宽高1～320、24位无压缩、40字节DIB且没有调色板的正高度BMP，并校验长度与行填充；不支持JPEG/PNG或任意BMP变种，非法输入抛ValueError。 |
| `run_media_test(robot, *, sd_pins=None, display_pins=None, hold_seconds=3)` | 使用已连接Robot；默认参数为当前PCB完整SD/TFT接线，建议换板时显式传完整字典。hold_seconds为0～60的有限秒数。需sd_files、display_bitmap、session_pin_claims能力；执行新目录写卡、读回SHA256、列表、图片/文字/音频元数据显示，最后卸载SD和停止屏幕驱动。返回含passed、directory、files、listing、audio、display及清理回执的报告；失败抛异常，保留测试资产，不返回虚假passed。屏幕声明由会话退出继续清理，不调用会写NVS的display.unconfigure。 |

辅助函数的 `passed=True`只表示上述软件检查与驱动命令完成，`display.state="commanded"/physical_verified=False`保持原义；WAV元数据的 `playback_performed=False`表示没有声音播放。屏幕显示后默认等待3秒再清理，实际画面需人工确认。

<a id="9-维护与配置"></a>

### Robot.maintenance 与 Robot.config

历史SDK0.10.1 / 教学固件0.9.1新增 `Robot.restore_defaults(keep_wifi=False, boot_original=False)`。默认清课程数据和Wi-Fi、安排重启当前固件；成功返回四个布尔字段并本地关闭连接。`keep_wifi=True`保留网络；`boot_original=True`需要预装并验证原教学还原镜像。调用、参数、异常、重启后连接及回工作固件步骤见[开发指南](开发指南.md#restore-defaults)和[本地恢复](教学固件本地恢复.md)。

| 接口 | 说明 |
|---|---|
| `maintenance.enter()` | 停止输出，保存维护标记；成功确认后才断电换线 |
| `maintenance.exit()` | 保存退出维护；不自动移动舵机或开始音频 |
| `config.get()` | 返回revision及持久config：schema_version、servos、可选display；新固件另有当前session_config，音频映射在audio.info里；历史定义不代表当前占用 |
| `config.apply(config, *, expected_revision)` | 维护中按最新revision保存并明确声明完整批量配置；拒绝未知字段、重复/系统脚/整组冲突；失败保留旧有效映射 |

物理换线：enter确认 → 断电 → 换线改代码 → 上电 → 配置 → start/exit → 显式测试。删除持久舵机定义仍需修改servos列表，release只停止本会话信号。新固件set是先检查冲突的单设备声明，不停止无关输出；旧固件set及显式完整config.apply保留原维护流程。关闭会话释放临时声明，保存参数仍在；清理失败保留故障owner待重试。

<a id="6-页面保存与默认页"></a>

### Robot.pages — 页面保存和启动页

| 接口 | 说明 |
|---|---|
| `pages.info()` | 保存大小、CRC、页ID、开机策略及当前页 |
| `pages.upload(project_or_path)` | dict或本地JSON；验证、CRC、768字节分块、提交；新上传关闭开机显示，不自动执行代码 |
| `pages.download()` | dict；完整读回并验证长度/CRC/模型，不是截图 |
| `pages.show(id="home")` | 显示已保存页；尺寸须与当前屏幕一致；不自动退出维护或修改接线 |
| `pages.text(id, text)` | 当前页文本控件的临时更新，不写入保存模板 |
| `pages.startup(id=None, enabled=True)` | 启用/关闭默认页；关闭会话/复位时按策略恢复，仅恢复屏幕 |
| `pages.clear()` | SDK先进入维护再清空页面包，随后仍维护 |
| `validate_project(project)` | 纯PC校验并返回项目副本，不连接设备、不执行内容 |
| `load_project(path)` | 纯PC读取并验证JSON，拒绝重复字段；源文件≤64KiB，紧凑包≤8192字节 |

最多4页、32控件、4图；单图≤48×48，总解码图像≤4608字节，紧凑包≤8192字节。双槽NVS提交保留上一有效版本，但不是历史版本菜单；空间不足返回错误，不自动擦除旧NVS。格式见 [pages-v1](../protocols/pages-v1.md)。

## 板端程序与自动执行

`Program` 是电脑上的流程构建器。`robot.program` 负责把可用操作保存、启动、查询或清除。运行时变量、已保存的策略和触发条件各有对应的接口。

<a id="13-program构建离线硬件流程06新增"></a>

### Program — 构建板端流程

从`ai_robot`导入`Program`。构造和添加步骤均不打开串口、不驱动硬件，不执行任意源码。Program收集白名单动作、主外设配置和板端条件；电脑的Python if/函数/导入库不会自动变成离线程序。

```python
from ai_robot import Program, Robot

program = Program()
program.led.color("red", brightness=8)
program.wait(1)
program.led.color("green", brightness=8)
program.wait(1)
with Robot(port="COM5") as robot:
    robot.program.save(program, loop=True, autostart=True)
```

只保存不立即运行；显式选择autostart=True后，下次重启且非维护状态运行。首次需要升级支持0.6的固件，以后改支持流程只需save。使用说明见 [开发指南](开发指南.md#15-程序固化通电后独立运行)，格式见 [program-v1](../protocols/program-v1.md)。

| Program接口 | 参数、返回与说明 |
|---|---|
| `Program()` | 纯电脑端创建构建器，初始config含空servos列表 |
| `wait(seconds)` | 有限正数≤60秒，四舍五入为毫秒且至少1ms；返回自身，不在电脑睡眠 |
| `when_digital(pin, value, *, then, otherwise=None)` | value严格0/1；运行时采样数字输入；then必须非空Program，otherwise可省略/为空Program；返回自身 |
| `when_analog(pin, operator, value, *, then, otherwise=None)` | ADC候选IO；operator为<、<=、==、!=、>=、>；value0～4095原始计数；返回自身 |
| `to_dict()` | 严格校验并返回深拷贝的schema_version/config/steps模型；不连接设备 |
| `Program.from_dict(project)` | 严格校验模型并创建独立Program，不执行其中内容；不读取文件 |

分支Program不能自带屏幕/舵机配置；把映射放在主Program，分支引用主配置名称。构建器会复制分支步骤，后续修改原分支不会隐式改变已经加入的条件。

| 子接口 | 行为与和在线Robot接口的区别 |
|---|---|
| `program.led.set(*, red=0, green=0, blue=0)` | 每通道0～32，记录步骤，返回Program |
| `program.led.color(name, brightness=16)` / `off()` | red/green/blue/yellow/white/off；brightness0～32；记录步骤 |
| `program.digital.set(pin, mode="input")` | input/input_pullup/input_pulldown/output；记录setup；不接受pwm |
| `program.digital.write(pin, value)` / `release(pin)` | 记录0/1写入或释放；没有read接口，条件用when_digital |
| `program.analog.set(pin)` | 记录ADC输入setup；没有read/write，条件用when_analog |
| `program.pwm.set(pin)` / `write(pin, duty)` | 记录PWMsetup或占空比0～100；1kHz，仍受板端通道预算限制 |
| `program.servo.set(pin, *, name="test", min_angle=30, max_angle=150, min_pulse_us=1000, max_pulse_us=2000)` | 修改主程序config快照，同名替换；不插入移动动作；默认脉宽与在线servo.set相同 |
| `program.servo.move(device, angle)` / `release(device)` | 记录步骤；名称须在主程序配置，move在保存时及板端校验范围 |
| `program.display.set(sck=None, mosi=None, cs=None, dc=None, rst=None, backlight=None, *, panel="st7789_240x320", rotation=1, invert=None, brightness=None, **labels)` | 与在线set相同丝印别名/参考IO；保存主程序快照并自动插入一次display.begin步骤；不接受fps |
| `program.display.fill(color="black")` | 记录填色；支持命名/RGB565整数/RGB元组0～255 |
| `program.display.text(text, x=0, y=0, color="white")` | 记录内置字库文字，UTF8 1～192字节、坐标按旋转后屏幕校验 |
| `program.display.rect(x, y, width, height, color="white", filled=False)` | 完整在屏内，filled严格bool |
| `program.display.line(x0, y0, x1, y1, color="white")` | 两端在屏内 |
| `program.display.brightness(percent)` / `release()` | 记录0～100亮度或释放；亮度需要GPIO背光 |
| `program.display.counter(...)`（0.7新增） | 根流程最后唯一的持续累加显示控件；参数和行为见 [板端持续累加显示](#板端持续累加显示)，保存loop=False |

这些构建方法返回Program，便于顺序添加；不是动作回执。Program不提供gpio/adc别名、servo.configure、display.configure/begin/clear/image/bitmap、audio、pages、web或ai等未列入口，不应照搬全部Robot方法。显示set会自动插入begin；不要把robot.start当成Program初始化步骤。

限制：紧凑UTF8模型≤3072字节、源节点≤64（所有分支合计）、条件≤4层。普通Python循环可用于在电脑生成重复步骤，但仍受数量/大小限制；需要整个流程持续循环时用save(loop=True)。条件按板端实时值判断，不是上传时捕获。先设置输入/输出/PWM模式，路径相关错误在板端执行时停止并报告。

<a id="14-robotprogram保存控制和查询06新增"></a>

### Robot.program — 保存、控制和查询

`robot.program`只在固件capabilities.standalone_program=True时可用，旧固件明确报UnsupportedCapability。程序拥有自己的屏幕/舵机配置快照，运行时临时生效，不改写原在线持久映射；结束后恢复映射不等于自动移动舵机。

| 接口 | 参数、返回与状态 |
|---|---|
| `program.info()` | dict：saved/enabled/loop/running/boot_pending/instruction/error/cleanup_required/physical_verified |
| `program.download()` | dict含program（模型深拷贝）、enabled、loop；SDK校验模型和元数据；未保存时返回明确错误 |
| `program.save(program=None, *, loop=False, autostart=False)` | 显式接受Program，或SDK0.6.1省略时使用最近成功end的快照；bool严格布尔。校验、进入维护、保存、成功退出维护；不立即运行；返回状态 |
| `program.enable()` | 保留模型/loop，启用下次开机，不立即运行；SDK维护进入/成功退出 |
| `program.disable()` | 保留模型/loop，关闭下次开机；SDK维护进入/成功退出 |
| `program.clear()` | 删除保存流程及开机策略；SDK维护进入/成功退出；不是仅停止 |
| `program.start()` | 非维护时当前会话显式运行已保存流程；先清理输出，不要求enabled=True；保持会话才继续运行 |
| `program.stop()` | 停当前流程并释放输出，保留保存内容和开机策略；返回stopped |

注意上表`program`是`robot.program`管理器；前一节`program = Program()`是待保存构建器，两者角色不同。

电脑建立会话时接管停止开机流程，之后可以正常用Robot写新代码。显式start运行期间先stop再发普通实时动作，不能同时混用。close或租约到期停止；**close默认不恢复固化，只有下次重启才按enabled策略启动**。loop=False到末尾清理输出；loop=True从程序起点继续；等待按tick处理，不阻塞整个USB读循环。

```python
from ai_robot import Robot

with Robot(port="COM5") as robot:
    print(robot.program.info())
    robot.program.stop()
    # robot.program.disable()  # 保留但不自启。
    # robot.program.clear()    # 明确需要删除时执行。
```

save/enable/disable/clear任何一步失败都不自动重试，也不自动假定已经退出维护。如果保存已完成而maintenance.exit失败，必须核对状态；不要把“可能已保存”当作“下次开机已准备好”。STORAGE_ERROR不触发擦除NVS；PROGRAM_INVALID是模型/映射/限位错误；HARDWARE_ERROR要检查error与cleanup_required，不假装执行或清理完成。

普通固化流程由板端 C++ 执行。固化测试开发版还支持 [板端音频、SD、相机及网络自检](#program-hardware-test-api)。历次构建、屏幕固化和清除恢复结果见 [验证记录](verification.md)。

<a id="program-hardware-test-api"></a>

### 固化硬件自检

本分支的 SDK 提供下表的离线构建方法。方法返回原 `Program`，不打开 USB。 `robot.program.save(flow, autostart=True)` 要求通用固件声明 `standalone_hardware_tests=true`。 [接线与代码示例](../离线硬件测试/README.md) · [最短音频示例](../examples/portable/62_autonomous_hardware_test.py)

| 方法 | 默认参数与行为 |
| --- | --- |
| `flow.test.audio(mode="tone", *, bclk=42, ws=41, din=None, dout=None, sd=None, mic_channel="left", volume=15, frequency=440, seconds=0.5, min_peak=0)` | `tone` 播放短音，`record` 检查麦克风，`echo` 采样后回放。省略数据脚时使用 DIN21、DOUT40、功放 SD39，按模式跳过未使用方向。无功放使能脚可设置 `sd=-1`。 |
| `flow.test.sd(mode="probe", *, clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5, frequency_khz=20000, text="AI Maker SD test")` | `probe` 只读首扇区，`onboard` 用 CAM 的固定映射。 `files` 在外接卡的新目录写入 UTF-8 并逐字节读回比对。 |
| `flow.test.camera(*, format="rgb565", show=False, min_luma=0, sensor_pid=0)` | 依据板端映射取帧。可检查型号或亮度。 `show=True` 将 RGB565 帧送到同一板的已声明 SPI 屏幕。 |
| `flow.test.network(mode="wifi", *, timeout=25)` | `wifi` 核对 STA IPv4，`web` 核对本板服务，`clock` 等待有效 SNTP 时间。时限 1～30 秒。 |

无效参数、放入条件分支、多项自检或 `loop=True` 抛 `ValueError`。旧固件保存前抛 `UnsupportedCapability`。固件在保存或启动时拒绝非法配置，运行结果由 `robot.program.info()["test"]` 读取。板端驱动和清理结果详见 `detail`。网络与相机预设使用原有持久化接口。 [字段与限制](../protocols/program-hardware-tests-v1.md)

<a id="15-开始结束同步录制sdk061新增固件仍060"></a>

### Robot.program — 同步录制动作

| 接口 | 参数、返回与作用 |
|---|---|
| `robot.program.begin()` | None；检查固化能力、非维护/程序未运行，快照当前屏幕和舵机映射；新能力下取session_config，旧固件取config；开始新轮并作废旧隐式save快照，不改NVS |
| `robot.program.end()` | 返回独立Program，另保留独立隐式save快照；不保存、不停止屏幕预览。无begin、空录制、wait未完成、录制失败时拒绝 |
| `robot.program.cancel()` | None；丢弃录制及隐式save快照，不撤销实际动作，不删除板端保存程序 |
| `robot.program.save(loop=True, autostart=True)` | SDK0.6.1可省略Program，保存最近成功end快照；显式save(Program)兼容 |

支持原Robot的白名单动作：led.set/off，gpio.setup/write/release，pwm.write，servo.move/release，display.begin/fill/text/rect/line/brightness/release及wait。clear会成为fill；首次屏幕绘制为回放补begin。屏幕/舵机set和start须在begin前，GPIO/PWM的set须在begin内；不快照已有GPIO模式/当前像素。

状态查询和心跳不计入动作。配置更改、页面、图片、音频及GPIO/ADC读取在录制期间拒绝；动态条件使用原Program构建器。发送前校验候选，成功回执后才提交；设备失败/超时不能结束为成功流程。wait仍真实等待并录入请求时长（0秒不加步骤），wait期间不允许并发end或动作。cancel/close不复活草稿；robot.stop始终可用，取消进行中录制并发送原停止命令，已完成end快照不因普通stop而丢失。

需要手动画多页时，只记录clear与重画顺序，没有自动page ID；要命名页/更新数字用既有pages模板，但此类pages操作不属于录制固化白名单。详情及完整代码见 [begin/end录制教程](绘图录制与固化_V0.6.1.md) 和 [portable15](../examples/portable/15_screen_record.py)。

<a id="16-板端持续累加显示sdk固件07新增"></a>

### 板端持续累加显示

签名：`Program.display.counter(*, name="count", start=0, step=1, interval=1, x=8, y=48, width=144, height=20, color="white", background="black")`。返回所属Program，只构建步骤，不连接、不睡眠、不立即驱动屏幕。

| 参数 | 语义和限制 |
|---|---|
| name | ASCII字母开头、字母/数字/下划线，最长24字节 |
| start | 精确整数0～9223372036854775807，每次start/重启从此值开始，默认0 |
| step | 整数1～2147483647，每周期增加量 |
| interval | 有限秒数0.05～60，换算round(interval×1000)为50～60000ms |
| x、y、width、height | 旋转后屏幕内的完整矩形，最小133×16，默认位置8/48、尺寸144×20 |
| color、background | 计数字体和擦除区域颜色；命名色、RGB565整数、RGB元组0～255 |

必须先在Program配置屏幕。counter只能在根steps最后，不能放条件分支，一个Program最多一个。它作为终端步骤持续按时钟周期更新，不需要while/Program.wait；计数器程序保存时必须loop=False，否则SDK在任何维护/IO前拒绝、固件也拒绝。不含counter的旧循环行为不变。

运行中值保存在RAM，不每周期保存NVS；数字区域先擦除后画新数，静态标题不必重复绘制。处理延迟按完整周期补足，毫秒回绕使用无符号差值；到64bit上限下一次会溢出时停止并报告错误，不回绕成0/负数。它不是硬实时精度保证。

`robot.program.save`对counter额外要求`capabilities.standalone_counter=True`，旧0.6板在维护/写入前报UnsupportedCapability，升级SDK不等于自动升级固件。0.7的program.info及device.status.program增加`counter`对象，含active/name/value/interval_ms；创建Robot仍会接管并停止开机程序，值不代表光学反馈。

录制背景后，可用`flow = robot.program.end()`、`flow.display.counter(...)`、`robot.program.save(flow, autostart=True)`；仍无Robot.display.counter实时方法，也不把此步骤加入录制wire白名单。end返回模型与隐式save快照独立，须显式保存追加控件后的flow。

停止/关闭会话规则与原Program相同；clear清程序，disable保留模型但关闭自启，start按start值重新试跑。还原旧流程必须先有download模型和loop/enabled备份，不改原live配置或降级固件。实际本机入口见 [tests/counter](../tests/counter/README.md)，完整示例见 [portable16](../examples/portable/16_counter.py)，参数及验证边界见 [计数指南](数字累加计数器_V0.7.md)。计数控件不代表通用变量绑定或命名页面离线调度。

### 固化页面与后台变量

本地SDK0.11.0 / 固件0.10.0新增：`program.start(interactive=True)`、`program.show_page(id)`、`program.set_page_text(page_id,index,text)`、页面`display.clock(...)`及`robot.clock.configure/status/sync`。完整参数、错误、清理规则和[综合联动示例](../examples/portable/28_ai_pages_clock.py)见[开发指南](开发指南.md#ai页面计时与网络时间联动)。交互标志与文字覆盖只在RAM，时钟/Wi-Fi设置持久保存。普通start保持旧行为，AI仍由电脑调用。

历史固件0.9.0 / SDK0.10.0引入固化页面；导入名仍为 `ai_robot`、USB协议仍v1。公开旧版[0.9.0](https://github.com/moran-007/Class_ESP_AI/releases/tag/v0.9.0)保留。固化页面需要 `standalone_page_program=true`；完整示例见[开发指南](开发指南.md#program-pages)，本地安装与回退见[教学固件恢复](教学固件本地恢复.md)。

这组接口在电脑构建 Program，在板端独立执行。页面函数仅在定义时执行一次；完整模型保存布局、变量初值和主流程，不保存任意 Python 源码。

| 接口 | 参数与行为 |
|---|---|
| `flow.variables.integer(name, start=0, step=0, interval=None)` | 声明有符号 int64。定时周期0.05～60秒、步长int32；默认手动变量，interval为None/0时step须0。返回flow。 |
| `flow.variables.set(name, value)` / `add(name, delta)` | 添加板端赋值/增量指令，value为int64、delta为int32，不重置定时相位。返回flow。 |
| `flow.pages.define(id, callback, replace=False)` | 页号1～8或合法字符串名，调用callback(page)构建布局；重复ID须replace=True。未知ID即追加，失败不部分替换。返回flow。 |
| `flow.pages.defaults(variable=None, title="我的机器人", status="准备就绪")` | 显式生成主页、状态页、数据页；可绑定已声明变量。先配置屏幕，page1～page3须未定义；不自动show。返回flow。 |
| `flow.pages.show(id)` | 主流程或条件中切换到已定义页，保持变量值。返回所属Program。 |
| `flow.when_variable(name, operator, value, then=..., otherwise=None)` | 板端比较int64，支持`< <= == != >= >`；分支Program只引用根定义，不能带接线/页面/变量定义。返回flow。 |
| `page.display.value(name, x=8, y=48, width=144, height=20, color="white", background="black")` | 在页面中绑定整数；区域须在旋转后屏内、至少7×16，同页字段不能重叠。返回页面构建器。 |

页面还支持`fill/text/rect/line`及`draw_text/draw_rect/draw_line`别名，参数同基础绘图。ID/变量名以ASCII字母开头，只用字母、数字和下划线，最长24字节；整数拒绝bool/浮点/字符串。页面函数不支持GPIO、等待、图片、外设配置或再次切页。

```python
from ai_robot import Program

flow = Program()
flow.display.set(panel="st7735s_128x160", rotation=1, backlight=16)
flow.variables.integer("count", start=0, step=1, interval=1)
flow.pages.defaults(variable="count")

def page4(page):
    page.display.fill("black")
    page.display.draw_text("自定义第四页", x=8, y=8)
    page.display.value("count", x=8, y=40, width=140, height=20)

flow.pages.define(4, page4)
flow.pages.show(3)
flow.wait(3)
flow.pages.show(4)
print(flow.to_dict())
```

用`robot.program.save(flow, loop=False, autostart=True)`保存并启用下次开机；会替换单个固化流程，先用`download()`备份原模型及策略。每次start/重启回初值，切页、等待和根循环不重置；隐藏页不绘制，当前页仅更新变化字段。schema2的loop=False在main结束后仍保持页面/后台变量；旧schema1有限流程仍结束清理。运行值只在RAM，不每周期写NVS；溢出int64或显示失败停止并报告错误。数值按每字符7像素预算，宽度不足显示`#`，变量原值保持精确。

上限为8页、8变量，全部页面与主流程共用3072字节/64步骤预算，条件4层；`robot.pages`原页面包仍是独立的4页/32控件接口。新schema2不能混用旧末尾`display.counter`，不含音频、AI、任意Python或通用表达式。旧固件保存前抛`UnsupportedCapability`，非法模型抛`ValueError`，板端存储/驱动故障返回`DeviceError`；保存失败停留维护，先查状态再处理，不自动重试动作。

`program.info()`新增`schema_version/page/variables`；普通控制会话接管停止固化，只读查询不接管；close/租约到期不自动恢复动作。可复制示例：[自定义三页](../examples/portable/25_program_pages.py)、[预置页替换与追加](../examples/portable/26_default_pages.py)。协议与验证分别见 [schema2](../protocols/program-pages-v2.md)、[验证记录](verification.md)；本轮未操作实板，不以软件通过代替实体屏幕验收。

## 网络、网页与设备间通信

`robot.wifi` 管理板端配网，`robot.web` 管理设备网页，`robot.wireless` 管理无线角色与远端操作。自定义网络客户端请同时阅读对应协议。

<a id="17-robotwifiusb-配网"></a>

### Robot.wifi — USB 配网

| 方法 | 参数与返回 |
|---|---|
| `robot.wifi.connect(ssid, password)` | `ssid` 1～32 UTF-8 字节，支持中文、不含控制字符；`password` 为空或 8～63 个可打印 ASCII 字符。需控制会话，启动试连并返回状态。 |
| `robot.wifi.status()` | 可只读查询，返回当前链接及最近一次配网结果。 |
| `robot.wifi.clear()` | 需控制会话，移除设备保存的 Wi-Fi 信息，关闭无线，返回状态。 |
| `robot.setwifi(name, password, *, progress=True)` | SDK 0.8.3 起默认实时打印请求、等待 IP 和结果；`progress=False` 关闭提示。复用同一个 `Robot` 连接，返回状态字典；轮询到期仍在进行时返回最后的 `connecting` 状态。USB 超时仍抛出原 SDK 异常。 |
| `robot.listwifi()` | SDK 0.8.2；返回当前连接的 `[{"ssid": 名称, "ip": IPv4}]`，未连接时返回 `[]`。支持只读 USB 会话。 |
| `robot.clearwifi()` | SDK 0.8.2；等同于 `robot.wifi.clear()`，断开 Wi-Fi 并清除保存的名称和密码，需要普通控制会话。 |

状态字段为 `state`, `provisioning`, `ssid`, `ip`, `saved`, `error`。状态不含密码。`wifi_provisioning` 缺失时抛出 `UnsupportedCapability`；参数非法抛 `ValueError`，设备拒绝会返回 `DeviceError`；连接失败看 `provisioning == "failed"` 及 `error`。旧网络可能已恢复，不能仅以 `ip` 非空判定配置成功。详细状态和 USB 格式见 [wifi-v1](../protocols/wifi-v1.md)。

`Robot(port="COM5", read_only=True)` 不取得控制会话，只允许无需会话的查询，例如 `wifi.status()`、`get_info()`、`get_status()`，不会接管并停止板端计数。配网完整示例见 [17_wifi.py](../examples/portable/17_wifi.py)。

### Robot.clock — 板端网络时间

需要 `network_clock`。开发板用已保存的 Wi-Fi 访问 NTP 服务器，保存的时区用分钟表示。页面时钟显示可使用板上校时后的本地时间。

| 接口 | 参数与返回 |
| --- | --- |
| `robot.clock.configure(*, enabled=True, timezone_minutes=480, server="ntp.aliyun.com")` | 控制会话。保存开关、UTC 偏移和服务器。时区是 −720 至 840 的整数分钟，服务器填 1～128 字符的 ASCII 主机名或 IPv4。 |
| `robot.clock.status()` | 只读查询。返回 `enabled`、`saved`、`connected`、`sync_pending`、`valid`、`source`、`epoch`、`local`、`timezone_minutes`、`server`、`uptime_ms` 和 `error`。 |
| `robot.clock.sync()` | 控制会话。请求一次重新校时并返回当前状态。校时完成后可再次查询 `valid`。 |

参数不符合要求时抛出 `ValueError`，固件缺能力时抛出 `UnsupportedCapability`。回执结构不符时抛出 `ProtocolError`。校时完成前 `epoch` 为 0、`local` 为空字符串，`uptime_ms` 仍可用。 [完整示例](../examples/portable/28_ai_pages_clock.py) · [时钟协议](../protocols/clock-v1.md)

<a id="通用板网页与相机配置"></a>

### 板载网页与相机配置

`robot.web` 管理面板服务。相机板型和镜头预设由 `robot.camera` 配置。支持的 HTTP 路径与固件版本整理在表后。

| 接口 | 参数与返回 |
| --- | --- |
| `robot.camera.board_config()` | 只读，返回 `profile`、`pins`，配置冲突时另有 `error`。 |
| `robot.camera.configure_board(*, profile, pins=None)` | USB 控制与维护状态。板型为 `none`、`n16r8-cam` 或 `external`。外接版可传自定义 GPIO 字典，省略时用当前 CAM 映射。返回保存的配置。 |
| `robot.camera.sensor_config()` | `camera_sensor_config` 能力。只读，返回保存的 `{"model": "auto"}` 或 `{"model": "ov3660"}`。实际型号见取帧回执。 |
| `robot.camera.configure_sensor(*, model)` | USB 控制与维护状态。保存 `"auto"` 或 `"ov3660"`，返回型号预设。选定 OV3660 时采集会校验已识别的 PID `0x3660`。型号校验失败抛 `DeviceError`，设备码为 `CAMERA_SENSOR_MISMATCH`。 |
| `robot.web.status()` | 只读，返回 `enabled`、`active`、`ip`、`port`、`editable` 和 `error`。 |
| `robot.web.configure(*, enabled, token=None)` | USB 控制会话保存总开关。令牌省略时保留，空串清除，16～64 个 ASCII 字母、数字、下划线或连字符用于浏览器编辑授权。返回状态。 |
| `robot.web.dashboard()` | 只读，返回标题 `title` 和有序 `widgets` 列表。 |
| `robot.web.set_dashboard(*, title, widgets)` | USB 控制会话保存标题与组件。组件为 `{"type": "status", "label": "设备状态"}` 等对象，类型可选 `status`、`camera`、`program`，不重复。返回保存的布局。 |

输入错误会抛出 `ValueError`，旧固件缺少能力时是 `UnsupportedCapability`，设备的维护、GPIO 冲突或保存错误通过 `DeviceError` 报告。查询可使用 `read_only=True`。GPIO 列表、最短示例及使用边界见 [通用固件与板载网页](N16R8通用固件与板载网页.md)。

通用固件 `0.12.0-dev.10` 的 HTTP `GET /frame?size=320x240` 返回高清 RGB565，添加 `&fresh=1` 要求拍照时生成新帧。无参数 `GET /frame` 继续返回 160×120，`robot.camera.capture()` 和 `stream()` 调用兼容。 [帧协议](../protocols/camera-v1.md#通用固件的分辨率与拍照)

`0.12.0-dev.11` 增加 `GET /photo?size=`。独立于预览选档，返回原生尺寸新帧，最多 1600×1200 RGB565。定长校验使用 `X-Camera-Bytes` 和 CRC32。网页或 [便携例程](../examples/portable/55_camera_relay.py) 在电脑端保存 PNG。USB 的 `robot.camera.capture()` 仍用原尺寸。 [帧协议](../protocols/camera-v1.md#通用固件的分辨率与拍照)

`0.12.0-dev.12` 增加 `GET /frame?format=jpeg`。已接入局域网的板载服务返回 320×240 JPEG 与 `X-Camera-Crc32`。主机临时试拍可用 `robot.camera.set(model="ov3660", format="jpeg")`，然后调用 `robot.camera.capture()`。 [测试脚本与设备限制](CAM视觉节点.md#ov3660-取帧与测试)

`0.12.0-dev.13` 的板载 `GET /api/status` 增加可选 `camera_preview_default`。已启用相机时给出网页默认格式 `jpeg` 或 `rgb565`，浏览器也可手动选档。分别用 `/frame?format=jpeg` 与 `/frame?size=320x240` 获取同尺寸的两种帧。 [预览使用说明](CAM视觉节点.md#网页-jpeg-预览)

`0.12.0-dev.14` 的 `GET /preview` 逐帧发送一小批 320×240 JPEG，帧前含大端长度和 CRC32。`GET /photo?size=2048x1536&format=jpeg` 请求所选原生尺寸的单张 JPEG，长度见 `X-Camera-Bytes`。返回码、支持的档位和调用例程见 [协议](../protocols/camera-v1.md#高速预览与原生-jpeg-照片) · [便携下载示例](../examples/portable/57_camera_jpeg_photo.py)

`0.12.0-dev.19` 提供同网段 `GET /stream`，网页和接收板使用同一 320×240 JPEG 长连接协议。请求无需参数，收到 HTTP 200 后按大端长度、CRC32 和序号依次读取帧。序号可跳过。最多两个观看连接，超限返回 503 与 `CAMERA_STREAM_BUSY`。该 HTTP 路径可脱离 USB 控制会话调用，旧的 `robot.camera.stream()` 仍用于 SDK 控制时的 Wi-Fi 取帧。浏览器及 dev.19 接收端会重连。 [长连接记录格式](../protocols/camera-v1.md#jpeg-长连接) · [便携取流脚本](../examples/portable/59_camera_jpeg_stream.py)

<a id="20-统一固件运行时角色与事件sdk0130dev0"></a>

### 分布式角色、请求和事件

历史多设备分支的 SDK 0.12.0.dev3 与固件 0.11.0-dev.4 已提供受限远端屏幕和页面接口。现行通用固件沿用无线简写和对应的能力检查。 [编号配对](#wireless-shortcuts-api) · [远端屏幕](#wireless-screen-api)

wireless新增set_role(role)、apply()、request(op,args=None)、emit(name,data=None)、events(limit=4)，configure/配对新增可选role。严格合同、最短复制示例、返回与错误、并发/队列限制见[完整分布式接口说明](分布式控制.md#公开接口与错误)；新42/43在portable目录。新capabilities为wireless_unified、wireless_runtime_role、wireless_bidirectional、wireless_events，旧API保留。

交互使用现有屏幕 API 的完整文件为 [44_wireless_screen_interactive.py](../examples/portable/44_wireless_screen_interactive.py)，不新增 SDK/固件接口。SDK0.13.0.dev0、统一固件0.12.0-dev.0，从当前分支根目录运行 `.\.venv\Scripts\python.exe examples/portable/44_wireless_screen_interactive.py`。默认 COM5 复用已保存配对向 COM4 显示 `1234\n9999` 两行；持续输入发送，字面量 `\n` 换行，`/q` 或 Ctrl+C 退出；可选 `--port`、`--text`、`--hold`。每次先清屏再写新文字，1～192 UTF-8 字节、不自动折行；不写配对/接线/页面包/Program，退出释放屏幕，仅原默认页启用时恢复该页；接管停止正在运行的 Program，退出不自动重启，保存策略保持。输入验证、回执、错误及“两行显示正常”的用户确认范围见[交互文字说明](分布式控制.md#交互屏幕文字测试)，回执 `physical_verified=False` 保持原义。

<a id="19-robotwireless无线主从常规引脚"></a>

<a id="19-robotwireless无线主从引脚与屏幕"></a>

### Robot.wireless — 无线主从引脚与屏幕

基础状态/引脚接口最低需要多设备分支 SDK `0.12.0.dev0`、固件 `0.11.0-dev` 的 `wireless_bridge=true`；`node.led` 最低需 SDK `0.12.0.dev1` 和两板固件 `0.11.0-dev.1`；35/36简写和38/39需SDK `0.12.0.dev2`。新增远端 `display/pages` 最低需SDK `0.12.0.dev3` 与两板固件 `0.11.0-dev.2` 的 `wireless_display=true`；LAN v2最低dev.3，当前推荐两板dev.4修正冷屏预算，详见[19.2](#wireless-screen-api)。一主一从，两块同款 ESP32-S3-WROOM-1 N16R8 分别构建 `master` / `slave`；不把主机硬件能力当成从机能力。两种承载选择其一，远端 API 相同。

<a id="wireless-shortcuts-api"></a>

<a id="191-robot无线编号简写sdk-0120dev2"></a>

#### 无线编号简写

以下是SDK0.12.0.dev2加入的电脑端RAM预设，不增加固件协议帧，当前0.11.0-dev.4仍是单peer主从；1～16为预设编号，当前仍只允许一个活动从机，不代表1对多已实现，不用于给本板配置静态IP。既有 `wireless.configure/status/node` 全部保留。

| 接口 | 参数、返回、限制 |
|---|---|
| `xxx.mac()` | 查询本板STA MAC，返回字符串；只读可用。 |
| `xxx.ip()` | 查询本板当前路由器IPv4字符串；ESP-NOW模式或无可用IP返回 `""`，不修改网络。 |
| `xxx.NOW(mac, *, index=1, channel=6)` | 仅RAM设置该编号ESP-NOW目标，返回MAC字符串；组号1～16整数，channel1～13；不保存或直接联网。 |
| `xxx.ip1(address=None, *, port=8765)` ～ `xxx.ip16(...)` | 有address时仅RAM设置对应编号LAN目标并返回地址；省略address时读该槽，未设置或该组当前为NOW时返回 `""`。含ip2～ip15，16组各自独立。 |
| `xxx.ip(index, address=None, *, port=8765)` | 通用IP槽操作，index为1～16整数；含义同ip1～ip16。只有无index的ip()查询本板IP。 |
| `xxx.配对码(code=None, *, index=1)` / `pairing_code(...)` | 省略code在该组生成一次32hex码，传code设置该组共同码；返回码字符串，SDK不写日志。两端须用同码；不能两板分别生成。组间码互不覆盖。 |
| `xxx.配对(index=1)` / `pair(...)` | 仅保存所选完整组到现有单peer固件；一次最多发一条configure，返回saved/reboot_required。任何发送尝试后消费该组码并阻止同对象再次配对()/pair或打开从机，须close、手动RESET、重连；原wireless.configure按兼容行为保留。无自动start/复位/重试。 |
| `xxx.从机(index=None)` | 委托wireless.node；显式index先核对RAM组与活动mode/peer/channel或port，不匹配拒绝，不误控旧peer。无index兼容旧接口；有组1预设时按组1核对。 |

每组独立持有mode、peer、channel、port和key；设置组1不改变组2。同组最后一次NOW或ip地址设置决定mode，切换NOW/LAN保留该组key。pair默认组1，只消费所选组key，不从NVS补全缺少的地址/码，其他组码保留。所有地址setter与码生成/设置拒绝只读连接及活动从机；mac、本机ip和IP槽getter只读可用。RAM地址保留供读取，close或恢复导致本地断开时清除；恢复被板端明确拒绝则保留暂存；配对码发送后已消费，不允许靠重复调用重发。缺地址/缺码或非法组号等为参数/状态拒绝，准备完整前不发送配置。失败或超时可能只一板保存，关闭后重新完成双端流程；保存与重启后的闪灯不能在同一段连接立即连用。

```python
from ai_robot import Robot

with Robot(port="COM5") as xxx:
    xxx.ip1("192.168.1.102")
    xxx.ip2("192.168.1.103")
    xxx.ip16("192.168.1.116")
    print(xxx.ip1(), xxx.ip2(), xxx.ip16())
```

双端同码写法为 `code = a.配对码(index=1)`、`b.配对码(code, index=1)`，设置双方NOW或IP目标后 `a.配对(1)`、`b.配对(1)`；不打印code。手动复位并重新连接后，`xxx.NOW(mac)`或`xxx.ip1(ip)`只设RAM目标，再 `with xxx.从机(1) as node:` 控制。完整短例见[38](../examples/portable/38_short_pair_now.py)、[39](../examples/portable/39_short_pair_lan.py)，参数用途与分阶段说明见[开发指南](开发指南.md#wireless-shortcuts)。

真正1对多仍待固件peer表、逐节点会话/超时/序号、寻址与测试；当前编号预设不能打开两个node。38/39示例脚本在双端保存成功后另外显式start，pair本身不自动start。

前轮dev2仅电脑SDK改变，固件与协议保持不变，无需重编、当轮未重编，沿用此前0.11.0-dev.1主从产物/分区。最终SDK运行290项OK（跳过1项历史quick）、配置20项、编辑器6项、focused48项（20简写+18无线+10例程）通过，全部38个portable文件AST及文档链接/diff检查通过；独立API/秘密/并发/恢复锁序与38/39审查无阻断项。当时新分支独立venv更新editable SDK0.12.0.dev2并确认本src路径，教学SDK0.11.0不变。当轮实板/实物待确认，1对多固件与收发尚未实现/验证，physical_verified=False保持原义。

| 接口 | 参数、返回与行为 |
|---|---|
| `robot.wireless.status()` | 无参数、允许只读 USB。返回角色、模式、`configured/ready`、`mac/peer/channel/port/ip/error` 和 `physical_verified=False`，不返回密钥。ready 仅表示本板初始化条件满足。 |
| `robot.wireless.configure(*, mode, peer, key, channel=6, port=8765)` | `mode` 为 `espnow` 或 `lan`；peer 为单播 MAC 或 IPv4；key 为 32 位十六进制；channel 为 1～13 整数；port 为 1024～65535 整数。需 USB 控制会话，保存 NVS，返回 `saved=True/reboot_required=True`；手动复位后生效。 |
| `robot.wireless.node()` | 仅主机、已配置且就绪的链路可用；建立从机身份握手、独立会话和默认 1 秒心跳。返回 `RemoteNode`，支持 `with`；首版每主机一个活动节点。 |
| `node.get_info()` / `get_status()` | 查询从机身份/状态字典；不使用主机缓存冒充从机。硬件能力和本无线白名单分别判断。 |
| `node.list_pins()` | 按从机分页结果返回引脚字典列表，保留 `reserved/owner` 等含义。 |
| `node.digital.set(pin, mode="input")` | 模式 `input/input_pullup/input_pulldown/output`；`node.gpio.setup(pin, mode)` 为底层形式，也支持 pwm。返回远端配置回执。 |
| `node.digital.read(pin)` / `write(pin, value)` / `release(pin)` | 读返回 0/1；写 value 为 0/1 整数，返回应用回执；释放恢复输入高阻。`gpio.read/write/release` 同义。输出读为指令值，不是电气测量。 |
| `node.analog.set(pin)` / `read(pin)` | 设为普通输入，读返回 12 位 0～4095 原始值；无线 ADC 首版限制 GPIO1～10，仍拒绝保留或已占用引脚。`node.adc.read(pin)` 同义。 |
| `node.pwm.set(pin)` / `write(pin, duty)` | 占空比 0～100 整数，默认 1 kHz；`set_duty` 为 write 别名。返回远端应用回执，PWM 不是真正模拟电压。 |
| `node.led.set(*, red=0, green=0, blue=0)` / `set_rgb(...)` | 新增于SDK0.12.0.dev1/固件0.11.0-dev.1。分量为0～32整数，控制从机板载RGB，不改变主机本地灯。返回red/green/blue、`state="commanded"`、`physical_verified=False`。 |
| `node.led.color(name, brightness=16)` / `set_color(...)` | name为red/green/blue/yellow/white/off，brightness为0～32整数；复用同一led.set命令和回执。 |
| `node.led.off()` | 熄灭从机板载灯，返回命令回执；没有光学反馈。 |
| `node.stop()` | 请求从机停止会话控制的运行输出，熄灭板载RGB、释放显示和GPIO/PWM，返回停止回执；不切断外设供电。 |
| `node.close()` / 上下文退出 | 停止子心跳并尽力关闭从机会话；主机关闭也清理子节点。关闭或从机独立执行6秒租约后熄灭板载RGB并释放显示及普通输出；默认页按原设置恢复。 |

ESP-NOW 的两端 peer 互填对方 STA MAC，并用同密钥、同信道；专用模式暂停路由器配网和网络时钟，保留原网络凭据。LAN 的两端连接同一可互访网络，peer 互填对方固定/预留 IPv4，密钥和 UDP 端口相同。从 ESP-NOW 切为 LAN，先 configure 保存并复位，再通过原 `setwifi()` 配网。更换配置后不自动迁移原远端会话。恢复课程数据会清除无线配对；`keep_wifi=True` 仅保留路由器凭据。

```python
from ai_robot import Robot

with Robot(port="COM5") as master:
    with master.wireless.node() as slave:
        slave.digital.set(12, "output")
        slave.digital.write(12, 1)
        master.wait(1)
        slave.stop()
```

代码会驱动从机 GPIO12 外接 LED。完整配置与分项 GPIO 示例见 [29](../examples/portable/29_wireless_setup.py)、[30](../examples/portable/30_wireless_gpio.py)、[31](../examples/portable/31_wireless_lan_setup.py)。主机或从机若处于维护模式，先由该板 USB 显式退出维护；原映射和引脚资源保护不变。

非法参数为 `ValueError`；旧固件/不可用能力为 `UnsupportedCapability` 或明确板端拒绝；远端核心错误以 `DeviceError` 原 code 传回。超时表示动作结果未知，不自动重发、重连或换承载重发。同一从机本地 USB 与无线控制互斥；仅只读查询可以共存。当前屏幕仅开放[19.2](#wireless-screen-api)运行时白名单，不开放远端servo/audio/config/restore/Program，不录制无线动作；局域网承载不提供应用数据保密。

32查询本板MAC/IP；33隐藏输入密码，只有saved、connected和非空IP同时满足才打印本次成功的IP；两者可用已保存屏幕映射临时显示15秒，不改接线或保存脱机页面。屏幕显示和配网会取得本板USB控制会话，不能和该板的无线控制并行，退出后再无线闪灯。

34一次性双USB配对只需明确两COM与MODE，自动读地址、内存生成共同随机密钥并保存两端，不打印或写电脑文件；双端成功后显式退出维护，手动复位后生效。35/36分别只改目标MAC/IP闪从机板载绿/蓝灯三次，检查保存peer一致，不自动更换配对；AUTO要求电脑只有一个USB候选。37为可选外接GPIO12灯。LAN在ESP-NOW活动模式下须先31显式配置规划/实际IP的LAN模式并复位，再33联网、34读实际IP配对。完整入口见[无线灯测试](../tests/wireless/README.md)。

前轮dev1的远端灯与简化示例已实现。native全回归、SDK运行269项（跳过1项历史quick）、配置20项、编辑器6项、独立环境27项无线/例程focused检查、9项例程流程检查、36个portable文件AST与文档链接通过；远端RGB协议和双端配对独立审查无阻断项。master/slave真实目标编译、最终源码一致性和产物SHA256核对通过；standalone当轮未重编。当轮实际无线HAL及实板灯光、屏幕与失联效果待确认，未刷写、未发布。0.11.0-dev不接受远端led.set/led.off，两板最低需0.11.0-dev.1；dev1当轮未改变其他远端白名单限制。

当前运行新脚本需在新分支独立 `.venv` 安装editable SDK0.12.0.dev3，pyserial使用3.5；选择该工作目录 `.venv/Scripts/python.exe`，避免导入教学main仍保留的SDK0.11.0。

此前dev0实现状态：双角色、ESP-NOW/LAN承载与从机常规引脚接口已实现。native全回归、SDK运行259项（跳过1项历史quick）、配置20项、编辑器6项、portable语法/文档链接及独立只读复审通过；ESP32-S3 master/slave/standalone最终编译通过。实际 HMAC/无线回调/UDP HAL当轮未运行，两块实板与实物验证当轮待完成，回执不改写 `physical_verified=False`。可信课堂配对与此前未见过的旧签名请求边界见[无线协议](../protocols/wireless-v1.md)；软件、角色编译及实物分项结果见[双板测试](多设备无线主从测试.md#验证记录)。

<a id="wireless-screen-api"></a>

<a id="192-从机屏幕运行时接口sdk-0120dev3--固件-0110-dev4"></a>

#### 从机屏幕运行时接口

屏幕白名单最低为0.11.0-dev.2，LAN v2最低为0.11.0-dev.3；当前推荐两板使用0.11.0-dev.4修正屏幕冷初始化预算，LAN主从须使用相容的v2固件，不能与LAN v1混用，不自动降级、换承载或重发。ESP-NOW仍使用v1；SDK接口名称与参数保持相同。

dev.4仅将 `pages.show/pages.text/display.begin/session.close` 的一次总无线交换预算设为1800ms，其余操作仍1000ms，SDK默认USB超时保持2秒。pages.text故障恢复和关闭会话重建默认页也可能走屏幕初始化；延长的是明确有界的等待，不自动重试动作。dev.3原1000ms预算的首次切页超时保留在[验证记录](多设备无线主从测试.md#验证记录)。

用途是按从机已保存的屏幕接线显示文字、切换已保存页面，不配置屏幕或传输页面包。主机和从机都需 `wireless_display=true`，从机另须声明相应 `display/pages` 能力；旧角色固件只支持本地屏幕时仍明确抛 `UnsupportedCapability`，两板均须更新。ST7735s 160×128 本轮接线直接复用，不改NVS或Program。

| 接口 | 参数、返回与限制 |
|---|---|
| `node.display.begin()` | 无参数，按已有屏幕映射初始化，返回从机应用结果字典；未配置或维护模式不自动修复。 |
| `node.display.fill(color="black")` / `clear(color="black")` | 清当前画面，`clear`仅为fill别名，不清除页面文件。color为black/white/red/green/blue/yellow/cyan/magenta颜色名、0～65535的RGB565整数，或各分量0～255的(R,G,B)元组；text同义。 |
| `node.display.text(text, x=0, y=0, color="white")` | text为1～192个UTF-8字节，允许换行、不含其他控制字符；x/y为0～319整数，板端进一步按旋转后屏幕范围校验。160×128横屏为x=0～159、y=0～127；先begin。 |
| `node.display.brightness(percent)` | percent为0～100整数；仅已保存GPIO背光映射时可用，不保存本次亮度为新配置。 |
| `node.display.release()` | 释放显示输出，保留型号、IO映射和页面文件，不切断外部电源。 |
| `node.pages.info()` | 无参数，返回保存状态、页面摘要、大小/校验、默认页等信息字典；不下载页面内容。 |
| `node.pages.show(id="home")` | 显示保存的页面，清除全部RAM文字覆盖；要求该页存在且尺寸匹配当前屏幕。id以ASCII字母开头，只含字母/数字/下划线，最长24字符。 |
| `node.pages.text(id, text)` / `set_text(id, text)` | id是当前页已有的**文字控件ID**；格式同页面ID。text为1～192个UTF-8字节，允许换行。须先show；返回命令回执。只在RAM覆盖，下一次show清除，不写页面包或Program。 |

示例会改变从机屏幕，先完成双端LAN配对；只改主机COM、从机IP和已有的页面/控件ID。ESP-NOW时改用 `master.NOW(从机MAC, index=1)` 选择既有配对目标。

```python
from ai_robot import Robot

with Robot(port="COM5") as master:
    master.ip1("192.168.3.247")
    with master.从机(1) as slave:
        slave.pages.show("home")
        slave.pages.text("status", "主机发来的文字")
        master.wait(2)
        slave.pages.show("status")
        slave.pages.set_text("status", "状态页文字")
        master.wait(2)
```

完整[40号例程](../examples/portable/40_wireless_screen.py)另演示display.begin/clear/text。页面不存在、当前页没有指定文字控件分别返回 `DeviceError`（如 `DEVICE_NOT_FOUND`）；尺寸不匹配为 `CONFIG_INVALID`，维护状态为 `MAINTENANCE_REQUIRED`；驱动失败为 `HARDWARE_ERROR`，参数校验仍区分本机 `ValueError` 与板端 `INVALID_ARGUMENT`。没有GPIO背光时brightness被板端明确拒绝。返回的 `state="commanded"`、`physical_verified=False`只表示回执原义，没有光学反馈；超时动作不自动重发。

仅提供上述facade，不开放 `display.configure/set/unconfigure`、rect/line/bitmap/image、页面upload/download/clear/startup，也不透传配置/恢复/Program/servo/audio。关闭、stop或租约到期会释放显示；原默认页启用时可能恢复，关闭时背光可能灭。本次显示不自动成为脱机画面；从机USB控制须等无线会话结束。实现、自动化/目标编译与本轮实板结果分别以[验证记录](多设备无线主从测试.md#验证记录)为准；人工确认另列，协议physical_verified=False保持原义。

2026-12-06的COM5主/COM4从均已安装dev.4并完成app-only校验；SDK0.12.0.dev3、默认USB超时2秒的LAN检查17项全部通过：冷home为1.3124秒、热status为0.0991秒，两页文字与display.begin/clear/text回执通过，40次device.info及60秒保持通过。退出后从机display.active=False，符合原startup_enabled=False；配置hash/修订、页面CRC和Program策略保持。用户原话“切页和中文正常”仅确认这块ST7735s 160×128的切页与中文；退出/断链光学、引脚电气、ESP-NOW、其他屏幕和实际断电未确认。


<a id="wireless-indicator-api"></a>

<a id="193-持续互通指示sdk-0120dev4--固件-0110-dev5"></a>

#### 持续互通指示

`robot.wireless.configure_indicator(mode="rgb", *, pin=None, brightness=8)` 只配置当前USB设备的系统灯；不是远端node接口，不发送配对码、不改变16组RAM地址。要求本地控制会话和maintenance=True；调用前显式maintenance.enter，成功后显式start。两板各配置一次，电脑退出后固件继续双向探测。默认off。

| 参数/用法 | 含义与限制 |
| --- | --- |
| `mode="rgb"` | 板载RGB，brightness为整数1～32，默认8；pin必须省略。互通绿常亮，应用交互蓝闪150ms，离线灭 |
| `mode="gpio", pin=12` | 空闲普通数字输出脚，高有效LED+限流电阻+GND；brightness使用默认8但不发送/不调光。互通HIGH，交互短LOW，离线LOW |
| `mode="off"` | 关闭并释放旧指示灯；pin省略、brightness用默认8 |

成功返回 `{"saved": True, "reboot_required": False, "indicator": {...}}`；不自动start、重启或重发。无wireless_indicator能力抛UnsupportedCapability；电脑非法参数抛ValueError，板端无效或保留脚报INVALID_ARGUMENT，占用报RESOURCE_CONFLICT，非维护报MAINTENANCE_REQUIRED，保存失败报STORAGE_ERROR。若设置已保存而旧灯释放失败，HARDWARE_ERROR明确提示新设置下次启动生效，旧运行时保留资源所有权且不驱动新脚；不能把这一失败当作完全未保存。灯驱动失败与通信离线分开报告。

启用后灯资源专用，普通led/GPIO及冲突Program先明确拒绝；不能后台循环覆盖用户刚写的颜色。关闭指示后原灯光接口恢复原语义。屏幕/舵机/音频映射、Program文件和策略保持，系统灯配置使用独立NVS项。GPIO不支持低有效；不提供遥控器闪烁编码或多peer汇总。

状态读取用 `robot.wireless.status()`：peer_connected为近期匹配探测应答确认的互通；peer_last_seen_ms为最近确认距今毫秒，未确认为None；traffic仅应用Request/Response交互，后台探测本身不闪；presence_error为独立探测错误。indicator含mode/pin/brightness/state/owner/error/physical_verified=False。双方每1秒探测、应答窗口600ms、4秒未确认离线；错误/迟到/重复应答不刷新在线计时，不影响应用序号、会话和去重状态。

完整配置例程见[41_wireless_indicator.py](../examples/portable/41_wireless_indicator.py)，验证分层见[连接灯测试](多设备无线主从测试.md#wireless-indicator-test)。基础持续指示dev.5和自选颜色dev.6的自动化/三角色编译/独立审查及实板记录均已补齐；绿/蓝、黄/紫人工反馈单列，旧屏幕验证仍只作历史记录。


<a id="194-自选连接灯颜色sdk0120dev5--固件0110-dev6"></a>

#### 自选连接灯颜色

完整签名为 `configure_indicator(mode="rgb", *, pin=None, brightness=8, connected_color=None, traffic_color=None)`。两色仅RGB模式可传，分别控制互通常亮、应用交互短闪；离线仍全黑。底层与普通LED共用纯颜色解析和writeLed驱动，配置不会调用普通led.color产生额外即时IO，led.set/color/别名的旧请求与错误保持。

| 新参数 | 合同 |
| --- | --- |
| `connected_color=None` | 省略时按brightness生成绿；字符串red/green/blue/yellow/white/off采用与led.color相同的brightness；三元RGB tuple采用与led.set相同的绝对整数通道0～32 |
| `traffic_color=None` | 省略时按brightness生成蓝；显式颜色规则同上，150ms脉冲时长不变 |

显式参数需本机wireless_indicator_colors=True，旧FWdev.5没有此能力时UnsupportedCapability且不发配置；省略两色仍允许旧wireless_indicator能力。GPIO/off传任意非None颜色拒绝；不接受列表、RGB565、bool或浮点。颜色名精确小写，普通LED默认brightness=16/允许0的合同不变，指示配置brightness仍1～32。

SDK将显式颜色编码为JSON对象 `{red,green,blue}`（三个键必需、0～32整数），Core严格验证、持久化normalize两色并在status.indicator中返回实际通道对象。brightness只生成缺省色/解析颜色名，显式tuple不再缩放。新颜色保存失败/清旧灯失败沿用 [持续互通指示](#wireless-indicator-api) 的错误与所有权约定；旧仅brightness记录继续读为原绿/蓝。直接编辑[41例程](../examples/portable/41_wireless_indicator.py)顶部两色常量即可复制使用。


自选色已实现并通过全native、SDK343项/跳过1项、三角色编译及源码/产物核对，交叉只读审查无阻断。COM5主/COM4从已烧dev.6；自选黄/紫颜色、交互、重启保持与原内容保留均有回执，用户确认“黄灯常亮、交互紫闪正常”。当前恢复绿/蓝；GPIO电气、ESP-NOW和实际断电仍未验，详见验证表。

## 视觉识别、训练与 AI 网关

`Vision`、`ImageTrainer`、`VoiceClient` 和硬件执行模块在电脑 Python 进程运行，可通过 `Robot` 把经过检查的动作交给板端。 [AI 与硬件协同](AI实验与硬件协同.md)

<a id="ai-实验室接口0180distributed"></a>

### AI 实验室、模型与识别函数

这些入口从 `ai_robot` 导入，在电脑上运行。实验窗口需要 Tcl/Tk，并在 Python 主线程打开。相机索引 `camera=0` 指第一路本机摄像头。识别结果可传给设备程序，通过 SDK 触发显示、灯光或其他动作。

| 入口 | 参数与返回 |
| --- | --- |
| `open_lab(name="image", *, workspace=None)` | 按名称打开实验。可用名称包括 `image`、`gesture`、`vision` 和 `hardware`。可指定学习数据目录 `workspace`。正常关闭返回 `0`，未知名称抛出 `ValueError`。 |
| `open_labs(*, workspace=None)` | 打开全部实验的选择窗口。选择后进入相应实验，直接关闭返回 `0`。 |
| `copy_examples(directory, *, overwrite=False)` | 将随 SDK 安装的示例复制到目标目录，返回本次写入的 `Path` 列表。默认保留已有同名文件。 |
| `ImageTrainer(root=None, *, camera=0)` | 载入或创建训练数据目录，默认 `AI_Maker_Training`。用 `add()` 导入样本，用 `capture()` 采集，用 `train()` 训练并写出模型。 |
| `Vision(camera=0, model_dir=None, *, image_model=None)` | 建立可复用的识别对象。首次使用时加载模型，需要拍摄时才打开摄像头。传入 `image_model` 可使用课堂训练的 NPZ 模型。 |
| `recognize_image(image=None, *, camera=0, model_dir=None, min_score=.65, image_model=None)` | 对路径、Pillow 图像或 SDK `Frame` 分类。省略 `image` 时用本机摄像头拍一帧。返回识别结果字典，单次调用结束时释放识别资源。 |
| `recognize_gesture(*, camera=0, model_dir=None, min_score=.65, stable_frames=3)` | 从本机摄像头识别手势，返回识别结果字典。稳定帧数接受 1～9 的整数，取帧结束时关闭本次使用的相机。 |
| `Vision.gesture_frame(frame, *, min_score=.65)` | 对外部 SDK `Frame` 进行单帧手势识别，返回同一识别字典。模型的视频时间戳单调递增，单帧结果不累计稳定性，返回图像由调用方关闭。 |
| `check_vision_models(directory=None)` | 只读检查模型文件及哈希，返回包含 `file`、`path`、`valid` 和 `sha256` 的列表。 |
| `prepare_vision_models(directory=None)` | 校验内置模型或将模型准备到指定目录，返回同样结构的校验结果。发现已有文件校验不符时抛出 `ValueError` 并保留原文件。 |

`min_score` 是 0～1 的分数门槛。使用识别结果控制硬件前先检查 `result["accepted"]`。未达到条件时读取 `reason`，结果中的 `label` 为空。结果中的独立图像由调用方在使用后关闭。循环识别可以用 `with Vision() as vision:` 复用相机和模型。 [识别字段、异常和示例](Python识别函数.md)

```python
from ai_robot import copy_examples

for path in copy_examples("AI 示例"):
    print(path)
```

上例只把示例复制到当前目录下的「AI 示例」。训练和硬件联动的完整参数可在对应专题查阅。 [图像训练接口](可视化训练与统一SDK.md) · [硬件协同接口](AI实验与硬件协同.md)

### 板载摄像头的电脑推理接口

| 入口 | 参数、返回值与异常 |
| --- | --- |
| `BoardCameraFeed(host, *, format="auto", timeout=6.0, white_balance=(1,1,1), rgb565_size="160x120")` | 显式指定 CAM 的单播 IPv4，通过 TCP 80 取流。进入上下文开始取图，每实例一个消费者。长连接遇到无数据时最多等待 3 秒，若指定更短的 `timeout` 则按该值，然后自动重连。RGB565 尺寸可设 `160x120` 或 `320x240`，旧固件回退到相同尺寸的单帧。白平衡依次为 0.25～4 的 RGB 增益。 |
| `feed.read(*, timeout=.25)` | 返回最新校验通过的 SDK `Frame`，像素为 `rgb24`。在等待时间内未收到新帧时返回 `None`；连接、帧头或 CRC 故障报告 `ConnectionLostError`，后台自动重连。有效负载的解码故障报告 `ProtocolError`。 `Frame.captured_at` 是电脑本地单调时钟估计，`frame_id` 来自相机序号或旧 JPEG 批帧的本机序号。 |
| `feed.read_jpeg(*, timeout=.25)` | 使用 `format="jpeg"` 时返回已校验的原生 320×240 JPEG 字节，可直接转发给浏览器。和 `read()` 共用同一个最新帧位置，超时返回 `None`。|
| `BoardVision(*, mode="object", image_model=None, model_dir=None, min_score=.65, stable_frames=3)` | 支持 `object`、`gesture`、`pose`、`color`。 `pose` 需要朝向标签的课堂 NPZ，`object` 可选 NPZ。 `model_dir` 与原 `Vision` 目录语义相同。稳定帧数为 1～9，分值阈值为 0～1。 |
| `vision.recognize(frame)` | 返回 JSON 兼容的结果字典。 `status` 为 `ok`（至少一个字段已确认）、`waiting`、`no_detection` 或 `stale`。识别项 `object`、`pose`、`color` 在无有效结果时为 `None`。结果还含 `schema_version=1`、`source`、`frame_id`、`reason` 和 `physical_verified=False`。输入过期或重复时不会累计到新结果。 |
| `vision.unavailable(source, reason="no_recent_frame")` | 用于取流失败或长时间无新帧。清除历史候选并返回 `status="offline"`、`frame_id=None`，三个识别字段均为空。 |
| `robot.camera.begin_live_display(host)` | 在屏幕板的 USB 控制会话内启用临时 JPEG 投屏，底部预留 40 像素。需要已保存屏幕映射、已连 Wi-Fi、并声明 `camera_display_live`。返回 `state="queued"`、`width`、`height`、`video_height`。 `robot.stop()` 或关闭会话释放。 |
| `robot.camera.display_overlay(first, second="")` | 更新实时画面底部两行，各支持 0～96 UTF-8 字节且为单行。返回 `state="queued"`。1.5 秒未更新时清掉旧标签。 `display_status()` 的 `live`、`drawn`、`overlay_drawn` 分别报告模式和成功写入计数。 |

```python
from ai_robot import BoardCameraFeed, BoardVision, ConnectionLostError, ProtocolError

with BoardCameraFeed("192.168.3.132") as camera, BoardVision(mode="color") as vision:
    try:
        frame = camera.read(timeout=2)
    except (ConnectionLostError, ProtocolError) as error:
        result = vision.unavailable(camera.source, str(error))
    else:
        result = vision.recognize(frame) if frame is not None else vision.unavailable(camera.source)
    print(result)
```

从同一来源连续调用可得到稳定类别。上面的单帧示例可能返回 `waiting`，可使用 63 号例程等待一个确认结果。上下文退出释放取流和已加载模型。彩图只在电脑内存中处理，序列化结果无图像数据。 [完整启动方式](Python识别函数.md#板载摄像头与电脑识别) · [相机 HTTP 协议](../protocols/camera-v1.md)

<a id="18-ai-语音服务器sdk-090091-扩展任务与录音控制"></a>

### VoiceClient 与 Robot.ai — AI 网关

| 方法 | 用途 |
|---|---|
| `VoiceClient(url, device_id=None, token=None, *, timeout=90)` | 创建电脑端客户端。地址使用服务器根地址或 /voice-api/v1，支持 HTTPS 和本机 HTTP。 |
| `robot.ai.set(url, device_id=None, token=None, *, timeout=90)` | 在当前 Robot 对象设置连接参数。省略凭据时，可在发出请求前分别设置。 |
| `ai.AIID(device_id)` | 设置设备 ID，3～64 个字母、数字或 ._:-。VoiceClient 和 robot.ai 都可调用。robot.ai 未指定地址时使用原项目 HTTPS 网关。 |
| `ai.AItoken(token)` | 设置设备 Token，1～512 个可打印 ASCII 字符，且不得包含空格。设置方法只更新当前对象的内存。 |
| `voice.ask(text, *, audio=False, progress=False, on_text=None, on_segment=None, cancel_event=None)` | 提交 1～8000 字符的非空文字并等待回答。两个回调分别接收 `text` 和 `(index, text, AudioClip)`。`audio=True` 另下载完整音频。`robot.ai.ask()` 同义。 |
| `voice.dialogue(clip, *, audio=True, progress=False, on_text=None, on_segment=None, cancel_event=None)` | 提交已有 `AudioClip` 并等待，可处理文字和音频分段。只需要分段时传 `audio=False`，避免最后再下载完整音频。`robot.ai.dialogue()` 同义。 |
| `voice.submit_text(text)` | 仅提交一次文字，返回服务器任务号字符串，参数限制同 `ask()`。`robot.ai.submit_text()` 同义。 |
| `voice.submit_audio(clip)` | 仅提交一次已有 `AudioClip`，返回任务号；16 kHz、单声道 PCM16LE，最多 30 秒，服务器可能另有限制。`robot.ai.submit_audio()` 同义。 |
| `voice.get_job(job_id)` | 单次 GET，返回经校验的 `job_id/status/recognized_text/answer_text/segment_count/error` 字典。失败任务返回 `status="failed"`，`error` 为 SDK 安全归类提示，不含服务器原始错误正文；正常为 `None`。`robot.ai.get_job()` 同义。 |
| `voice.wait_job(job_id, *, audio=False, progress=False, on_text=None, on_segment=None, after_segment=-1, cancel_event=None)` | 仅 GET 查询原任务、分段和所需音频，完成返回 `VoiceReply`。超时、取消、失败抛出 `VoiceError`。`robot.ai.wait_job()` 同义。 |
| `robot.ai.talk(seconds=3, *, play=True, progress=False, stream=False, on_text=None, cancel_event=None)` | 固定时长录音后问答，默认等完整回复后播放。`stream=True` 按就绪段播放，`reply.audio=None`；`play=False` 只取文字且无需功放。 |
| `robot.ai.start_recording(*, max_seconds=20, play=True)` | 配置网关及音频并启动后，后台采集且立即返回，不上传；上限 0.2～30 秒。`play=False` 只要求输入能力和麦克风配置。旧名 `record_start()` 同签名。 |
| `robot.ai.finish_recording(*, progress=True, play=True, on_text=None, on_segment=None, cancel_event=None)` | 停止采集并提交一次，默认逐段打印并自动播报；`play=False` 不自动取音频，但 `on_segment` 仍会取得音频供回调使用。完成返回 `VoiceReply(audio=None)`，少于 0.2 秒返回 `None`。旧名 `record_end()` 同签名。 |
| `robot.ai.cancel_recording()` | 停止并等待采集线程清理，丢弃未提交录音，不上传。有录音返回 `True`，无录音返回 `False`；正在结束录音/提交时拒绝并报 `recording_busy`。 |

`progress=True` 把提交、接收、任务阶段以及最终用时打印到终端。`on_text(text)` 和 `on_segment(index, text, clip)` 都是同步回调，段号从 0 开始；回调耗时均暂停网关等待预算。启用任一回调时读取分段，完成时核对总段数。若任务后来失败或超时，已交付的分段只代表部分回复。

`job_id` 须为 32 位小写十六进制字符串；状态为 `queued/transcribing/generating/completed/failed`。`get_job()` 的未就绪文字可能为空。`after_segment` 是最后已处理的段号，严格要求整数且至少为 `-1`；默认 `-1` 从首段开始，仅在提供回调时可设为其他值。恢复等待时传入已处理段号可避免重复回调，最终 `VoiceReply` 仍含完整文字。换进程后可用相同服务地址和设备凭据恢复，须自行保留任务号和处理段号，且服务端任务未过期。此接口不保证跨新任务的多轮上下文。

`VoiceReply` 提供 `job_id`、`recognized_text`、`answer_text` 和 `audio`（`AudioClip` 或 `None`）。HTTP、任务、响应格式错误抛 `VoiceError`，可用 `RobotError` 一并捕获；参数错误抛 `ValueError`，缺少固件能力或音频配置抛 `UnsupportedCapability`。`VoiceError.job_id` 在已取得或明确查询任务号时为该编号，否则为 `None`。`timeout` 配置每次调用请求和轮询的等待预算，单位秒，范围 `(0, 300]`，不含录放及同步回调时间。SDK 在请求和分块读取之间检查截止时间，已阻塞的网络操作可能略超预算。

超时后对同一编号再次调用 `wait_job()` 重新获得本次预算，只发 GET，SDK 不重发 POST。提交回执超时且未知任务号时不能判断服务器是否已经接收，应核对服务器日志后再决定。单个 `AudioClip` 最长 30 秒，完整长回答音频可能超过该上限，改用 `audio=False` 和 `on_segment`，或 `talk(stream=True)` 逐段处理。

`VoiceError.code` 可用于自定义提示。`invalid_credentials` 表示网关拒绝设备凭据，`quota_exhausted` 表示服务已报告额度或余额不足，`rate_limited` 表示服务限流。`connection_error`、`timeout`、`tls_error` 分别表示连接失败、超时和 HTTPS 连接异常。`cancelled` 表示通过 `cancel_event` 停止本地等待。其他错误包括 `http_error`、`job_failed`、`protocol_error`。

`cancel_event` 须为 `threading.Event`。调用前已置位时不上传、不查询；其他线程或界面可用 `.set()` 请求停止。SDK 在请求、读取及轮询边界检查，不能抢占正在阻塞的网络操作或同步回调。取消后服务端任务可能仍运行；携带原任务号可继续等待，下一次调用应使用未置位的事件。服务器没有对话任务取消接口。

一轮录音尚未结束时重复开始会得到 `recording_busy`，没有进行中的录音便调用结束会得到 `recording_inactive`。`start_recording(play=False)` 后改用 `finish_recording(play=True)`，会重新校验输出能力和功放配置。纯麦克风用 `audio.set(..., dout=-1, sd=-1)`，开始和结束均传 `play=False`。关闭 Robot 会停止未提交录音；按 Ctrl+C 退出时释放板端会话。已经提交的任务可能继续运行，已播放音频不能撤回。

`talk()` 和录音控制使用普通 USB 会话及 `audio.set(...)`、`robot.start()` 已启动的音频硬件。完整按钮播报见 [单文件 AI 测试](../tests/ai/ai_test.py)。可复制到其他电脑的范例：[21_ai_dialogue.py](../examples/portable/21_ai_dialogue.py)、[23_ai_jobs.py](../examples/portable/23_ai_jobs.py)、[24_ai_record_control.py](../examples/portable/24_ai_record_control.py)。协议见 [voice-gateway-v1](../protocols/voice-gateway-v1.md)。

实现状态：任务控制、回调扩展、本地取消、纯麦克风和逐段播放由 SDK 0.9.1 实现，沿用原网关和固件，不要求升级教学固件。自动化检查是否通过以 [验证记录](verification.md) 为准；真实录音、出声和取消时的实物表现仍待本轮接线确认。

### Robot.ai — 脱机语音助手

以下接口用于声明 `standalone_voice=true` 的 N16R8 通用固件。开发板上的助手使用已保存的屏幕配置和 Wi-Fi，USB 用于首次配置与诊断。 [脱机语音助手接线和用法](ESP32脱机语音助手.md)

| 方法 | 用途 |
| --- | --- |
| `robot.ai.standalone_status()` | 查询助手的保存状态及当前运行状态。允许 `Robot(read_only=True)` |
| `robot.ai.configure_standalone(*, enabled, ...)` | USB 控制会话保存完整配置。传 `enabled=False` 清掉保存的助手配置及密钥 |

启用时填写 `url`、`api_key` 并按协议填写其余参数。

| 参数 | 格式和作用 |
| --- | --- |
| `protocol="voice_gateway_v1"` | 可选 `voice_gateway_v1`、`openai_compatible`、`custom_json` |
| `url` | HTTPS 地址，最多 255 个 ASCII 字节，可带端口。网关模式填写源站或 `/voice-api/v1`，兼容模式填写聊天 API 基址，`custom_json` 填完整 POST 路径 |
| `api_key` | 1～512 个不含空格的可打印 ASCII 字符，用于网关或聊天请求的鉴权。原项目网关填设备 Token |
| `username=None` | 可选，1～64 个 ASCII 字母、数字或 `._@:-`，供聊天或网关识别用户 |
| `device_id=None` | 网关可选，3～64 个 ASCII 字母、数字或 `._:-`。已登记设备按服务器要求填写 |
| `button_pin=2`、`record_seconds=4` | 按钮 GPIO 与 GND 相接。已有板载 BOOT 时可用 `button_pin=0`，启动就绪后短按触发。录音秒数为 1～10 的整数 |
| `bclk=42`、`ws=41`、`din=21`、`dout=40`、`sd=39` | I²S 时钟、录音数据、播放数据和功放使能。按实际接线填写可用且互异的 GPIO。硬件固定使能时 `sd=-1` |
| `mic_channel="left"`、`volume=20` | 麦克风 `left` 或 `right`，与模块 L/R 接线一致；功放音量为 0～100 的整数 |
| `model=None` | `openai_compatible` 的聊天模型必填 |
| `speech_url=None`、`speech_api_key=None` | 兼容语音 API 基址和密钥成对填写，`custom_json` 必填。兼容聊天模式省略时使用同一基址与密钥 |
| `stt_model="whisper-1"`、`tts_model="tts-1"`、`tts_voice="alloy"` | 直连语音服务要用的转写模型、合成模型与音色。按实际服务的可用型号设置 |
| `auth_header="Authorization"` | 自定义聊天鉴权。可用 `Authorization`（Bearer）、`X-API-Key`、`Api-Key`（原始密钥） |
| `prompt_field="text"`、`reply_path="answer"` | 自定义聊天的输入 JSON 字段与输出文字路径，例如 `question` 和 `data.items.0.reply` |

查询与配置返回 `enabled`、`active`、`state`、`error`、`physical_verified=False`。启用后另含 `url`、`protocol`、`button_pin`、`record_seconds`、`audio`，直连模式附 `direct` 的公开参数。相关回报用于诊断，屏幕和扬声器效果以实物观察为准。可手动关闭 USB 控制会话让助手恢复。

参数非法抛出 `ValueError`，固件缺少新能力或只读会话尝试写入时抛出 `UnsupportedCapability`。固件拒绝配置时通过 `DeviceError.code` 读错误码，例如 `RESOURCE_CONFLICT` 对应屏幕配置、GPIO 资源或已选无线模式，`STORAGE_ERROR` 对应保存故障。运行错误通过状态字段查询。 [状态、网络和兼容示例](ESP32脱机语音助手.md#运行状态与排查) · [USB 操作](../protocols/usb-v1.md#脱机语音助手)

控制会话结束后，若助手的按键或 I²S 引脚仍被占用，`standalone_status()` 返回 `active=false` 和 `error="RESOURCE_CONFLICT"`。完成外设清理后可恢复助手。

## 公共数据类型与异常

这些类型可以从 `ai_robot` 导入。模块章节给出常用的创建方法，以及字段在不同固件与运行环境下的含义。

### 可导入的数据类型

| 类型 | 常用字段或成员 | 相关接口 |
| --- | --- | --- |
| `Frame` | `pixels`、`width`、`height`、`pixel_format`、`frame_id`、`source`、`captured_at` | 相机和视觉处理中的单帧数据 |
| `CameraSettings` | `model`、`format`、`byte_order`、`channel_order`、`white_balance` | `robot.camera.set()` 的电脑端取帧和解码设置 |
| `CameraShot` | `frame`、`pixel_format`、`sensor_pid`、`sensor_model`、`received_bytes` | `robot.camera.capture()` 及取帧会话的回执 |
| `AudioClip` | `pcm`、`sample_rate`、`channels`、`sample_width`、`samples`、`duration_seconds`、`levels` | 录音结果、PCM 或 WAV 数据 |
| `VoiceReply` | `job_id`、`recognized_text`、`answer_text`、`audio` | 语音网关完成后的回复 |
| `ClassificationResult` | `label`、`score`、`score_kind`、`source`、`model_id` | 模型分类结果 |
| `Detection`、`PerceptionResult` | 单个目标有 `label`、`score` 和 `bbox`，感知结果包含关联的 `frame`、`detections` 和 `model_id` | 视觉识别与硬件联动 |
| `VisionProvider` | `predict()` | 自定义视觉提供者的接口 |
| `HardwareBindings`、`PreparedPlan`、`ExecutionReport` | 分别描述硬件映射、会话绑定的待执行动作和执行结果 | `ActionExecutor` |

相机回执同时提供传输像素格式和电脑端解码后的帧。识别结果的分数含义由 `score_kind` 给出，查询或序列化字段时按实际对象类型处理。 [识别结果与模型](Python识别函数.md) · [硬件执行约束](AI实验与硬件协同.md)

### 异常与处理方式

| 异常 | 含义与处理 |
| --- | --- |
| `ValueError` | SDK 参数、选项或输入格式不合约定，先检查参数。 |
| `UnsupportedCapability` | 当前固件缺少能力、当前连接模式不适用，或接口在当前会话中不可用。查 `get_info()["capabilities"]` 与该接口的前提。 |
| `DeviceError` | 板端按协议拒绝请求，包含 `code`、`message` 和 `request_id`。例如资源冲突应查 `list_pins()`。 |
| `ProtocolError` | 回执格式、长度、校验值或设备协议不符。对可能已完成的写入先查询状态。 |
| `RequestTimeout` | 未在时限内收到对应回执。动作可能已执行，先查状态，再决定是否重发。 |
| `ConnectionLostError` | 连接或会话失效，重新建立连接并查询现状。 |
| `RobotError` | USB 与设备控制类错误的公共基类。 |
| `VoiceError` | AI 网关通信或任务相关失败，按任务状态排查。 |

可使用只读连接查询当前状态或配置修订号。溯源时同时保留设备错误码和请求编号。 [传输与诊断示例](#异常及传输扩展) · [USB v1 协议](../protocols/usb-v1.md)

## 测试、示例与验证

按功能选择便携示例，运行前核对组合中的串口、硬件和安装版本。验证记录按自动化、目标编译、板端回执和人工观察列出。

<a id="12-测试位置与验收"></a>

### 测试位置与验收

01信息例程现为只读；18只有 `--wifi` 才配网并隐藏输入密码；40默认复用当前配对，页面尺寸不匹配时继续直接文字。[45状态查询](../examples/portable/45_teaching_status_check.py)、[46音频手测](../examples/portable/46_teaching_audio_check.py)、[47引脚手测](../examples/portable/47_teaching_pin_check.py)，46/47先填顶部实际接线再加 `--run`。教学完整范围、运行命令、参数/错误/清理与验证限制见[功能对标](教学功能对标与测试.md)。

可运行的脚本按类别列在 [便携示例目录](../examples/portable/README.md)。首次连接和固件安装见 [开发指南](开发指南.md) 和 [分区与版本兼容](固件安装与版本兼容.md)。音频接线与真实声学观察见对应的 [I²S 测试](数字模拟IO与音频测试_V0.5.md)。各版本的构建和实板结果见 [验证记录](verification.md)。

软件、构建、实际板端配置及物理收音/出声分别验收；FakeHardware合成的PCM或仅driver_ok=true不证明真实麦克风/扬声器工作。当前用户将自行调整接线，实际声音质量仍待其测试。

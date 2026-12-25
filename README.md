# 统一分布式控制：同BIN、软件角色、双向请求与事件

`codex/multidevice-integrated` 汇集分布式控制、CAM 联动、无线多设备和电脑视觉巡检。 [整合与验证记录](docs/verification.md#multidevice-integration) · [历史分支与恢复命令](docs/分支归档.md)

[单板离线硬件测试](离线硬件测试/README.md)包含 50 个可保存、重启和逐项验证的样例。

本分支源码 SDK **0.18.0+distributed.2** 包含十二个实验室、图像/手势预训练模型和 22 个 AI 示例。在本分支目录运行 `python 安装SDK.py`，再运行 `python 启动AI课堂.py`。 [本分支安装与使用](docs/AI实验室分支使用说明.md)。

开发指南按用途组织安装、接线与操作步骤。SDK 库参考手册可按模块查询方法签名、返回值和错误。 [分类开发指南](docs/开发指南.md) · [SDK 库参考手册](docs/SDK函数说明与示例_V0.6.md)

N16R8 通用固件源码 `0.12.0-dev.21` 新增脱机语音助手，可由 ESP32 经 Wi-Fi 直接问答、显示和播报。 [接线与使用](docs/ESP32脱机语音助手.md) · [0.12.0-dev.20 预发布](https://github.com/moran-007/Class_ESP_AI/releases/tag/firmware-0.12.0-dev.20)

`set` 声明本次会话使用的引脚，`configure` 显式保存。历史配置在初始化对应外设时才申请 GPIO。 [引脚规则复核](docs/引脚规则同步复核.md) · [48 号例程](examples/portable/48_session_pins.py)

新增[教学全功能对标](docs/教学功能对标与测试.md)、[45只读检查](examples/portable/45_teaching_status_check.py)、[46音频手测](examples/portable/46_teaching_audio_check.py)、[47引脚手测](examples/portable/47_teaching_pin_check.py)和[简易课程规划](docs/简易课程规划.md)。音频/引脚文件默认仅说明，填实际接线后显式运行。

统一角色、双向通信和运行时旋转的早期记录使用 SDK 0.13.0.dev3 与固件 0.12.0-dev.2。现用通用固件继续提供软件选角色与无线屏幕。`44_wireless_screen_interactive.py` 可用于已配对板的交互文字测试。此前的 COM4/5 屏幕方向和设备回执见对应记录。 [分布式配置与验证](docs/分布式控制.md) · [无线屏幕示例](examples/portable/44_wireless_screen_interactive.py)

以下保留原多设备分支的历史介绍与兼容信息。

# AI小创客本地固件与Python SDK

旧多设备开发分支的 **SDK 0.12.0.dev5 / 固件 0.11.0-dev.6**，增加[持续互通指示灯](examples/portable/41_wireless_indicator.py)，支持两块同款 S3 的 ESP-NOW 或路由器局域网 UDP 主从实验。可用 `从机.pages.show/text` 切换已有页面、更新文字，或 `从机.display.text` 直接绘字，见[无线屏幕示例](examples/portable/40_wireless_screen.py)。当前LAN使用v2，两板须同步升级；ESP-NOW保留v1。保留 `NOW`、`ip1`～`ip16`、`配对码`、`配对` 和 `从机(编号)` 简写；编号只预留未来配置，现固件一次仍只控制一个从机。见[测试入口](tests/wireless/README.md)和[完整步骤](docs/多设备无线主从测试.md)。原教学内容保存在 `main` 提交 `3e239f3`（SDK 0.11.0 / 固件 0.10.0）；公开下载不包含本分支的新通信能力，实物结果与软件回执分别记录。

[AI 页面、音频与计时示例](examples/portable/28_ai_pages_clock.py)及 `robot.restore_defaults()` 继续可用。多设备统一固件构建后，使用 USB 命令为各板配置无线角色。 [开发指南](docs/开发指南.md) · [无线角色配置](docs/分布式控制.md#最短配置与角色切换) · [本地恢复](docs/教学固件本地恢复.md)

开发时先在本工作目录创建独立环境 `python -m venv .venv`，再用 `.venv/Scripts/python.exe -m pip install -e "./sdk/python[drawing]"` 安装，避免改变教学 `main` 使用的 Python 环境。

用电脑上的 Python 通过 USB 控制 ESP32-S3：配置 GPIO、舵机、屏幕和音频，也可以把支持的流程保存到板上独立运行。

## 在线安装 Python SDK

在运行自己程序的 Python 3.11+ 环境中安装。下面的命令会同时安装串口和绘图依赖。

```powershell
python -m pip install --upgrade "ai-maker-robot[drawing] @ https://voice.bsnlch.xyz/downloads/ai-maker-sdk/0.11.0/ai_maker_robot-0.11.0-py3-none-any.whl"
```

安装完成后，在任意文件夹的 Python 脚本中写 `from ai_robot import Robot`。IDE 选择刚用于安装的同一个 Python 解释器。

此前 **SDK 0.10.0 / 教学固件 0.9.0** 增加自定义固化页面、预置三页和跨页后台整数变量；完整用法与资源上限见 [开发指南](docs/开发指南.md#program-pages)。固化页面需要板端声明 `standalone_page_program=true`，仅升级 SDK 不会升级固件。

[SDK 0.9.0 发布页](https://github.com/moran-007/Class_ESP_AI/releases/tag/v0.9.0) 继续提供原 SDK 附件；原教学固件 0.8.0 从 [v0.8.3 教学预发布](https://github.com/moran-007/Class_ESP_AI/releases/tag/v0.8.3) 获取。这些公开附件不包含新页面能力。本地 0.10.0 / 0.9.0 尚未发布，教学固件通过 USB 安装与恢复，沿用现有分区，见 [本地固件恢复](docs/教学固件本地恢复.md)。使用完整工程时，运行一次 [安装Python环境.cmd](安装Python环境.cmd)，所有示例共用根目录 `.venv`。原兼容名称与 0.9.1 增加的电脑端 AI 任务控制继续保留。

[AI 测试目录](tests/ai/README.md) 提供按住按钮录音、松开后提交并播报的入口。电脑负责联网，ESP32 通过原生 USB 收音和播报。[AI 调用教程](docs/开发指南.md#接入原-ai-服务器) 包含任务查询、超时恢复、本地取消及仅麦克风交互。

| 我想做什么 | 从这里开始 |
|---|---|
| 在电脑上运行课程示例 | 下载源码 ZIP，运行安装入口；见 [开发指南](docs/开发指南.md) |
| 在自己的 Python 项目里 `import ai_robot` | 在线安装或下载 wheel，见 [安装方法](docs/跨电脑安装与直接导入_V0.5.md) |
| 安装或升级开发板固件 | 下载固件 ZIP，先读 [分区和版本兼容](docs/固件安装与版本兼容.md) |
| 配网、查 IP 或清除网络 | 用 `robot.setwifi/listwifi/clearwifi`，见 [Wi-Fi 测试](tests/wifi/README.md) |
| 屏幕画图、开机显示或固化计数 | [页面与 Turtle](docs/页面编辑器与Turtle_V0.4.md) · [固化录制](docs/绘图录制与固化_V0.6.1.md) · [计数器](docs/数字累加计数器_V0.7.md) |
| 自定义三页、替换预置页、隐藏页继续计数 | [固化页面与后台变量](docs/开发指南.md#program-pages) · [自定义三页示例](examples/portable/25_program_pages.py) · [预置页修改示例](examples/portable/26_default_pages.py) |
| 查 API 和验证结果 | [SDK 函数手册](docs/SDK函数说明与示例_V0.6.md) · [验证记录](docs/verification.md) · [更新记录](CHANGELOG.md) |

## 直接运行：优先使用这里

跨电脑或新课程直接 `from ai_robot import Robot`。可复制的脚本见 [portable 示例](examples/portable/README.md)，音频入口见 [运行音频测试.cmd](运行音频测试.cmd)。

组合顺序：先audio/display/servo.set → robot.start → digital/analog/pwm.set → 动作。下方保留原工程内便捷课程入口。

SDK0.4.1新增 `robot.display.set(...)`、`robot.servo.set(pin=14)` 和 `robot.start()`：支持常见屏幕丝印别名及位置参数，可不使用with；多个外设先set再统一start。`fps`仅限制电脑端整屏图片发送上限。详见 [set接口、丝印与刷新帧率](docs/set接口_丝印对照与刷新帧率.md)，组合示例为 `tests/guide/12_multi_parts.py`，测速示例为 `13_display_fps.py`。旧configure/with写法继续支持，无需重刷固件。Turtle也可在开头配置，结尾 `finish(screen, robot=robot)` 复用连接，完整示例 `tests/guide/14_turtle_top_setup.py`。

现在优先使用**代码内配置**：[运行示例.cmd](运行示例.cmd) 打开 [tests/guide](tests/guide/README.md) 中的实验。串口直接写 `Robot(port="COM5")`，IO 可写 `robot.display.set(SCL=4, SDA=5, ...)`。也可使用 [配置窗口](配置硬件.cmd) 与 [hardware.json](config/hardware.json)，配套示例在 `tests/guide_shared/`。

1. 双击根目录的 **安装Python环境.cmd**（本机已准备好 `.venv`，以后通常不需要重复安装）。
2. 双击 **运行示例.cmd** 选择实验，串口和IO就在对应Python文件的参数中；板载RGB只需USB。
3. 自己写代码时，打开 `tests/guide/` 内的 `.py` 文件点击运行。IDE 解释器选择 `.venv/Scripts/python.exe`。这些短文件不需要命令行参数。

主示例 `tests/guide/01_info.py`、`02_rgb.py` 只需 USB。其他文件先完成接线，再修改开头的 `PORT` 和 `pin=.../sck=...` 等参数。`tests/guide/` 和 `tests/quick/` 的课程脚本直接导入已安装的 SDK；`tests/guide_shared/` 另外读取本工程的统一接线配置。

```python
from ai_robot import Robot

with Robot(port="AUTO") as robot:
    robot.start()
    robot.led.color("red")
    robot.wait(2)
```

上面的文件保存在 `tests/guide/` 中即可运行。连接、心跳和退出释放由公共模块及 SDK 处理。[简易测试说明](tests/quick/README.md)列出了每个文件的接线与作用；[完整上手说明](docs/快速上手与板级固件V0.2.md)解释固件、引脚和换线流程。

## 已实现范围

| 功能 | 本地固件 0.9.0 / SDK 0.10.0 状态 |
|---|---|
| USB JSONL、版本握手、请求与错误回执 | 已实现 |
| GPIO 输入、上下拉、输出及释放 | 已实现 |
| ADC 原始 12-bit 读数 | 已实现，未作电压精度与校准验收 |
| PWM | 默认 1 kHz，最多 4 路，GPIO 背光占 1 路。支持按新固件能力设置频率、小数占空比和微秒脉宽。 |
| 位置舵机 | 已实现，最多 4 路、50 Hz、逻辑名称、可配置引脚和校准范围 |
| 维护、配置修订、持久保存 | 已实现，写入独立 NVS 命名空间 |
| 会话与停止 | 每秒 SDK 心跳，6 秒租约，关闭或到期释放运行输出 |
| 板载 RGB 灯 | GPIO48 默认、可明确构建 GPIO38；GRB 帧与 LOW 复位，检查 RMT 错误，上电主动熄灯 |
| Python 安装包与示例 | 基础、屏幕、页面和Turtle短脚本，颜色名称与等待接口、双击入口；保留原进阶 API |
| 屏幕 | ST7735S128×160、ST7789240×320/240×240；可保存SPI映射、四向旋转、中文、图形和可选BLK PWM |
| 页面编辑器与开机页 | `robot.pages` 页面包最多 4 页、合计 32 控件、4 图标；电脑本地网页编辑和 JSON 导入导出，启用后恢复默认页 |
| 标准库Turtle／整屏图片 | 原生电脑窗口画图，点击发送或Enter，适配当前屏幕；临时画面，关闭窗口恢复已启用默认页 |
| 麦克风、功放 | INMP441 / MAX98357A I²S驱动、会话IO映射、半双工录放已实现；原生USB；实际声学验收待接线 |
| 数字/模拟IO | digital数字量、analog ADC、PWM占空比独立；真正DAC模拟电压输出不支持 |
| 本地/云端音频数据 | 相同AudioClip，严格PCM/WAV、显式有界HTTP音频URL；非AI云服务 |
| SD、任意学生网页上传 | 尚未实现，能力声明false |
| Wi-Fi | USB 配网、状态和 IPv4 查询、开机重连 |
| 板端固化 | 有界 `Program`、会话绘图录制、开机独立执行、计数显示、清除与恢复 |
| 固化页面与后台变量 | schema 2：最多 8 页、8 个 int64 变量；Python 函数在电脑构建页面，主流程切页，隐藏页变量继续增长，当前页字段局部刷新；预置三页可替换和追加 |
| AI 对话 | 电脑端支持文字与语音问答。N16R8 通用固件 dev.21 支持板端按键问答、文字显示与播报。 [配置说明](docs/ESP32脱机语音助手.md) |
| ESP32 无线控制和 OTA | 未实现 |

普通 GPIO、舵机和屏幕SPI信号映射现已实现；I²S音频已接入当前会话的共享时钟映射，退出会话清除，不自动收音。屏幕SPI目前独占，不与其他SPI设备共享。回执不能替代实际屏幕图像验收。

新旧 `Program` 均受紧凑 UTF-8 JSON **3072 字节、合计 64 个源步骤、4 层条件**限制；schema 2 的页面绘图也计入同一预算，8 页和 8 变量并非各自另有字节额度。它与 `robot.pages` 的 4 页页面包分别保存。schema 2 的 `loop=False` 在主流程结束后保持页面和后台变量；旧 schema 1 有限流程仍结束并释放输出。运行值只保存在 RAM，不逐次写 NVS；重启回初值。新功能不包含 AI、音频、图片/Turtle 或任意 Python 固化。自动化、目标编译及实物观察分别见 [验证记录](docs/verification.md)，本说明不代表新功能已通过真机验收。

## 目录

```text
ai_maker/
├── firmware/
│   ├── ai_maker_s3/       # Arduino入口、生产协议核心、真实ESP适配
│   ├── led_diagnostic/    # 单独GPIO常高与固定RGB诊断，非SDK固件
│   └── build.ps1          # 只编译，不烧录
├── sdk/python/           # ai_robot源码、pyproject、SDK与联调测试
├── editor/               # 本地网页编辑器，不依赖AI服务
├── protocols/usb-v1.md   # 固件与SDK共同遵守的协议
├── examples/             # 状态、GPIO、舵机、板载RGB示例
├── scripts/              # 主机编译、测试、真机RGB验证工具
├── tests/native/         # 同一生产C++核心的主机测试与模拟适配
├── tests/hardware/       # 可自行运行的真机脚本与操作参考
├── tests/quick/          # 学员直接运行的短Python文件
├── docs/                 # 验证记录与后续任务
├── build/                # 按UART或原生USB分开的固件产物与清单
├── build-native/         # 主机测试程序
└── backups/              # 本地硬件备份，已忽略，可能含设备私有数据
```

## 硬件和构建基线

已用于验证的工具链包括 Arduino CLI 1.4.1、Arduino-ESP32 3.3.12、ArduinoJson 7.4.3、IRremote 4.7.1 和 C++17 编译器。Python 代码要求 3.11 或以上，本机测试使用 Python 3.14。 [构建依赖安装](docs/固件安装与版本兼容.md#空白板或分区不同的板)

构建目标为 ESP32-S3、16 MiB Flash、OPI PSRAM，使用 [自定义教学分区](docs/固件安装与版本兼容.md)。默认原生 USB，启用 Hardware CDC；UART 构建使用开发板 USB 转串口的 UART0。两种镜像的通信端点不同，不能仅按文件名混用。已有数据的板不要使用 Arduino 默认 Upload，以免写入项目 NVS。

新工程没有依赖旧 AI 模型、旧密钥或服务器。虽然基础程序体积较小，没有存储更小开发板的完整验证记录，不能把参考镜像直接当作通用 S3 固件。

### 编译固件

在当前 `ai_maker` 目录执行：

```powershell
.\firmware\build.ps1 -Transport uart
.\firmware\build.ps1 -Transport native-usb
# 当板载RGB实际接GPIO38时
.\firmware\build.ps1 -Transport uart -BuiltinRgbPin 38
```

脚本核对核心和 ArduinoJson 版本，产物位于 `build/uart`、`build/native-usb`，同时生成包含 FQBN、分区标识、文件大小和 SHA256 的 `build-manifest.json`。构建不会自动上传或接触串口。

首次安装通常需要匹配的 bootloader、分区和应用；更换已有设备固件前应读取实际分区和备份必要区域。本次硬件验证采用保留现有分区、仅写入可容纳的应用分区的专门流程，不能据此照抄为其他板的通用烧录步骤。

## 安装SDK和查询设备

Windows 上双击 [安装Python环境.cmd](安装Python环境.cmd)。安装只使用项目根目录的 `.venv`；再次运行会先检查，环境正常就复用，不会重装。运行示例、配置窗口、页面编辑器和本机测试都用这一份环境。

```powershell
.\.venv\Scripts\python.exe .\examples\device_status.py --port COM5
```

用 VS Code 打开 `ai_maker` 文件夹，选择 `.venv/Scripts/python.exe`。如果之前选过旧解释器，切换一次即可；也可在「运行和调试」选「AI 小创客：运行当前 Python 文件」，它固定使用项目环境。

把 COM5 换为实际端口。查询也会连接并握手，但不会配置普通输出或移动舵机。`AUTO` 只有在唯一 USB 串口候选时才选择，不自动遍历控制其他串口设备。

已有 AI 机器人 2.1.6 固件不实现此教学协议，必须安装兼容教学固件后使用本 SDK。开串口可能因开发板驱动触发复位；握手超时后显式重连，不自动重发动作。

```python
from ai_robot import Robot

with Robot(port="COM5") as robot:
    print(robot.get_info())
    print(robot.get_status())
    print(robot.list_pins())
```

SDK API、维护换线示例及异常说明见 [SDK说明](sdk/python/README.md)。协议细节见 [USB协议](protocols/usb-v1.md)。

## 板载RGB测试

默认通用 S3 构建将 RGB 定义为 GPIO48，可通过 `-BuiltinRgbPin 38` 生成 GPIO38 版本；不能从芯片标识自动推断实际板载接线。RGB 接口只允许控制所选命名设备，没有开放保留引脚的任意写入。

```powershell
python .\examples\builtin_rgb.py --port COM5 --run
```

使用低亮度红绿蓝指令，默认完成后熄灯。USB 回执和状态查询只证明程序执行了灯控制指令；是否真的发光、颜色顺序是否正确，需要实物观察。

更完整的自动记录工具：

```powershell
python .\tests\hardware\02_builtin_rgb.py --port COM5 --run --lease-test
```

该工具仅调用设备查询与板载 RGB 接口，记录指令、状态及 6 秒租约到期后的清零，不配置其他引脚或舵机。它不会烧录设备。没有 `--run` 时不连接设备。

独立测试文件、原项目红灯/黄灯参考模式、完整运行命令和故障排查见 [真机测试说明](tests/hardware/README.md)。

## 换线和配置

初次启动为空舵机列表，不输出舵机脉冲。合法信号引脚可以更换；保守板级描述保留启动、Flash/PSRAM、原生 USB、UART0 与板载 RGB 资源。

GPIO.setup 的模式和引脚只属于当前会话。舵机映射保存在独立 NVS 记录中，必须经过维护流程修改：

1. 连接设备，进入维护并确认成功；停止当前会话输出，保存维护标记。
2. 断电换线。重新上电仍保持维护状态。
3. 查询最新配置修订，保存合法的新映射。
4. 核对供电、实物接线和校准范围，显式退出维护。
5. 显式发送动作，再观察效果。配置保存、重启和退出维护都不自动移动。

`servo.configure` 会进入并保持维护，不能代替换线之前的操作。保存失败或配置损坏会停留在维护，不自动格式化，也不盲目按旧映射驱动已经改过的接线。

舵机使用匹配电压与峰值电流的电源支路，非隔离连接按方案共地。GPIO 仅作信号，不能用开发板 3.3 V 稳压器给舵机供电。普通舵机没有位置反馈，`position_verified=false`；释放 PWM 不切断电源，也不保证悬挂负载安全。

## 会话和已知边界

默认 SDK 每秒心跳；设备 6 秒没有收到有效身份的会话操作就撤销 PWM、舵机脉冲及 RGB 指令，并将会话 GPIO 恢复输入高阻。正常关闭执行同样释放。上电和断连不会自动重新执行旧动作。

RGB 驱动失败时不能保证实际熄灯。`device.status.led.driver_ok=false` 表示最后驱动失败，颜色字段保留最后成功指令，不能解读为当前物理颜色；显式停止/关闭返回 `HARDWARE_ERROR`。RMT 发送超时后锁定缓冲区，需要复位板卡恢复；GPIO 和舵机释放仍会执行。

公开状态查询不续租，其他会话不能接管活跃会话。请求超时表示结果未知，SDK 不自动重试动作。本版仅面向物理可信的 USB 实验，不含学生教师身份隔离、远程授权或固件安全发布系统。

普通输出模式的 `gpio.read` 返回最后指令值，附带 `source=commanded`，不冒充物理电平测量；数字输入为真实读取。PWM 占空比从状态中查询。ADC 返回原始计数，读后恢复数字输入路径，未提供校准伏特值。

## 软件验证

```powershell
.\scripts\test.ps1
```

脚本先用真实生产 `device_core.cpp` 编译并运行 C++ 测试，再让 Python SDK 通过子进程连接同一核心进行联调。测试不会打开真实串口。构建目录、虚拟环境和本地备份由本目录 `.gitignore` 排除。

学员可自由修改 `tests/quick/01`～`08`，默认回归不自动执行这组可编辑课程文件；需要检查当前示例时显式运行 `scripts/test.ps1 -IncludeExamples`。SDK、核心、新增 SG90 示例和长帧探针的独立回归仍默认执行。

测试与实机结果分别记录于 [验证记录](docs/verification.md)。后续工作见 [后续任务](docs/next_steps.md)。


当前分布式分支为SDK0.13.0.dev0/统一固件0.12.0-dev.0，在e110448多设备功能之上合并主从BIN并增加软件角色切换、双向请求、主动事件。[整合与测试入口](docs/分布式控制.md)。教学main、原多设备分支保持；本分支尚未发布。

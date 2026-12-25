# PCB 引脚占用与复用说明

**结论：软件可以停用外设、管理占用并重新配置 ESP32-S3 内部信号路由；已焊在 PCB 上的引脚能否复用，仍取决于外部电路。** 取消软件声明不会切断铜线，也不会使已经焊接的 SD 卡座、屏幕或音频芯片自动断开。本轮仅做可行性判断，不执行引脚复用实验、1位/SPI模式切换或重新映射。

## 三种不同的“占用”

| 层次 | 表示什么 | 软件能够改变什么 |
|---|---|---|
| PCB 固定连接 | 某 GPIO 通过铜线接到哪个器件、上拉、开关或电源控制电路 | 修改配置不能搬动铜线；是否可隔离取决于原有 CS/EN、开关或多路复用电路 |
| 芯片内部路由 | GPIO 连接到 SPI、SDMMC、I²S、PWM 或普通输入/输出 | 驱动可停止并重新配置路由；还须遵守芯片保留脚和信号能力限制 |
| 固件软件 owner | 当前会话把某 GPIO 声明给哪个外设 | 正常清理可释放；失败时保留 owner，阻止其他功能抢占 |

ESP32-S3 使用 GPIO Matrix/IO MUX 路由内部外设信号；这不改变 PCB 外部连接。`list_pins()` 中 `owner=""` 仅表示固件没有记录软件占用，不能证明电气上空闲，也不能识别板上焊接了什么。参见 [Espressif GPIO 说明](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/gpio.html)。

## 外接红外接收和 WS2812

`robot.ir` 占用一个接收模块的 OUT 引脚与一路采样定时器。`robot.ws2812` 占用一路 RMT TX DMA 和一个 DIN 数据引脚。先查实际 PCB，再用 `list_pins()` 查运行态占用。保留的板载 RGB、BOOT、USB 以及正在使用的屏幕、SD、音频或摄像头引脚仍受原有检查。灯带清理失败时保留占用，直到成功释放。 [接线、参数和独立例程](开发指南.md#红外遥控接收和外接-ws2812-灯带)

## 电机驱动与电调

直流电机的 PWM、方向和可选 EN/STBY，步进电机的 STEP、DIR、EN，以及传统电调的 PWM 信号均按用途申请空闲引脚。每路有刷电机或电调占用一个通用 PWM 通道。当驱动板两路电机共用一个 STBY 时，须核对板子的共用使能接线，SDK 会拒绝两次申请同一 GPIO。

GPIO 用于控制信号，负载供电走驱动器和电调规定的电源端子。按模块规格核对信号电平和共地。启用信号应有与模块匹配的外部默认禁用电平，使板端复位、掉电和高阻期间仍符合停机条件。对于只有信号线的传统电调，停机还取决于电调的最低油门和失联策略。换线前切断负载电源，验收时观察整组引脚及实物动作。 [运动控制接口与示例](开发指南.md#基础机器人运动控制)

## 当前 PCB 的固定信号

测试基线来自参考项目 `fixed_robot_sd_20261028/esp32_multi_mic_device/hardware_pins.h`。不同 PCB 应另存一份经过核对的信号表，不把本表推广成所有 ESP32-S3 板的默认接线。

| 外设 | 信号 | GPIO | 当前用途与注意点 |
|---|---|---|---|
| SDMMC | CLK / CMD | 1 / 8 | 固定4位SDMMC，默认20MHz；不是SPI SCK/MOSI命名 |
| SDMMC | D0 / D1 / D2 / D3 | 13 / 2 / 9 / 12 | 卡数据线；挂载使用期间保留全部声明 |
| SD 卡检测 | CD | 5 | 输入上拉，低有效；检测线路仍连接在PCB上 |
| TFT | SCLK / MOSI | 10 / 11 | 当前TFT与SD使用不同线路 |
| TFT | RST / DC / CS / 背光 | 7 / 21 / 14 / 6 | 当前测试面板ST7789 240×320、rotation=1；背光GPIO不是电源脚 |
| I²S | BCLK / WS / MCLK | 15 / 16 / 39 | 已焊音频线路；本轮媒体示例不新增Codec/MCLK控制 |
| 麦克风 | MIC_DATA | 17 | 数据从外部器件进入ESP32，不能假定可任意改推挽输出 |
| 功放 | AMP_DATA / AMP_SD / AMP_MUTE | 42 / 38 / 18 | 数据、关断、静音是不同信号；停数据不等同切断功放电源 |
| Codec | SDA / SCL | 40 / 41 | 按I²C总线、电压、上拉与地址规则判断共享 |
| 按键 | TALK / BOOT | 0 | 参考项目共用此按键，涉及启动功能；不是自由输出脚 |
| 未启用外设 | 共享ADC、各舵机、ABORT、MIC3信号 | -1 | 表示参考配置未启用，不表示可驱动SD/屏幕/Codec已有线路 |

旧 PCB 屏幕默认 MOSI5、ADC实验GPIO1及某些舵机GPIO8与当前SD线路重叠，不能混用。完整供电和测试接线见 [SD卡测试与接线](SD卡测试与接线.md)。GPIO为3.3V逻辑并共地，模块电源脚须按实物标识核对。

## 各类复用的可行性

| 情况 | 可行性判断 | 需要满足的条件 |
|---|---|---|
| 不再使用SD，改用这些GPIO | 芯片端可解除驱动和声明；本板能否作为其他输出尚不能仅凭软件判断 | 卡和PCB仍在线，须核对引脚方向、上下拉、卡状态、检测触点及是否存在输出对冲；本轮不做此实验 |
| SD从4位改1位 | 芯片支持，项目本轮API尚未实现 | 主机减少D1～D3信号需求，但这些卡端线路仍有上拉/状态要求；不能直接认定三个脚都能任意输出 |
| SPI屏幕与其他SPI器件共享 | 规范允许共享总线 | PCB已按共享总线接线，设备有独立有效CS、未选中设备不干扰总线，驱动统一仲裁；DC/RST/背光不是因此自动可共享 |
| SD改SPI后与屏幕共享 | 芯片与卡协议存在此路径，本轮未实现 | 必须匹配实际卡座接线、SD SPI驱动与初始化顺序；当前SDMMC接线不会因修改变量自动变成TFT共享SPI总线 |
| Codec与其他I²C器件共享SDA/SCL | 适合按I²C总线共享 | 开漏、电压、上拉和总线负载兼容，设备地址可区分；不等同改成任意推挽GPIO仍让Codec正常工作 |
| I²S音频线改作其他GPIO | 驱动可停用，电气可行性逐脚判断 | 麦克风可能仍输出，功放输入/静音端仍接着；须核对器件方向、关断后的输出状态和外部偏置 |
| 只修改SDK的引脚参数 | 可选择芯片端路由，不能重接PCB | 新GPIO若没通过铜线接到目标器件，修改后不会与该器件通信；同一节点上的原器件也不会自动消失 |

[官方SDMMC文档](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/sdmmc_host.html)说明ESP32-S3支持配置SD信号GPIO和1位总线；[SD上拉要求](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/sd_pullup_requirements.html)仍要求1位或SPI模式下CMD及DAT0～DAT3满足上拉要求。因此“减少协议数据线”不等同“已焊卡座在这些线上没有影响”。

[SPI主机说明](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/spi_master.html)描述了共享MOSI/MISO/SCLK、分别使用CS的模型；[SD共享SPI限制](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/sdspi_share.html)还要求正确的SD初始化顺序，卡进入SPI后不能假定软件释放就恢复为SD模式。[I²C说明](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/i2c.html)规定其双向开漏与上拉的电气模型，地址和负载也须逐板核对。

## 当前 SDK 的释放含义

| 接口或状态 | 软件层行为 | 不能据此推断的事情 |
|---|---|---|
| `robot.sd.probe()`正常结束 | 单次探测结束并尝试释放SDMMC和GPIO | 不是拔掉卡，也没有切断SD供电或铜线 |
| `robot.sd.mount()`成功后 | 文件系统挂载，保留SD所需引脚声明 | 不能把这些脚同时声明给普通GPIO |
| `robot.sd.release()`成功 | 卸载/清理成功后解除SD声明；失败保留占用供重试 | `cleanup_ok`不证明PCB电气隔离 |
| `robot.display.release()` | 停止屏幕驱动；当前屏幕声明仍保留 | 不代表`owner="display"`已清，也不代表电源断开 |
| `robot.audio.release()` | 停止音频驱动；当前音频配置仍保留 | 不代表音频信号声明已取消或功放物理掉电 |
| `robot.audio.unconfigure()` | 清理成功后清除会话音频配置 | 外部音频器件仍焊在原线路上 |
| `robot.display.unconfigure()` | 取消屏幕声明；当前SDK默认调用还会删除保存的屏幕定义并写NVS | 不是无副作用的查询，不作为本轮可行性判断演示 |
| `robot.gpio.release(pin)` | 释放固件已声明的普通GPIO/PWM信号 | 不会关闭外部舵机等外设的独立电源 |

挂载期间，文件操作或清理首次通过CD观察到拔卡后会锁存 `NO_CARD`，插回卡也不能续用旧挂载；先成功释放再重新挂载才建立新的SD生命周期。清理分阶段进行，失败保留owner，不能把拔卡或插回卡当作“软件占用已清”。这不是热插拔无损或掉电恢复保证，未观察到的瞬间拔插不能保证检测；本轮不做拔插或复用实验。

SD、音频当前底层清理涉及 `gpio_reset_pin()`。官方定义包括恢复GPIO功能、启用上拉并关闭输入/输出，不能笼统称为“无影响地断开”或“无上拉高阻”。屏幕驱动则会停止总线并把相关GPIO配置成输入，软件owner是否保留仍由会话声明决定。参见 [GPIO API](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/gpio.html#_CPPv414gpio_reset_pin10gpio_num_t)。

## 本轮范围与验证状态

本轮写卡和屏幕显示沿用上述已确认的固定线路，SD与TFT无需互相抢占引脚。引脚复用仅完成文档与源码层面的可行性判断：不新增任意复用API，不切换SD为1位/SPI，不进行“release后改普通输出”的试验。具体某条焊接线路能否复用，仍须依据完整原理图、外设数据手册与必要测量确认。

软件owner检查、驱动清理回执和人工实物观察分开记录，`physical_verified=False`保持原义。SD文件与媒体测试的实现、自动化、目标编译、板端回执及人工显示结果见 [验证记录](verification.md)。

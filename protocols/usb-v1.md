# 本地 USB 协议 v1

## 通用通信与编码器（本地源码）

`device.info.capabilities` 中的 `i2c`、`spi`、`uart`、`encoder` 分别声明以下接口。每种接口最多一个实例，需要控制会话。`setup` 启动驱动并申领全部引脚，成功回执为 `configured:true, physical_verified:false`。引脚须有效、非保留、互不重复、当前无占用。已有声明须先 `release` 再设置。设置失败时尝试清理，清理失败保留 owner 供重试。`*.release {}` 回执 `released:true`，可幂等重试；停止、进入维护、会话关闭及到期也尝试释放。除 `release` 外，维护模式禁止实际操作。扩展操作用于实时会话。

| op | args | data |
|---|---|---|
| i2c.setup | sda,scl,frequency（10000～400000 Hz） | configured,physical_verified |
| i2c.transfer | address（8～119）, tx（数组）, read（0～64） | rx（数组，长度等于 read） |
| spi.setup | sck,miso,mosi,cs,frequency（10000～8000000 Hz）,mode（0～3） | configured,physical_verified |
| spi.transfer | tx（1～64 字节） | rx（数组，长度等于 tx） |
| uart.setup | tx,rx,baudrate（9600～1000000） | configured,physical_verified |
| uart.write | tx（1～64 字节） | written（接受并提交给 TX 的字节数） |
| uart.read | read（1～64） | rx（当前可用字节，最多 read 个） |
| encoder.setup | a,b,filter_ns（0～10000，0 关闭） | configured,physical_verified |
| encoder.read / encoder.clear | {} | count（有符号整数）/ cleared:true |

整数和字节不接受布尔或浮点。传输字节数组长度最多 64，每元素 0～255。I²C 主机单次传输有 50 ms 驱动超时，写后读通过重复起始。SPI 主机用 SPI3、软件 CS 低有效、MSB 优先，板载屏幕 SPI2 独立。UART1 固定 8N1，TX FIFO 放不下整批时返回 `DEVICE_BUSY`，主机不得将发送回执当作对方的接收确认。编码器为 PCNT 四倍频，计数可通过 `clear` 重置。冲突返回 `RESOURCE_CONFLICT`，短读、NACK、传输或清理失败返回 `HARDWARE_ERROR`。失败后不自动重发。

## 可配置 PWM（本地源码）

`device.info.capabilities.pwm_configurable=true` 声明普通 PWM 的扩展参数。`gpio.setup` 的 `mode="pwm"` 可附带整数 `frequency_hz`（50～100000）。缺省使用 1000 Hz 并保留旧回执 `pin,mode`。显式设置时另回传 `requested_hz`（请求值）、`frequency_hz`（LEDC 定时器频率）和 `resolution_bits`。重设目标脚的结果为 0% 占空比，重接通道期间可能有过渡脉冲。`device.status.gpio` 中 PWM 项另带这三个字段，`value` 为占空比指令值。

`pwm.write` 选择 `duty` 或 `pulse_us`。`duty` 为有限的 JSON 数值（含小数），范围 0～100。`pulse_us` 为 0～20000 的整数，且须满足 `pulse_us * frequency_hz <= 1000000`。板端以定时器频率换算高电平占空比。响应中的 `duty` 表示写入指令，`pulse_us` 只在脉宽写入回执中出现。整数占空比的旧请求及回执保留。

最多四路普通 PWM，GPIO 背光占固定一路。50 Hz 舵机与 1 kHz 背光预留各自定时器配置，普通 PWM 在这两个频率之外最多同时申请两种频率。同频通道可共享定时器；各通道独立写占空比。通道或频率超预算返回 `RESOURCE_CONFLICT`。参数和容量检查先于驱动重配。底层配置失败时释放受影响的目标脚并回报 `HARDWARE_ERROR`。停止、关闭会话、进入维护、会话到期均释放 PWM。扩展字段用于实时请求，Program 仍使用原有操作合同。

## 超声波测距与 GPIO 输出扩展（本地源码）

`device.info.capabilities.ultrasonic=true` 声明 `ultrasonic.measure`。请求需要当前控制会话且处于非维护模式。`trigger_pin` 与 `echo_pin` 须不同、存在、非保留且没有任何当前占用，含普通 GPIO、PWM 和已声明外设。`timeout_us` 为整数 `1000～30000`，包含触发后等待 ECHO 与捕获完整脉冲的时间。固件在同一请求中发出至少 10 微秒的高脉冲，回传整数 `echo_us`。初始 ECHO 高、超时或无完整回波时 `echo_us=0`。设置 GPIO 或发脉冲失败返回 `HARDWARE_ERROR`。参数和占用均先检查，结束与失败会释放本次两脚。客户端应留至少 60 毫秒的连续触发间隔。仅用于实时 USB 请求。

`gpio_extended_output=true` 声明 `gpio.setup` 的 `output_open_drain` 模式和可选 `initial`。`initial` 仅支持两个数字输出模式的整数 `0` 或 `1`。推挽缺省 `0`，开漏缺省 `1`。在使能输出前设置初始值；开漏 `0` 拉低，`1` 释放线路。两种输出的 `gpio.read` 回报最后命令值及 `source="commanded"`。旧固件可能忽略 `initial` 字段，客户端必须先检查能力。`pull` 是 SDK 写法，线上继续使用原有输入模式名。固化 Program 的允许字段和模式沿用原有定义。

## SD 测试文件扩展（本次未发布）

`sd_files=true`新增受限FAT文件操作：`sd.mount`、`sd.directory.create`、`sd.file.begin/write/commit/abort/read`、`sd.files.list`，均需要控制会话。只有`sd.status`是缓存只读查询；`sd.probe`仍保持不挂载、不写卡的旧语义。文件仅限专用测试命名空间，写入只能独占创建，不能覆盖、删除或格式化；上传/读回有界且无自动重发。字段、错误、清理和能力门禁见 [SD协议](sd-v1.md)。

## SDMMC 探测扩展（本次未发布）

`device.info.capabilities.sd_probe=true` 表示提供四位SDMMC只读诊断，`sd_files=false` 表示没有文件系统接口。`sd.status {}`不要求会话，只返回上次缓存；`sd.probe`与`sd.release`要求当前控制会话。参数、资源冲突、故障报告、DMA与清理规则见 [SD协议](sd-v1.md)。原有外设和会话语义保持；旧固件不能因安装新SDK而自动获得此能力。

固件家族 `ai-maker-s3`，当前源码版本 `0.11.0`，协议仍为v1，配套SDK0.12.0。新增 `session_pin_claims=true`：每个控制会话只声明实际使用的外设；历史NVS接线不占新程序的GPIO。基础接口保留；屏幕、页面、音频、固化和配网按 `device.info.capabilities`查询。Arduino-ESP32 3.3.12；默认原生USB CDC，可显式构建USB转UART115200版本。参见[屏幕](display-v1.md)、[页面](pages-v1.md)、[音频](audio-v1.md)、[固化](program-v1.md)、[固化页面与变量](program-pages-v2.md)和[Wi-Fi配网](wifi-v1.md)。

V0.4新增能力 `pages/page_images/page_startup/display_bitmap=true`。`display.bitmap`以RGB565大端base64传输最多384像素小块；SDK据实际屏幕分块整帧。`pages.*`为不执行代码的JSON页面传输、保存和显示。未持有控制会话且非维护时，可显示明确启用的默认页；关闭会话/租约到期会先释放运行输出，再恢复默认页。进入会话后默认页让出屏幕。此行为不包含舵机程序自动恢复。

UTF-8 JSONL，一行最多 4096 字节（不含换行）；输出只有结构化响应，不混入维护控制台或二进制。上电 ROM 日志可能出现，SDK 可跳过非 JSON 行。无自动重试有副作用的请求。

V0.2.1 将 UART 与原生 HWCDC 的接收缓冲统一设置为 8192 字节，覆盖完整合法帧和换行；V0.2.0 原生 USB 误用了 256 字节默认缓冲，可能在较长 config.apply 请求到达时丢字节并超时。增加主机超时时间不能补回已丢字节。

```json
{"kind":"request","protocol_version":1,"request_id":"r1","session_id":"demo-session","op":"servo.move","args":{"device":"head","angle":60}}
{"kind":"response","protocol_version":1,"request_id":"r1","ok":true,"code":"OK","data":{"state":"commanded","angle":60,"position_verified":false}}
```

失败响应 `ok:false,code:"…",message:"…"`。请求编号为非空字符串，最长 64 字节；会话编号最长 40 字节。`args` 必须为对象。除明确标明可用小数的字段外，数值参数只接受 JSON 整数，拒绝布尔和字符串。

## 操作合同

| op | args | data |
|---|---|---|
| device.info | {} | firmware_family, firmware_version, protocol_version, target, capabilities, limits, boot_id |
| device.status | {} | session_active, maintenance, storage_fault, config_revision, gpio 数组, servos 数组, led |
| pins.list | {} | pins 数组，每项 pin/input/output/adc/reserved/owner |
| config.get | {} | revision, config持久定义，session_config当前执行映射；均为schema_version=1、servos数组及可选display，音频另查audio.info |
| session.open | {} | session_id, lease_ms=6000；首次接管清理后从空外设声明开始，同一session重复open不重置 |
| session.heartbeat | {} | lease_ms |
| session.close | {} | closed:true |
| outputs.stop | {} | stopped:true；保留会话和配置，释放本会话运行输出 |
| led.set | {red:整数0～32,green:整数0～32,blue:整数0～32} | 三色指令值，state=commanded，physical_verified=false |
| led.off | {} | 三色全0，state=commanded，physical_verified=false |
| maintenance.enter | {} | maintenance:true；停止输出，持久保存维护标记 |
| config.apply | {config:{schema_version:1,servos:[…]},expected_revision:整数} | revision, config；维护中保存并明确声明完整批量配置；整组互斥，成功才发布 |
| servo.configure | {name,pin,min_angle,max_angle,min_pulse_us,max_pulse_us,persist?:bool} | revision, config当前执行映射, persisted；persist默认false，只声明该舵机；true额外保存该名称定义 |
| maintenance.exit | {} | maintenance:false；不会自动输出舵机脉冲 |
| gpio.setup | {pin:整数,mode:"input"/"input_pullup"/"input_pulldown"/"output"/"output_open_drain"/"pwm",initial?:0/1,frequency_hz?:整数} | pin, mode；显式 PWM 频率时附加定时器配置 |
| gpio.read | {pin:整数} | pin, value=0/1；必须已 setup |
| gpio.write | {pin:整数,value:0/1} | pin, value；须为推挽或开漏输出 |
| gpio.release | {pin:整数} | pin, released:true |
| adc.read | {pin:整数} | pin, raw, bits=12；原始值，无电压校准；必须已 setup 为 input |
| pwm.write | {pin:整数,duty:数值0～100} 或 {pin:整数,pulse_us:整数} | pin, duty, frequency_hz，按请求附加 pulse_us；必须 pwm |
| ultrasonic.measure | {trigger_pin:整数,echo_pin:整数,timeout_us:整数1000～30000} | echo_us:整数，0 表示无完整回波 |
| servo.move | {device:字符串,angle:整数} | state:"commanded",angle,position_verified:false |
| servo.release | {device:字符串} | released:true |

device.info/status、pins.list、config.get 不要求会话，其余要求与已打开会话一致；另一会话打开时报 DEVICE_BUSY，过期会话须重新打开。心跳每 1 秒建议一次；设备过期 6 秒释放 GPIO 与 PWM，撤销舵机脉冲。释放信号不切断舵机电源，不保证机械负载安全。SDK 断连不自动重新执行动作。

会话活动时每次有效身份操作续租；显式心跳避免长时间无命令时掉线。到期、关闭、维护与outputs.stop均将GPIO恢复高阻并撤销LEDC。stop/维护在同一会话内保留外设声明，正常close/到期清除临时声明，持久定义保留。清理失败保留故障runtime及owner供重试；新会话不得用历史定义覆盖故障实际占用。已明确启用的默认页仅在成功清理后按需申请屏幕。

新原子display.configure/servo.configure/audio.configure在更改任何输出前检查参数、当前GPIO模式、显式外设声明和PWM通道预算，冲突返回RESOURCE_CONFLICT，不能先maintenance.enter抹掉冲突。单次配置保持原maintenance，不停止无关输出；屏幕/舵机persist=false只写RAM，persist=true仅保存明确目标定义。未同时声明的历史定义可重叠，运行声明及手动完整config.apply仍必须互斥。直接display.begin/pages.show/servo.move已保存名称时先按需申请并查冲突；未声明的servo.release幂等成功，不释放同脚普通GPIO。

板载 RGB 指令通过单独的 `led` 逻辑设备执行，构建可明确选择GPIO38或GPIO48，普通GPIO接口拒绝占用当前选择的引脚。`device.info` 返回 builtin_led 描述和能力；`device.status.led` 返回 red/green/blue 最后成功指令值、driver_ok 和 physical_verified=false。上电主动发送熄灯帧；停止、维护、关闭及租约到期尝试发送熄灯帧，驱动成功才归零。驱动失败置 driver_ok=false，保留最后成功颜色，其物理状态未知；显式停止/关闭/进入维护返回 HARDWARE_ERROR，但仍释放 GPIO、舵机，并关闭会话或保存维护状态。RMT 写入超时后需复位恢复。没有光学反馈，不能仅凭回执声明实际灯色已验证。`gpio.read` 在 output 模式返回最后指令值且 source=commanded；输入模式 source=input；PWM 模式使用状态中的占空比，不通过数字读值冒充测量。

维护模式允许查询、会话、停止、配置应用、新原子外设配置与幂等release；实际GPIO、绘图、舵机移动及录放仍报MAINTENANCE_REQUIRED。换线流程：进入维护并确认 → 断电换线 → 上电仍维护 → 连接并应用新配置 → 退出维护 → 显式测试。新会话无外设声明，不自动移动；保存或读取历史display定义不初始化SPI。

servo配置项：`name`（1～24字节ASCII字母数字及下划线，首字符字母）、`pin`、`min_angle/max_angle`（0～180，严格递增）、`min_pulse_us/max_pulse_us`（500～2500，严格递增）。字段必须给出，persist仅原子命令可选且为bool。当前会话最多4路、引脚互斥；持久参数定义另行保存。脉宽按完整0～180度线性换算，角度上下限仅限制可发角度；未知字段拒绝。

默认配置 `{ "schema_version":1,"servos":[] }`，所有可分配引脚空闲。当前参考板描述保守保留启动、原生 USB、UART0、模组存储与板载 RGB；以匹配发布目标为准，不能代表任意 S3 板。现有模块接线不能凭此自动识别。通用 PWM 默认 1 kHz，舵机为 50 Hz。扩展参数以 `pwm_configurable` 为准。

历史V0.3能力：gpio/adc/pwm/servo/configurable_servo_pins/display/configurable_display_pins=true；audio_in/audio_out/sd/student_web/ai=false。屏幕SPI已可运行时配置；V0.5原生USB构建新增I²S会话映射、录放及引脚分页，详见audio-v1。SDK调用未实现模块明确报不支持。GPIO背光保留一个普通PWM通道；配置含display字段时降级旧固件前须移除该字段或恢复匹配NVS。

错误码：INVALID_REQUEST、INVALID_ARGUMENT、PROTOCOL_MISMATCH、UNSUPPORTED_OPERATION、SESSION_REQUIRED、DEVICE_BUSY、MAINTENANCE_REQUIRED、PIN_INVALID、PIN_RESERVED、PIN_CAPABILITY_MISMATCH、RESOURCE_CONFLICT、CONFIG_REVISION_MISMATCH、CONFIG_INVALID、STORAGE_ERROR、HARDWARE_ERROR、DEVICE_NOT_FOUND、ANGLE_OUT_OF_RANGE、LINE_TOO_LONG。

本地 USB 是物理可信实验通路，本版无课堂身份鉴权。维护模式、心跳和资源冲突检查不等于抵御可物理重刷设备的安全控制。

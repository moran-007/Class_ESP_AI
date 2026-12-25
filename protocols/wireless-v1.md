# 双板无线协议（ESP-NOW v1 / LAN v2，开发分支）

会话引脚同步后，远端begin/pages.show可按已保存定义申请屏幕；未使用历史定义不占GPIO。新display.configure/servo.configure/display.unconfigure及config.apply不加入无线白名单，仍需本地USB。实际申请受GPIO/音频/其他外设和连接灯专用资源约束；帧/认证/超时/角色/事件不变。版本与验证见[同步说明](../docs/主分支引脚规则同步.md)。

当前统一固件0.12.0-dev.1 / SDK0.13.0.dev1在同BIN软件角色与双向通信基础上新增[远端运行时屏幕方向](#wireless-runtime-rotation)。帧版本保持ESP-NOW v1 / LAN v2；下文旧编译角色与dev.0验证为历史边界，当前行为以下方统一固件扩展为准。

用途：两块相同 ESP32-S3-WROOM-1 N16R8 之间的一主一从实验。主机通过 USB 接电脑，主从选择 ESP-NOW 或同一路由器局域网 UDP。SDK 0.12.0.dev3 增加运行态屏幕，当前固件 0.11.0-dev.6 使用 LAN v2；不改变原 USB v1 协议和普通引脚信号含义。每板只配置一个 peer，未实现多主仲裁、mesh、自动发现或自动切换传输。

## 角色、配置与身份

`firmware/build.ps1 -WirelessRole standalone|master|slave` 构建角色，默认 standalone。角色由构建确定，传输由 NVS `ai-maker-v1/wireless` 配置确定；空记录关闭链路。恢复教学数据会清除该配置，`keep_wifi` 只保留路由器凭据。

会话外允许 `wireless.status {}`，返回 `role/mode/configured/ready/mac/peer/channel/port/ip/error/physical_verified`，未配置时 `mode="off"`、`peer=""`；`physical_verified=false`。`ready` 只说明本机驱动条件就绪，不代表 peer 在线或已经观察到外设效果。

USB 控制会话内允许：

```json
{"op":"wireless.configure","args":{"mode":"espnow","peer":"02:11:22:33:44:55","key":"<32个十六进制字符>","channel":6,"port":8765}}
```

此处仅展示 op/args，实际需要完整 USB v1 请求信封。`mode` 为 `espnow` 或 `lan`；ESP-NOW 的 peer 是对方 STA 单播 MAC，LAN 是对方 IPv4。key 为两端相同的随机 16 字节密钥，以 32 个十六进制字符提交，不返回在状态或错误中；channel 1～13，port 1024～65535（默认 8765）。首版无子网掩码，LAN 保守拒绝首字节 0/127/224 以上及尾字节 0/255，要求固定 DHCP 租约；不接受广播、回环或主机名。

成功返回 `{"saved":true,"reboot_required":true}`，只保存配置，状态仍描述当前活动配置。两端需手动复位后启用。ESP-NOW 模式占用固定信道，暂停现有路由器配网和网络时钟，但不删除 Wi-Fi 凭据；LAN 模式复用已有 Wi-Fi 配网，UDP 使用当前 STA 信道，配置/状态中的 `channel` 只作 ESP-NOW 参数，不表示路由器实际信道。切换模式必须保存并复位，不在动作超时后自动换路重发。

## 主机 USB 桥接

`wireless.request` 需要主机 USB 会话，args 只包含一个 `request` 对象。内部请求和应答均使用现有 USB v1 JSON 格式，包括独立 `session_id/request_id`，成功桥接返回 `{"response":<从机完整response对象>}`。外层成功只代表收到了合法的从机回执，仍须检查内层 `ok/code`。

白名单：`device.info`、`device.status`、`pins.list`、`session.open`、`session.heartbeat`、`session.close`、`outputs.stop`、`led.set`、`led.off`、`gpio.setup/read/write/release`、`adc.read`、`pwm.write`，以及下方8个运行态屏幕操作。禁止递归桥接、维护/配置、servo、固化程序、音频、屏幕接线/图片传输和恢复操作。引脚列表使用原有分页，避免超长应答。

### 运行态屏幕与页面（dev.2增加，dev.4修复冷初始化超时）

主从两端 `device.info.capabilities.wireless_display=true` 时，SDK才开放受限屏幕对象；旧端缺少能力时在屏幕动作发送前拒绝，并明确要求升级两板固件。新增白名单仅以下8项：

| op | args与行为 |
| --- | --- |
| `pages.info` | `{}`，读取现存页面包的ID、CRC与状态；不下载或更改页面文件 |
| `pages.show` | `{id}`，显示已经保存的页面；未知ID拒绝，切页清除该会话旧文字覆盖 |
| `pages.text` | `{id,text}`，修改当前页的现有文字控件，1～192 UTF-8字节；仅RAM，不写页面槽或NVS |
| `display.begin` | `{}`，复用从机已保存屏幕接线初始化；未配置屏幕不自动采用默认IO |
| `display.fill` | `{color}`，RGB565整屏颜色；SDK `clear()` 委托本操作 |
| `display.text` | `{text,x,y,color}`，1～192 UTF-8字节，允许换行，其余控制字符拒绝；坐标须在从机屏幕内 |
| `display.brightness` | `{percent}`，整数0～100，仅已配置GPIO背光的屏幕 |
| `display.release` | `{}`，释放运行态显示设备；不更改保存接线 |

显示操作均沿用从机的会话、维护、资源映射和驱动错误检查；回执仍为指令状态、`physical_verified=false`。不开放 `config.apply`、页面上传/下载/clear/startup、Program 或图片操作。会话关闭、停止和从机租约到期仍释放显示，按原配置可能恢复默认页；默认页未启用时屏幕可能熄灭，不承诺退出后保留最后画面。

`led.set` 参数为 `red/green/blue` 整数 0～32，`led.off` 参数为 `{}`；两者直接复用从机已有板载 WS2812 驱动，回执为三色指令值、`state="commanded"`、`physical_verified=false`。不操作主机灯，不将板载 RGB 引脚当普通 GPIO，也不解除引脚保留。停止、关闭或从机租约到期会尽力熄灭 RGB；驱动失败沿用 `HARDWARE_ERROR`。前一开发版未开放这两个远程命令，使用新灯光示例需升级两板固件。仅白名单增量，帧格式和配对配置保持兼容。

无线 ADC 首版只接受 ADC1 GPIO1～10，并继续执行保留脚/资源映射/模式检查；数字和 PWM 复用从机 DeviceCore。`gpio.read` 对输出仍是 `source="commanded"`，不能当作电气回读；ADC 原始值 0～4095，PWM 占空比 0～100、1 kHz，不提供 DAC。

输出超时与安全电平、数字输入消抖与边沿／脉宽、ADC 电压与批量采样，以及 IR 和 WS2812 属于本地实时协议。无线 v1 的旧字段和操作保持兼容。新增操作按白名单拒绝，额外配置或采样字段在网关及板端收发路径返回或过滤为不支持。 [本地协议](usb-v1.md#输出保护与输入采样)

直流电机、步进和传统 ESC 的 `motor.*`、`stepper.*`、`esc.*` 为本地会话操作。 [运动控制协议](usb-v1.md#基础机器人运动控制)

从机网络入口与 USB 共用一个 DeviceCore，控制会话互斥；已有本地会话返回 `DEVICE_BUSY`。独立远端租约为 6000 ms，默认 SDK 每秒续租；从机本地 tick 在失联后释放普通 GPIO 和 PWM 为输入高阻，并熄灭板载 RGB，不依赖最后一条停止报文，也不切外设电源。会话结束可能恢复原有默认页面，已有页面/servo/audio 占用仍受保护。

## 两种承载的二进制分片

所有多字节整数为小端；不是 C++ 内存结构直传。两种承载共用34字节头和16字节认证标签，但使用固定的不同帧版本与分片尺寸：

| 承载 | 帧版本 | 每片最大payload | 含头与认证标签最大数据报 | 4096字节最多分片 |
| --- | ---: | ---: | ---: | ---: |
| ESP-NOW | 1 | 200 | 250 | 21 |
| LAN UDP | 2 | 1400 | 1450 | 3 |

LAN v2在固件0.11.0-dev.3启用，双方必须同步升级；不兼容此前LAN v1，不自动降级或重试动作。1450字节小于固定ESP32 Arduino 3.3.12 NetworkUDP的1460字节缓冲。配对NVS格式不变，ESP-NOW v1格式不变。完整应用JSON仍最多4096字节；750ms内有界重组，支持乱序，重复片不重复计数，冲突重复、元数据冲突、CRC错误、过期消息拒绝。同一重组流固定分片尺寸，直到显式reset；不允许混用v1/v2，即使是更高序号。

| 偏移 | 字节 | 字段 |
| --- | ---: | --- |
| 0 | 4 | ASCII `AMW1` |
| 4 | 1 | 帧版本：ESP-NOW为1，LAN为2；接收端严格按承载验证 |
| 5 | 1 | 类型：request=1，response=2，hello=3，helloAck=4，Probe=5，ProbeAck=6（dev.5） |
| 6 | 1 | 分片序号，从 0 开始 |
| 7 | 1 | 分片总数 |
| 8 | 8 | 来源本次启动随机 nonce，非零 |
| 16 | 8 | 目标本次启动 nonce；hello 为 0 |
| 24 | 4 | 非零请求序号 |
| 28 | 2 | 完整应用 payload 字节数 |
| 30 | 4 | 完整 payload 的 IEEE CRC32 |
| 34 | 0～200或0～1400 | 本片payload；按承载固定分片尺寸计算偏移与片数 |
| 后续 | 16 | HMAC-SHA256(header+本片payload) 的前 16 字节 |

hello/helloAck 无 payload，单片，CRC32 对空串。主机每次 exchange 先认证握手取得从机当前启动 nonce，再发送请求；从机启动变化使旧请求失效。主机检查来源地址、目标 nonce、对方 nonce、请求序号和内层 request_id，迟到应答不能满足后续请求。

ESP-NOW 使用配置 MAC 的单播，加密 peer 的 LMK 及应用 HMAC 均取配置 key；不执行广播配对。接收回调仅复制到32项、每项250字节数据报缓冲的有界队列，验签、JSON解析和引脚动作都在主循环；没有将radio队列扩大为LAN尺寸。LAN UDP绑定配置port，仅接收配置peer IP与port，逐片校验相同HMAC。LAN链路有IP且绑定前关闭Wi-Fi modem省电，设置失败不声明ready；重连重新设置。UDP片间让出4ms，最多3片的主动间隔约12ms，普通操作的总exchange截止仍为1000ms；`pages.show`、`pages.text`、`display.begin`、`session.close`在dev.4起为1800ms（包含握手），为冷屏初始化或恢复默认页留出时间；动作均不重发。SDK默认USB等待2秒不变，调用方显式设短超时仍可能先超时。关闭省电会提高无线运行耗电，不保证实时性。此前LAN v1关闭省电与4ms间隔仍曾出现长回复超时，不能据此声称已证明全部超时根因。LAN提供消息认证，不加密payload；用于可信课堂局域网。

从机按主机启动 nonce 和序号防重复执行；最近请求可返回缓存应答，旧序号拒绝。新序号会废弃未完成的旧消息，过期或校验失败的消息不能重新激活。Hello 只回 Ack，不切换或退休控制方；只有指向当前从机 nonce 的 Request 才参与主机启动标识选择。退休的主机启动 nonce 不再次激活；单次从机启动最多记录 16 个不同主机启动 nonce，达到后需要复位从机。序号耗尽需重启主机。身份和配对不会按 COM 顺序猜测。

去重保证以本次从机启动中已接收的主机启动标识和序号为边界；没有每次交换独立的随机挑战，不承诺拒绝所有被录制但此前从未到达从机的旧签名请求。首版面向可信课堂配对环境。

## 错误与验证边界

- `UNSUPPORTED_CAPABILITY`：普通固件、非主机转发或 ADC2；`UNSUPPORTED_OPERATION`：不在白名单。
- `INVALID_ARGUMENT`：配置、请求信封或字段非法；`STORAGE_ERROR`：配对保存失败，当前活动链路不变。
- `WIRELESS_NOT_READY`：未配置、驱动未就绪或 LAN 无 IP；`WIRELESS_SEND_FAILED` / `WIRELESS_TIMEOUT`：发送失败或未收到匹配应用应答。
- `WIRELESS_PROTOCOL_ERROR`：主机收到非法应用应答；`RESPONSE_TOO_LARGE`：从机应答超过有界长度。
- 从机原有 `SESSION_REQUIRED/DEVICE_BUSY/PIN_RESERVED/RESOURCE_CONFLICT/MAINTENANCE_REQUIRED/HARDWARE_ERROR` 等保留为内层错误。

超时或部分发送失败时，动作可能已执行。SDK 和固件均不自动重试动作，不把 MAC 层发送成功当成应用执行成功，更不声称实物效果已确认。应用回执、软件自动化、目标编译和实物确认分别记录。该协议不保证实时延迟，首版普通引脚租约不能用作电机运动停止指标。

验证状态：软件自动化、目标编译与实板回执结果见 [双板测试说明](../docs/多设备无线主从测试.md)。实物效果需现场观察，`physical_verified=false`。

## SDK dev2 的编号预设与简写

`NOW`、`ip1`～`ip16`、`配对码` 仅操作电脑端按编号保存的暂存配置，不发送新的报文，不在从机注册多个节点。每组独立包含 mode、peer、channel/port 和本次待保存的码；`配对(编号)` 只把所选一组交给现有 `wireless.configure`，仍是单 peer、保存后手动复位的合同。一次保存尝试后，同一 SDK 连接不能再次调用 `配对()/pair()` 保存第二组或启动控制，须先处理结果、关闭并复位重连。原显式 `wireless.configure` 保持兼容，不读取或修改暂存分组；显式再次保存也不会解除简写已设置的待复位保护。

`从机(编号)` 核对本机预设与固件当前唯一活动 peer 匹配后，才使用现有 `wireless.request`；不匹配会明确拒绝，不自动重配或切换链路。编号只是 SDK 当前对象中的预设编号，没有新增到空中帧，也不是已实现的全网路由 ID。后续真正一对多仍需固件 peer 表、目标寻址、逐节点会话与失联状态等实现和独立验证。编号简写本身没有改变帧、密钥派生、信道或设备租约语义；当前LAN v2升级另见上文。


## dev.5独立互通探测与指示配置

新增Probe=5、ProbeAck=6控制帧，保持既有34字节头/HMAC及承载版本：ESP-NOW v1、LAN v2。二者均单片、total=0、payload空、CRC32空串；Probe目标nonce=0，ProbeAck目标为Probe的来源本次启动nonce。双方每1秒各发一次Probe，使用独立非零递增探测序号；600ms内只有目标为本机本次启动nonce、匹配当前pending序号的认证ProbeAck才刷新在线时间。重复/过期/错误目标或序号不刷新，4秒未确认离线；序号耗尽停止探测，重启后新boot nonce才重新开始。收到Probe仅回Ack，不因单向收到报文就认定互通。

探测通过原来源MAC/IP+端口过滤和逐帧HMAC；在应用角色分支前处理，绝不改变应用sequence/waiting_sequence/peer_nonce/replay/assembler/cache，不打开控制会话，不重发应用动作。ESP-NOW发送仍串行使用原单槽回调；探测错误放presence_error，不覆盖普通应用错误。仅匹配应用Request/Response交互触发150ms traffic，不用探测本身制造交互闪烁。旧固件拒绝未知类型，不确认新探测；旧应用协议兼容边界不变。

本地USB新增wireless.indicator.configure，仅允许控制会话且维护态，不能加入无线远端白名单。严格args：off只mode；rgb仅mode、brightness(1～32，默认8)；gpio仅mode、pin(空闲普通数字输出，高有效)。独立wireless_led NVS项，默认off，成功saved=true/reboot_required=false并立即保存配置；维护态抑制实际输出，显式退出维护后生效。系统灯独立于应用输出租约，选中的资源专用，冲突明确拒绝；恢复课程数据清除配置。状态由Core仲裁灯资源，BoardWireless仅提供认证互通事实与traffic；不会直接绕过Core写RGB/GPIO。

wireless.status增加peer_connected、peer_last_seen_ms（距最近确认的年龄，未确认null）、traffic、presence_error以及indicator配置/状态。物理观察与physical_verified=false协议语义分列；默认1秒/600ms/4秒属于有界探测策略，不是硬实时停机指标。新增验证记录见[双板测试](../docs/多设备无线主从测试.md#wireless-indicator-test)。


### dev.6指示灯自选颜色（不改变空中帧）

wireless.indicator.configure的RGB args可选connected_color/traffic_color，各为严格三键对象{red,green,blue}，每通道整数0～32且非bool；off/gpio拒绝这些字段。缺省按brightness生成原绿/蓝；显式RGB为绝对通道，不乘brightness。持久化归一化保存两色，记录上限256字节，旧仅brightness记录保持兼容。status.indicator的RGB模式返回两组实际通道对象；新增capability wireless_indicator_colors。Probe/ProbeAck、应用白名单、总等待期限、资源专用及维护/失败合同均不变。


## 统一固件0.12.0-dev.0扩展

主从改为同BIN运行时NVS role=off/master/slave；无角色旧记录保留配对但inactive。非off双方均接受/发送请求，TX响应与RX请求的序号/nonce/assembler/replay/cache独立；交换期间也处理对方请求。新增Event=7：非空、最多512字节，目标当前接收方nonce，独立事件序号/重组/去重，不响应/转发Event。payload为name/data，data紧凑JSON对象最多384字节，接收队列8、满丢最旧、每次读取1～4；sent仅未确认发送。link.connected为互通边沿主动上报。Probe认证/4秒策略与应用1000/1800ms总截止保持。新本地USB角色/应用/事件操作不加入无线远程白名单，详见[分布式说明](../docs/分布式控制.md)。

<a id="wireless-runtime-rotation"></a>

## 统一固件0.12.0-dev.1远端屏幕方向

在原8个运行态屏幕操作之外，白名单新增 `display.rotation`，args严格为 `{"rotation":0}`（0～3整数、非bool）。SDK远端调用 `node.display.rotation(value)` 要求双方 `display_rotation=true` 且原 `wireless_display=true`；旧端缺能力时在发送旋转请求前拒绝。先begin；与本地相同的会话、维护、资源保护和 `INVALID_ARGUMENT/HARDWARE_ERROR` 等内层错误继续有效。

成功内层data包含 `state="commanded", physical_verified=false, rotation, width, height, cleared=true`。仅当前控制器原地旋转并清黑屏，不重复冷初始化，因此本操作总exchange预算仍1000ms；`display.begin`仍1800ms，不改变帧/HMAC/分片/Probe/事件/配对或角色，不自动重发。ST7789 240×320配置的0/2为240×320、1/3为320×240；通用支持的ST7735S仍为0/2 128×160、1/3 160×128。逻辑尺寸来自保存profile，不能用于自动识别面板；当前COM4型号由用户说明为ST7789 240×320 7针。实物朝向0竖屏、3横屏获用户确认，1虽横屏但相反朝向，physical_verified仍false。

状态 `display.rotation` 为当前有效方向、`configured_rotation` 为保存方向，width/height按有效方向计算；inactive时恢复保存方向。仅RAM，不写NVS、接线、保存页或Program；成功release、再次begin、关闭/租约到期清运行方向。旋转清当前页标识及RAM覆盖，不改页面CRC；尺寸不符show返回 `CONFIG_INVALID`，不自动重排或缩放。旧160×128页面和Program仍保留原字节/策略，自带旧映射未改，不能直接当作ST7789新尺寸模板。[44交互例程](../examples/portable/44_wireless_screen_interactive.py)的 `/p`、`/l` 分别使用可改常量0/3，`/r0`～`/r3`保持原始值；本地另行保存配置方向3，未改变运行态rotation不持久化的协议。实现、自动化、目标编译、实板回执和人工确认见[验证记录](../docs/verification.md)。

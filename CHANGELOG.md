# 更新记录

## 0.18.0+distributed.1 — 分支固件与配套 SDK

同一固件支持运行时角色、双向请求、主动事件、屏幕实时旋转、会话引脚规则及 SDMMC 文件功能。

本提交在 AI 实验室同步提交之后，便于分别比较固件和电脑端实验行为。

## 0.18.0+distributed — AI 实验室同步

- 加入十二个 AI 课堂、视觉模型、训练工具及 22 个示例。
- 沿用本分支设备接口，板端调用继续按固件能力判定。

## SD 测试文件、媒体显示与 PCB 引脚说明（本次未发布扩展）

- 在原只读probe之外增加独立的 `sd_files` 能力与 `mount/create_test_directory/write_bytes/write_text/read_bytes/read_text/list_files/abort_upload` 接口。文件操作限 `/ai_maker_test` 命名空间，只向本次会话新建目录独占创建文件；文件上限1MiB、分块768字节、提交校验长度与CRC32，不覆盖、不删除、不格式化、不开放任意整卡路径。失败关闭上传并保留部分文件，动作不自动重发。
- 文件操作/清理观察到CD拔卡后锁存NO_CARD，插回也不继续旧挂载，需release后重新mount。隔离旧挂载事务，避免关闭时把旧FAT元数据写向替换卡；旧卡上下文只消费一次，VFS/主机/GPIO分阶段清理，失败保留owner，release耗时同样补偿租约。这不是热插拔无损、掉电恢复或未观察瞬间拔插的保证，不增加现场拔插/复用试验。
- 新增portable31和硬件06媒体测试：写入彩色BMP、中文UTF-8 TXT、短WAV，读回SHA256比较，通过电脑中继与现有TFT接口显示图片、文字及音频元数据；不依赖Pillow，不执行当前PCB Codec播声，不声明脱机播放。沿用当前PCB固定SD/TFT接线，资产留卡，卸载失败保留引脚声明。
- 新增 [PCB引脚占用与复用说明](docs/PCB引脚占用与复用说明.md)，区分固定铜线、芯片内部路由和软件owner；SD/屏幕/I²S/I²C复用仅做可行性判断，不进行1位/SPI切换或release后改GPIO试验。同步指南、完整API、协议和入口索引；实现、自动化、目标编译、实板回执及人工显示的分阶段结果见 [验证记录](docs/verification.md)。未发布。

<!-- sd-integration:changelog:begin -->
## SDMMC 只读探测（本次未发布扩展）

- 从参考项目提取当前PCB的四位SDMMC默认接线：CLK1、CMD8、D0=13、D1=2、D2=9、D3=12、低有效CD5，默认20MHz；同步记录当前TFT/I²S接线，不把旧PCB示例当作当前测试基线。
- 增加 `robot.sd.probe/status/release` 与 `sd_probe` 能力：卡初始化、物理容量、DMA内存首扇区读取及CRC32、故障后资源释放；probe不挂载文件系统、不写卡/格式化/NVS。无卡及驱动失败返回诊断报告，检查read_ok和cleanup_ok；此probe-only阶段不提供文件API，`sd_files=false`，后续文件扩展另以上节能力声明。
- 增加可复制portable30与硬件测试入口，更新固定开发指南、完整API手册、接线、协议和验证状态。保留各分支既有版本与用户实验接线；主分支优先检查，其他分支适配状态、自动化/目标编译和实物确认分别见 [验证记录](docs/verification.md#sdmmc-只读探测本次未发布扩展)。本次未发布，未以参考项目历史实测代替当前固件验收。
<!-- sd-integration:changelog:end -->

## 未发布 — 同步主分支会话引脚（SDK0.13.0.dev3 / 统一固件0.12.0-dev.2）

- 从教学主工作树未提交改动移植session_pin_claims；保存定义与本次声明分开，set不写NVS，configure显式保存，音频原子配置不强制维护，Program录制使用session_config，旧固件fallback保留。
- 保留同BIN软件角色/双向事件/旋转；状态区分claimed与保存参考参数，连接灯在lazy/newclaim时仍拒绝抢脚；未扩大无线配置白名单。
- 新48示例默认只说明，指定引脚和--run才执行，29无线入口不变。同步API/协议/安装/接线说明，详见[两分支说明](docs/主分支引脚规则同步.md)。本轮不修改主工作树/学员quick，不提交上传或烧录；软件/编译与实物状态分别记录。

## 未发布 — 教学全功能对标（SDK0.13.0.dev2 / 沿用统一固件0.12.0-dev.1）

- 教学基线3e239f3的12个SDK模块、183个公开函数签名无删除/改变；区分本地完整能力与无线白名单、软件/实板/实物验证。
- 修复SerialTransport.read(0)误消费首字节，非法size在IO前拒绝；01查询不再接管Program；18默认不配网、显式--wifi才隐藏输入凭据，青色采用有效RGB通道；40旧页尺寸不匹配时继续直接文字，默认复用活动配对。
- 新增45只读检查、46音频/47引脚手测（默认不连接/输出），以及[简易课程规划](docs/简易课程规划.md)。全native、最终SDK378项/skip1、配置20/editor6及14项已接硬件回执检查通过；完整范围及未确认项见[功能对标](docs/教学功能对标与测试.md)与[验证记录](docs/verification.md)。无固件改动、重刷或发布。

## 未发布 — 运行时横竖屏（SDK0.13.0.dev1 / 统一固件0.12.0-dev.1）

- 新增本地/远端 `display.rotation(value)`，整数0～3、非bool，需先begin及 `display_rotation` 能力（远端双方均需）。同款板仍使用同BIN，旋转原地修改控制器并清黑屏，不重复冷初始化，回执含有效方向、尺寸、cleared:true与physical_verified:false。
- 状态区分有效rotation与保存configured_rotation。只改RAM，不写NVS/接线/保存页/Program；成功release、再次begin、会话关闭/租约到期恢复保存方向，清当前页及临时覆盖。尺寸不符的保存页返回CONFIG_INVALID，切回匹配方向再显示，页面CRC保持。无线旋转仍1000ms预算，begin仍1800ms，不自动重试。
- 44交互示例的 `/p`、`/l` 使用顶部可改常量 `PORTRAIT_ROTATION=0`、`LANDSCAPE_ROTATION=3`；`/r0`～`/r3`及可选 `--rotation`直接指定方向，成功后重画最后文字，默认不旋转的旧文字路径保留。全native、SDK373项/skip1、配置20/editor6、目标编译与独立审查通过；COM4/5同BIN升级/verify、43双向事件正常。首轮14项采用当时错误保存的ST7735S profile，其尺寸是逻辑回执，不是实际面板识别。
- 用户纠正COM4为ST7789 240×320 7针；仅本地配置校准为st7789_240x320、invert=True、rotation3，保留原引脚/亮度60，revision29，固件/BIN未变。新四方向回执0/2为240×320、1/3为320×240；用户确认竖屏0正常，横屏1倒置、横屏3“朝向正确”。原160×128页面/Program字节及启用策略保留，尺寸不符仍拒绝、不缩放，旧Program自带映射未改。本轮只实时Python控制；保存默认方向3与运行态API不写NVS分开，physical_verified仍False。完整校准及实物记录见[验证记录](docs/verification.md)。

## 未发布 — 无线屏幕交互示例（沿用 SDK0.13.0.dev0 / 统一固件0.12.0-dev.0）

- 新增 [44_wireless_screen_interactive.py](examples/portable/44_wireless_screen_interactive.py)：主机 COM5 复用已保存配对向 COM4 屏幕发送文字，默认 `1234\n9999` 两行；持续输入、字面量 `\n` 换行，`/q` 或 Ctrl+C 退出，可选 `--port/--text/--hold`。
- 只用现有 API 清屏和绘制，不写配对、接线、页面包或 Program；文字 1～192 UTF-8 字节、不自动折行。控制会接管停止正在运行的 Program，退出不重启 Program，保存策略保持；退出释放屏幕，仅原默认页启用时恢复该页。同步开发指南、完整 API 手册、分布式说明和便携示例入口；无 SDK/固件逻辑变化，无需重编。
- 2026-12-06 当前完整文件已获得 COM5→COM4 LAN 屏幕指令回执，用户确认“两行显示正常”。人工确认与命令回执分开记录，协议 `physical_verified=False` 不变；不据此确认其他字符、屏幕或 ESP-NOW。软件及后续实板检查见[验证记录](docs/verification.md)。


## 未发布 — 连接灯自选颜色（SDK0.12.0.dev5 / 固件0.11.0-dev.6）

- configure_indicator新增connected_color/traffic_color，分别设置常亮和交互色；共享普通LED的颜色解析/通道验证与RGB驱动，普通led.color/set/别名语义保持。
- 颜色名使用brightness，tuple为0～32绝对通道；默认绿/蓝、离线灭。旧brightness记录继续加载，新颜色需wireless_indicator_colors能力；GPIO/off拒绝颜色。独立NVS归一化持久化，两板例程41顶部可直接改色。
- Probe/Ack、应用协议、资源专用与维护/保存失败合同不变。全native、SDK343项/跳过1项（27.119秒）、三角色构建/38份源码与12BIN核对、交叉只读审查通过。两板已app-only升级/verify，实际旧记录兼容、黄/紫自选色、交互、重启保持、学生内容保留与恢复绿/蓝通过；用户确认黄常亮/紫闪正常。GPIO电气、ESP-NOW和实际断电未验，未发布。


## 未发布 — 持续互通指示（SDK0.12.0.dev4 / 固件0.11.0-dev.5）

- 新增独立Probe/ProbeAck，双方固件每秒双向探测，匹配认证应答才更新peer_connected；4秒无应答离线。不会打开应用会话或重发动作，不改变应用序号/去重/重组；应用交互traffic短闪，后台探测本身不闪。
- 本地configure_indicator保存独立系统灯配置，默认off；RGB互通绿/交互蓝/离线灭，空闲高有效GPIO为亮/短灭/灭，维护时抑制。灯资源专用，冲突普通led/GPIO/Program明确拒绝；不清学生屏幕、页面或Program内容/策略。
- 新增41可复制例程及用途/参数/返回/错误/限制/验证说明。dev.5新增核心、SDK330项/跳过1项、配置20/editor6、三角色编译与独立审查通过；双板持续绿/蓝、交互、ROM暂停对端后的另一端离线、重启恢复与原内容保持通过，用户确认绿常亮/蓝闪正常。未把dev.4屏幕验收冒充此结果；尚未发布。

## 未发布 — 无线屏幕切页与文字（SDK 0.12.0.dev3 / 固件 0.11.0-dev.4）

- 新增受限 `RemoteNode.display`：begin、fill/clear、text、brightness、release；新增 `RemoteNode.pages`：info、show、text/set_text。只操作从机已有屏幕映射和页面，不透传接线配置、图片/图形、页面上传/下载/clear/startup、Program、舵机或音频。
- 主机和从机均需新版 `wireless_display=true`；旧固件缺此无线能力时明确抛 `UnsupportedCapability`，不能只升级电脑SDK。两种无线承载复用相同白名单、会话互斥和失联释放规则。
- LAN v2自固件dev.3提供：每片1400字节应用载荷、1450字节含头/HMAC报文，4096字节消息最多3片，与LAN v1不兼容；当前推荐两板dev.4。ESP-NOW仍为v1的200/250字节、最多21片，不自动降级或动作重试。
- dev.3实板首次pages.show因屏幕冷初始化超过原1000ms截止而超时：本地USB冷页1.2856秒、热页0.0719秒。dev.4仅将pages.show/pages.text/display.begin/session.close的一次总无线交换预算改为1800ms（text故障恢复和close恢复默认页也可初始化），其余仍1000ms、SDK默认USB2秒不变；旧失败记录保留，不通过重试掩盖未知结果。
- LAN取得IP后关闭Wi-Fi省电，UDP分片间隔由1ms改为4ms；仅这两项调整后的重复device.info仍出现超时，不能作为稳定通过或已证明全部超时根因的证据。LAN运行耗电可能增加，未量化功耗；v2最终编译与实网结果另记。
- pages.text仅RAM覆盖当前页已有文字控件，pages.show清覆盖，不改NVS、页面文件或Program。关闭/stop/租约到期释放显示，按原策略恢复启用的默认页；默认页关闭时背光可能灭，不自动保存脱机画面。
- 新增[40_wireless_screen.py](examples/portable/40_wireless_screen.py)，顶部设置主机COM、从机IP、页面与控件ID及文字；按ip1→从机(1)切换home/status、更新文字，再直接清屏写字。复用已接ST7735s 160×128，不套用默认IO。
- dev.4全native通过；SDK源码未变，沿用SDK314项、跳过1项历史quick及配置20项、编辑器6项通过结果。master/slave目标编译通过，应用分别1397376/1397840字节；两构建各36个cpp/h源码副本与最终源码一致，manifest/产物SHA256核对通过；standalone本轮未重编。
- 同步开发指南、完整API、安装、双板测试与示例索引；本轮软件/目标编译、独立协议/外设审查及授权COM5主/COM4从安装和LAN应用回执分别见[验证记录](docs/多设备无线主从测试.md#验证记录)。2026-12-06两板dev.4应用仅写0x10000并verify成功、未擦NVS；COM4串口已恢复。默认USB2秒的LAN检查17项全部通过：冷home1.3124秒、热status0.0991秒、两页文字、display.begin/clear/text、40次device.info、60秒保持及退出释放；配置hash/修订、页面CRC与Program策略保持。用户原话“切页和中文正常”，单列为本轮人工确认；协议physical_verified=False不变。ESP-NOW、其他屏幕、引脚电气、退出/断链光学和实际断电未确认，尚未发布。

## 未发布 — 无线编号预设与简写（SDK 0.12.0.dev2，沿用固件 0.11.0-dev.1）

- 新增 `Robot.NOW(mac, index=1)`、本机 `mac()/ip()`、16组 `ip1()`～`ip16()`/通用 `ip(index, address)`，以及 `配对码/pairing_code`、`配对/pair`、`从机(index)`。地址只在当前对象RAM预设，组号稳定；每组分别保存模式、地址、信道/端口和配对码，不互相覆盖。
- `配对(编号)`只把完整的所选组保存至现有单peer固件，一次调用最多发送一次配置；一经发送尝试即消费该组码，阻止同对象再次调用配对()/pair或打开节点，须关闭连接、手动RESET并重新连接，不自动start、复位或重试。
- `从机(编号)`先核对编号预设与板上当前模式/地址/信道或端口；不匹配明确拒绝，避免操作旧peer。16个RAM槽不是已支持16台在线从机或静态IP设置，当前仍是一主一从，一个活动节点；旧wireless接口保留。
- 新增38/39双USB简写配对示例，35/36改用NOW/ip1与从机(1)；两端必须使用同一组共同码，不能各自独立生成。本轮仅电脑SDK API变化，不改变固件运行逻辑或协议帧，不需要重编0.11.0-dev.1固件。
- 本轮SDK运行290项OK（跳过1项历史quick），配置20项、编辑器6项通过；focused48项（20简写+18无线+10例程）通过。独立API、秘密、并发/恢复锁序与38/39审查无阻断项，全部38个portable文件AST与更改Markdown链接/diff检查通过。
- 新分支独立.venv已更新editable SDK0.12.0.dev2并确认新src路径，教学SDK0.11.0保持不变。本轮纯SDK不重编固件，沿用前轮0.11.0-dev.1两角色产物与分区；实板/实物及真正1对多收发未验证/未实现，不发布或刷写设备。

## 未发布 — 无线灯光简化测试（SDK 0.12.0.dev1 / 固件 0.11.0-dev.1）

- 新增从机 `node.led`，复用板载 RGB 的 `set/set_rgb/color/set_color/off`，分量仍为0～32；应用回执、物理未确认及会话/失联熄灯规则与本地接口一致，主机本地灯独立。上一版固件不接受远端板载灯命令，两板都需升级对应角色固件。
- 新增32～37便携示例：查询MAC/IP、隐藏密码配网并打印确认的新IP、双USB自动读取地址并生成共同密钥配对、按MAC/IP三次闪从机板载灯、可选外接GPIO12灯。首次双端配对仍需两个明确COM；配对后闪灯只改从机地址，电脑唯一USB串口时使用AUTO。
- 配对密钥仅在内存生成并保存两板，不打印或写电脑文件；两端保存成功后显式退出维护，失败报告可能部分保存，手动复位后生效。查询/配网可按已保存的屏幕接线临时显示15秒，不保存脱机页面或改接线。
- 同步[直接测试入口](tests/wireless/README.md)、开发指南、API与安装说明。native全回归、SDK运行269项（跳过1项历史quick）、配置20项、编辑器6项、新独立环境27项无线/例程focused检查及9项例程流程检查通过，36个portable文件语法与文档链接通过；独立RGB协议和双端配对审查无阻断项。
- master/slave真实目标编译、最终源码一致性及manifest/全部产物SHA256核对通过；standalone本轮未重编。新分支.venv独立安装editable SDK0.12.0.dev1与pyserial3.5，教学main及其SDK0.11.0保持不变。实际无线HAL、实板灯光、屏幕与失联效果待确认，不发布或刷写设备。

## 未发布 — 多设备开发分支（SDK 0.12.0.dev0 / 固件 0.11.0-dev）

- 教学内容保存为 `main` 的 `3e239f3`；无线开发位于独立 `codex/wireless-multidevice` 分支及工作目录，不更改课堂分支的引脚和示例。
- 同一固件源码增加 `master` / `slave` 角色；默认 `standalone` 保持单板行为。首轮使用两块相同 ESP32-S3-WROOM-1 N16R8，通过 ESP-NOW 或路由器局域网 UDP 组成一主一从。
- 新增 `robot.wireless.status/configure/node` 和远端数字 IO、ADC1、PWM、身份及引脚查询；两承载共用应用回执、设备会话、资源冲突与失联释放规则。配置保存后手动复位生效，动作超时不自动重发。
- 同步[双板引脚测试](docs/多设备无线主从测试.md)、开发指南、API 手册、安装说明及 portable 示例。native全回归、SDK运行259项（跳过1项历史quick）、配置20项、编辑器6项、示例语法/文档链接和独立只读复审通过；master/slave/standalone最终目标编译通过。实际无线HAL未运行，两块实板回执与实物效果待验证，不发布或刷写设备。
- 协议明确可信课堂配对及去重范围：当前无每次交换独立随机挑战，不承诺拒绝所有此前未到达从机的旧签名请求。

## SDK0.11.0 / 教学固件0.10.0 — AI页面与网络时钟联动（本地）

- 显式Program交互协作模式允许原音频映射录放，实时切换已定义页面并覆盖有界文字；后台整数持续，默认独占start及旧模型保持兼容。停止/租约/关闭/故障统一清理。
- 新增持久化SNTP服务器/时区配置和clock查询/同步接口；页面display.clock按板端时间局部刷新，未校时显示占位符。Wi-Fi设置仍沿用独立存储，不把密码写进Program。
- 综合示例自动提出两个问题，联动输入/思考/回答/状态页、跨页运行秒数与分段语音；AI调用仍由电脑承担。软件、构建及实物验证分别记入verification，不发布新附件。

## SDK0.10.1 / 教学固件0.9.1 — 本地还原

- 修复Windows音频传输过慢：复用最长50ms的串口读取超时，避免每个响应分片触发完整串口重配，整体请求超时仍由Robot管理。无需重刷固件。录音回放示例增加准备倒计时、开始/结束提示音，以及分别保存的原始录音和限峰值增益回放副本。
- 新增 `restore_defaults()`，默认清空教学NVS用户数据含Wi-Fi，支持保留网络；停止输出、冻结后台写入、回执发送后重启。
- 独立持久化pending任务支持中途断电恢复，清理失败不复活旧默认页或写回旧RAM；显式重试可处理启动期暂态故障。
- 固定ota_1作为原教学0.8.0还原镜像槽，完整文件SHA256核验后可选切换；无需网络更新。函数清理不擦应用和分区。
- 新增SDK恢复与并发关闭、核心恢复、命名空间故障/断电、镜像选择故障、USB预置布局测试及默认只读示例。真实板端安装/调用记录见verification，公开附件未变。

## SDK 0.10.0 / 教学固件 0.9.0 — 固化页面与后台变量（本地开发，尚未发布）

- 增加 schema 2 `Program`：`variables.integer/set/add`、`pages.define/show/defaults`、`when_variable` 与 `page.display.value`。旧 schema 1、同步录制及末尾 `display.counter` 保持兼容。
- 页面函数只在电脑构建时执行并保存白名单绘图数据；主流程通过页号或 ID 显示页面。显式预置三页可用 `replace=True` 替换，再追加页面；不自动修改旧 `robot.pages` 页面包。
- 后台有符号 int64 变量按周期推进，隐藏页、长等待和根循环均不重置。当前页变化字段局部刷新，同页未变化不重画；漏过周期一次补算，不逐周期写 NVS。每次 start/重启回保存初值。
- schema 2 的 `loop=False` 在主流程末尾保持页面和后台运行；`loop=True` 只重跑主流程。停止、接管、租约、维护及错误处理沿用原规则；关闭会话不自动恢复固化动作。旧 schema 1 有限流程仍在末尾清理。
- 模型共用 3072 字节、64 源步骤、4 层条件预算，最多 8 页、8 变量。int64 算术溢出停止并报告；数值区域显示不下时用 `#` 标记，不修改实际值。新模型需要 `standalone_page_program=true`，SDK 在维护/写入前检查能力。
- 同步开发指南、API 手册、可复制示例和 [schema 2 协议](protocols/program-pages-v2.md)。此功能不增加 AI、录放音、任意 Python 或图片固化。
- 沿用现有教学分区，仅提供本地 USB 安装与 [恢复说明](docs/教学固件本地恢复.md)，不引入 OTA 或发布新附件。原公开 SDK 0.9.0 和固件 0.8.0 下载入口保留。软件检查与目标编译结果由 [验证记录](docs/verification.md) 单列；未据此声称新功能已烧录或实物验收通过。

## SDK 0.9.1 — 命名整理、AI 任务控制与开发指南（本地开发）

- 增加 RGB、PWM、屏幕绘图、页面、Wi-Fi、板端动作录制和 AI 的描述性调用名，原函数继续兼容。
- 统一 `Robot` 和 `Program` 中同类动作的名称。USB 请求、AI 网关和固化数据格式沿用现有协议。
- [开发指南](docs/开发指南.md) 按功能列出每个公开函数的调用，并注明 GPIO 候选、PWM 与舵机通道、屏幕和音频数量。
- AI 新增 `submit_text/submit_audio/get_job/wait_job`，可保留任务号并在超时后继续等待，恢复时用 `after_segment` 跳过已处理分段；查询和继续等待只发送 GET。
- 文字和语音问答都可接收文字/音频分段回调，回调耗时不计入网关等待预算；`VoiceError.job_id` 提供可读取的任务号，`cancel_event` 可停止本地等待。
- 增加 `cancel_recording()`、纯麦克风 `play=False`，以及 `talk(stream=True)` 的分段播放；保留旧调用默认行为和录音方法旧名。新增可复制任务恢复、录音取消示例。沿用原 AI 网关和教学固件，实际收音/出声仍需实物验证。

## SDK 0.9.0 — 在线安装与 AI 语音

- GitHub Release 提供可直接用 pip 在线安装的 SDK wheel。选择 `[drawing]` 可一次装齐串口与绘图依赖。

- 电脑端 `VoiceClient` 复用原 `/voice-api/v1` 文字、语音和任务接口；`robot.ai.talk()` 复用 `AudioClip` 与现有录放接口。无需升级教学固件。
- 新增单文件对话示例，服务器地址、设备 ID 和 Token 在电脑配置。
- 示例显示 AI 请求进度和任务编号，文字回答在服务器分段就绪后逐段显示。SDK 可选择 `progress=True` 与 `on_text`，既有调用及回执保持兼容。
- 可调用 `AIID(device_id)` 和 `AItoken(token)` 分别设置凭据。`tests/ai/` 提供按住录音、松开发送并播报的单文件测试，读取 Git 忽略的本机配置。
- `audio.record_while(keep_recording, max_seconds=20)` 复用现有 USB 音频协议，在按键松开或到达录音上限时结束采集。
- `robot.ai.record_start()` 在后台录音，`robot.ai.record_end()` 负责停止、上传并按服务端段序打印文字和播放音频。
- AI 调用区分凭据无效、明确的额度不足、限流、连接故障、HTTPS 故障与超时，可通过 `VoiceError.code` 自定义提示。

## v0.8.3 教学预发布 — SDK 0.8.3 / 固件 0.8.0

提供 SDK wheel、应用 BIN、分段固件 ZIP、源码 ZIP 和校验清单。安装和分区条件见 [发布说明](RELEASE_NOTES.md)。

- `Robot.setwifi()` 默认在控制台显示发送请求、等待 IP 和最终结果；状态字典与异常规则不变。传 `progress=False` 可静默调用。
- `listwifi()` 仍只查询当前连接，未取得 IP 时返回空列表。固件和 USB 协议不变。

## 本机开发环境统一

- Windows 安装入口只创建、检查和复用根目录 `.venv`；运行按钮、VS Code 调试和自动化测试使用同一解释器。
- 已有健康环境不重复安装；从源码安装的 SDK 与项目代码同步。固件及 SDK 版本不变。

## SDK 0.8.2 — 简化 Wi-Fi 操作（本地）

- `Robot.listwifi()` 返回开发板当前连接的 Wi-Fi 名称及 IP 列表；`Robot.clearwifi()` 断网并忘记板端保存的配置。沿用原 USB 协议和 0.8.0 固件。
- `tests/wifi/` 增加可单独运行的配网、查询和清除脚本；屏幕测试可在文件开头设置网络。

## SDK 0.8.1 / 16 MiB 分区布局 — 串口设置与单文件配网（本地）

- 「配置硬件 → 串口」可同时配网、查看状态/IP 和清除配网；密码不写入电脑接线文件。
- `robot.setwifi(name, password)` 复用已有 USB 连接并等待配网结果，可与外设代码放在同一份 Python 文件。
- 16 MiB 自定义布局保留原 NVS，并提供 3 MiB 的 USB 恢复应用区、两个 3 MiB 的 OTA 槽和约 6.88 MiB 文件区；OTA 联网传输尚未接入。

## SDK/固件0.8.0 — USB Wi-Fi 配网（本地，尚未发布）

- 通过终端或本地页面编辑器输入 2.4 GHz Wi-Fi 名称和密码。SSID 支持中文 UTF-8，连接并取得 IPv4 后才保存。
- 配网失败保留上次成功的配置；上电和断网后自动尝试重新连接。新增 `robot.wifi.connect/status/clear`，状态和控制台不返回密码。
- 固化程序、页面与 Wi-Fi 配置分别保存。本版仅实现配网，不提供无线控制、远程后台或 AI 接口。

## SDK/固件0.7.0 — 板端数字累加（本地，尚未发布）

本机实测：备份此前启用的13步A/B流程后，COM5只升级应用至0.7；原config/页面/程序升级后保留。保存counter并复位，约14.235秒无owner采样52→66、逐次每秒+1，用户实屏确认正常；保留计数运行。原流程可用tests/counter/restore_previous.py恢复，私有备份不发布。

- 新增Program.display.counter终端控件，默认从0开始每秒加1；不依赖电脑循环、重启从start重新计数，不每秒写Flash。
- 根流程最后唯一一个counter，不能在条件分支；控件自带持续运行，保存loop=False。旧固件缺standalone_counter能力、loop=True及不合法模型在写入前拒绝。
- 非负64位整数、正步长、50～60000ms周期；按完整周期追赶延迟并处理毫秒回绕，到数值上限报错停止而不是静默回绕。
- 计数区域最小133×16且完整在屏内，默认144×20；只更新该区域，保留静态背景/标题。
- 保留0.6.1录制；可在end返回的Program后追加counter再显式save。计数器不是任意变量/传感器绑定或命名页面调度。
- 新增portable16及计数指南，主指南/API/协议同步；真实构建、备份、当前板升级及用户实屏结果单列在verification，本条不预先声称本轮实机成功。

## Python SDK 0.6.1 — begin/end同步预览录制（本地，尚未发布）

- 新增robot.program.begin/end/cancel，先实时绘图再结束录制；save省略Program时使用最近成功结束的快照，显式save(Program)继续兼容。
- 支持既有Program白名单动作和等待；查询/心跳不录制，动态输入读取、图片/音频/页面和配置更改在录制期间拒绝。
- 发送前验证模型，成功回执后才录入；等待仍实际发生，设备失败/中断不假装成功录制；关闭连接取消未完成录制。
- 无固件或板端协议变更，继续使用已验证的0.6.0固件；不改用户的历史screen_text.py。
- 同步增加portable15和录制说明，主指南和完整手册更新；验证结果见verification.md。

## 0.6.0 — 本地实现完成（2026-11-14，尚未发布）

后续实机进展：已备份并将COM5应用升级0.6.0，原配置和默认页面保留；屏幕A/B固化复位后无会话运行超过13秒，用户确认文字/颜色/横条正常。已清除测试流程并复位，saved/enabled/running均false，原home默认页恢复回执及原config/页面CRC保持通过；用户再次确认原页面已恢复且不再出现A/B。真实拔电/独立电源验证未声称完成，见verification.md最新节，不把下述先前本地验证边界当成最新设备状态。

- 新增Program流程构建与robot.program保存、查询、下载、开机启停、显式运行和清除接口；首次需更新支持0.6的教学固件，以后修改支持流程无需重刷完整固件。
- 板端保存自己的屏幕/舵机配置快照，支持RGB、GPIO、PWM、舵机、基本屏幕、等待、数字/ADC条件及整个流程循环；不是任意Python函数序列化。
- 保存默认不运行、不启用开机；显式autostart=True后下次重启运行。USB会话接管停止；close默认不恢复；单次流程到末尾清理输出。
- 白名单模型最多3072字节/64源节点/4层条件，等待按tick推进；录放、图片/Turtle和云端不在本版固化范围。
- 主开发指南、V0.6完整接口手册、Program协议、MicroPython差异说明及12/13/14可复制示例同步补充。

验证状态：完整SDK113项运行（1项旧学员实验预期跳过）、配置15项、编辑器5项、生产C++及驱动测试通过；固化模型6组和执行11组通过；ESP32-S3目标编译通过，应用717376字节。另有一次未改动的编辑器过大请求测试出现Windows连接中止，单项重跑及最终完整运行均通过，保留日志边界。本节不声称0.6已刷入真板、断电实物测试通过或GitHub附件已发布；0.5.0历史发布保持不变。

## 0.5.0 — 2026-11-14 首次独立仓库发布

SDK和固件版本均为0.5.0；本次发布归档的是已构建应用和wheel，新增教程不改变其运行字节。

- SDK作为常规Python库安装，直接导入ai_robot；包含屏幕/页面/Turtle、RGB、舵机、GPIO及音频。
- 数字IO、ADC输入、PWM占空比分开；真DAC模拟电压输出明确不支持。
- INMP441/MAX98357A可配置I²S信号，原生USB半双工收音/播放，严格PCM16LE/16000Hz/mono。
- 本地WAV、录音、显式HTTP/HTTPS音频统一AudioClip；一次最多30秒，无AI服务器、ASR、TTS或MP3解码。
- 引脚能力分页，保留旧接口；失败动作不自动重发，关闭会话清理输出。
- 固定主教程docs/开发指南.md、完整API手册、可复制短示例，以及后续功能同步文档的维护规则。
- Release提供SDK wheel、应用BIN、固件说明ZIP、源码ZIP、发布清单和SHA256SUMS。

验证边界：自动化回归与ESP32构建、实际板端配置检查已通过；SG90/屏幕有历史用户实物确认。收音、功放出声和录音回放质量仍待实际接线测试；未提供定制PCB文件或一键空白板安装包。


## 未发布 — 分布式统一固件（SDK0.13.0.dev0 / 固件0.12.0-dev.0）

- 新codex/distributed-control基于多设备e110448，同款板同BIN，软件维护指令设置off/master/slave并热应用，不重刷/改接线；旧无role记录默认off且保留配对。
- 双端发送/接收/应答，独立主动事件Event7与有界8条队列，request/emit/events SDK及42/43例程；不自动重试动作，不做自动选举/多peer。
- 本轮全native、SDK363项/skip1、配置20/editor6、统一目标编译及交叉只读审查通过；COM4/5已刷同BIN并verify，42轮双向并发查询、主动事件/队列、热切/关闭恢复/重启保存通过。首轮栈占用及事件旧epoch问题已修并重测；原页面/Program/灯配置保持，无效果展示。详见[验证表](docs/分布式控制.md#验证记录)。未发布。

# 本地版本验证记录

## 分支固件源码交付复核（0.18.0+distributed.1）

本批独立于前一提交的 AI 实验室同步。复核了 ESP32-S3 原生 USB、GPIO48 应用构建 runtime（1,516,224 字节），构建快照与待推送的固件源码和分区表一致，SDMMC DMA 防护已启用。无线多机主、从角色补做目标编译。新 SDK wheel 核对了源码、依赖、22 份示例和模型资源。

复跑 SD、驱动和相关会话/无线专项。Python SDK 专项 **103 项通过**。独立只读审查复核了构建覆盖、驱动和协议发布边界。检查没有连接实物，板端和双板实测继续以此前分项记录为准。

## AI 实验室分支同步（0.18.0+distributed）

已同步十二个 AI 实验室、图像和手势模型及 22 个短例。AI 短例放在 `examples/portable/ai_labs/`，原无线示例编号查找保持正常。

Python SDK 共 503 项，470 项通过、33 项跳过，跳过项包含未启用的原生核心或硬件路径。实验室套件 38 项通过。校验实际 wheel 内源码、示例、资源、授权文件及依赖描述，两份内置模型在中文路径安装后用静态测试图和注入帧完成离线推理。

本次同步未改动固件源码或板端协议。没有在这个分支重做开发板、真实摄像头或无线双板实测。各项适用条件见[分支使用说明](AI实验室分支使用说明.md)。

<!-- sd-media-root:verification:begin -->
## SD 写卡与图文显示（本次未发布扩展）

验证日期：2026-12-09。本轮使用当前PCB固定线路，不做GPIO复用、1位/SPI模式切换或重映射。用户要求的复用部分仅判断可行性，见 [PCB引脚占用与复用说明](PCB引脚占用与复用说明.md)。旧 `codex/sdk-0.11.0` 分支按用户要求继续暂缓。

- **已实现**：`sd_files`能力、显式FAT挂载、新建唯一测试目录、独占新文件分块上传、CRC32校验、受限读回和分页目录。仅 `/ai_maker_test/<16～32位小写hex>/<ASCII文件名>`；同次挂载最多8个新目录、文件最多1MiB、块最多768字节、列表最多256项。不覆盖、删除或格式化，异常partial保留。挂载期间保留SD七线owner，清理成功才解除。
- **自动化检查通过**：主分支完整主机C++回归、原SD核心10组/probe HAL8组、新文件协议、最终文件HAL14组、DMA防护12项通过。SDK完整286项，1项可自由修改的学员实验跳过，其余通过；审查修复后另重跑全部SD相关68项（含4项生产C++联调）全部通过。新增媒体/文件SDK检查21项。软件检查没有代替当前卡或画面验收。
- **独立只读审查通过**：首次观察拔卡后锁存失效，插回也不续用旧挂载；隔离旧card事务回调阻止关闭文件刷新旧FAT到替换卡。card只消费一次，VFS/host/GPIO分阶段清理；挂载失败的遗留host也核对状态，清理失败保留owner。慢速文件操作与释放补偿租约。修复后14组故障测试及独立复核通过，无遗留阻断项。未测试实物拔插，不能保证未被CD观察到的瞬间换卡或热插拔无损。

| 分支 | 本轮主机C++ / SD SDK联调 | ESP32-S3原生USB目标 | 实板 |
|---|---|---|---|
| `main` | 通过；完整SDK286项，跳过1项 | 通过，应用1,443,680字节 | 写卡、复位读回、画面确认通过 |
| `codex/teaching-session-pins` | 通过；完整SDK286项，跳过1项 | 通过，应用1,443,696字节 | 未烧录此分支 |
| `codex/distributed-control` | 通过；完整SDK422项，跳过1项 | 通过，应用1,516,224字节 | 未烧录此分支 |
| `codex/wireless-multidevice` | 通过；完整SDK389项，跳过1项 | 通过，应用1,483,808字节 | 未烧录此分支 |
| `codex/sdk-0.11.0` | 用户暂缓，不同步本轮文件扩展 | 暂缓 | 未烧录此分支 |

- **主分支烧录通过**：沿用用户“可以直接进行测试，无需备份”的授权，未备份旧应用。COM12实读确认当前app0在`0x10000`、容量3MiB，只更新1,443,680字节应用，SHA256为`b7666cab859fa0d923698c61bbe37d58cbd5e7ce4ba60e2b006fa630fdf8d314`；写入摘要和独立`verify-flash`均通过。没有把教学构建参考分区表或merged镜像写到实板；bootloader/分区/NVS未作为烧录目标，分区表与otadata前后读回逐字节相同。最终ELF已确认SDMMC DMA wrapper及原函数存在，构建清单标记guard启用。
- **SD写入与读回通过**：SD保持四位20MHz，容量31,267,487,744字节。本次目录 `/ai_maker_test/375d22694eca45978339c7bf1aea2223` 中保留以下文件，均为独占新建，未覆盖或删除卡上既有内容；正常写入/关闭后完整读回SHA256一致。随后MCU复位、重新挂载，再次读回三文件校验一致；这不等同突然断电耐久或整卡完整性测试。

| 文件 | 字节数 | SHA256 | 首次及复位后读回 |
|---|---:|---|---|
| `test.bmp` | 9,270 | `b2ae4d5800837bfb87c2eb86bcaf03a7da6d09ccadf3ce1d6e76444cca692e1c` | 通过 |
| `notice.txt` | 115 | `21692bcf965d78996396aaf73f563bf4ad0d8e66cd2308ed21ad3400bb96263c` | 通过 |
| `tone.wav` | 12,844 | `40e72bcbdbc3e9cf12c594ee24a45a652ce71603e1d20e4aa5ed568bcfea878d` | 通过 |

- **显示命令及人工画面确认通过**：使用从SD读回的BMP和中文TXT，经USB到电脑解码，再经现有`display.bitmap/text`发送TFT；320×240画面中图像分8块发送，显示图片、中文和WAV名称/字节数/时长。保留画面60秒，用户明确反馈“**三项显示正常**”。这项人工观察单列记录；协议回执的`physical_verified=False`继续保持原义，没有由软件静默改成True。
- **音频边界**：WAV为16kHz、单声道PCM16、0.4秒，本轮只存储、完整读回和显示元数据，没有设置Codec/功放、没有发声，不声明板端脱机SD音频播放。
- **清理通过**：SD卸载后`filesystem_mounted=False/cleanup_ok=True/pins_claimed=False`，七根SD信号owner均为空，屏幕驱动释放成功，会话关闭，配置修订号0→0。本轮未执行引脚复用实验；owner为空不代表PCB铜线断开。
- **入口与记录**：[portable31](../examples/portable/31_sd_media.py)、[硬件06](../tests/hardware/06_sd_media.py)、[SD/TFT接线](SD卡测试与接线.md)。SD为CLK1/CMD8/D0=13/D1=2/D2=9/D3=12/CD5；TFT为SCLK10/MOSI11/CS14/DC21/RST7/BL6、ST7789 240×320、rotation1，线路互不重叠。原始构建/串口/元数据/人工反馈记录在忽略目录`output/sd_media/`，不作为源码或发布资产；未提交、推送或发布。
<!-- sd-media-root:verification:end -->

<!-- sd-integration:verification:begin -->
## SDMMC 只读探测（本次未发布扩展）

本轮验证日期：2026-12-09。当前PCB测试以参考项目 `fixed_robot_sd_20261028/esp32_multi_mic_device/hardware_pins.h` 为准：SD为CLK1、CMD8、D0=13、D1=2、D2=9、D3=12、低有效CD5；TFT为SCLK10/MOSI11/RST7/DC21/CS14/BL6，二者不重叠。完整信号表见 [SD卡测试与接线](SD卡测试与接线.md)。

- **已实现**：`robot.sd.probe/status/release`、四位SDMMC单次探测、物理容量、首扇区内部DMA读取及CRC32；状态查询只读缓存，故障清理保留占用并可重试。未搬参考项目会写卡建目录的初始化逻辑，不挂载文件系统、不格式化、不写卡/NVS，不提供文件读写。同步探测时间计入会话续租补偿，覆盖9秒探测和计时回绕。
- **自动化检查通过**：以下四条有效分支的主机C++核心/驱动构建及回归均通过，其中本次SD核心10组、真实驱动故障注入8组；两个无线分支另外通过SD/无线指示灯双向占用、故障占用保留及独立引脚共存检查。四分支各14项SDK/脚本测试和2项SDK到生产C++线协议联调均通过。独立只读审查已检查协议、DMA、资源清理、旧板冲突和当前PCB共存，未发现遗留代码阻断项。

| 分支 | SDK完整回归 | ESP32-S3原生USB目标编译 | 实板测试 |
|---|---|---|---|
| `main` | 263项，跳过1项学员实验，其余通过 | 通过，应用1,399,088字节 | COM12读取与清理通过 |
| `codex/teaching-session-pins` | 263项，跳过1项，其余通过 | 通过，应用1,399,104字节 | 未烧录此分支 |
| `codex/distributed-control` | 399项，跳过1项，其余通过 | 通过，应用1,472,096字节 | 未烧录此分支 |
| `codex/wireless-multidevice` | 366项，跳过1项，其余通过 | 通过，应用1,439,328字节 | 未烧录此分支 |
| `codex/sdk-0.11.0` | 已同步源码增量；按用户最新要求暂不继续验证 | 暂缓 | 未烧录此分支 |

主分支网页编辑器6项通过。完整配置/课程回归20项中19项通过，1项既有失败：`tests/guide_shared/11_image.py`中的学员端口为字面值`PORT`，而共享课程测试期待`TEST-SHARED`。该文件在本次开始时已修改，本轮没有改回学员端口，故不将完整配置回归记为全通过。`tests/quick/`不作为默认固定基线。

- **主分支烧录与实板回执通过**：按用户“可以直接进行测试，无需备份”的授权，未备份旧应用；只读确认COM12为参考项目对应ESP32-S3，并解析实板分区与启动记录：当前app0位于`0x10000`，容量3MiB。本轮只写该槽的主分支应用1,399,088字节，SHA256为`46c0e2fc90a8ab29bd136b75f4a1e8314350754adf3fe3dba421e8787d3c0e1f`；写入摘要校验及独立`verify-flash`均通过。实板是参考机器人的双OTA布局，没有用教学构建的参考分区表或整板合并镜像覆盖；分区表与otadata前后读回逐字节一致，未执行bootloader/分区/NVS写入或清卡。
- **SD实板结果**：固件回执`sd_probe=true`，默认4位/20MHz，`present/initialized/read_ok/cleanup_ok=true`、`pins_claimed=false`、`error`为空；物理容量31,267,487,744字节、扇区512字节、第0扇区CRC32为483601394（十六进制`0x1cd32bf2`），单次探测约0.045秒。缓存与本轮报告一致，测试后七根SD信号owner均为空、配置修订号0→0、会话已关闭；正式入口`tests/hardware/05_sd.py --port COM12 --run`再次通过。
- **实物确认待验证**：以上是当前板端自动回执，不等同于人工观察、整卡数据完整性、文件系统可用空间或读写耐久验收；`physical_verified=False`保持原义，未做写卡/格式化/拔插实物测试。首扇区CRC32未与已知卡内容比较，不证明整卡完整。
- **记录与交付**：原始构建、串口和元数据记录在本机忽略目录`output/sd_integration/`，不纳入源码或发布资产。各分支版本及原有未提交工作保留；本轮未提交、推送或发布。入口：[portable30](../examples/portable/30_sd_probe.py)、[硬件检查](../tests/hardware/05_sd.py)、[开发指南](开发指南.md#sd-卡只读探测本次未发布扩展)、[协议](../protocols/sd-v1.md)。
<!-- sd-integration:verification:end -->

## COM4 GPIO11微型电调低油门实物测试（2026-12-02）

- 用户提供1S/3.5A、标注3～6V、无BEC的微型无刷电调照片，确认拆桨，随后确认改用独立动力电源。根据同布局焊盘标注与舵机测试仪演示，区分LD灯、S信号、−及B+，以常规航模脉宽作为有限测试方案；不凭颜色或“无BEC”断定全部协议。
- COM4教学固件0.10.0，GPIO11经现有servo通道输出50Hz。显式配置min_pulse_us=1000、max_pulse_us=2000、min_angle=0、max_angle=27，按1000µs保持5秒、1050/1100/1150µs各1.5秒、1000µs保持2秒执行，退出再保持最低1秒。max_angle27在板端限制本轮最高指令约1150µs，没有满油门校准或自动扩大范围；脉宽为固件换算目标，未用示波器测量。
- 用户实物确认“能转动，转速有变化”。本轮证明该实物组合可接受上述50Hz低油门信号；不能据此判定全量程、转速精度、带载、最大电流、失信号停机或其他协议均已验证。
- 测试结束后恢复原完整屏幕/舵机配置，保存Program及策略与测试前相同；只读复查无控制会话、GPIO11无owner、无新增舵机映射。无固件/SDK改动，不烧录，不保存电机开机流程；关闭不自动恢复之前被接管的页面程序。

候选脚本在本机忽略目录`output/esc11_low_test.py`，默认只显示计划，--run才运行；生产C++模拟板已验证最大1150µs及原配置恢复。实测回执、人工反馈和配置备份在`output/esc11_20261202_222810/`。协议回执的physical_verified仍维持驱动无实物传感器的含义，用户观察另列。

## SDK0.11.0 / 教学固件0.10.0：AI、四页、跨页变量与网络时间联动（2026-12-02）

- **范围**：按用户选择自动使用预设文字提问，沿用实际屏幕ST7735S160×128、SPI4/5/15/7/6/BLK16，以及音频42/41/21/40/39。四页为输入/思考/回答/网络时间，使用同一Program的板端elapsed变量；思考页隐藏数字，AI请求与播放期间不stop/start。
- **实现**：显式interactive启动、已定义页切换和RAM文字覆盖；原音频映射可录放但禁止运行中重配，普通start仍独占。新增板端SNTP异步DNS、时区/服务器NVS配置、只读状态与页面clock字段；只有实际NTP同步后才返回valid/source=ntp。变量、时钟局部刷新，隐藏页不画。AI请求仍由电脑发出，未宣称脱离电脑的完整AI固化。
- **自动化与审查**：19个生产核心/驱动测试程序通过，其中交互运行6组、clock核心与生产HAL状态机12组、程序模型15组。最终完整SDK242项，241通过、1个历史实验按规则跳过；配置20项和编辑器6项通过。综合例子通过生产核心模拟板联动；新增阻塞POST/USB失败回归验证停止动作、等线程退出及保留晚到job_id。独立只读审查Looks good，已修复后台worker退出泄漏与冻结计数误判；浮点测试保留原始JSON类型。未以模拟音频或时钟替代实物反馈。
- **目标构建与安装**：Arduino-ESP323.3.12、ArduinoJson7.4.3、原生USB/GPIO48。程序1,356,798字节、静态RAM51,228字节；应用BIN1,356,944字节，SHA256 `010e3fa3ac4f265c862cbdd3b48f96000aa2de5903f8dab8debbb94c8194111e`。29个生产C++/头文件与编译副本一致。COM4实读分区与构建表（含擦除padding）一致，otadata全FF，确认factory启动后仅写0x10000工作应用并通过哈希，分区表前后相同，还原区未写入。
- **网络过程**：首次沿旧脚本网络配网超时，尚未保存新Program，也未发送AI问题。核对电脑实际连接后，用户选择moran70并提供密码；重新联动成功连接并保存，板端NTP校时成功。密码/Token仅在本机忽略配置和板端所需存储中使用，未写入报告或源码。
- **实板联动结果**：两个问题各提交一次，收到5段真实AI回复，功放驱动累计播放690012字节/21.563秒PCM，每段另存WAV。四页随输入、等待、分段回答切换；同一boot、同一Program运行，elapsed从1增至50。两轮思考页隐藏期间分别4→9、28→35，返回页显示当前值。运行前后下载模型及保存策略相同，clock.source=ntp，配置saved=true。
- **人工实物确认**：用户回复“页面、秒数、时间和回答声音都正常”。此次确认覆盖本轮四页、变量显示、时钟走动和AI播报，不推广为全部屏幕型号、麦克风ASR、失真/底噪测量或唤醒验收。协议中的physical_verified=false保持原义，人工观察独立记录。
- **复位后固化验证**：通过ROM工具复位后boot_id改变，全程只读查询、未打开控制会话。板端自动重连moran70，加载保存的时区/服务器并再次取得NTP时间；Program自主显示status页、interactive=false，屏幕active/driver_ok=true，音频未配置。间隔3秒后elapsed和UTC epoch均增长，证明设置和页面已保存；运行秒数重启归零，未宣称掉电续数。真实拔USB改独立电源仍需用户另行观察。
- **保留与交付**：旧Program及策略备份至本机报告目录，当前保存新联动Program，开机显示网络时间状态页。用户tests/quick文件与本轮哈希快照相同。新包未发布、未操作原完整系统或云端工程。

证据位于忽略的`output/integrated_ai_20261202_213008/`：`summary.json`、`report.json`、`persisted_boot_report.json`、`pre_flash_verification.json`、烧录/复位日志、原Program备份及分段WAV。软件日志为`output/integrated_regression_final.log`、`output/integrated_sdk_latest.log`、`output/integrated_example_final.log`，目标构建日志`output/integrated_esp_final.log`。用法见[综合示例](../examples/portable/28_ai_pages_clock.py)、[指南](开发指南.md#ai页面计时与网络时间联动)、[时钟协议](../protocols/clock-v1.md)。

## COM4功放与麦克风实测、Windows传输修正（2026-12-02）

- **设备与接线**：教学固件0.9.1、原生USB COM4，BCLK42、WS41、麦克风DIN21/left、功放DOUT40/SD39、输出volume20。复用原完整系统的接线，测试期间保留用户已保存Program与启用/循环策略；普通控制会话接管后停止自主程序。
- **功放实物确认**：440Hz、880Hz各0.45秒测试音，用户确认“两声清晰、音量合适”。初始2秒环境录音64000字节，非全零、无削波，但实际采集7.364秒，未将样本数量当作连续收音验收。
- **根因与修正**：分段计时证实SerialTransport每次设置timeout均触发Windows串口重配，平均16.627ms，真正read1平均0.833ms；改变baud115200/460800/921600无改善。SDK复用最长50ms读取片段，仅变化时重配；整体请求deadline、分块和不自动重试语义不变。相同2秒录音实测降至2.071秒，无需修改或重刷固件。
- **人声实测**：首次文字倒计时准备不足，用户确认有录音但不能据此判断完整句子；第二次使用一声开始/两声结束提示音，8秒采集耗时8.074秒，但用户未听到回放并怀疑音量过小。第三次10秒录音320000字节、耗时10.074秒，原始峰值1659/RMS148.27、无削波。电脑另存约8.439倍增益副本，峰值14000/RMS1251.22，回放耗时10.102秒，用户确认“提示音和人声都能听清”。原始与处理后WAV均已保存，未覆盖原始数据；未单独量化失真、底噪或逐字完整性。
- **启停与资源**：三次短录音均取得8000字节，录完recording/playing=false；release后映射保留但总线关闭，重新begin能继续采集，unconfigure与关闭后映射/总线均释放、driver_ok=true、无cleanup_required。测试前后download的完整Program及enabled/loop完全一致；关闭不会自动恢复自主运行，下次复位按原启用策略运行。
- **自动化与独立审查**：新增串口分片/超时回归4项通过；完整SDK及生产C++模拟板联调共231项，230通过、1项历史实验按原规则跳过。独立只读审查通过。提示音示例用生产模拟板执行，原始/回放WAV另做校验；本次仅电脑端改动，不产生新固件构建。实物听感确认另记，不改写协议中的physical_verified=false。
- **交付与范围**：[回放示例](../examples/portable/04_audio_echo.py)包含准备倒计时、提示音和可调整的电脑回放增益；更新指南、API手册及音频协议说明。录音与串口报告仅保留在忽略的 `output/audio_check_20261202_205704/`，不发布。尚未测试第二/第三麦克风、唤醒、云端人声识别、降噪或全双工。

## SDK0.10.1 / 教学固件0.9.1 本地还原与COM4安装（2026-12-02）

- **用户授权与设备**：用户确认当前为完整2.1.6系统，明确“不需要备份，直接写入”。实读设备为COM4、ESP32-S3、16MB Flash、MAC `28:84:85:43:cb:54`，与此前COM5教学板分开处理。未备份这块板的2.X固件或私人数据。
- **实现**：`restore_defaults(keep_wifi=False, boot_original=False)`默认清教学NVS用户数据及Wi-Fi，重启当前固件；可保留Wi-Fi或选择预装原教学0.8.0。独立pending任务保证清理顺序、掉电重试；恢复失败冻结旧RAM写入，租约/关闭不恢复旧默认页。固定还原镜像按完整文件SHA256核验，不通过网络升级。
- **先红后绿与审查**：恢复SDK缺API及并发close重复关闭取得红信号，SDK专项10项通过；恢复核心首次11组中3组失败，确认并修复pending默认页复活，另两条测试修正为租约到期后重新开会话；最终11组通过。存储故障/断点8组、镜像选择6组通过，移除地址守卫的临时副本被测试正确检出。独立只读审查发现并修复启动恢复暂态故障无法显式重试、启动选择未确认错误提示两项问题，软件无剩余阻塞。
- **回归**：17个主机核心与驱动测试程序通过；SDK227项、226通过/1个历史实验按规则跳过；配置20项通过。恢复文档82段Python代码与146个本地链接检查通过。镜像SHA测试stub仅校验驱动数据流，真实摘要另以本地文件及板端执行验证。
- **最终目标构建**：原生USB/GPIO48，Arduino-ESP323.3.12、ArduinoJson7.4.3。程序1,302,682字节、静态RAM49,484字节；应用BIN1,302,832字节，SHA256 `38d35b6af519e12827855ce25902bc8fbd4be3104722bc5c4e86d545e2419627`。26个生产C++/头文件与最终编译副本一致（排除Arduino加入的#line），build/restore-native-usb清单与产物校验通过。
- **实际烧录**：按授权擦除COM4旧Flash，再写匹配bootloader@0x0、教学分区@0x8000、工作0.9.1@0x10000及原教学0.8.0@0x610000。esptool各段哈希验证通过。原2.X布局转换为教学布局；以后函数清数据不再写分区。首次查询0.9.1，程序/页面/Wi-Fi为空、无storage_fault。
- **实际清理验证**：仅保存一个关闭RGB的临时Program，不启用开机运行；调用默认restore_defaults，收到完整回执、SDK本地关闭，设备boot_id变化，重连0.9.1后临时程序已删除，页面/Wi-Fi为空，无存储错误。
- **实际还原镜像验证**：调用`restore_defaults(boot_original=True)`成功，经板端完整SHA核验和启动选择后，实读版本0.8.0且用户数据为空。随后仅擦教学otadata的0x910000/0x2000字节，成功返回factory工作0.9.1。最终COM4保持最新0.9.1，restore_defaults/recovery_boot能力为true，Program/页面/Wi-Fi均未保存，舵机映射0。
- **范围与限制**：本轮实板证明USB安装、清理/重启和跨槽启动；没有声称屏幕光学、功放听感、舵机机构、真实断电故障注入或有真实Wi-Fi凭据的保留模式已验收。旧0.8.0不支持新函数，返回工作版本使用本地USB启动选择。未发布外部附件。

日志和回读：`output/com4_teaching_install.log`、`output/com4_restore_defaults_verified.json`、`output/com4_original_recovery_boot_verified.json`、`output/com4_return_factory.log`、`output/com4_final_teaching_verified.json`；软件日志`output/restore_native_final.log`、`output/restore_sdk_final.log`、`output/restore_configuration_final.log`。历史COM5备用槽尝试在读回阶段中断，不作为COM4成功证据；当前COM4为重新识别、按用户不备份指令执行的完整安装。

## SDK 0.10.0 与固件 0.9.0 固化页面及后台变量（2026-12-02，本地）

- **已实现**：`Program` schema 2，自定义函数定义页、显式预置三页、替换/追加页面、主流程切页、8个有符号整数变量的定时/手动更新及变量条件。隐藏页不绘制，变量继续推进；当前页仅重画变化数值区域；同页重复show不整页重绘。保存后支持开机无电脑会话运行，旧schema 1、录制和末尾counter保持兼容。
- **失败基线**：先扩展生产程序模型测试，旧模型6组通过，新schema2相关4组按预期拒绝而失败；实现后程序模型10组全部通过。新增真实core.tick运行时测试验证行为，不以模拟SDK响应代替板端执行器。
- **最终C++检查通过**：14个主机生产核心/驱动测试程序全部通过；其中新页面运行时14组、程序模型10组、旧counter模型5组与运行时6组。覆盖无控制会话启动、三页共享变量、隐藏页零绘制、长wait、多周期补算、先推进变量再判断、正负int64溢出、毫秒回绕、显示失败、清理失败、接管/租约、保存失败及存储损坏。运行值不写NVS。
- **最终SDK检查通过**：217项运行，216通过，1项历史自由实验按原开关跳过。新增页面API/模型13项、SDK与生产C++跨进程联调5项，共18项。包括接近3072字节且含中文的完整模型经真实USB帧层模拟保存/下载、int64和页面状态往返；不连接实际串口。
- **配套检查通过**：课程/接线配置15项、页面编辑器HTTP 6项。12份相关文档的78段Python代码块及141个本地文件链接通过语法/存在性检查；所有portable示例语法通过。25/26默认执行仅打印有效模型，无设备连接；模型分别1331/1597字节，真实SDK与生产核心的save/download/start/stop通过。
- **目标编译通过**：ESP32-S3，Arduino-ESP32 3.3.12，ArduinoJson 7.4.3，原生USB/GPIO48。程序占用1,296,802字节，静态RAM49,484字节；应用BIN为1,296,944字节，SHA256 `452f553b03ba523ea8a0fd2733e9b8e8ec0297fd5c18ea6791dea9a5aaf2610c`。产物与清单位于本机 `build/page-program-native-usb/`。21个C++/头文件与Arduino编译副本逐行一致，比较时去除编译器加入的首行`#line`。
- **恢复与保护**：沿用原16 MiB教学布局，分区CSV及编译后分区BIN均与保留的0.8.0副本一致。原始应用及清单保留在本机 `backups/teaching_0.8.0_before_page_program/`，应用SHA256仍为 `d46f1b3afba83ba333bce3f9d719dc2a86434a4797cb2928d45e59ed59355661`。这份应用副本不是设备NVS或整板备份。32个`tests/quick/`文件与本轮开始时SHA256快照完全一致；未覆盖用户实验或其他工程。
- **独立只读审查通过**：原版功能审查代理复核SDK/模型/执行器合同、生命周期、溢出、资源归属、长度限制及恢复路径，软件范围Looks good，无P1/P2阻塞项。已按建议澄清示例默认model，只有ACTION=save才备份和替换Program。实际WQY字体中数字、负号、`#`的最大advance为7像素，符合字段预算。
- **实板与发布边界**：本轮未连接、烧录或恢复实际开发板，未发布。实体屏幕的切页、局部擦除、负号/多位数、独立供电冷启动和USB恢复待实物确认。页面函数在电脑构建时执行；固化模型不支持任意Python、通用表达式、浮点/字符串变量、音频或AI独立运行，不能把本次页面固化写成全套AI固化。

最终日志：`output/program_pages_cpp_final.log`、`output/program_pages_sdk_final.log`；差异格式检查为本轮文件范围通过。用法见 [开发指南](开发指南.md#program-pages)、[schema 2协议](../protocols/program-pages-v2.md)、[25自定义三页](../examples/portable/25_program_pages.py)、[26默认页替换与追加](../examples/portable/26_default_pages.py)、[本地固件恢复](教学固件本地恢复.md)。

## SDK 0.9.1：AI 任务控制与录音交互（2026-12-02，本地）

- **已实现**：`VoiceClient` 与 `robot.ai` 的 `submit_text/submit_audio/get_job/wait_job`，已知任务号的错误属性、分段续取、文字/音频回调及本地等待取消；录音取消、仅麦克风交互和 `talk(stream=True)`。保留已有接口、默认行为和别名，沿用原 `/voice-api/v1` 端点与 USB 音频协议。
- **自动化检查通过**：最终 SDK 运行 199 项，198 项通过、1 项历史自由实验按原规则跳过；其中 AI 专项 50 项全部通过，新增 33 项。覆盖一次提交后恢复、超时编号保留、游标与总段数、回调预算、取消后停止请求/下载、429 正文/EOF/异常读取取消，以及采集线程清理、并发结束拒绝和仅输入配置。
- `scripts/test.ps1` 完整执行通过：13 个主机 C++ 核心与驱动程序、课程/共享配置 15 项、页面编辑器 6 项均通过。该次 SDK 为新增最后 4 项边界回归前的 195 项；新增回归和最终实现再单独运行完整 SDK，以上 199 项是最终结果。
- **原网关隔离联调通过**：使用原 `cloud_server` FastAPI 应用、真实回环 HTTP、临时数据库和模拟 ASR/LLM/TTS。文字与 PCM 任务按序读取三段回复，取消首段后凭原编号/游标继续，无重复文字或 POST；额度失败保留任务号并隐藏提供方原始错误。未读取真实设备凭据或连接线上 AI 提供方。
- 两份新增 portable 示例实际执行通过：`23_ai_jobs.py` 用原网关查询和等待；`24_ai_record_control.py` 以生产 C++ 核心模拟板采集，取消的第一轮零上传，第二轮一次上传且不播放。退出后采集/串口模拟会话及子进程均释放，没有打开真实串口。网关联调所缺的 `pypinyin 0.55.0` 仅安装到被忽略的 `output/ai_gateway_deps/`，没有改动共享 Python 环境或兄弟仓库。
- 独立只读审查已完成；提出的已知任务号丢失、429 读取忽略取消及 EOF/异常返回取消边界均已修复并增加回归。10 份相关文档的本地文件链接、74 段 Python 代码块及所有 portable 示例语法检查通过；`git diff --check` 通过。历史 `tests/quick/` 文件与本轮开始时的 SHA256 快照完全一致。
- **目标编译**：本轮只修改电脑 SDK，未改变固件运行逻辑，不产生新固件构建；继续使用现有 0.8.0 教学固件。
- **实板回执 / 实物确认**：本轮没有实板测试，真实麦克风收音、人声识别和功放出声仍待接线确认。模拟 PCM、播放命令及自动化检查不构成实物验收，`physical_verified=False` 的含义不变。本地 0.9.1 尚未发布。

本轮证据：`output/ai_interfaces_full_tests.log`、`output/ai_interfaces_final_sdk.log`、`output/ai_jobs_real_gateway_20261202.log`。用法见 [开发指南](开发指南.md#接入原-ai-服务器)、[任务示例](../examples/portable/23_ai_jobs.py) 与 [录音示例](../examples/portable/24_ai_record_control.py)。

## SDK 0.9.1：命名整理与开发指南

- 新旧名称的签名、实现和底层操作保持一致。SDK 回归 166 项，课程和共享配置回归 15 项通过。页面编辑器的 6 项回归连续两次复跑通过，首次运行时单个拒绝请求测试遇到本机 Windows 回环连接中止。
- 核对新版指南的 API 条目、44 个 Python 代码块及 Markdown 链接。使用 C++ 模拟板验证连接、PWM、RGB、舵机、屏幕、页面、固化和音频示例。Wi-Fi 使用模拟响应，AI 和网络音频使用本机模拟服务。Turtle 示例完成语法检查，窗口行为另有 SDK 单测。
- 在空白 Windows Python 3.11 环境安装本地 0.9.1 wheel，验证导入和依赖。模拟板确认 RGB48 配置的 24 个 PWM 候选、默认 4 路、启用 GPIO 背光后可同时使用 3 路通用 PWM 与 4 路舵机通道。硬件行为沿用现有 0.8.0 固件，本轮使用模拟板验证。

## SDK 0.9.0：测试脚本跨目录运行

- 使用从 GitHub 安装的 SDK 0.9.0 运行回归。SDK 164 项、共享配置与课程 15 项、页面编辑器 6 项通过，其中旧简易测试也显式启用。13 个 C++ 核心与驱动测试程序通过。
- 将 40 个脚本复制到工程目录外，使用独立安装的 SDK 和 C++ 模拟板验证设备查询、GPIO、RGB、屏幕、Turtle 发送、页面、音频、配网流程和固化操作。另验证单独复制的 `tests/ai/ai_test.py` 可读取旁边的模拟配置，松开后提交一次并播放两段回复。配网和按键分别使用模拟响应，未改写实板。
- 代码内配置示例使用 `from ai_robot import Robot`。统一配置版仍需工程的接线配置，恢复计数流程需提供自己的备份。真机外设效果沿用下方各项实测记录。

## SDK 0.9.0：原 AI 语音网关联调

- 电脑端复用原 `cloud_server` 的 `/voice-api/v1`。用原 FastAPI 应用、真实本机 HTTP、临时数据库和 mock ASR/LLM/TTS 验证中文提问、Token 拒绝、PCM 上传和 16 kHz 回复。
- SDK 回归 149 项（1 项旧实验预期跳过），配置 15 项、编辑器 HTTP 6 项通过；独立只读审查通过。板端录音和播放在本轮以 SDK 接口组合验证，实际麦克风和功放未测试。
- AI 功能使用现有教学固件。SDK 0.9.0 wheel 通过 GitHub Release 分发。
- 用同一文字示例实测线上 HTTPS 网关：「你好」显示提交、接收、生成和完成，约 3.8 秒后收到回复；未连接开发板。
- 线上故事任务在 `generating` 时已可查询到 10 段，但最终 `answer_text` 尚为空，约 52 秒才完整返回。客户端改为在文字示例读取已就绪的分段；本机 HTTP 测试验证分段能在任务完成前显示，且只提交一次。
- 合并测试入口前，文字测试读取本机配置，线上 HTTPS 对「你好」约 3.1 秒返回完整回答。配置已验证被 Git 忽略。独立审查及本机测试验证凭据失效、额度、限流、连接故障、TLS 和超时提示。
- `tests/ai/ai_test.py` 使用 C++ 模拟板、原网关和模拟语音服务联调。正常松开提交并播放一次，达到录音上限仍等松开才提交，短按没有提交。验证了录音分块之间可查询通用 GPIO，以及退出后串口会话关闭。真实按钮、麦克风和功放待接板验证。
- 改为 `record_start()` / `record_end()` 后重新联调。按住时零请求，正常松开和达到录音上限后松开各发一次，原网关三段回复在模拟板分别播放。短按零请求。语音单测验证首段在任务完成前交给播放器、错误分段不会播放、终止录音不会提交。SDK 回归运行 164 项（1 项历史实验跳过），独立只读审查通过。双击入口能加载本机设置，当前未发现 USB 串口候选。
- COM5 实板（教学固件 0.8.0）验证 `ai_test.py`。电脑模拟按钮，使用原网关的本机模拟服务。按住期间未发送请求，松开后提交一次，板端回读采集 8448 字节 PCM，三段音频的 I2S 播放命令均成功完成，共 63358 字节。未验证实际人声或扬声器出声。退出后串口和音频已释放，复位后原固化程序从初值开始运行，后续读回计数从 7 增至 9，配置修订号保持 38。

实测板运行 0.8.0 固件与 16 MiB 自定义分区。固件发布附件见 [v0.8.3 教学预发布](https://github.com/moran-007/Class_ESP_AI/releases/tag/v0.8.3)。以下按功能及时间保留验证记录。

## SDK 0.8.3：配网阶段提示

- 模拟串口验证阶段提示、成功 IP、超时保留旧配置、密码不输出及 `progress=False`；SDK 回归 145 项，1 项历史实验跳过。独立只读审查通过。
- COM5 用只读会话查询到上次配网 `connect_timeout`，当时查询的空列表不代表没有保存过网络；后来设备已自动连回保存的网络。本轮没有重发配网或改写板端凭据。

## Windows 项目环境统一

- 从空的项目根目录 `.venv` 运行统一安装入口，安装 SDK 0.8.2（读取本项目源码）、pyserial 3.5、Pillow 13.0.0；Python 3.14.0、Tk 8.6 通过检查。再次运行识别并复用同一环境，不重复安装。项目内只剩根目录一份 `pyvenv.cfg`。
- 用该环境运行 `scripts/test.ps1`：C++ 核心及驱动通过，SDK 143 项有 1 项历史实验跳过，配置 15 项及编辑器 6 项通过。从项目外启动 Wi-Fi 两个入口的 `--help` 成功。检查了 Tcl/Tk 窗口和本地课堂脚本语法，未打开串口或动开发板设置。

## SDK 0.8.2：Wi-Fi 查询与清除

- 复用固件原有 USB 操作。配网、查询、清除可在同一 `Robot` 连接中使用；只查时支持只读连接。新增 SDK 行为由模拟串口验证，完整 SDK 回归 143 项，1 项历史实验跳过。独立只读审查通过。
- 本轮 COM5 打开时返回拒绝访问，未重做实机查询，也未清除现有凭据。旧版固件的实机配网结果见下文。

## USB Wi-Fi 屏幕测试：实机连网与自动重连

- 在 COM5 实机配网，中文 SSID 正常，获得 IPv4 并保存配置。使用板上已有 ST7735S 160×128 接线运行 30 秒，屏幕初始化及名称、IPv4、北京时间绘制指令均执行完成；未做实物目视确认。测试脚本现位于 [tests/wifi/wifi_screen.py](../tests/wifi/wifi_screen.py)。
- 测试退出后用 ROM 工具复位，确认没有 USB 控制会话时按已保存配置自动连上 Wi-Fi；原接线、页面 CRC 和计数程序均保留，计数程序恢复运行。没有再次烧录或修改分区。
- 时间由电脑按 UTC+8 提供；此测试未验证板端 NTP 或脱离 USB 刷新。

## 单文件配网与 COM5 分区迁移

- COM5 串口、芯片型号、MAC 和 16 MiB 实际容量核对后，读回完整 Flash，备份存于本机 `backups/wifi_ota_com5_20261119/`。核对旧镜像、分区表校验和、空闲区域及 OTA 元数据后，写入应用、16 MiB 引导程序和自定义分区表，未整片擦除。
- 三处写入均通过 esptool 校验；首次启动前再次读回，引导程序和分区表与构建一致，NVS/PHY 区字节与迁移前完全相同，OTA 元数据仍为空。复位后设备报告 0.8.0 和 `wifi_provisioning`；接线版本仍为 38，页面 CRC 仍为 `c70fa309`，无 USB 控制会话时计数从 15 增至 17。
- `build/ota-ready-native-usb/ai_maker_s3.ino.bin` 为 1,283,712 字节；SHA256 `d46f1b3afba83ba333bce3f9d719dc2a86434a4797cb2928d45e59ed59355661`。SDK 0.8.1 wheel SHA256 `3318dcae6e12797aca3241217716a41669cab3c5a0d52b717d4461315224deeb`。
- SDK 回归 142 项（1 项历史实验预期跳过）、配置 15 项、编辑器 HTTP 6 项。独立只读审查复核分区、构建产物、Tk 串口设置和配网 SDK。COM5 当前报告尚未配网；实际路由器及 DHCP 需输入本地 Wi-Fi 信息后验证。OTA 只预留两个槽，尚未实现联网传输。

## V0.8 USB Wi-Fi 配网：迁移前的构建与软件验证

- 旧核心调用 `wifi.status` 返回 `UNSUPPORTED_OPERATION`。新核心模拟验证中文 UTF-8、控制会话限制、拿到 IPv4 才保存、失败保留旧配置、重启重连、不泄露密码，以及清除后停止重连。
- `scripts/test.ps1` 通过：SDK 141 项（1 项历史实验预期跳过）、配置 15 项、编辑器 HTTP 6 项，以及 C++ 核心和驱动检查。独立只读审查复核固件、SDK 和网页路径，按反馈修正只读接管、输入检查及异常状态。
- Playwright 用模拟设备提交中文名称，确认网页从正在配网更新为已保存并显示测试 IP，提交后密码框清空。390 像素宽显示见本机 `output/wifi_v080_browser.png`。模拟 IP 不代表接入真实路由器。
- 0.8 应用 `build/wifi-native-usb/ai_maker_s3.ino.bin` 为 1,283,712 字节，SHA256 `3287f296cc8db783118cc3d6723274bafa1551d351834b5b86bfbec07d1d6e2d`。目标构建通过；原板已确认应用区只有 1,048,576 字节，本轮未刷写或修改分区。实际 Wi-Fi 连接、DHCP、掉线恢复和独立供电仍未验收。
- SDK 安装包 `sdk/python/dist/ai_maker_robot-0.8.0-py3-none-any.whl` 为 54,109 字节，SHA256 `7f53d5657ba4db7f37666fa2e415d150751fc9408b4f2bc608359fe7e74553fd`。全新虚拟环境安装后用 `python -I` 运行 3 项配网 SDK 测试通过；终端模拟也输出了成功、中文名称和测试 IP，未输出密码。

## V0.7数字累加：固化后每秒加一实测通过

- 用户要求持续数字累加；按板端定时控件实现，默认start0、step1、interval1秒，计数存在RAM，重启回start，不每秒写Flash。display.counter是根末尾唯一终端步骤，loop=False，不是全局变量/命名页面引擎。
- 有效Red：旧0.6固件缺standalone_counter；新模型和SDK有效counter用例先因无接口而失败。新增模型5组、执行器6组通过，覆盖严格类型/终端/矩形、每秒进度、延迟追赶、uint32毫秒回绕、int64溢出停止、驱动失败、接管/close/lease/disable/clear和无NVS运行写入。
- 完整软件回归：SDK138项，137通过、1项旧学员自由实验预期跳过；配置15项、编辑器5项通过。新增2项真实SDK/生产C++核心联调含进程重启后的无owner计数、保存内容不随数值更新、接管重置、end后添加counter。
- ESP32-S3原生USB/RGB48构建通过，应用721984字节，SHA256 `7414df74fa1486c838807d369d433a656e53475975da146117d00d09280b6bd4`，小于原板1MiB应用区。
- 发现板上已有用户启用的13步A/B流程。先在`backups/counter_v070_20261115/`保存原程序及enabled/loop、原config/页面模型、真实64KiB前缀和完整1MiB旧应用；0.6应用字节和原分区表核对正确后，仅写0x10000新应用并哈希验证通过。
- 升级后0.7能力通过，原config和完整页面模型/原保存程序完整相等，舵机未激活、音频未启动。再运行portable16保存counter并ROM复位，之后无控制会话运行。
- 只读采样15次，约14.235秒从52增加到66，每条约1.017秒、数值逐次+1；超过6秒会话租约仍running/active且无错误，随后串口关闭。用户回复“每秒正常加一，显示正常”，实屏确认通过。
- 当前按用户“一直增加”要求保留计数运行，没有自动清除。清除入口tests/counter/clear_counter.py；恢复本次测试前旧A/B流程的入口restore_previous.py。两脚本已对native核心实际执行，恢复blob与原程序/loop/enabled相同；此检查没有打断真板计数。
- 独立只读counter_review确认无未解决P0/P1/P2；原用户quick文件哈希保持，不改写学员实验。实际拔USB改独立电源的冷启动未声称由软件代做，当前证明是复位后无SDK会话运行及用户观察。
- SDK wheel52967字节，SHA256 `05c3bff4958be01d1dab56d81422901796eed59025cec84db771c1d5f3ac47b9`；9模块与源码核对，版本0.7.0。本轮不提交/推送/发布，不覆盖旧GitHub附件。
- 工程editable及SDK独立环境已更新0.7.0；全新venv安装最终wheel和drawing依赖，从工程目录外以Python -I运行全部138项SDK检查通过，1项预期跳过。11份文档50段Python和全部本地链接检查通过。

证据：`output/counter_v070_hardware.json`、`counter_v070_full_tests.log`、`counter_v070_sdk_final.log`；私有备份/刷写日志均被忽略。用法见 [数字累加指南](数字累加计数器_V0.7.md) 和 [清除/恢复入口](../tests/counter/README.md)。

## SDK0.6.1：begin/end录制验证

- 新增begin/end/cancel、save省略Program的同步预览录制，保留显式Program写法；固件和协议模型不变。屏幕/舵机set及start在begin前，GPIO/PWM模式设置在块内；不是屏幕像素或设备完整运行状态截图。
- 行为Red：新增测试先因缺begin/end失败。实现后14项录制测试通过，覆盖预检、成功提交、原config快照、深拷贝、非法/不支持操作、DeviceError/超时、wait真实等待及并发、取消令牌、stop/close、中文大小/64节点上限。
- 新增2项与同一生产C++核心联调通过；完整portable15真实预览等待两次3秒，录制13步骤并保存，隐式快照与显式Program一致；原配置和清除路径验证通过。
- 最终SDK129项运行：128通过、1项旧学员实验预期跳过；配置15项、编辑器5项通过。新的全量结果记录在output/recording_v061_full_sdk.log等日志。
- 回归基线修正：用户已自由修改quick/screen_text.py，其内容不再符合旧测试硬编码的config.apply预期。保留用户文件，改用发布的portable11标准文本示例，保留原初始化顺序和close断言；其他屏幕核心验证未减弱。
- wheel51748字节，SHA256 `2325237417a2c58e6aaae731cd27f73b8bfc4dbc6f0eff1ca73b2c5ddbdb0f6b`，9个模块与最终源码逐字节相同。工程editable与SDK独立环境均升级0.6.1。
- 全新venv安装最终wheel及drawing，从工程目录外以Python -I运行完整129项SDK检查通过（1项预期跳过）。安装验证日志output/recording_v061_installed_sdk.log。
- 独立只读审查recording_review确认无未解决P0/P1/P2；45个固件/用户quick文件hash与保护快照一致。8份相关文档48段Python语法与本地链接检查通过。
- 本轮未打开真实串口、未改固件、未改写板上已清除的程序、未发布GitHub新版本。0.6.1同步预览本轮验证为生产核心模拟硬件；之前0.6.0屏幕实物固化/清除结果单列如下，不重复声称为新录制层的实屏测试。

主示例：[portable15](../examples/portable/15_screen_record.py)，操作说明：[绘图录制与固化](绘图录制与固化_V0.6.1.md)。命名页面/动态数字使用已有pages模板的在线show/text；不因录制新增离线变量或自动page ID。

## V0.6屏幕真机测试：固化、清除与原页面恢复通过

- 识别同一原生USB COM5，升级前为0.5.0、无控制会话；屏幕ST7735S128×160、rotation1、GPIO4/5/15/7/6/16；原默认页home启用，CRC c70fa309，原舵机映射保留且未激活。
- 在`backups/screen_program_v060_20261114/`保存配置/完整页面模型、真实64KiB前缀及完整1MiB应用区；实际旧应用与已知0.5.0产物一致，原分区表与先前备份一致。没有公开这些私有备份。
- 只写0x10000应用717376字节，esptool哈希验证通过；0.6.0握手、原config完整相等、原页面模型/CRC相等；没有移动舵机或启用音频。
- 运行`tests/standalone/screen_save.py`保存A/B屏幕循环并关闭会话，再通过ROM复位。新boot_id变化；无SDK控制会话，program.saved/enabled/running=true，display.active=true，error为空。
- 只读查询间隔13秒后仍运行，超过6秒会话租约；随后关闭串口，留下A/B画面供用户观察。该结果是板端状态，不是屏幕光学确认，也不是替用户断USB改电源的证明。
- 用户确认A/B正常交替，中文和青色/黄色横条均正常，屏幕固化光学观察通过。
- 之后电脑会话接管停止固化，原config和完整页面模型再次核对相同；运行screen_clear实际清除并ROM复位。新boot_id变化，无会话时program.saved/enabled/running/boot_pending/cleanup_required全部false，error为空；page home独立显示、CRC仍c70fa309，原config完整相同，舵机未激活。
- 当前板已清除测试流程，保留0.6固件；不会再按保存策略启动A/B。用户再次确认“已恢复原页面，不再出现A/B”，原默认页恢复实屏观察通过。本轮屏幕固化、清除、软件复位后保持清除和恢复原页面的测试通过；实际拔USB、改独立电源的断电测试仍未声称完成。
- 两个短测试文件语法检查通过；screen_save模型检查通过，screen_clear已对生产native核心验证会话关闭与清除逻辑，后者不代替实际板测试。

记录：`output/screen_program_v060_hardware.json`；备份/刷写/复位日志在上述私有目录。操作说明见 [屏幕固化、清除与恢复](屏幕固化测试与清除恢复_V0.6.md)。

## V0.6本地验证：固化流程与MicroPython路线说明

| 检查 | 结果与边界 |
|---|---|
| 行为Red | 旧0.5核心device.info不含standalone_program，新增能力断言失败；SDK缺Program接口，模型有效用例在stub上失败 |
| 生产核心回归 | 基础29、屏幕11、页面模型10、页面运行12、音频12组及RGB/屏幕故障检查通过，音频HAL8组通过 |
| 固化模型与执行 | 模型6组、执行11组通过：3072B/64节点/4层条件、严格类型/范围/白名单、RGB/数字/ADC/PWM/舵机/屏幕、非阻塞等待、循环预算及uint32时间回绕 |
| 重启/接管 | 同一C++核心无owner的模拟启动执行；保存不立即运行，session.open停止接管，close/租约不自动恢复，maintenance阻止开机动作 |
| 保留配置 | 独立程序映射临时切换，正常停止恢复原在线屏幕/舵机与休眠音频映射；没有把程序映射写入原live配置 |
| 故障Red与修复 | 新回归先重现：cleanup失败保存临时映射、尾随坏数据仍启动、失败close/expiry泄漏音频快照；修复后11组全通过 |
| 中文请求边界 | 接近3072B中文模型曾因ensure_ascii转义超4096；仅program.save改UTF8编码，实际线长仍校验；真实SDK+C++保存/下载通过 |
| Python回归 | 完整113项，112通过、1项旧学员自由实验预期跳过；新增3项真实核心联调含文件持久化进程重启、无session执行/接管、控制及中文大小边界 |
| 课程/编辑器 | 配置15项、编辑器5项最终完整运行通过；曾有一次旧413超大请求测试发生Windows10053连接中止，同码单独重跑5项及最终全量均通过，未因此改动编辑器 |
| ESP32构建 | Arduino-ESP32 3.3.12、原生USB/RGB48编译通过；应用717376字节，小于已核对原板factory1MiB；没有写设备或参考分区 |
| SDK安装包 | wheel49415字节；9个模块与最终源码一致；本机项目editable和SDK独立环境更新0.6.0 |
| 新环境可移植性 | 新venv安装最终wheel及drawing依赖，从工程目录外以Python -I运行全部113项SDK检查，1项预期跳过；12/13/14示例分别复制到临时目录，用安装包与真实native核心运行、关闭和保存策略验证通过，不依赖_board或源码src导入 |
| 独立审查 | standalone_review只读追踪运行/故障/配置/lease/编码与实际产物；提出问题均有回归修复，最终无未解决P0/P1/P2 |
| 文档与示例 | 固定开发指南、V0.6全API、Program协议、MicroPython比较、README/CHANGELOG及12/13/14示例同步；7份主要文档41段Python语法/本地链接和14个portable脚本语法通过 |
| 实物边界 | 本轮未打开串口、未刷板、未驱动实物；真板断电自启、NVS掉电恢复、外部按钮/电气/机械效果待验收。模拟文件持久化不是NVS实物断电测试 |

最终应用：`build/standalone-native-usb/ai_maker_s3.ino.bin`，SHA256 `44785b9ff225b256a48258ebaac48626519b616e9b09959dc70983b7fd22e95b`。

最终wheel：`sdk/python/dist/ai_maker_robot-0.6.0-py3-none-any.whl`，SHA256 `a9abf9a0a1b64f49d2e6525aeccefe979b707cb09051825ab3b2b92db0f32db5`。

运行命令：`scripts/test.ps1 -Python .venv/Scripts/python.exe -Compiler D:/msys64/ucrt64/bin/g++.exe`；日志`output/standalone_v060_full_tests.log`。目标构建`firmware/build.ps1 -Transport native-usb -BuiltinRgbPin 48 -BuildDirectory build/standalone-native-usb`。

检查点：实现、Red、回归/目标构建及独立审查通过；0.6未提交/推送/发布，没有覆盖0.5附件。实际板需先升级匹配0.6应用才能运行固化示例。用户的MicroPython比较问题已在独立说明中结合官方文档回答。

## V0.5当前验证：IO分类、I²S音频、统一格式与跨电脑SDK

| 检查 | 结果与边界 |
|---|---|
| 初始失败证据 | 旧固件audio_in/out=false、SDK无AudioClip；新增公开接口检查先失败后实现通过 |
| 生产C++核心 | 基础29组、屏幕11组、页面模型10组、页面运行12组、音频12组通过；原RGB/屏幕驱动故障测试通过 |
| I²S真实HAL | 8组严格C++17故障/PCM转换测试通过；还用真实ESP32-S3交叉编译参数编译HAL单元成功 |
| 录放生命周期 | 配置与运行分开；半双工；768字节有界块、偏移/长度/base64校验、局部失败不假装完成、不自动重播；关闭/超时释放；运行时IO不写NVS |
| 引脚能力与回执上限 | 新digital/analog/pwm标识；真DAC=false。发现直接扩展全表8347字节超4096，改为兼容旧全表+新SDK每页12项；最坏旧表仍小于4096 |
| 已纠正的审查问题 | 失败的I²S释放不能被stop错误清除故障；跨源重定向中Proxy-Authorization按实际大小写规范清除；补齐GPIO即时set在start后调用的说明 |
| PythonSDK | 完整100项运行：99通过，1项旧学员自由修改课程按开关跳过；含实际C++核心收音/回放、PCM精确字节和pin分页 |
| HTTP本地/云端格式 | 本地HTTP实际服务6项通过；PCM/WAV/显式URL都得到同一16kHz/mono/PCM16LE AudioClip；只接音频入口，无AI服务调用 |
| 原课程与网页编辑器 | 配置/课程15项、编辑器HTTP5项通过；旧gpio/adc/pwm、页面、RGB、舵机、屏幕及旧Turtle辅助保留 |
| 可移植性 | 全新venv安装wheel并从工程目录外以Python -I导入site-packages；AudioClip/WAV往返、包内Turtle、100项SDK验证通过；再将01_info.py单独复制到临时目录，以安装包查询真实COM5成功，无_board/E盘源码定位依赖 |
| 依赖与安装 | 包本体纯Python；核心只需pyserial。图片/Turtle可选Pillow，窗口需Tcl/Tk；未声称一套Pillow二进制能适配所有电脑 |
| ESP32最终构建 | 原生USB/RGB48；Arduino-ESP32 3.3.12固定；应用688832字节，小于实际factory1MiB，未写参考分区/merged |
| 升级备份 | 先verify-flash确认真实旧V0.4应用匹配已知产物，再保存该应用副本；ROM读取当前64KiB前缀含NVS，原分区表逐字节相同；未声称全16MiB备份 |
| 实板写入 | 核对 COM5 设备身份，确认无控制会话后，仅写0x10000应用；esptool哈希验证通过 |
| 实板配置回归 | 身份0.5.0、45项新SDK分页、audio运行时映射/冲突/保留脚拒绝/清理通过；旧screen/servo配置完全一致，退出后默认页恢复、舵机未激活 |
| 实物音频边界 | 用户确认模块INMP441/MAX98357A，但IO将自行调整；本轮实板未audio.begin、未录放、未操作舵机，不声称真实收音或听感通过 |
| 文档与入口 | V0.5完整函数手册覆盖当前公开方法；5份入口文档的11段Python代码语法、全部本地链接、8个portable文件语法检查通过；菜单启动并输入0退出通过 |
| 审查 | 独立只读审查者audio_review确认运行实现无未解决P1/P2；其提出的释放故障、重定向鉴权头、配置顺序问题均已修正并回归。最终文档补充由主代理核对签名、示例与链接；实际音频接线验收单列待测 |

应用：`build/audio-native-usb/ai_maker_s3.ino.bin`，688832字节，SHA256：`f35a1233ca191dbe6260a41c025b61b947594b21e69c997a4ff4386a62c52a9a`。

SDK：`sdk/python/dist/ai_maker_robot-0.5.0-py3-none-any.whl`，42160字节，SHA256：`1b46d87ef9c4fc39e4677c22ac5296ace1e2f00a3f6419d217367c7befc4bc7e`。8个Python模块与最终源码逐字节一致；两个项目环境已更新0.5.0。最终wheel重建只补明即时GPIO与映射set顺序，运行代码未变。

备份/刷写记录：`backups/audio_v050_backup_manifest.json`、`pre_audio_verify_v040.log`、`pre_audio_read_prefix.log`、`audio_v050_flash.log`。配置证据：`output/audio_pre_upgrade_state.json`、`output/audio_v050_hardware_config_proof.json`。备份和output均已忽略，不应作为公开源码分发。

当前入口：[IO与音频测试](数字模拟IO与音频测试_V0.5.md)、[跨电脑安装](跨电脑安装与直接导入_V0.5.md)、`examples/portable/`、根目录运行音频测试.cmd。原生USB流为本轮支持路径；UART构建音频能力关闭，已有板级接口保留。

本轮检查点：实现的隔离、初始失败、回归证明及独立运行代码审查已完成；最后文档检查通过。没有提交、发布或AI服务器交付步骤。后续由用户按实际IO完成麦克风、功放及回放的实物测试；不把该项未接线验收写为通过。

## 2026-11-11：Turtle开头配置、复用已有Robot

新增项目教学辅助 `finish(screen, robot=robot)`，不修改SDK运行代码或固件。开头全部set、start，后面绘图并将已有Robot交给finish；不得同时传第二组port/IO。发送前捕获画布，首次发送幂等start，重复发送复用该Robot。关闭窗口接管并关闭整条连接及其所有外设输出，即使没有发送；失败后关闭、禁用按钮并要求修正重跑，不会另开连接。

测试先因不支持robot参数失败，新增5项通过：同一Robot两次发送、关窗前从未发送也清理、失败只关闭一次且不重连、拒绝混合配置、finish传递对象身份并退出清理。完整配置套件15项通过；SDK78项OK（1项可编辑旧课程跳过）。真实Windows Turtle画布与生产native C++核心传图两次、同一Robot、关闭通过，记录 `output/turtle/top_setup_native_gui_proof.json`。

首次COM5复测因其他进程占用而被拒绝，未关闭用户进程。用户明确回复“已关闭，可以复测”后，真实COM5路径通过：执行当前quick/turtle_demo.py，用原发送回调传图两次，Robot构造一次，协议session.open=1、session.close=1，发送期间display.active=true，最后连接关闭；无舵机动作。证据 `output/turtle/top_setup_reuse_hardware_proof.json`。仅程序回执，不替代实屏图像的光学确认。

当前默认quick/turtle_demo已改为开头配置，作者字段及绘图AST保持相同；原延迟连接版存于 `backups/turtle_demo_before_top_setup_0b8efcdd0901.py`。新增最小示例 `tests/guide/14_turtle_top_setup.py`。旧延迟连接模式继续支持。SDKwheel0.4.1保持原运行代码及文件，本次变化位于项目教学辅助和文档，两个环境无需重装SDK。

## 2026-11-11：Turtle屏幕发送冲突修复

用户的quick/turtle_demo.py在绘图前创建Robot(COM5)并display.set，结尾又finish(screen)。前者持有串口和心跳、配置后保持维护；后者发送按钮会再次尝试建立独立连接。离线执行原文件确认finish之前已存在Robot，违反单连接路径；只移动连接配置后，同一检查通过。

修正仅删除前置Robot/屏幕配置，将同一COM5和实际IO传给finish；作者信息、三色值及全部绘图语句逐字比较一致。原文件存于 `backups/turtle_demo_before_connection_fix_0589ea9ab158.py`。没有修改SDK或固件，没有驱动舵机。

实际COM5验证：`tests/guide/08_screen.py`完成，退出码0；修正后的真实标准库Turtle文件执行，并通过原Sender发送回调连续传图两次，构造Robot计数=1，display.active=true，关闭窗口后Robot.closed=true。记录 `output/turtle/connection_fix_proof.json`。这证明连接/初始化/传图闭环，不替代用户对本次Turtle屏幕图像的光学确认。

## 2026-11-11：SDK0.4.1 set别名、多设备与整屏图片限帧

新增display.set、servo.set、robot.start，旧API保留；屏幕丝印别名大小写不敏感，供电脚、重复信号、未知拼写拒绝后不发送配置。位置顺序固定SCK/MOSI/CS/DC/RST/BLK，与排针位置无关。set保存配置并保持维护，全部set之后start初始化本连接请求的屏幕，不移动舵机。

fps=1～60/None仅用于电脑端display.image帧开始上限，不写NVS、不改面板扫描率、不限制text/line/rect/bitmap。新增transfer_seconds是分块传输耗时，未声称已测真实面板FPS。

验证：完整SDK78项OK（1项旧可编辑课程跳过）；新增6项覆盖别名与位置顺序、无IO失败提示、确定性限帧、同一生产C++核心屏幕+2舵机共存且start不移动/重复start不停止PWM。配置/课程10项通过（含新12多外设、13图片测速脚本运行真实native核心）；编辑器HTTP5项通过。实际串口本轮未打开，未驱动真实舵机、未测实屏FPS。

新wheel `sdk/python/dist/ai_maker_robot-0.4.1-py3-none-any.whl`（28948字节），SHA256：`99a870a768ad8207e5798b2d4efbc3f9db80c595da5589d2e5c7508fa2e95eef`。6个Python模块与源码逐字节一致；项目editable环境与SDK独立环境已升级0.4.1。板端应用仍为原V0.4.0，未烧录。

## 2026-11-11：改为推荐代码内COM与IO配置

用户进一步明确课堂应在当前Python文件中写连接和IO调用。主示例 `tests/guide/` 已改为 `connect("COM5")` 及命名IO参数；原集中配置示例保留在 `tests/guide_shared/`，不删除配置窗口。

`classroom`兼容入口改为懒加载：显式串口和屏幕参数不读取可选JSON；原无参数入口保留原行为。Turtle的 `finish(screen, port=..., sck=..., ...)` 仅在点击发送后应用参数。未改变SDK安装包和板端固件。

验证：配置套件10项通过，覆盖不读JSON的显式COM/屏幕参数、公共模块导入、Turtle参数转交和生命周期、10个主示例与10个保留集中配置示例连接同一生产C++核心；72项SDK回归OK（1项旧可编辑课程跳过）。本轮没有连接真实串口或驱动外设。

## 2026-11-11：统一配置与全API手册

本次不修改ESP32固件或SDK安装包。新增 `config/hardware.json`、本地Tk配置窗口和11个新课程示例；串口、基础GPIO、舵机、屏幕预设集中管理。现有用户01～08、screen_text、turtle_demo文件SHA在修改前后相同，旧settings/_screen_settings原文保存在config/legacy，原有效屏幕参数与统一配置相同。

验证：配置读写/备份/无效数据拒绝/兼容入口以及10个非GUI示例在生产C++核心的集成，共5项通过；使用替代GPIO13/18/2/17/舵机21，确认没有写死原预设。SDK72项OK（1项旧可编辑课程按开关跳过）；编辑器HTTP5项通过，新增统一设置预填接口不连接USB。

真实Tk窗口在临时配置上修改COM123/LED13、保存及读回一致，屏幕重复引脚保存被拒绝，serial.Serial打开次数为0。已查看串口、屏幕页截图，字段和操作区完整可见。实际Chrome有界面运行验证统一串口AUTO、屏幕型号及4/5/15/7/6/16预填、反相false、背光60，0控制台错误；本轮未点击连接硬件。

全API说明按当前源码核对，22段Python示例通过语法检查、本地链接存在，公开方法名称无遗漏。独立只读审查发现并纠正了异常捕获示例（原始Robot异常与课堂SystemExit区别）和旧配置入口说明，最终Review Gate PASS。

证据位于 `output/configuration/`（Tk截图、浏览器截图与快照）；该目录已忽略。配置新示例的外部实际电气效果沿用此前已验收能力，本轮没有驱动真实GPIO/舵机，未将native验证当成新接线验收。

## V0.4 当前验证：页面、默认页与标准库Turtle

| 检查 | 结果与边界 |
|---|---|
| 初始失败证据 | 原V0.3生产核心不支持pages；SDK缺失接口测试先失败；模型占位解析器拒绝合法项目，完成后通过 |
| 生产核心主机验证 | 基础29组、屏幕11组、页面模型10组、页面运行时12组通过；真实显示与RGB适配桩故障测试通过 |
| Python完整测试 | 72项运行，71通过、1项可编辑旧课程整组测试按开关跳过；图片、页面、实际C++核心跨进程通信均覆盖 |
| 独立wheel验证 | 0.4 wheel全部Python模块与源码字节一致；装入SDK独立环境，从site-packages导入，72项结果相同；Pillow13/pyserial3.5 |
| 编辑器HTTP | 4项实际HTTP测试通过，检查显式连接、上传、关闭、令牌及来源；Fake硬件不作为真机证据 |
| 浏览器界面 | 实际Chrome验证属性编辑、拖拽、16×16图片导入、JSON导入导出、非法JSON提示；0控制台错误；截图在output/playwright |
| Windows Turtle画布 | 真实标准库Turtle内部Canvas HWND截图418×318；已断言已知填色像素并检查只含画布；独立审查再次用纯绿背景得到96.16%精确绿像素 |
| 窗口生命周期 | 捕获先于USB连接，显式点击后连接一次、多次发送复用会话，关闭窗口才释放；失败不自动重试 |
| ESP32目标构建 | native-usb/RGB48、Arduino-ESP32 3.3.12；应用661056字节，小于实际factory1MiB |
| 升级保护 | ROM路径读取升级前V0.3应用620736字节和64KiB前缀；应用SHA与已知V0.3一致，原分区表逐字节一致，备份清单已保存 |
| 实板刷写 | 核对 COM5 设备身份；只写0x10000应用，esptool哈希校验通过；未写参考merged或分区表 |
| 配置迁移 | 屏幕ST7735S、160×128横屏、自定义SPI/BLK和SG90 GPIO14映射保留；全程无servo.move |
| 真实NVS页面 | 含48×48图像的页面JSON超过4KiB，上传、保存、下载内容完全一致，证明实际blob路径可用；随后保存1577字节示例页 |
| 真实网页到开发板 | 本地HTTP服务→实际SDK→COM5完成连接、上传、显示、启用默认页、断开；不是FakeRobot |
| 整屏图像 | Windows实际Turtle截图经64块发送160×128；随后实际执行turtle_demo.py和发送回调，显示active、窗口关闭清理通过；不能替代屏幕逐像素光学验证 |
| 关闭与复位 | 关闭会话、ROM硬复位后在未打开控制会话条件下查询，默认页active、显示驱动ok、无storage_fault、舵机active=false，boot_id已变 |
| 用户图像确认 | 用户2026-11-11确认默认页“文字、图标和颜色均正常”；Turtle自由作品尚待用户自行运行观察 |
| 独立审查 | review_pages只读审查页面保存/恢复、位图边界与RGB565顺序、捕获及会话生命周期，无阻塞问题；review gate通过 |

当前应用：`build/native-usb/ai_maker_s3.ino.bin`（661056字节）。SHA256：`1e778344d76ad650dda2528aaab9ecda1f4c788fd1acd7dc0ec1dfce59665f04`。

SDK：`sdk/python/dist/ai_maker_robot-0.4.0-py3-none-any.whl`。SHA256：`d00e8b8cfd7223df0829659aedb675870c2f2433d7b2034ed4f57825322d004d`。

本地证据：`output/pages_hardware_proof.json`、`output/pages_reboot_status.json`、`output/turtle/demo_hardware_proof.json`、`output/turtle/demo_capture.png`；备份清单 `backups/pages_v040_backup_manifest.json`、刷写日志 `backups/pages_v040_flash.log`。这些均不应作为产品源码发布，备份可能包含旧NVS私有数据。

实现范围：本地受限页面编辑、图标与默认页、标准Turtle临时传图；尚未实现任意HTML作品宿主、视频/实时动画、音频、AI服务。默认页仅恢复屏幕，不恢复舵机动作。

## V0.3 历史验证：屏幕与自定义引脚

| 检查 | 结果与边界 |
|---|---|
| 初始失败证据 | 旧生产核心返回display=false；新增SDK屏幕接口测试先因缺少接口失败，实现后通过 |
| 生产C++核心 | 原29组通过，新增10组屏幕合同通过；包含三种尺寸、四向旋转、持久化、UTF8、资源和故障状态 |
| 真实屏幕适配驱动 | board_display.cpp配HAL桩的故障测试通过；初始化/绘图8MHz、运行时SPI映射、BLK、部分失败及完整清理；不是实际波形/光学验收 |
| Python SDK与跨进程 | 52项中51通过，1项可编辑课程整组测试按显式开关跳过；三个真实短屏幕脚本均连接同一生产C++核心执行 |
| 安装包 | wheel源码逐一核对一致，安装到SDK独立环境并确认从site-packages导入，重复52项结果一致；项目内环境已更新0.3.0 |
| ESP32目标构建 | native-usb/RGB48、Arduino-ESP323.3.12、ArduinoJson7.4.3；AdafruitGFX1.12.6、ST7735/ST7789库1.11.0、BusIO1.17.4、U8g2适配1.8.0 |
| 应用文件 | 620736字节，小于当前原factory1MiB；不是将参考合并分区写入当前板 |
| 刷写前备份 | 扩展至原始和升级前factory完整1MiB，并备份当前64KiB前缀（含NVS）；前384KiB+此前未改写的640KiB尾部重建，升级前应用SHA与已知0.2.1一致 |
| 串口备份读取异常 | 大块stub读取多次中断，不作为成功备份；随后完整384KiB由ROM路径读取成功，213.65秒，才完成备份拼接和哈希核对 |
| 当前板写入 | 已确认同一COM5，原分区一致；仅写0x10000应用，esptool哈希校验通过 |
| 真机配置测试 | ST7789240×320无BLK、带BLK与ST7735S带BLK三种配置保存/完整读回通过；实际自定义信号18/21/9/10/11、BLK16或-1，保留舵机映射 |
| 真机保护与恢复 | 屏幕配置拒绝USB保留脚19；owner与3/4路普通PWM配额吻合；恢复原配置和维护状态，没有发送display.begin或servo.move |
| USB长帧回归 | 新固件160～4096字节8组单次发送查询全部通过，保留V0.2.1修复 |
| Windows入口 | 开始测试.cmd包含11项，菜单进入/退出实测通过；运行屏幕测试.cmd已提供 |
| 独立审查 | review_screen软件范围Looks good；核对SPI引脚、析构、失败清理、PWM配额和旧配置兼容 |
| 用户屏幕图像确认 | 2026-11-09用户反馈“纯色、满屏范围和中文都正常”，本次所测屏幕的这三项通过；未在回复中明确型号，不推广为所有型号均实测通过 |

V0.3历史应用（已由V0.4替换）：升级前备份 `backups/pre_pages_v030_application.bin`。

SHA256：`4d7f132de196cc2f286e12de222c8a1d3692de57a707d19b51ca19deaee82524`。

SDK包：`sdk/python/dist/ai_maker_robot-0.3.0-py3-none-any.whl`。

SHA256：`1cddc35852ddd117315e4eda0ec9452b71de44f1e5a326d772bf2deaedeeb047`。

本地忽略的实机记录：`tests/hardware/reports/flash_v030_native_usb_COM5.log`、`COM5_screen_v030_config.json`、`usb_rx_v030_regression.json`。私有备份清单：`backups/display_v030_backup_manifest.json`，不是整片16MiB备份，不公开分发。

自动验证阶段只保存映射，没有初始化SPI屏幕。随后用户确认本次测试的纯色、满屏范围和中文正常，已获得独立人工图像反馈；驱动自身仍无光学传感器，回执继续physical_verified=false。反馈时配置文件为st7735s_128x160、SCK4/MOSI5/CS15/DC7/RST6/BLK16、ROTATION1，此为当前文件状态，用户回复未逐项确认各型号和背光调光，因此其余组合仍需分别记录。使用步骤见 [屏幕测试说明](屏幕测试与自定义引脚_V0.3.md)。

修改范围限于任务创建的ai_maker；保留用户01～08及屏幕接线配置等编辑，原AI/云端工程未改动。Implementation与独立Change Review已完成，并已有本次屏幕图像人工确认；其他屏幕组合与背光继续逐项验收，没有提交、推送或发布。

## V0.2.1 历史验证：舵机配置超时修复

根因是原生 HWCDC 接收缓冲默认256字节，而V0.2.0的8192字节设置被条件编译限制为UART。真实配置请求293字节，可能因队列满而丢字节；该报错发生在servo.move之前。修复后两个通路都在Serial.begin前设置8192字节接收缓冲，未修改舵机PWM驱动，也未加入动作重发。

- 同一COM5板在旧版的长帧单次发送失败、64字节分段成功；更新后160～4096字节的8组只读请求全部通过。
- GPIO14完整配置保存约50.92ms完成，内容读回与写入完全一致；结束后恢复原空配置和维护状态，没有发送servo.move。
- 原生USB / RGB48构建通过，应用360720字节；仅写入原应用区0x10000、哈希校验通过，分区与备份核对正确。
- V0.2.1应用SHA256：`d86c32c3ecc8289c0fba9e412b64cbc794c4d476e67afd2111b57dc54de79d1e`。
- 29组核心测试及RGB驱动故障检查通过；44项Python/联调中43通过，1项可编辑课程文件整组检查改为显式选择。
- 独立审查review_usb_rx_fix：Looks good，无未解决阻塞项。
- 用户随后运行SG90/GPIO14动作测试，明确反馈“能看到来回转动”，该组合的实际往返运动验证通过；精确角度、供电余量、带载能力及PWM波形未测量。

新增 `tests/quick/servo_sg90.py`，用户原07等脚本未覆盖。原02的颜色元组不是SDK支持的颜色名称；默认SDK回归不再自动运行可编辑的01～08，显式 `scripts/test.ps1 -IncludeExamples` 可检查当前学员版本。新SG90示例和只读长帧工具独立回归仍默认执行。

详情和复现命令见 [舵机配置超时排查](舵机配置超时排查_V0.2.1.md)。SDK源码及wheel未变，版本仍0.2.0；修复在板端，无需用户重新安装SDK。

实施、独立审查和用户SG90往返运动确认均已完成，本次配置超时问题已解决，无必需后续技能交接。没有提交、推送或发布。

## V0.2.0 历史验证

| 检查 | 结果 |
|---|---|
| 启动熄灯与关闭失败信号 | 新增测试先复现启动未清灯、停止失败却成功回执；修复后通过 |
| 生产 C++ 核心 | 29 组通过，包含 RGB 启动清理、停止失败仍释放 GPIO、租约到期与恢复 |
| 生产 RGB 适配驱动 | 真实 board_rgb.cpp 配合故障注入 HAL 通过；GRB 顺序、LOW 复位、熄灯、初始化/清理/发送超时；不等于实测波形 |
| Python 与联调 | 42 项通过，含全部 8 个短文件连接同一生产 C++ 核心；旧硬件 02 实际脚本正常及真实 6.4 秒租约等待通过 |
| Python 退出异常 | 正常退出传播明确硬件错误并关闭串口；正文原异常不被覆盖；已到期会话关闭不误报；对应先失败后通过 |
| 主固件原生 USB | Arduino-ESP32 3.3.12、ArduinoJson 7.4.3、RGB48 构建通过；应用文件 360704 字节 |
| 兼容构建 | V0.2 的 UART / RGB38 目标编译通过；未刷入当前 RGB48 板，不作为 GPIO38 实物验证 |
| 当前板刷写 | 识别同一 COM5 板；原始备份大小/SHA256 正确；实时分区与原备份一致；仅写 0x10000 应用，esptool 哈希校验通过 |
| 简易脚本真机 | 未指定端口，01_device_info.py、02_rgb.py 均退出 0；固件家族/版本/引脚符合，结束后 RGB=0,0,0，driver_ok=true |
| 真机超时释放 | 旧硬件02颜色/状态匹配，6.4秒后会话释放、RGB归零，软件结果 passed |
| Windows 入口 | 开始测试.cmd 实际运行菜单、输入0、退出码0；环境安装在项目内 .venv 成功 |
| 独立审查 | review_board_v02：Looks good；两项 P2（关闭错误被吞掉、旧硬件脚本状态兼容）已修复并回归，无未解决阻塞项 |

V0.2.0 主应用 SHA256：`170eb20d9c1aeb22b6452cf03bc4f4a8dff14f03a5ca146dceaeb1b1c7fed5d2`。

当前 SDK wheel：`sdk/python/dist/ai_maker_robot-0.2.0-py3-none-any.whl`，SHA256：`362c63b11a57f1a2236c981ea46d39be9d5872b1313b448fa1db011a6f32a45f`；zip 内 Python 源码逐一核对与最终 SDK 源码一致。

该 wheel 已安装到 SDK 独立虚拟环境，核对导入路径来自 site-packages 后，相同 42 项测试再次通过。面向用户的 README 和上手说明本地 Markdown 链接检查全部存在。

本轮真机记录（本地忽略文件）：

- `tests/hardware/reports/flash_v02_native_usb_COM5.log`
- `tests/hardware/reports/COM5_v02_partitions.bin`
- `tests/hardware/reports/COM5_v02_quick_test.json`
- `tests/hardware/reports/COM5_v02_rgb_lease.json`

主固件启动时熄灯，已替换此前默认白灯的独立诊断固件。先前“GPIO48白灯已亮”是用户确认的历史光学证据；本轮主固件有真实 RMT 成功回执与状态检查，未追加用户光学确认，不将其写成三色光学验收。外部设备仍等待用户接线后逐项验收。

实施范围隔离：仍使用原工作区，所有改动限于本任务创建的 ai_maker，原 AI、云端和其他用户变更未编辑。Implementation → Change Review 完成，下一步无必需技能交接；没有提交、推送或发布。后续外设接线验收见 next_steps.md。

## V0.1 历史验证与排查

## 软件验证

| 检查 | 结果与证据 |
|---|---|
| 初始失败信号 | 空协议核心返回 UNSUPPORTED_OPERATION，device.info 测试按预期失败；实现后通过 |
| 生产C++核心 | 27组行为测试通过，使用 -Wall -Wextra -Werror；模拟适配器，不代表物理外设 |
| Python SDK与联调 | 23项SDK协议测试、4项真实C++核心跨进程测试通过，共27项 |
| SDK安装包 | wheel构建并安装至独立环境，相同27项测试通过 |
| ESP32 UART目标 | Arduino-ESP32 3.3.12、ArduinoJson 7.4.3，16M Flash、OPI PSRAM目标编译通过 |
| ESP32原生USB目标 | 同工具链编译通过；未在当前硬件通路执行原生USB真机测试 |
| GPIO38/48配置 | 增加单一编译参数控制实际RGB、能力声明及资源保留；按目标参数分别回归 |
| 独立审查 | 已修正GPIO预置、ADC切换和字符串NUL边界；软件范围无剩余阻塞项 |

自动命令从 ai_maker 目录运行：

```powershell
.\scripts\test.ps1 -BuiltinRgbPin 48
.\scripts\test.ps1 -BuiltinRgbPin 38
.\firmware\build.ps1 -Transport uart -BuiltinRgbPin 38
```

核心测试覆盖会话争用、心跳续租、6秒租约与计时回绕、GPIO模式、ADC能力、PWM配额、舵机限位与脉宽、维护模式重启、坏配置与保存失败事务、重映射、严格类型、NUL/超长字符串、行边界及RGB释放。跨进程测试运行同一份生产C++核心，不只验证Python mock。

## 实物识别与备份

- 串口：COM3，FTDI USB转串口通路。
- 芯片：ESP32-S3 revision v0.2，检测到16 MB Quad Flash、8 MB内置PSRAM。
- 本次只读取安全状态：安全启动与Flash加密均未启用，未写eFuse。
- 现有分区：NVS起始0x9000、长度0x6000；phy_init位于0xF000；factory应用起始0x10000、长度1 MiB。
- 原始Flash完整高速读取出现数据错误，因此没有宣称取得完整16 MB备份。
- 最终备份为起始64 KiB（含原启动、分区与配置）和factory应用前384 KiB（覆盖本次写入及擦除范围），文件大小与SHA256已校验。
- 备份保存在本机 `backups/`，清单为 `backup-manifest.json`，可能含设备私有配置，已加入忽略规则。

写入应用前检查镜像不超过已备份区域及原factory分区。测试采用只写0x10000应用的方式，保留原bootloader、分区和其余资源；实际写入日志位于本地备份目录。普通完整安装包仍以构建清单中的参考分区为准，不能把这次专门操作直接推广到其他设备。

## 真机RGB记录

### GPIO48首轮

SDK已成功连接教学固件0.1.0，六次红绿蓝指令与状态一致；请求往返约33～35 ms，仅为少量本地烟雾测试数据，不是完整性能分位统计。专门关闭心跳后，约6秒租约到期，会话失效、RGB指令清零。

用户观察反馈为“无变化，疑似引脚不对”。因此此轮只记为软件通信通过，**本块板GPIO48光学测试不通过**。原始报告 `build/hardware-rgb.json` 已写入光学反馈为false，不把软件成功等同于灯亮。

### GPIO38后续

已核对原项目的状态灯实现：录音红色(28,0,0)、思考黄色(18,10,0)、播放绿色(0,22,0)，均调用rgbLedWrite(RGB_BUILTIN,...)。这个别名依赖开发板定义，不能从源码别名直接判定实物引脚。

官方资料说明DevKitC-1早期版与v1.1的RGB引脚为GPIO48和GPIO38；因此本轮加入明确的38/48构建选择，不能遍历任意GPIO猜灯。两种配置均运行了27项核心与27项SDK/跨进程测试，全部通过。

GPIO38教学固件编译、写入和哈希校验通过，状态查询显示`s3-n16r8-rgb38-v1`。参考颜色测试在第二轮红色后出现心跳通信失败，共完成4条颜色命令，没有完成整轮及该轮超时测试。报告位于`tests/hardware/reports/rgb38_states.json`，软件结果为failed；不记录为GPIO38灯光通过。断线原因尚未证明，后续教学固件真机稳定性测试需继续追踪。

### 持续高电平诊断

根据用户后续要求，另建`firmware/led_diagnostic/`，保留教学固件不混用。诊断应用308240字节，写入原factory的0x10000后哈希校验通过，没有改写分区表。

本次实际运行：

```powershell
python .\tests\hardware\03_led_diagnostic.py --port COM3 --run --mode high --pin 38 --seconds 6
```

连续6秒返回`firmware_family=ai-maker-led-diagnostic`、`mode=gpio_high`、`pin=38`、`commanded_level=1`、`read_level=1`、`driver_ok=true`。这证明GPIO38当前逻辑高电平，不证明RGB灯光已点亮。诊断状态记录位于`tests/hardware/reports/gpio_high38.log`。

当时板上保留独立诊断固件，GPIO38持续高电平，没有教学SDK心跳或6秒租约；用户随后确认灯仍未亮。GPIO38读回高电平不能证明该引脚连接着RGB，也不能代替单线像素的颜色数据帧。

另提供固定白色RGB模式供明确选择，发送WS2812数据帧而非直流高电平。本次未把该模式声明为已经光学通过，也未自动遍历其他GPIO。

### COM5原生USB续测

用户更换连接后，外置FTDI的COM3消失，原生USB的COM5出现。串口设备序列号和esptool读取的芯片MAC一致，确认是同一颗ESP32-S3；COM5显示USB-Serial/JTAG。通过COM5读回的分区表与原始备份一致。

已复现的通信问题：旧诊断构建`CDCOnBoot=default`，应用输出走UART；在COM5运行03不能收到诊断家族，报`No LED diagnostic firmware detected`。新增`build_diagnostic.ps1 -Transport native-usb`，设置`CDCOnBoot=cdc`，与UART产物分目录；编译后仅写入原factory应用区，哈希校验通过。该变化修复应用串口路径不匹配，不将它直接认定为所有灯光异常的唯一原因。

诊断发送增加真实RMT初始化、写入返回值和清理错误报告；明确保证颜色帧前后LOW复位间隔。像素位时序与本机Arduino驱动保持一致。失败时静态缓冲保留生命周期并终止RMT，故障后拒绝复用，避免超时后仍发送的数据引用失效。该故障分支经源码审查，未在真实硬件上强行制造RMT故障。

实际运行：

```powershell
python .\tests\hardware\03_led_diagnostic.py --port COM5 --run --mode rgb --pin 48 --seconds 60
```

60秒监测结束成功，`mode=rgb_solid`、`pin=48`、`driver_ok=true`、`driver_error=none`、`cleanup_ok=true`。脚本结束后再次只读检查，仍为GPIO48固定白色指令状态，没有复位回常高模式。日志为`tests/hardware/reports/COM5_rgb_solid48.log`。随后用户明确反馈“亮白色了”，本板GPIO48固定白色光学验证通过。固件仍报告`physical_verified=false`，因为它没有光学传感器；人工观察单独记录。

### 最终上电常亮版本

确认实际接线后，诊断固件默认改为原生USB、GPIO48，上电自动发送固定白色，不依赖电脑点灯命令。03测试脚本默认`--mode rgb --pin 48`，HIGH和OFF仍可显式选择。

最终应用304672字节，写入COM5原factory应用区并通过哈希校验。随后仅打开COM5读取、不向应用发送任何命令，连续收到5条启动状态：`mode=rgb_solid`、`pin=48`、`driver_ok=true`、`driver_error=none`。这验证了自动启动路径。记录为`tests/hardware/reports/COM5_boot_white48.json`。

本次确认有效的组合为COM5原生USB、GPIO48、RGB颜色数据帧。已证明换口后的UART构建与原生USB输出路径不匹配；GPIO38常高也不是本板RGB的正常控制方式。最初COM3不亮是否还涉及供电或旧驱动起始状态，没有单独测量，不将它归为已证明的唯一原因。

## 自行重复测试

入口、安装命令、测试现象、原项目状态颜色和故障排查见 [真机测试说明](../tests/hardware/README.md)。

```powershell
python .\tests\hardware\01_device_status.py --port COM3 --run
python .\tests\hardware\02_builtin_rgb.py --port COM3 --run --pattern states --lease-test
```

测试脚本不会烧录固件；不带--run不连接设备。默认报告保存在tests/hardware/reports，可用--report单独保留。

## 尚未验证

真实GPIO电平、ADC精度及ADC/数字模式切换、PWM波形、舵机校准和机械行为、NVS真实断电恢复尚未完成。屏幕、音频、SD和学生网页上传尚未实现；对应能力为false。没有把板载RGB测试扩展声称为全部技术需求已经完成。
## 2026-12-05：导入后的简写与16组编号预设（dev2）

SDK `0.12.0.dev2` 新增 `Robot.NOW`、本板 `ip()`、对端 `ip1`～`ip16`、`配对码/pairing_code`、`配对/pair` 和 `从机(编号)`。每组独立暂存 mode、peer、channel/port 和待保存的码；地址和码设置不发请求，选择一组保存时才调用已有 `wireless.configure`。这些编号只属于当前电脑对象，不是已实现的多节点空中寻址或多从机连接。

| 检查 | 本轮结果 |
| --- | --- |
| 红绿验证 | 先观察新增简写缺失及组隔离、无效本机 IP、仅配对码暂存误用旧 peer 等检查失败，再实施通过 |
| 完整 SDK / native 联调 | 父任务确认导入新分支 `src`，运行 290 项，跳过 1 项，结果 OK；日志 `output/shortcuts-sdk-full.log` |
| 重点 SDK / 例程 | 20 项简写、18 项无线、10 项例程共 48 项通过；覆盖16组边界、独立码/端口、所选组保存、未保存/未复位拒绝误控、只读/节点占用、部分保存、不重试、关闭及 restore 清理 |
| 配置课程 / 编辑器 | 20 项 / 6 项，全部通过 |
| 独立只读审查 | 非作者审查 SDK、例程、密钥生命周期和恢复锁序，无阻断项；额外验证配对与关闭并发只发送一次、无死锁，以及 restore 明确拒绝时保留草稿 |
| 示例与链接 | 38 个 portable 文件语法、更改 Markdown 文件链接及 `git diff --check` 通过；新增38/39简写配对，35/36改为编号入口 |
| 开发环境 | 多设备目录 `.venv` editable SDK 更新为 0.12.0.dev2；教学 `main` 及其 SDK 0.11.0 环境未改动 |
| 固件 / 协议 | 沿用既有 `0.11.0-dev.1` master/slave；本轮未改固件运行逻辑、帧、分区或实际协议操作，不要求或声称重新编译固件 |
| 实板与一对多 | 未运行两板新简写实测；一对多收发尚未实现，`physical_verified=false` 不变 |

一次完整 `配对()` 尝试会消费所选组的码，保留其他组；当前固件仍只有一个 peer，因此同一连接再次调用 `配对()` 或打开控制节点会被拒绝，须处理结果、关闭并手动复位重连。原显式 `wireless.configure()` 保留原合同，不读取或清除暂存分组，也不会解除简写的待复位保护。编号节点入口只有在预设与实际活动模式、地址、信道/端口一致时才执行原有握手，不自动轮流写入预设或偷偷切换控制目标。

关闭和 restore 断开分支均清除当前对象暂存引用；Python 字符串不保证物理内存擦除，也不会清理调用者自行保存的返回码。两板需共用同一码；各自独立生成不同码不能配对。未来一对多还需固件 peer 表、逐节点会话/超时与请求序号、寻址和独立链路验证。

下一步：按[简写灯光入口](../tests/wireless/README.md)进行实际配对、手动复位及单节点灯光观察，再推进一对多固件。本轮没有提交、推送、发布或刷板。

## 2026-12-05：简单灯光测试与地址查询（dev1）

本轮仅改 `codex/wireless-multidevice` 工作目录，教学 `main` 及其 SDK 0.11.0 环境保持原样。新增 32～37 六个独立可复制示例：只读 MAC/IP 信息、Wi-Fi 配置确认与可选屏幕、双 USB 自动密钥配对、按 MAC/IP 的板载 RGB 闪灯、可选 GPIO 外接 LED。SDK 为 `0.12.0.dev1`，主从固件为 `0.11.0-dev.1`；两端需使用新增 RGB 白名单的固件。

| 检查 | 本轮结果与边界 |
| --- | --- |
| 先观察失败 | 原无线核心拒绝 `led.set`；原 RemoteNode 缺少 `led` 属性；已运行并确认这两处失败后实施 |
| `scripts/build_native.ps1 -Compiler g++` | 全部核心/模型/存储/驱动测试通过。双 DeviceCore 新增从机 RGB 指令、主机灯隔离、0～32、驱动失败、`physical_verified=false` 和从机六秒失联熄灯 |
| SDK 完整回归 | 确认加载新分支源码，运行 269 项、跳过 1 项，结果 OK；含 18 项无线接口与 9 项新例程场景 |
| 配置 / 编辑器 | 20 项 / 6 项，全部通过 |
| 新例程关键失败路径 | 角色或网络不符不写配对、目标地址不符不开远端会话、两板同随机密钥不回显、第二端保存失败不重试、配网失败不把旧 IP 当成功、屏幕不改保存接线 |
| ESP32-S3 master / slave | 两角色原生 USB、RGB48 目标编译通过；应用分别 1396816 / 1397360 字节，小于 3 MiB；最终构建复制源码与源文件一致，所有产物 SHA256 与各自清单一致 |
| standalone | 本轮未重编；下方 dev0 三角色检查保留为历史记录 |
| 独立只读审查 | 远端 RGB 协议及驱动路径、34 双端配对脚本分别由非作者审查，无未解决阻塞项；旧主/从拒绝、驱动错误及超时单次发送另作模拟核对 |
| 运行环境 | 多设备工作目录新建独立 `.venv` 并安装 editable SDK 0.12.0.dev1 / pyserial 3.5；从该环境运行无线接口与例程 27 项检查通过；未改教学环境 |
| 示例、链接 | 36 个 portable Python 文件语法通过，变更 Markdown 相对文件链接及 `git diff --check` 通过 |
| 实际双板无线 / 灯 / 屏幕 | 尚未运行；软件回执不代表实体发光或屏幕效果，`physical_verified=false` 保持不变 |

屏幕选项只在本地 USB 控制会话中显示 15 秒，沿用保存的屏幕接线，退出后依原设置恢复默认页；没有新增远端屏幕协议或写入脱机页面。第一次双端认证仍需两块 USB 板，脚本自动生成同一密钥并分别保存，后续运行灯示例只需目标 MAC/IP 和唯一主机串口；改目标地址不会静默重新配对。

下一步：用[灯光入口](../tests/wireless/README.md)依次完成查询、配对、手动复位及两种承载的板载灯观察。本轮没有刷写、推送或发布；设备分区、配对与实体效果仍须按实板结果记录。

## 2026-12-05：独立分支双模式无线主从开发检查点

范围：教学内容先保存到 `main` 提交 `3e239f3`；无线代码仅在 `codex/wireless-multidevice` 的独立工作目录开发。教学主目录源码、Python 环境和已有学员接线未改动。开发版本为 SDK `0.12.0.dev0` / 固件 `0.11.0-dev`，没有推送、发布或烧录。

| 检查 | 结果与边界 |
| --- | --- |
| 功能前失败信号 | 无无线能力的原核心不能满足新增 capability 检查；先观察失败，再实现通过 |
| `scripts/build_native.ps1 -Compiler g++` | 全部核心/模型/存储/驱动组通过；新增真实双 DeviceCore 桥接与 frame/profile/replay 测试通过 |
| SDK 全套 | 显式加载本分支 `sdk/python/src`，设置本分支 native 进程后运行 `unittest`；运行 259 项，跳过 1 项，结果 OK |
| 配置课程 / 编辑器 | 20 项 / 6 项，全部通过 |
| 示例与文档 | 30 个 portable Python 文件 AST 通过；变更 Markdown 的相对文件链接通过；`git diff --check` 通过 |
| ESP32-S3 master / slave | 固定 Arduino ESP32 3.3.12 / ArduinoJson 7.4.3，原生 USB、RGB48，分别编译通过；实际构建复制源码与最终源文件一致，BIN SHA256 与构建清单一致 |
| ESP32-S3 standalone | 最终增量编译通过；默认不启用无线驱动、不分配无线运行实例，保留普通固件路径 |
| 独立只读审查 | 对固件、对外协议、配对、HMAC/来源过滤、会话与失联路径审查通过；下述两处 P2 已复现、修复并复审 |
| 两块实板回执 / 实物 | 均待验证，未连接或烧录本轮固件；`physical_verified=false` |

新增回归覆盖保留引脚拒绝、主从硬件隔离、ADC1 原始值、PWM 指令、从机 USB 与无线会话互斥、关闭释放、独立六秒失联释放、超时不重发、嵌套 USB 行长上限。分片测试包括 4096 字节消息、250 字节帧、小端编码、乱序、重复/冲突、CRC、毫秒计数回绕和配置边界。

独立审查发现并关闭：

1. A/B/C/A 未完成消息交错可能恢复已过期请求：先用新回归观察失败，改为单 stream 单调序号高水位，旧序号和已失败序号不能重新激活。
2. 历史 Hello 可能退休当前主机：先复现失败，改为 Hello 仅回 Ack，只有指向当前从机 nonce 的 Request 可选择主机启动标识。

保留限制：HMAC、ESP-NOW 回调和 UDP 真实无线 HAL 尚无实测证据；没有每次交换独立随机 challenge，去重保证只覆盖本次从机启动中已接收的启动标识和序号。此前从未到达从机的旧签名 Request 不在完整历史重放抵抗承诺内，可能影响可用性；该项经独立审查分类为可信课堂开发检查点的 P2 后续加强，不作为公开部署或运动控制验收。后续应增加挑战绑定与对应回归。

构建命令为 `./firmware/build.ps1 -Transport native-usb -WirelessRole master`、`slave`、`standalone`；每次脚本均只编译与生成本机清单，没有设备写入。应用分区上限仍是 3 MiB；合并镜像仍仅供空白板参考，不能据此覆盖已有教学设备。

下一步：按[双板测试说明](多设备无线主从测试.md)分别完成 ESP-NOW 和路由器 LAN 的握手、常规引脚、失联回执与电气观察，再单独记录实物验证结果。

## 无线预存图文切换：SDK0.12.0.dev3 / 固件0.11.0-dev.4（2026-12-06）

- 用户最终确认保留COM5主机、COM4从机。两板USB均读回0.11.0-dev.4，LAN分别为192.168.3.116、192.168.3.247；配对、Wi-Fi及屏幕接线沿用保存配置。仅升级已核对factory的0x10000应用；写入后verify-flash摘要匹配，不写分区表、引导或NVS。用户明确要求直接烧录、不再备份，未增加整板读回。
- 从机复用保存的home/status图文包，主机仅发送页面ID与RAM文字覆盖，不重复传图片、不重存页面。无线白名单只新增8个运行时屏幕操作，SDK提供受限display/pages，持久配置与上传仍经本地USB。
- 中间失败保留：dev.2关闭省电和4ms间隔后，长device.info仍曾超时。dev.3改为LAN v2（1400字节载荷、1450字节数据报、4096字节最多3片），连接和pages.info成功，但首次pages.show超时。COM4本地冷切页1.2856秒、热切页0.0719秒；固定库ST7735初始化至少1160ms，超过原1000ms总交换期限。dev.4仅pages.show/pages.text/display.begin/session.close改为1800ms，其他操作仍1000ms，SDK默认2秒不变，动作不自动重试。COM4随后出现Windows错误31；本轮已恢复访问并完成升级，不将其误记为屏幕命令或配对失败。
- 实板回执：使用默认Robot(timeout=2)，冷pages.show(home)1.3124秒、热pages.show(status)0.0991秒，均收到commanded；两页status文字控件更新、display.begin/clear/text均通过。独立USB只读查询从机shown_page分别为home/status，display.active及driver_ok为true。显示阶段保持60秒；连续40次远端device.info全部成功，单次0.0426～0.0632秒。本轮未复测ESP-NOW，不把40次成功推广为所有网络长期稳定性保证。
- 关闭与保存检查：远端会话退出后从机display.active=false、driver_ok=true，符合其startup_enabled=false原策略。两板config完整对象SHA保持一致，修订号COM5为38、COM4为27；页面CRC均为c70fa309，Program的saved/enabled/loop/schema_version策略保持。没有重新上传图文、改变接线或保存开机策略。保存内容可继续使用与退出后是否亮屏分别处理；从机默认页恢复、物理断链和断电效果本轮未新增实测。
- 人工实物确认：用户原话“切页和中文正常”。此确认仅覆盖本轮页面切换与中文显示，不代表其他屏幕、复杂页面、引脚电气、退出背光或断链验收；协议physical_verified=False保留原义，人工观察独立记录。
- 自动化：dev.4全native通过（screen-v4-native.log）；SDK源码仍0.12.0.dev3，沿用最终314项/跳过1项、25.498秒的通过结果（screen-v2-python-tests.log），配置20项、编辑器6项此前通过。master/slave目标编译均成功，各36个cpp/h副本匹配源码，全部8个BIN的大小/SHA与manifest一致；standalone本轮未重编。
- 产物：master应用1397376字节，SHA256 `260aedbc96edaca21ad5d10ecfad792f5db67486e28ab8cb39d369ef846a0100`；slave应用1397840字节，SHA256 `12fdb8bafd560ca77e93c48e3dc4324087d867193072b9b2a3db9c90977263e1`。均小于实际已核对的3MiB factory应用区；编译参考分区及merged空白板镜像不用于本轮升级。
- 独立只读审查：screen_final_review给出Looks good / Review Gate PASS，无阻断；独立执行无线core/frame测试通过，核对计时、兼容边界、36份构建源码和8个BIN。协议1800ms名单漏项已补pages.text。教学目录main仍为3e239f3且干净，tests/quick未修改；未发布、未推送。

本机证据为忽略目录output中的screen_hardware_test.json（success=true）、screen-hardware-smoke-v4.log、screen-local-timing.json、screen-v4-native.log、screen-v4-master-build.log、screen-v4-slave-build.log及flash_preflight角色烧录/校验日志。最短用法见[无线屏幕例程](../examples/portable/40_wireless_screen.py)，预存图文方案与限制见[双板测试说明](多设备无线主从测试.md)。后续真正一对多仍需固件多peer与逐节点会话；当前16组地址只为电脑端预设。


## 持续互通连接灯：SDK0.12.0.dev4 / 固件0.11.0-dev.5（2026-12-06）

- 主从独立认证Probe/Ack，1秒间隔、600ms应答窗、4秒无确认离线；应用交互150ms traffic。Core仲裁独立NVS系统灯，默认off，本轮COM5主/COM4从显式RGB8配置成功。RGB资源专用，普通led.off分别返回RESOURCE_CONFLICT，保存Program不改模型/启用/循环，冲突启动先拒绝。
- 全native通过；SDK330项/跳过1项（26.298秒）、配置20项/无跳过、editor6项通过。40个portable AST及293相对文件/目录链接通过；独立只读Review Gate PASS无阻断。三角色各38份cpp/h与源码一致，总12BIN实际大小/SHA与manifest一致，应用SHA及体积见双板测试的dev.5记录。
- 按现有授权两板仅写factory0x10000应用并verify摘要匹配，不写引导/分区/NVS，不新增整板备份。实际运行41例程配置；关闭控制会话后两板持续peer_connected=true、indicator.connected、无presence_error。交互32轮读取时双端traffic均出现，屏幕status切页/文字并行成功（合计1.4562秒）。用户明确确认“两板绿灯常亮、交互蓝闪正常”。协议physical_verified=False保留，人工观察单列。
- 分别令COM4、COM5留下载模式，另一端仍有Wi-Fi IP且ready=true，但报告peer_connected=false、indicator.offline。观测距最近有效Ack分别28.209秒、7.730秒，只证明该时点离线；不声称实测精确4秒阈值或真实断电。恢复应用并复位后两端自动connected、RGB8持久配置保持；离线/重连光学未另确认，GPIO灯电气未验，ESP-NOW本轮未实测。
- 前后完整config SHA保持、修订号COM5=38/COM4=27，页面CRC均c70fa309。下载Program对象完整SHA保持：COM5 f0445ac69089813dc15159625a2abf6827e286684395f830bc9680e072bd876f，COM4 09b46246f781259ef463ea407286019c5009663221caa470a9cad829d78e5eac；enabled/loop策略未变。未覆盖学员接线、页面或Program。
- 证据为忽略目录output/indicator_hardware_test.json（success=true）、indicator-before-hashes.json（仅校验元数据）、indicator-native/python/configuration/editor-tests及三角色build和flash_preflight日志。教学main仍干净，无commit/push/发布。用户后续追加自选颜色，另按dev.6扩展实现和验证，不混同本次固定绿/蓝结果。


## 连接灯复用LED颜色解析：SDK0.12.0.dev5 / 固件0.11.0-dev.6（2026-12-06）

- 新增connected_color/traffic_color，颜色名沿用普通led.color六精确名字并按brightness，tuple沿用led.set的0～32绝对通道。提取私有led_colors.py纯解析共享，普通LED默认亮度16、允许0、别名/请求/错误保持；显式状态色不调用普通led.color产生临时IO。Core写入同一RGB驱动，离线仍黑，颜色不影响Probe/Ack或资源/维护合同。
- Core/SDK新行为先红后绿，双方独立交叉只读审查均Looks good无阻断。全native、SDK343项/跳过1项（27.119秒）通过；配置20/editor6继承dev.5记录不冒充重跑。三个目标均编译成功，各38份源码匹配，12BIN与manifest全核对；实际应用字节/SHA见双板dev.6表。
- 两板已按原授权app-only0x10000升级并verify，通过USB确认dev.6、角色COM5主/COM4从。legacy仅brightness记录按原绿/蓝加载；实际运行41传yellow与(8,0,8)，两板回执分别为(8,8,0)/(8,0,8)，关闭Python后持续互通。32轮交互双端traffic、RGB资源冲突和并行屏幕状态页/文字回执通过，显示合计1.4548秒。两板复位后自选颜色配置及自动互通保持，最后已用41默认配置恢复并保存绿色常亮/蓝色交互。
- 用户人工原话“黄灯常亮、交互紫闪正常”。只确认当前两板RGB；GPIO电气、ESP-NOW、精确4秒/实际断电未验证，不将physical_verified=False改True。先前固定绿/蓝和离线恢复记录保留，未把旧测试冒充本次新色测试。
- config完整SHA、Program完整下载SHA与enabled/loop及页CRC均与dev.5前一致；COM5修订38/COM4修订27、页面c70fa309。无学生接线/页面/Program内容或策略改写，无main变更、commit/push/发布。独立多设备SDK editable已为0.12.0.dev5且内部共享模块可导入，未构建或发布wheel资产。
- 忽略目录证据：indicator-colors-hardware-test.json（success=True，14记录；人工反馈单列）、indicator-colors-artifact-verification.json、indicator-colors-native/python-tests与三角色build日志、flash_preflight的两板应用write/verify/reboot日志。安装的真实应用与编译参考分区分别处理，原教学main保留。

Checkpoint：implementation→独立交叉change-review→已授权本地应用安装与实板验证完成；proof/review/ship证据均具备，下一项none。后续新需求另行开发，不推送或发布。


## 统一分布式控制：SDK0.13.0.dev0 / 固件0.12.0-dev.0（2026-12-06）

新worktree与分支codex/distributed-control基于已上传的e110448；同款板同BIN，NVS role off/master/slave；新set_role/apply热重建链路，不重启MCU。双方可发/收请求、返回数据与主动Event7，保留原资源与会话约束。自动选举、故障接管、多peer未实现。

全native最终通过（distributed-native-complete.log）；SDK363项/跳过1项、25.790秒，配置20/editor6通过；Core、SDK、transport独立交叉审查及最终边界修复审查PASS。统一ESP32目标编译通过，40份cpp/h与sketch一致、4BIN大小/SHA匹配，无角色宏；readEvents静态栈32字节。最终应用1427808字节/SHA256 b46af88cf6f5d732f607d00df747724cacfb62e57720d490159e009b315089df。

COM4/5按已核对factory0x10000仅刷同一应用、verify均成功。旧记录首次默认off且peer保留，42软件设角色成功；初始20/交换主从10/同master4/同slave4/off恢复4轮并发互查，总84请求，均匹配对端boot_id。双向主动中文事件、MCU自主link.connected、8条队列丢旧/累计dropped、热切三轮即发事件全通过。热切boot_id不变；随后显式复位验证角色持久化，最后恢复COM5主/COM4从，并真实运行43双向lesson.message均收到。最终报告distributed-hardware-test.json success=True、19记录。

完整config/Program下载SHA、enabled/loop与RGB双色设置保持，修订号38/27、页CRC c70fa309未变；没有发送灯光/屏幕/舵机/GPIO展示动作，没有覆盖学生接线、页面或Program。physical_verified=False不改，无本轮光学/电气/ESP-NOW或实际断电确认；当前实板仅LAN。

首轮发现并关闭：readEvents fallback局部WirelessEvents导致4496B任务栈预留，非空事件读取panic；直接空JSON修复为32B并加入512B编译门。热切RPC已到新boot但事件目标仍旧Probe标识，实板3/3即发丢失；认证RPC握手更新目标及Probe水位防回退后，乱序native红绿/实板三轮即发全绿。新对端epoch连接边沿也会重新主动上报，旧Ack不触发。早期失败及测试工具只读下载Program误用分别保留，未将失败冒充通过。

详细API/限制、构建与产物、最短示例和分层验证见[分布式控制](分布式控制.md)。本机output报告、NVS/串口/临时工具均忽略，不作源码或发布资产；教学main和原多设备分支保持，未提交/推送/发布。Checkpoint：实现→独立交叉审查→授权同BIN实板验证已完成，下一项none。

## 交互屏幕文字示例44（2026-12-06）

- 已实现：[44_wireless_screen_interactive.py](../examples/portable/44_wireless_screen_interactive.py)，只连接主机COM5，复用现有LAN配对无线控制COM4的已配置屏幕；默认文字为用户提供的两行 `1234`、`9999`。交互输入支持字面量 `\n` 换行、反复更新、`/q` 或 Ctrl+C 退出；也支持 `--text`、`--port`、`--hold`。没有增加SDK/固件接口，没有重编或烧录。
- 软件与实板回执：43个portable文件AST、214条相关文档相对链接、`git diff --check`和44独立只读审查通过。真实运行默认交互文件，初次发送和输入 `1234\n9999` 再次发送均返回 `state=commanded, physical_verified=False`；等待输入期间从机display.active=True，心跳持续。193字节输入在清屏之前被拒绝，程序继续等候；`/q` 正常关闭，命令行 `--port COM5 --text '1234\n9999' --hold 2` 正常结束，退出码均0。
- 实物确认：用户观察后回答“两行显示正常”，仅确认本轮这块ST7735s 160×128屏幕的指定文字与换行。协议 `physical_verified=False` 保持，未据此声称ESP-NOW、其他屏幕或退出后的光学效果通过。
- 保存状态：两板完整配置查询SHA、保存页CRC及page_ids、Program保存/启用/循环/schema/interactive策略未变，boot_id未变；最终仍COM5 master/COM4 slave，ready=True、maintenance=False。普通远程控制接管会停止正在运行的Program，退出不自动重启Program；本轮未下载比较Program字节，不将运行状态和变量值当作保存内容。显示退出会释放，是否显示默认页按原startup设置，本次文字不固化。
- 证据在忽略目录 `output/interactive-screen-before.json`、`interactive-screen-test.json`（success=True）；首次检查误比较program.info的running/page/elapsed等运行态导致断言失败，原比较保存在 `interactive-screen-runtime-comparison.json`，更正为保存策略后通过，未修改SDK或固件绕过。

## 运行时横竖屏：SDK0.13.0.dev1 / 统一固件0.12.0-dev.1（2026-12-06）

- 已实现：本地及远端 `display.rotation(0～3)`；有效方向与保存方向分离，清屏后重绘，保留配置/页面/Program。44支持 `/p`、`/l`、`/r0`～`/r3`、`/r` 和 `--rotation`，详情见[运行时横竖屏](分布式控制.md#运行时横竖屏与44交互命令)。
- 自动化：Core新用例在旧实现返回UNSUPPORTED_OPERATION，驱动新用例先失败于runtime rotation must succeed，SDK新接口用例红→绿；最终全native通过，SDK373项/跳过1项（25.918秒），配置20项（3.432秒）、编辑器6项（3.153秒）通过。43个portable AST、95个Python文档代码块、275条相关本地相对链接及diff检查通过。独立Core/HAL/driver审查与SDK/44审查均无阻断，父代理重读diff并运行完整集成检查。
- 目标编译与应用：统一native-usb/RGB48成功。40份cpp/h与sketch一致，4个BIN大小/SHA均匹配manifest，无主从编译宏；readEvents栈32字节static。应用1,429,488字节，SHA256 `ad1a71aef1225641153cf2afa65cea2d7d32646160c0ed4f18fc6be71d901b2d`。两板新读分区与otadata确认16MiB教学布局、factory 0x10000；只写同一应用、分别verify digest matched，不写bootloader/分区/NVS或merged镜像，不做整板备份。
- 实板回执：COM5主/COM4从LAN共14项记录success=True。0/2为128×160，1/3为160×128，status.rotation与configured_rotation分开，旋转后继续显示用户提供的 `1234\n9999`；4次交换约0.0765～0.1414秒，为该次测量而非时延保证。竖屏x=128拒绝INVALID_ARGUMENT，保存横屏页拒绝CONFIG_INVALID，恢复横屏后原home页及文字可用；begin/release/远端session.close均恢复保存方向1。config查询SHA、完整Program下载SHA、页面CRC/ID/startup/default、配对peer/角色和指示颜色在前后相同，未修改学生内容。实际运行43，两向lesson.message都收到。
- 首轮完整例程：44真实启动 `--rotation 0` 并保持等待输入，另用COM4只读连接确认active=True、rotation=0、128×160，随后 `/q` 正常退出。真实输入 `/p`、`/l`、`/r2`、`/r3`、`/r`、`/q` 的完整命令链也通过。此处尺寸仅来自当时保存的ST7735S配置，之后用户更正实际屏幕为ST7789，不能据此声称识别出实物分辨率。
- 证据在忽略目录：rotation-core-red、rotation-sdk-red/green、rotation-native、rotation-python-tests、rotation-configuration/editor-tests、rotation-esp32-build日志；rotation-artifact-proof.json、rotation-before.json、rotation-hardware-test.json及两COM write/verify日志。不作源码或发布资产。无隔离构建初次缺少setuptools，按项目build-system使用隔离editable安装后SDK0.13.0.dev1元数据正确；配置测试初次未设置native环境跳过2项，补环境后最终20项全通过。
- Checkpoint：implementation→独立change-review→授权app-only安装与实板回执验证已完成；用户随后更正屏幕型号并完成下述安装朝向校准。教学main和原多设备工作树保持，未提交、推送或发布。

### 实际屏幕型号更正与安装朝向校准

- 用户说明实际为“7789 240x320 7p”。SPI配置/回执不等于自动识别，初始沿用的 `st7735s_128x160` 是错误保存配置。按用户信息将COM4改为 `st7789_240x320`、`invert=True`，接线保持sck4/mosi5/cs15/dc7/rst6/backlight16、brightness60；配置修订27→28。仅在当前实例修正硬件类型，没有修改全局默认接线或其他电脑的基线。
- 同一固件无需重编/重刷，ST7789四方向真实无线回执均通过：0/2竖屏240×320、1/3横屏320×240。44持续竖屏0，用户确认“竖屏正常，继续横屏”；横屏1用户确认“正常，方向倒置”；切到横屏3后用户确认“朝向正确”。这是本轮这块屏幕0/3的人工光学确认，2方向和其他硬件不据此确认；所有协议回执 `physical_verified=False` 保持。
- 保存默认方向为3，COM4配置最终修订29；当前SDK/例程默认不指定旋转时按该配置初始化。44新增顶部 `PORTRAIT_ROTATION=0`、`LANDSCAPE_ROTATION=3`，`/p`、`/l`采用这两个可修改常量；`/r0`～`/r3`仍按精确数字，不改变公开API方向语义。校准相关10项focused测试先红→绿，最终10项通过（0.062秒）。真实运行更新后的44，`/p`→0/240×320、`/l`→3/320×240、`/r`查询及`/q`退出通过，串口已全部释放。
- 保存Program下载SHA、页面CRC/ID/startup/default、peer/角色、连接灯配置均与本轮旋转前一致。配置类型/反相/默认方向是本轮明确修正的三个字段，不再声称最终config SHA与初始错误屏幕配置相同。原160×128页面不会自动缩放，在新屏幕尺寸下show会CONFIG_INVALID；保存Program仍有它自己的旧屏幕映射，未改其内容或启用策略，本轮只验证Python实时控制。
- 新证据在忽略目录 `rotation-correct-st7789.json`、`rotation-st7789-test.json`、`rotation-portable44-st7789-calibrated.log` 与 `rotation-sdk-calibration-red/green.log`。ESP-NOW、实际断电、方向2和其他屏幕光学效果仍未确认。最终COM5主/COM4从、同BIN0.12.0-dev.1、维护关闭，原教学与多设备分支未改；下一项none。

## 教学全部已有功能对标：SDK0.13.0.dev2 / 沿用固件0.12.0-dev.1（2026-12-06）

范围：包含教学版的全部已有能力，以及当前分支的无线扩展。用户确认主机COM5为裸板，从机COM4有ST7789、功放和麦克风；常规引脚测试要求先放进文件、后续自行接线。原接线/页面/Program不覆盖，`tests/quick/`不作为标准回归也不修改。完整逐项边界见[功能对标与测试](教学功能对标与测试.md)，项目及时间见[简易课程规划](简易课程规划.md)。

### 已实现与修正

- SDK0.13.0.dev2：SerialTransport.read(0)不再误取首字节，非法size在串口访问前ValueError，正读取保持。新测试在旧实现观察red，修正后6项transport与协议35项focused均通过。
- 01信息查询改为read_only，不接管停止固化程序。18默认不配网，--wifi才隐藏输入密码并保存一次；青色通过有效RGB通道设置。两例程在旧行为下用隔离复现观察控制会话/默认配网问题，修正后再通过真实SDK+生产native核心运行，01无session.open、18无wifi操作且LED有效、两者连接关闭。
- 40默认复用当前已配对节点，显式IP保留匹配检查；保存页尺寸不符则跳过页面，继续实时文字，不覆盖旧页。旧实现经真实SDK通道在pages.show收CONFIG_INVALID，末尾文字未执行；修正后15项例程、22项无线屏幕回归通过，真实COM5→COM4运行也收到直接文字commanded。
- 新增45只读教学状态检查、46音频手测、47常规引脚/已有本地舵机映射手测。46/47默认不打开设备，缺参数在串口前拒绝；仅--run执行。46通过生产native核心验证清理为audio.release→maintenance.exit→session.close，audio.begin仅一次，避免释放后用start又重新初始化；47禁止远程舵机且不写映射。新增简易课程规划仅含12项目与时间，按45分钟/课时完整26课时=19小时30分钟。

### 自动化与兼容

- 对照教学基线3e239f3：12个原SDK模块、183个公开def签名逐项比较，无删除/改变；兼容别名另经已有测试。不是把本地全部能力承诺为无线透传。
- 完整scripts/test.ps1回归：全native/Core/模型/驱动/故障状态机通过，SDK373项/skip1（25.941秒）、配置20项（3.634秒）、编辑器6项（3.206秒）通过。后续SDK修复与40用例落盘后再次运行最终SDK：378项/skip1、25.295秒，通过。跳过项是未启用的旧学员quick实验，非音频/Program等教学核心漏跑。
- 两次独立只读审查：transport及新46/47无阻断，transport6项实际执行；46真实SDK/生产native tone清理验证、no-run/缺pins/remote-servo边界均通过。父代理检查代码并补18真实SDK/native运行，修复FakeLed检查漏掉的cyan颜色名；普通LED支持的名字仍为red/green/blue/yellow/white/off，不静默扩展信号含义。
- 本轮没有改变固件源码或USB报文格式；沿用先前已独立核对40份源码/4BIN、同BIN烧录verify的0.12.0-dev.1。未无故重编/重刷开发板。新工作树editable安装确认SDK0.13.0.dev2，原教学环境保持。

### 实板回执与限制

- COM4/5只读查询、双板RGB控制/资源保护及恢复、COM4本地文字/矩形/线/2×2 RGB565位图/320×240整屏图片、亮度恢复、网络时间、无线屏幕文字与0/3切换共14记录success=True。整屏图片240块、约4.935秒，仅为该次发送测量。COM4返回valid=True/source=ntp，不使用电脑时间冒充。恢复原连接灯颜色/亮度后，两板完整config及Program下载SHA、页面CRC/ID、peer/角色/指示参数与各阶段测试前一致。
- 当前保存页仍160×128，正确返回CONFIG_INVALID；新40继续实时文字，不改页面包。14项回执不是新增图形/图片的人工光学验收；之前用户对ST7789竖0/横3的反馈保留原范围，所有协议physical_verified=False不变。
- 音频引脚尚未提供且板上audio.configured=False，本轮收音/听感用46留待用户填写后实测；常规GPIO/ADC/PWM/舵机按用户要求留待47手测。真实云端AI/STT/TTS、本轮ESP-NOW、真实GUI/Turtle、电气/动作/实际断电未确认；对应软件流程已有自动化覆盖。恢复清数据仅在native故障注入中测试，不对用户现板执行清除。
- 证据均位于忽略目录output：teaching-parity-regression.log、teaching-sdk-final.log、teaching-api-parity.json、teaching-hardware-check.json/log、teaching-status-check.log、teaching-native-example-review.json、teaching-example40-hardware.log、example40-red/green、existing-sdk-transport-red/green、teaching-audio-review.json等。首轮实板工具误用LED.set位置参数、随后误用不支持的cyan颜色名，原失败另存first/color-attempt，修正调用并恢复连接灯后最终14项通过，未掩盖失败为成功。

最终静态核对：358条本地相对链接、97个Python文档代码块、46个portable文件AST通过；12项目/26课时的课时算术一致。40份固件源码仍与已编译sketch一致，4个BIN仍匹配manifest大小/SHA；无需为本轮电脑端改动重编。两原工作树保持干净，diff检查通过。

Checkpoint：implementation→独立change-review→本轮验证完成。没有发布授权，不提交/上传/发布；新分支保留，下一项none。

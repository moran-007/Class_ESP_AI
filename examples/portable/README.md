# 可复制到其他电脑的SDK示例

## 基础 I/O、总线与反馈示例

| 文件 | 用途 |
|---|---|
| [64_ultrasonic.py](64_ultrasonic.py) | USB 实时测距，需 `ultrasonic` 固件能力。按板修改 TRIG/ECHO，5V 模块的 ECHO 先降至 3.3V 逻辑。 |
| [65_gpio_modes.py](65_gpio_modes.py) | 选择上拉、下拉、推挽或开漏实验并按注释接线。`initial` 和开漏需要 `gpio_extended_output` 固件能力。 |
| [66_pwm_frequency.py](66_pwm_frequency.py) | 带限流电阻的外接 LED，演示 25 kHz、小数占空比和 8 μs 脉宽。需 `pwm_configurable` 固件能力。 |
| [67_peripheral_buses.py](67_peripheral_buses.py) | 三选一测试 I²C、SPI 回环、UART 回环；需对应固件能力与显式 `--run i2c/spi/uart`。 |
| [68_camera_feed.py](68_camera_feed.py) | 使用已有 CAM 的 HTTP 端点读取局域网 JPEG，显式启用后返回一张 `Frame`。 |
| [69_two_board_usb.py](69_two_board_usb.py) | 显式选择两个 USB 串口并行亮灯，报告电脑收到回执的时间差。无线见 [多设备联动](../../docs/开发指南.md#05-多设备联动)。 |
| [70_camera_feedback.py](70_camera_feedback.py) | CAM → 电脑视觉 → 连续帧门控 → 短时 RGB 反馈，默认不联网。 |
| [71_motor_encoder.py](71_motor_encoder.py) | `--read` 手转读正交编码器，`--motor` 才驱动接至独立驱动器的低压电机。 |
| [72_output_guard.py](72_output_guard.py) | 外接低电流 LED，观察板端超时锁定安全状态。可用 `--pwm` 改测 PWM。 |
| [73_adc_sampling.py](73_adc_sampling.py) | ADC 原始计数与板端 16 次采样校准 mV。 |
| [74_gpio_edges_and_pulse.py](74_gpio_edges_and_pulse.py) | 上拉按键消抖和边沿队列，也可测一个完整高／低脉冲。 |
| [75_ir_receiver.py](75_ir_receiver.py) | IRremote 接收解码并打印遥控器按键字段。 |
| [76_ws2812_strip.py](76_ws2812_strip.py) | 外接 1～60 颗 WS2812，演示整条填色和逐像素帧。 |
| [77_dc_motor.py](77_dc_motor.py) | 显式启用短时有刷电机控制，演示有符号占空比和暂停换向，配置板端超时。 |
| [78_stepper.py](78_stepper.py) | STEP/DIR/EN 步进驱动的有限步加减速与状态查询。 |
| [79_esc.py](79_esc.py) | 传统单向 50 Hz PWM 电调的最低油门解锁与解除。接入前按实物设置脉宽并拆下桨叶。 |

77～79 号示例默认显示用法，接线核对后用 `--run` 启用动作。 [运动控制接线与限制](../../docs/开发指南.md#基础机器人运动控制)

[62 板端音频自检](62_autonomous_hardware_test.py) 将 I²S 提示音的参数保存到 Program。重新上电后由板端播放。 [单板整套测试](../../离线硬件测试/README.md)

## AI 实验室示例

用 `copy_examples('AI示例')` 复制 22 个 AI 示例。可运行 [52_image_preview.py](ai_labs/52_image_preview.py) 或 [53_gesture_preview.py](ai_labs/53_gesture_preview.py) 检查电脑摄像头和预览。无线分支的 AI 示例位于 `ai_labs/`。训练与协同示例见[分支使用说明](../../docs/AI实验室分支使用说明.md)。

[48_session_pins.py](48_session_pins.py)同步主分支新规则，默认只说明；指定实际空闲 --pin N --run 后演示GPIO/舵机声明冲突，不发送舵机动作、不写保存接线。需SDK0.13.0.dev3与统一固件0.12.0-dev.2。旧固件fallback及两个分支范围见[同步说明](../../docs/主分支引脚规则同步.md)。29号无线入口保持原样。

教学全功能检查新增[45状态查询](45_teaching_status_check.py)、[46音频手测](46_teaching_audio_check.py)、[47常规引脚手测](47_teaching_pin_check.py)。45默认只读COM4/5；46/47默认只说明，顶部填实际引脚后加 `--run`，缺参数在打开串口前拒绝。音频使用从机本地USB；47可用 `--wireless` 测常规IO，但舵机仅本地。参数与错误见[功能对标](../../docs/教学功能对标与测试.md)，项目与时长见[课程规划](../../docs/简易课程规划.md)。

01现为只读；18仅 `--wifi` 才保存网络，默认只测RGB；系统连接灯开启时普通RGB仍会RESOURCE_CONFLICT，需显式off。40默认复用当前配对，保存页尺寸不符时跳过旧页、继续直接文字，不重写作品。

实际屏幕固化、清除与恢复原默认页的测试文件在 [tests/standalone](../../tests/standalone/README.md)，直接导入ai_robot；不会清除原页面模板或全部舵机配置。

这些文件只导入已安装的 `ai_robot`，没有 `_board`、项目目录定位或绝对路径。01～11沿用SDK0.5接口；12～14最低需SDK/固件0.6.0；15的begin/end录制最低需SDK0.6.1及固件0.6.0；16计数器需SDK/固件0.7.0及standalone_counter能力；25～26需本地SDK0.10.0、教学固件0.9.0及standalone_page_program能力。历次软件和实物验证分别记录在verification，新功能不沿用旧屏幕验收结论。本地新包尚未发布GitHub附件，公开0.9.0下载仍提供旧SDK。可以把某个文件单独复制到其他文件夹编写、运行。IO直接在文件开头 `set(...)` 中调整。

有完整工程时只运行一次 [项目安装入口](../../安装Python环境.cmd)，用根目录 `.venv` 运行所有示例，不用再装 wheel。只带走几个 `.py` 时，在目标电脑的同一 Python 环境里安装一次相应 SDK wheel；带图片/Turtle 时一次安装该 wheel 的 `[drawing]` 并使用带 Tcl/Tk 的 Python。详见 [跨电脑安装说明](../../docs/跨电脑安装与直接导入_V0.5.md)。

| 文件 | 所需外设/行为 |
|---|---|
| 01_info.py | 只需USB，打印当前固件能力和引脚分类 |
| 02_audio_record.py | INMP441，录 3 秒后保存 recording.wav 及电平统计。SDK 0.9.0 可设置 BUTTON_PIN 按住录音。 |
| 03_audio_tone.py | MAX98357A+扬声器，播放1秒低幅440Hz测试音 |
| 04_audio_echo.py | 两个模块共享时钟；5秒准备，一声提示音后录8秒，两声提示音后回放；保存原始WAV与限峰值增益副本，半双工 |
| 05_audio_file.py | 播放严格16kHz/单声道/16bit PCM WAV |
| 06_audio_url.py | 同一播放链读取显式HTTP/HTTPS WAV；示例地址需先自行提供文件服务 |
| 07_io_types.py | 明确区分digital数字量、analog ADC、pwm占空比；先按注释接线 |
| 08_turtle.py | 标准Turtle窗口，发送功能来自SDK包内，关闭窗口释放整条连接 |
| 09_rgb.py | 只需 USB，板载 RGB 依次亮黄色和自定义 RGB，各 2 秒后熄灭 |
| 10_servo.py | 独立匹配供电并共地的SG90，运行立即发90° |
| 11_display.py | 自定义IO的ST7735S，显示中文与RGB颜色矩形 |
| 15_screen_record.py | SDK0.6.1开始/结束录制，原robot绘图同步预览，随后save；固件仍为0.6.0 |
| 12_program_save.py | 仅保存板载RGB红绿循环，重启/重新接电后自动执行；需0.6 |
| 13_program_control.py | 接管停止、查询；启用/禁用/清除/当前运行均为可选择注释，默认不删除；需0.6 |
| 14_program_button.py | 固化GPIO2按钮控制GPIO12外部LED，带then/otherwise和等待；重启后动作；需0.6 |
| 16_counter.py | 板端每秒加1，重启从0；counter为末尾持续控件，保存loop=False；需SDK/固件0.7 |
| 17_wifi.py | USB 配网，支持中文名称，终端显示状态和 IPv4；`--status` 只读查询，`--clear` 清除；需支持配网的 0.8 固件 |
| 18_single_file.py | 在一个 `.py` 中使用串口、可选的 `robot.setwifi(name, password)` 和板载 RGB；配网简写需要 SDK 0.8.1 |
| 20_wifi_manage.py | 查询当前连接；修改 `CLEAR` 后可清除板端保存的网络。需 SDK 0.8.2。 |
| 21_ai_dialogue.py | 默认连接原项目 HTTPS 网关进行文字对话。`MODE = "voice"` 录 3 秒后播报，`MODE = "button"` 按住录音、松开上传并逐段播报。需 SDK 0.9.0 和服务端设备凭据。 |
| [22_named_actions.py](22_named_actions.py) | SDK 0.9.1 源码示例。只需 USB，用 `set_color()` 和 `set_rgb()` 控制板载灯。 |
| [23_ai_jobs.py](23_ai_jobs.py) | SDK 0.9.1，电脑提交一次文字任务、查询并等待；超时保留任务号和已显示段号继续读取。可填已有任务号恢复，不需要串口。 |
| [24_ai_record_control.py](24_ai_record_control.py) | SDK 0.9.1，实际采集麦克风；第一轮取消且不上传，第二轮上传并显示识别文字/回答，`play=False` 无需功放。 |
| [25_program_pages.py](25_program_pages.py) | SDK0.10.0 / 固件0.9.0：自定义Python函数构建三页，共享后台整数，主流程切页；保存并启用后复位独立运行。 |
| [26_default_pages.py](26_default_pages.py) | 同上：显式生成默认三页，替换第2页、追加第4页，再编排主流程；不修改原robot.pages页面包。 |
| [27_restore_defaults.py](27_restore_defaults.py) | SDK0.10.1 / 固件0.9.1。默认只读查询；改ACTION后清课程数据并重启，KEEP_WIFI/BOOT_ORIGINAL分别选择保留网络或启动原教学镜像。 |
| [28_ai_pages_clock.py](28_ai_pages_clock.py) | SDK0.11.0 / 固件0.10.0。默认打印模型；--run保存网络、NTP与新Program，自动两次文字提问、四页实时切换、板端跨页秒数和分段回答播报；旧Program备份到报告目录。 |
| [29_wireless_setup.py](29_wireless_setup.py) | SDK0.12.0.dev0 / 固件0.11.0-dev主从角色：ESP-NOW只读状态或显式保存配对；两端同密钥/信道，保存后手动复位。 |
| [30_wireless_gpio.py](30_wireless_gpio.py) | 同上：主机USB控制从机外接GPIO，顶部TEST分别选LED、按钮、ADC1或PWM；会实际改变输出，两种承载共用。 |
| [31_wireless_lan_setup.py](31_wireless_lan_setup.py) | 同上：局域网只读状态、显式保存对端IPv4/密钥/端口，或USB配网；configure后复位再wifi，使用本机环境变量。 |
| [32_wireless_info.py](32_wireless_info.py) | SDK0.12.0.dev1 / 固件0.11.0-dev.1：默认只读查询角色、MAC与路由器IP；SHOW_ON_SCREEN可复用已保存接线显示15秒，不固化页面。 |
| [33_wireless_wifi_ip.py](33_wireless_wifi_ip.py) | 同上：隐藏输入密码配网，确认saved+connected+非空IP后打印成功；可用已保存屏幕显示15秒。 |
| [34_wireless_pair.py](34_wireless_pair.py) | 同上：填两COM及MODE，自动读MAC/联网IP、生成共同密钥仅存两板；双端成功后显式退出维护，手动RESET生效。 |
| [35_wireless_led_mac.py](35_wireless_led_mac.py) | SDK0.12.0.dev2：已配对后用NOW与从机(1)，只填SLAVE_MAC，ESP-NOW板载绿灯闪三次；AUTO要求唯一USB串口。 |
| [36_wireless_led_ip.py](36_wireless_led_ip.py) | SDK0.12.0.dev2：已配对后用ip1与从机(1)，只填SLAVE_IP，LAN板载蓝灯闪三次；核对选组，不自动改配对。 |
| [37_wireless_external_led.py](37_wireless_external_led.py) | 同上：可选从机外接LED，填MAC/IP与实际空闲GPIO（默认12），两模式共用。 |
| [38_short_pair_now.py](38_short_pair_now.py) | SDK0.12.0.dev2 / 沿用固件0.11.0-dev.1：双USB用NOW(index=1)、同码和配对(1)保存双方；成功后显式start，关闭后手动RESET，不自动复位或重试。 |
| [39_short_pair_lan.py](39_short_pair_lan.py) | 同上：双USB准备ip1/ip2等独立RAM预设，选组1与同码配对；16槽不是1对多，只有所选组写现有单peer固件。 |
| [40_wireless_screen.py](40_wireless_screen.py) | SDK0.12.0.dev3 / 两板固件0.11.0-dev.4：主机按ip1与从机(1)无线切换已保存home/status页、更新文字，最后直接清屏写字；复用从机ST7735s 160×128接线，不保存页面或Program。 |
| [30_sd_probe.py](30_sd_probe.py) | 本次源码SDK/教学固件及sd_probe能力。按当前PCB四位SDMMC1/8/13/2/9/12、CD5进行卡初始化、容量和首扇区只读CRC32测试；20MHz，结束释放引脚，不写卡/格式化/挂载文件系统。 |
| [31_sd_media.py](31_sd_media.py) | 本轮源码SDK/教学固件及sd_files能力。在新测试目录独占写入BMP/TXT/WAV，读回SHA256，再经电脑中继显示图片、中文文字与音频元数据。SD1/8/13/2/9/12/CD5；TFT10/11/RST7/DC21/CS14/BL6，ST7789 240×320、rotation1。不覆盖/删除/格式化，不播Codec声音，资产留卡。 |
| [Wi-Fi 屏幕真机测试](../../tests/wifi/README.md) | 测试入口在 `tests/wifi/`，复用板上 Wi-Fi 和屏幕接线，实时显示名称、IP 和北京时间 |

逐项用途、短代码、参数解释和常见问题见 [开发指南](../../docs/开发指南.md)。后续新增功能同时更新该指南与本表；上述文件可单独复制，所有IO按实际接线调整。

SD媒体测试使用当前PCB明确接线，不依赖本机素材文件或配置窗口；显示由电脑解码后发送，不是脱机执行。软件owner为空不证明焊接线路电气空闲；[PCB引脚说明](../../docs/PCB引脚占用与复用说明.md)仅给可行性判断，本轮不执行引脚复用或模式切换。

媒体测试不做现场拔插：文件操作/清理首次观察到CD拔卡后锁存NO_CARD，插回卡也需成功release后重新mount，不继续旧上传。清理失败保留owner；未观察到的瞬间拔插不能保证检测，异常可能留部分文件，不自动删除/重发，不构成热插拔无损或掉电耐久测试。

音频功能要求教学固件0.5.0；旧固件会明确报不支持，不模拟成功。默认接线来自原项目但不是强制接口。INMP441的SD是**音频数据输出**，接ESP32 din；MAX98357A的DIN接ESP32 dout，功放SD/EN是**关断控制**，不是数据。换线先维护、断电。麦克风L/R接地选left；若接高电平，set中改mic_channel="right"。

电平统计只能帮助定位全零、削顶等数据问题，不证明实际收音/播放质量。功放需要匹配的供电和扬声器；BTL扬声器输出不能把任一端直接接GND。仅传图/音频回执不等于实物验收。关闭程序会停止运行输出；sd=-1时软件不能保证功放物理断电。

本地和云端统一数据对象是AudioClip：固定pcm_s16le/16000Hz/mono/16bit/little。WAV只是在电脑存文件的容器。URL接口仅下载明确提供的WAV或显式声明的原始PCM，不做语音识别、聊天、TTS或MP3解码，也不会自动访问旧云服务。

Program只保存允许的设备流程。25～26的页面函数在电脑构建时执行一次，板上保存绘图数据及变量定义，不执行Python函数，也不把电脑Turtle、音频、图片或AI一起固化。save默认loop=False/autostart=False；示例12/14明确选择True。schema2的loop=False保持当前页及后台变量，schema1有限流程仍结束清理。变量运行值只在RAM，不每周期写NVS，start/重启回初值。连接普通Robot会接管停止固化；只读连接不接管；close不自动恢复，下次重启按enabled策略执行。基础固化需0.6以上固件，新页面需0.9.0能力；以后修改支持流程只需重新save。见 [程序固化](../../docs/开发指南.md#15-程序固化通电后独立运行)、[固化页面与变量](../../docs/开发指南.md#program-pages) 和 [本地固件恢复](../../docs/教学固件本地恢复.md)。

`flow.pages` 最多8页、8变量，页面绘图与主流程共用3072字节/64步骤预算；`robot.pages` 是另一个最多4页、32控件的页面包。25～26默认仅构建并打印模型；改为`ACTION='save'`时才会备份并替换单个保存Program；不会因此更新固件、重写分区或发布内容。屏幕位置、颜色、字段擦除与断电独立运行仍需目标实板观察。


29～40仅属于 `codex/wireless-multidevice` 开发分支，教学 `main` 保持原基线。简单入口见[无线灯光与屏幕测试](../../tests/wireless/README.md)：32查询 → 38（NOW）或39（LAN）双USB简写配对 → 关闭并手动RESET → 35/36用NOW/ip1与从机(1)闪灯，或40无线切页/发文字；旧34配对流程保留。LAN先33配网，当前运行ESP-NOW时先31显式配置LAN模式与规划/实际IP并复位。首次双端认证需要两个COM，不能单填目标地址完成；配对后电脑只接主机、唯一USB候选时才可AUTO。

32/33可选屏幕显示复用保存映射15秒，不改线、不保存脱机页；USB控制脚本退出后再无线测试。当前远端保留GPIO、ADC1、PWM和板载RGB，并增加受限屏幕运行时接口；不开放舵机/音频/配置/恢复/Program，从机已有映射继续占脚。34/38/39在双方保存成功后显式start退出维护，配对API本身和其余控制测试不静默改维护或配对。前轮dev1 native全回归、SDK运行269项（跳过1项）、配置20项、编辑器6项、独立环境27项无线/例程focused检查、9项例程流程检查、全部portable36文件AST与文档链接通过，独立RGB协议/双端配对审查无阻断项；master/slave目标编译与源码/SHA256核对通过，当轮standalone未重编。各轮实际无线HAL及实板/实物状态分别见[验证表](../../docs/多设备无线主从测试.md#验证记录)，不以回执代替灯光、屏幕、波形或电压验收。

当前示例需在新分支独立 `.venv` 安装editable SDK0.12.0.dev3并确认本src路径，pyserial使用3.5，教学SDK0.11.0不变。编辑器选该工作目录 `.venv/Scripts/python.exe`；从新分支根目录可运行 `./.venv/Scripts/python.exe examples/portable/40_wireless_screen.py`。不要使用教学main仍为SDK0.11.0的解释器运行新脚本。

40顶部的主机COM、从机IP、页面ID和文字控件ID按本作品设置；仅选已配对目标，不自动改配对。当前推荐两板dev.4修正冷屏预算，LAN v2最低dev.3，不能与LAN v1混用；屏幕白名单虽自dev.2提供，不代表能与新LAN互通。两板均需新版 `wireless_display=true`，复用已保存屏幕映射和页面。每次pages.show清除RAM文字覆盖，pages.text/set_text只更新当前页已有文字控件，不写页面文件或Program。display.clear仅清画面，不是pages.clear。无线端不提供接线配置、图形/图片传输、页面上传/下载/删除/开机策略；退出/stop/租约到期释放显示，默认页按原设置恢复，关闭默认页时背光可能灭，不自动固化本次画面。dev.4给show/text/begin/close的总交换预算1800ms，其余1000ms；超时不自动重试或降级。详见[屏幕说明](../../docs/开发指南.md#wireless-screen)。

2026-12-06本轮COM5主/COM4从均为dev.4、SDK0.12.0.dev3，默认USB2秒的LAN实板检查17项通过：冷/热切页、两页中文命令、直接显示、40次查询、60秒保持与退出释放；配置、保存页面和Program策略保持。用户原话“切页和中文正常”，仅作为本块ST7735s 160×128的人工确认，协议physical_verified=False保持原义；ESP-NOW、其他屏幕、引脚电气、退出/断链光学及实际断电未确认。完整结果见[验证表](../../docs/多设备无线主从测试.md#验证记录)。

以下为前轮dev2检查记录，不替代本轮屏幕验证。

前轮dev2最终SDK运行290项OK（跳过1项），配置20项、编辑器6项、focused48项（20简写+18无线+10例程）、全部38个portable文件AST及文档链接/diff检查通过，独立审查无阻断项。该轮仅电脑API改变，沿用此前0.11.0-dev.1两角色产物/分区，无需重编、当轮未重编固件。NOW/index和ip1～ip16只设各组独立RAM预设，不改板端配对或本机静态IP。同组最后NOW/IP设置决定mode并保留该组key。配对码在同一组生成一次供两端共用；配对默认组1，不从NVS补全，仅完整所选组才写一次配置并消费该组码，其他组码不变；发送尝试后阻止同对象再次配对()/pair或开节点（原wireless.configure兼容保留），close、手动RESET、重连后再从机(组号)。现固件只有一个peer/活动从机，16组不是1对多；组号/地址不匹配不能自动转控旧peer，旧wireless接口保留。


[41_wireless_indicator.py](41_wireless_indicator.py)在本地USB分别保存主从持续互通指示，默认RGB绿常亮、应用交互蓝短闪、离线灭；可改高有效GPIO灯，具体COM与引脚在顶部填写。需要SDK0.12.0.dev4、两板dev.5；默认off，配置后退出Python仍持续探测。系统灯资源专用，普通LED/GPIO实验先off；不会清保存页面或Program。新增验证结果见[连接灯测试](../../docs/多设备无线主从测试.md#wireless-indicator-test)。


[41例程](41_wireless_indicator.py)的自选颜色参数需要SDK0.12.0.dev5/固件dev.6：CONNECTED_COLOR/TRAFFIC_COLOR分别填原LED颜色名或0～32的RGB tuple；名称采用BRIGHTNESS，tuple为绝对通道，不二次缩放。默认仍绿常亮/蓝交互，GPIO无彩色。新颜色能力在两板进入维护前检查，失败不会自动启动。


dev.6已完成两板app-only升级/校验、自选黄/紫、32轮交互、重启保持和恢复默认绿/蓝；用户确认黄常亮/紫闪正常。配置/Program完整校验与页CRC保持，全native、SDK343项/跳过1项及三角色编译/交叉审查通过。GPIO电气、ESP-NOW和实际断电仍另验，所有物理反馈独立于physical_verified=False。


分布式SDK0.13.0.dev0/统一固件0.12.0-dev.0新增[42软件设置角色](42_unified_wireless_roles.py)、[43双向请求与事件](43_bidirectional_events.py)。两板使用同一BIN，填COM5/4，复用原配对；只做通信回执，不展示灯/屏幕效果。完整参数、迁移和验证见[说明](../../docs/分布式控制.md)。


本轮42/43已在COM4/5真实运行：同BIN、主从热切、42轮并发双向查询、主动事件/队列与重启保持通过。两板最终COM5主/COM4从，原灯/屏幕/Program配置保持，不做效果展示。已知首轮栈/epoch问题已修并重测，证据与限制见[最终记录](../../docs/分布式控制.md#最终实板与交付记录2026-12-06)。

新增 [44_wireless_screen_interactive.py](44_wireless_screen_interactive.py)，使用 SDK0.13.0.dev0 和统一固件0.12.0-dev.0。只通过主机 COM5 USB 输入文字，复用已保存配对无线控制 COM4 屏幕；不改配对、接线、页面包或 Program。在当前分支根目录运行：

```powershell
.\.venv\Scripts\python.exe examples/portable/44_wireless_screen_interactive.py
```

默认显示两行 `1234`、`9999`；继续在 `发送文字>` 输入内容并回车，输入字面量 `\n` 可换行，`/q` 或 Ctrl+C 退出。也可加 `--port COM5 --text '你好\n同学' --hold 10`，显示十秒后退出。文字为 1～192 个 UTF-8 字节，不自动折行；保持脚本运行供观察，退出释放屏幕，仅原默认页启用时恢复该页；接管停止正在运行的 Program，退出不自动重启，保存策略保持，本次文字不固化。无需同时打开 COM4 控制会话。2026-12-06 已获 COM5→COM4 LAN 指令回执，用户确认“两行显示正常”；协议 `physical_verified=False` 保持不变。完整说明见[交互文字测试](../../docs/分布式控制.md#交互屏幕文字测试)。

44新增方向命令需 SDK0.13.0.dev1 / 两板同BIN固件0.12.0-dev.1 和双方 `display_rotation` 能力：`/p` 使用顶部 `PORTRAIT_ROTATION=0`、`/l` 使用 `LANDSCAPE_ROTATION=3`，均可按安装朝向修改；`/r0`～`/r3`直接指定方向，`/r`查询。切换后重画最后成功文字；`--rotation 0` 可选初始方向，省略时保留保存方向并兼容原文字能力。ST7789 240×320的0/2为240×320、1/3为320×240；ST7735S仍支持0/2 128×160、1/3 160×128。切换清屏、不自动重排，不写保存方向/页面/Program，退出使用保存方向，默认页按原启用策略决定。

当前COM4实际屏幕由用户说明为ST7789 240×320 7针，本地另行保存了正确面板/invert=True/默认方向3，原引脚与亮度60保持（revision29）；用户确认竖0正常、横1倒置、横3朝向正确。因此本屏 `/p`、`/l` 默认0/3，省略 `--rotation` 下次直接使用正确横屏。型号并非自动检测，首轮ST7735S profile的回执不是实物尺寸识别。旧160×128页面/Program字节与策略保留，不缩放、不改Program自带映射；本轮只实时Python控制。实物确认单列且physical_verified=False不变，见[本轮验证](../../docs/verification.md)与[完整合同](../../docs/分布式控制.md#运行时横竖屏与44交互命令)。
- [52_board_camera.py](52_board_camera.py) 使用专用 CAM 固件取图，在电脑预览并通过 GPIO48 显示通信状态。
- [53_camera_web.py](53_camera_web.py) 查询 CAM 板的脱机网页地址，或通过 USB 保存开关。默认查询只读。
- [54_board_web.py](54_board_web.py) 查询通用 N16R8 板的 IP，配置相机引脚、网页布局和浏览器编辑权限。默认查询只读。
- [55_camera_relay.py](55_camera_relay.py) 在电脑浏览器选择预览帧率。用 `--format jpeg` 直通原生 JPEG，或用 `--format rgb565-stream` 从支持的 CAM 持续读取 RGB565。两个长连接选项使用当前分布式 SDK。原有 RGB565 转 PNG 和 `--photo` 仍支持标准库模式。 [启动方式](../../docs/CAM视觉节点.md#浏览器帧率与-rgb565-长连接)
- [56_ov3660_test.py](56_ov3660_test.py) 检查 OV3660 的 PID、JPEG 和 RGB565，支持 USB 或 Wi-Fi 取帧及 PNG 样张。通过例程 54 的 `--sensor ov3660` 可在通用固件上另行保存型号预设。

通用固件 dev.13 可先用 54 查询板载 IP，再打开网页直接从相机组件选择 JPEG 或 RGB565。使用 `56_ov3660_test.py --transport wifi --format jpeg --count 5` 可在 USB 控制会话中测试原生 JPEG 连续回传。 [板载 JPEG 预览](../../docs/CAM视觉节点.md#网页-jpeg-预览)

- [57_camera_jpeg_photo.py](57_camera_jpeg_photo.py) 从 dev.14 的板载 IP 下载选定分辨率的原生 JPEG，用 Pillow 校验图片的实际像素尺寸。可用 `--camera-ip` 取帧或通过 USB 只读查询地址。 [可选档位](../../docs/CAM视觉节点.md#高帧率预览与分档下载)
- [58_camera_display.py](58_camera_display.py) 用接收板的 USB 串口保存 CAM 板 IPv4 与 JPEG 或 RGB565，支持只读查询和定时测量刷屏帧数。dev.16 可加 `--mirror-x` 校正左右镜像。可用 `--benchmark` 测本地全屏写入速度，dev.20 在 ST7789 上可加 `--spi-mhz 15` 单测新档。用 `--spi-mhz 15 --watch 20` 保存该档并采样实际投屏，恢复原档可填 12。保存后两板直接通过 Wi-Fi 联动。 [配置与接线](../../docs/N16R8通用固件与板载网页.md#另一块-esp32-直接显示)
- [59_camera_jpeg_stream.py](59_camera_jpeg_stream.py) 只读测量 dev.19 CAM 的 JPEG 长连接，核对长度、序号和 CRC32，输出首帧时间与持续帧率。可直接填写 CAM IPv4 或由 SDK 通过 USB 查询。
- [60_standalone_voice.py](60_standalone_voice.py) 默认只读查询通用固件 dev.21 的板端语音助手，使用 `--enable` 保存服务器、协议、密钥与接线。`--disable` 清除助手配置。配置完成后可用独立电源和 Wi-Fi 运行。 [接线与各协议示例](../../docs/ESP32脱机语音助手.md)
- [61_standalone_voice_test.py](61_standalone_voice_test.py) 是语音助手最短示例。顶部填写板子与网关配置，默认只读。把 `SAVE_CONFIG` 设为 `True` 可通过 USB 保存配置。 [测试步骤](../../docs/ESP32脱机语音助手.md#测试按键屏幕与整轮问答)
- [63_board_vision.py](63_board_vision.py) 用 CAM 的板载摄像头取图，在电脑识别类别、手势或自训朝向及颜色。 `--once` 返回一个 JSON，`--screen-port COM4` 将结果显示到另一块板已配置的屏幕。 [运行方式与参数](../../docs/Python识别函数.md#板载摄像头与电脑识别)
- 63 号例程加入 `--live-screen` 时，兼容的屏幕板直接通过 Wi-Fi 拉取 JPEG，USB 只传底部识别文字。 [固件能力要求](../../docs/固件安装与版本兼容.md)

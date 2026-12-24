# 可复制到其他电脑的SDK示例

## 基础 I/O、总线与反馈示例

| 文件 | 用途 |
|---|---|
| [64_ultrasonic.py](64_ultrasonic.py) | USB 实时测距，需 `ultrasonic` 固件能力。按板修改 TRIG/ECHO，5V 模块的 ECHO 先降至 3.3V 逻辑。 |
| [65_gpio_modes.py](65_gpio_modes.py) | 选择上拉、下拉、推挽或开漏实验并按注释接线。`initial` 和开漏需要 `gpio_extended_output` 固件能力。 |
| [66_pwm_frequency.py](66_pwm_frequency.py) | 带限流电阻的外接 LED，演示 25 kHz、小数占空比和 8 μs 脉宽。需 `pwm_configurable` 固件能力。 |
| [67_peripheral_buses.py](67_peripheral_buses.py) | 三选一测试 I²C、SPI 回环、UART 回环；需对应固件能力与显式 `--run i2c/spi/uart`。 |
| [68_camera_feed.py](68_camera_feed.py) | 使用已有 CAM 的 HTTP 端点读取局域网 JPEG，显式启用后返回一张 `Frame`。 |
| [69_two_board_usb.py](69_two_board_usb.py) | 显式选择两个 USB 串口并行亮灯，报告电脑收到回执的时间差。无线另见 [归档路径](../../docs/开发指南.md#05-多设备联动)。 |
| [70_camera_feedback.py](70_camera_feedback.py) | CAM → 电脑视觉 → 连续帧门控 → 短时 RGB 反馈，默认不联网。 |
| [71_motor_encoder.py](71_motor_encoder.py) | `--read` 手转读正交编码器，`--motor` 才驱动接至独立驱动器的低压电机。 |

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
| [29_session_pins.py](29_session_pins.py) | SDK0.12.0 / 固件0.11.0及session_pin_claims。无屏幕时GPIO4作普通输出，展示GPIO与舵机会话声明的双向冲突；不移动舵机、不改持久接线。 |
| [30_sd_probe.py](30_sd_probe.py) | 本次源码SDK/教学固件及sd_probe能力。按当前PCB四位SDMMC1/8/13/2/9/12、CD5进行卡初始化、容量和首扇区只读CRC32测试；20MHz，结束释放引脚，不写卡/格式化/挂载文件系统。 |
| [31_sd_media.py](31_sd_media.py) | 本轮源码SDK/教学固件及sd_files能力。在新测试目录独占写入BMP/TXT/WAV，读回SHA256，再经电脑中继显示图片、中文文字与音频元数据。SD1/8/13/2/9/12/CD5；TFT10/11/RST7/DC21/CS14/BL6，ST7789 240×320、rotation1。不覆盖/删除/格式化，不播Codec声音，资产留卡。 |
| [Wi-Fi 屏幕真机测试](../../tests/wifi/README.md) | 测试入口在 `tests/wifi/`，复用板上 Wi-Fi 和屏幕接线，实时显示名称、IP 和北京时间 |

逐项用途、短代码、参数解释和常见问题见 [开发指南](../../docs/开发指南.md)。后续新增功能同时更新该指南与本表；上述文件可单独复制，所有IO按实际接线调整。

SD媒体测试使用当前PCB明确接线，不依赖本机素材文件或配置窗口；显示由电脑解码后发送，不是脱机执行。软件owner为空不证明焊接线路电气空闲；[PCB引脚说明](../../docs/PCB引脚占用与复用说明.md)仅给可行性判断，本轮不执行引脚复用或模式切换。

媒体测试不做现场拔插：文件操作/清理首次观察到CD拔卡后锁存NO_CARD，插回卡也需成功release后重新mount，不继续旧上传。清理失败保留owner；未观察到的瞬间拔插不能保证检测，异常可能留部分文件，不自动删除/重发，不构成热插拔无损或掉电耐久测试。

SDK0.12.0配合固件0.11.0时，display/servo.set只声明本次会话，不再写持久接线；audio.set同样按当前占用检查。正常关闭程序后临时声明释放，历史参数不挡新的GPIO实验。原子set不主动进入维护、不停无关输出，失败先报RESOURCE_CONFLICT；旧固件仍沿用维护/持久映射预占流程。开机页面只在用户明确启用后按已连接屏幕工作。

音频功能要求教学固件0.5.0；旧固件会明确报不支持，不模拟成功。默认接线来自原项目但不是强制接口。INMP441的SD是**音频数据输出**，接ESP32 din；MAX98357A的DIN接ESP32 dout，功放SD/EN是**关断控制**，不是数据。换线先维护、断电。麦克风L/R接地选left；若接高电平，set中改mic_channel="right"。

电平统计只能帮助定位全零、削顶等数据问题，不证明实际收音/播放质量。功放需要匹配的供电和扬声器；BTL扬声器输出不能把任一端直接接GND。仅传图/音频回执不等于实物验收。关闭程序会停止运行输出；sd=-1时软件不能保证功放物理断电。

本地和云端统一数据对象是AudioClip：固定pcm_s16le/16000Hz/mono/16bit/little。WAV只是在电脑存文件的容器。URL接口仅下载明确提供的WAV或显式声明的原始PCM，不做语音识别、聊天、TTS或MP3解码，也不会自动访问旧云服务。

Program只保存允许的设备流程。25～26的页面函数在电脑构建时执行一次，板上保存绘图数据及变量定义，不执行Python函数，也不把电脑Turtle、音频、图片或AI一起固化。save默认loop=False/autostart=False；示例12/14明确选择True。schema2的loop=False保持当前页及后台变量，schema1有限流程仍结束清理。变量运行值只在RAM，不每周期写NVS，start/重启回初值。连接普通Robot会接管停止固化；只读连接不接管；close不自动恢复，下次重启按enabled策略执行。基础固化需0.6以上固件，新页面需0.9.0能力；以后修改支持流程只需重新save。见 [程序固化](../../docs/开发指南.md#15-程序固化通电后独立运行)、[固化页面与变量](../../docs/开发指南.md#program-pages) 和 [本地固件恢复](../../docs/教学固件本地恢复.md)。

`flow.pages` 最多8页、8变量，页面绘图与主流程共用3072字节/64步骤预算；`robot.pages` 是另一个最多4页、32控件的页面包。25～26默认仅构建并打印模型；改为`ACTION='save'`时才会备份并替换单个保存Program；不会因此更新固件、重写分区或发布内容。屏幕位置、颜色、字段擦除与断电独立运行仍需目标实板观察。
## SDK0.13.0 AI协同示例（本地未发布）

32—37默认离线演示，显式`--run --port COMx`才读取或控制真实硬件；顶部COM/IO按本板修改。直接导入安装的`ai_robot`，不依赖配置窗口、`_board`或固定盘符。模型示例使用演示数据时明确标注，不把成绩当作真实准确率。硬件需要教学固件0.11.0临时引脚能力；本轮不需修改固件。

| 文件 | 真实运行路径 |
| --- | --- |
| [32_knn_hardware.py](32_knn_hardware.py) | ADC→KNN→RGB；`--model`可加载个人模型。 |
| [33_sound_hardware.py](33_sound_hardware.py) | 板端两秒录音→显式PCM转换→Sound KNN→RGB；需SDK`[sound]`。 |
| [34_text_hardware.py](34_text_hardware.py) | 本地文本类别→公布的类别提示颜色，不直接执行输入指令。 |
| [35_knowledge_hardware.py](35_knowledge_hardware.py) | 离线检索摘录→真实屏幕，不调用大模型。 |
| [36_robot_hardware.py](36_robot_hardware.py) | 离线计划→整批校验→RGB/已标定舵机。 |
| [37_agent_hardware.py](37_agent_hardware.py) | 真实ADC上下文→有限计划→传感器/RGB/屏幕；不自主循环。 |
| [38_vision_contract.py](38_vision_contract.py) | 测试帧与测试检测，只验证扩展接口，无真实识别或设备动作。 |

用法与错误边界见[AI接口说明](../../docs/AI实验与硬件协同.md)，结果须区分命令回执与实物确认。关闭程序会释放本会话输出；中途失败不自动重放动作。

## SDK0.14.0 新增资源短例（本地未发布）

以下39—43默认只在电脑使用合成数据；44默认只生成建议，明确指定`--run`且本人确认后才执行真实灯光。均直接导入`ai_robot`，不依赖工程配置、安装路径或`_board`。

| 文件 | 用途 |
| --- | --- |
| [39_image_training.py](39_image_training.py) | 合成图像→分组训练→ROI/拒识→NPZ往返。 |
| [40_model_evaluation.py](40_model_evaluation.py) | 不均衡准确率/宏F1对照与验证集选K。 |
| [41_vision_rules.py](41_vision_rules.py) | 合成HSV→原图框契约，明确无置信分数。 |
| [42_gesture_training.py](42_gesture_training.py) | 合成关键点→按组划分→KNN与拒识→候选动作。 |
| [43_multimodal_evidence.py](43_multimodal_evidence.py) | 图像/声音证据→模板汇总与文字提示，不调用服务。 |
| [44_evidence_hardware.py](44_evidence_hardware.py) | 静态视觉报告→可审阅灯光建议→现有执行器。 |

依赖、文件格式、返回/错误与待核验项目见[融合说明](../../docs/新增实验融合说明.md)。

## SDK0.16.0 直接Python函数与电脑预览

[45_image_function.py](45_image_function.py)、[46_gesture_function.py](46_gesture_function.py)直接由Python启动，调用识别函数、取得字典并弹出电脑画面/类别/分数窗口，再用自己的if操作图片/文字/RGB。Q/Esc或窗口X退出，等待使用preview_wait保持响应。运行会打开电脑摄像头与COM4；7P ST7789按GPIO4/5/15/7/6、rotation3配置，按自己的套件改顶部参数。不用SD、CMD或配置窗口，不保存Program。

模型与资源管理见[函数API](../../docs/Python识别函数.md)。结果图片用完close，with释放模型/相机与Robot；仅本地模拟/模型加载检查通过，真实套件效果待观察。
# 统一SDK补充：采集、训练与课堂窗口

SDK0.18.0自带32—53号示例。调用`from ai_robot import copy_examples`后用`copy_examples('我的AI示例')`复制，默认保留已有文件。低年级直接运行50号窗口，高年级依次参考47、48、49号。52和53号用包内模型显示电脑预览。安装和操作见[统一SDK说明](../../docs/可视化训练与统一SDK.md)。

| 示例 | 运行效果 |
| --- | --- |
| 47_image_collect.py | 代码调用摄像头，标注保存本地照片，按次采集分组。 |
| 48_image_train.py | 读取自己的数据集，训练并导出课堂NPZ。 |
| 49_custom_image_function.py | 加载课堂模型、电脑弹窗、if判断后操作7P屏幕。 |
| 50_visual_classroom.py | 直接打开可视化图像训练课堂。 |
| 51_bundled_examples.py | 将SDK附带示例复制到当前目录，不执行设备动作。 |
| [52_image_preview.py](52_image_preview.py) | 使用电脑摄像头和随包安装的模型，显示图像分类。 |
| [53_gesture_preview.py](53_gesture_preview.py) | 使用电脑摄像头和随包安装的模型，显示手势类别和关键点。 |


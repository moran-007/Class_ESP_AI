# AI小创客SDK函数说明、配置与示例 V0.6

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

普通电脑可用[一条安装指令](跨电脑安装与直接导入_V0.5.md)同时安装SDK、十二课堂和全部Python依赖，允许系统Python全局安装，导入方式和下列API不变；无需先拉取仓库或使用本项目环境。

SDK0.18.0随包安装图像与手势预训练模型。`Vision()`默认使用包内文件，也可通过`model_dir`或`AI_MAKER_MODEL_DIR`覆盖。图像和手势的电脑预览分别见[52号](../examples/portable/52_image_preview.py)和[53号](../examples/portable/53_gesture_preview.py)示例。

## SDK0.17.0统一课堂、图像采集与模型训练

| 接口 | 参数、返回与行为 |
| --- | --- |
| `open_lab(name='image',*,workspace=None)` / `open_labs(*,workspace=None)` | 主线程显式打开一个实验或图形选择窗口，关闭后返回；不主动打开设备。 |
| `ImageTrainer(root=None,*,camera=0)` | 持有学习数据目录，省略root用当前目录AI_Maker_Training；构造不打开相机，with/close释放相机；add保存标注图像，capture采集，train导出同一课堂NPZ模型。 |
| `trainer.add(image,label,*,source='import',group=None)` | 保存标注样本；图像输入复用图像Dataset要求，调用者仍拥有原图。 |
| `trainer.capture(label,*,count=1,interval=.1,group=None,cancelled=None)` | 显式保存1～100帧，返回added/paths/group等字典，一次采集共用一个组；相机跨次复用，由with/close释放；取消保留已存样本。 |
| `trainer.train(model_path,*,report_path=None,...)` | 训练并保存NPZ，返回report；支持原图像训练参数，report_path可输出JSON。 |
| `Vision(camera=0,model_dir=None,*,image_model=None)` | 原接口兼容，指定课堂NPZ时用该模型做图像分类，无需固定图像权重；延迟加载。 |
| `ai.capture()` | 无需模型取一张独立RGB图片，由调用者close。 |
| `copy_examples(directory,*,overwrite=False)` | 复制SDK内示例，默认保留已有文件，返回实际复制的Path列表。 |

完整最短程序、配置、参数、返回/错误、数据分组与拒识限制、安装镜像及验证状态见[可视化训练与统一SDK](可视化训练与统一SDK.md)。SDK自动安装所需Python库，不自动安装系统Tk/设备驱动或下载扩展模型；所有硬件动作仍由自己的程序决定。

## SDK0.16.0直接Python识别函数与预览（本地未发布）

| 接口 | 参数、返回与行为 |
| --- | --- |
| `Vision(camera=0,model_dir=None)` | 惰性加载的本地识别对象，无Robot/窗口依赖；循环复用，with/close释放自有模型与相机。 |
| `ai.image(image=None,*,min_score=.65)` | 文件/PIL/Frame或默认相机一帧，返回label/name/score/accepted/reason/image等字典；静态捕获时间None。 |
| `ai.gesture(*,min_score=.65,stable_frames=3)` | 最多9帧求连续稳定单手，未知/低分/陈旧拒识；name提供中文。 |
| `recognize_image(image=None,*,camera=0,model_dir=None,min_score=.65)` | 一次调用并关闭模型/相机；循环推荐Vision。 |
| `recognize_gesture(*,camera=0,model_dir=None,min_score=.65,stable_frames=3)` | 一次调用稳定手势并释放自有资源。 |
| `ai.preview(result,*,title='AI识别预览')` | 首次显式调用打开电脑窗口，显示图像、类别、分数与拒识状态；关闭后False，不自动重开。只在主线程调用。 |
| `ai.preview_wait(seconds=0)` | 0～3600秒内等待并处理窗口事件；Q/Esc/X退出返回False；须先preview。 |
| `prepare_vision_models(directory=None)` / `check_vision_models(directory=None)` | 0.18.0默认校验并使用安装包内模型，显式目录可复制权重。返回文件名、路径、SHA256及valid。不同的已有文件保留并报错。 |

结果image为调用者自有PIL RGB图片，用完close；拒识label=None，candidate不作为接受结果。用途、最短示例、所有字段/错误、依赖/限制及验证见[函数说明](Python识别函数.md)。识别与自己的if分支分开，不改变原Robot/robot.ai/USB API。

## SDK0.14.0 AI学习与协同API（本地未发布）

纯核心在电脑端运行，原`Robot/robot.ai/VoiceClient`保留。统一安装`./sdk/python ./labs`后用`python -m ai_maker_labs`启动十二GUI，算法可独立导入。声音额外依赖NumPy，基础导入不加载它。完整用途、最短代码、模型格式和所有教学函数见[AI实验与硬件协同](AI实验与硬件协同.md)，主机契约见[host-ai-v1](../protocols/host-ai-v1.md)。

| 接口 | 参数、返回与行为 |
| --- | --- |
| `learning.knn.KNN(k=3)` | `fit(rows)`、`predict(adc)`返回类别/投票/邻居，`save/load`保存JSON；采样值0～4095，原三类与平票规则保留。 |
| `learning.text.LocalModel(training=None)` | 本地朴素贝叶斯，`predict(text)`返回类别/权重/特征，`save/load`保存训练语句并重建；另有`rule/classify_prompt/parse_label/batch_prompt/parse_batch`。 |
| `learning.sound` | `normalize_audio/from_audio_clip/extract`，11维KNN、`train_eval`、JSON存取；AudioClip的PCM16显式缩放，短音补零、长音截两秒。原算法合法K值保留。 |
| `learning.image` | `Dataset/Extractor/Model/train/decide`，分组图像训练、ROI与拒识；NPZ兼容schema1/2，无pickle。 |
| `learning.vision` | `Settings/ColorDetector/YoloDetector/to_perception`，原图坐标检测；HSV无置信分数，可选本地权重不自动下载。 |
| `learning.gesture` / `gesture_camera` | 关键点特征、分组KNN与拒识；合成演示和可选真实MediaPipe输入分别标记。 |
| `evaluation` / `evaluation_adapters` | 混淆矩阵、逐样本拒识、历史报告和已有KNN模型评价；未定义指标为None，来源显式声明。 |
| `multimodal` | 结构化证据、模板摘要、文字网关提示与可选本机图像输入；不推断音画同步。 |
| `hardware_learning` | ADC/声音/静态报告生成有限动作建议；不建立串口、不自动执行、不把历史报告变成实时帧。 |
| `knowledge` | `retrieve(documents, question, top_k=3)`返回原文命中；`build_prompt/format_hits/offline_answer`与显式偏好校验，不是Embedding或自动长期记忆。 |
| `planning` / `agent` | 严格JSON、离线计划、上下文和虚拟执行；Agent允许5工具、单轮最多4动作，不自主循环。 |
| `lab_gateway.Gateway` | 复用现有VoiceClient，字符串返回兼容，保存`last_job_id`；`resume(job_id)`只恢复等待，取消不撤销服务器任务。 |
| `HardwareBindings(...)` | 舵机逻辑名/限值、ADC引脚、screen、文字位置/亮度、可选交互`page_id/text_index`；不配置或抢占引脚。 |
| `ActionExecutor(robot, *, bindings=None, allowed_tools=..., max_age=30)` | 只使用注入Robot，`prepare/preview`查询并整批检查；`execute(ticket, confirmed=True)`单次顺序执行，返回ExecutionReport；`invalidate/close`失效票据，close不关闭Robot。 |
| `ExecutionReport.to_dict()` | `ok/steps/error/physical_verified=False`；步骤为未发送、已回执、失败、结果未知，不承诺目标达成或硬件事务回滚。 |
| `ClassificationResult` | 类别、分数、分数语义、来源、模型；投票占比不当作校准概率。 |
| `Frame/Detection/PerceptionResult/VisionProvider` | 有界原图像素、原图坐标框、有限分数及帧时间，`is_fresh()`检查时效；Provider实现`predict(frame)`，不隐式提供摄像头/模型。 |

新增模块的逐项参数、最短示例、返回/错误、文件格式、依赖、限制与状态见[融合说明](新增实验融合说明.md)。

配置、最短代码和返回示例见[开发指南本节](开发指南.md#ai-host-sdk)。`ValueError`表示格式/维度/模型种类、映射或票据不合法，缺能力抛`UnsupportedCapability`，会话丢失抛`ConnectionLostError`；执行中超时标unknown且停止后续，不重发。严格模型读取拒绝重复键、非有限值、过大文件/样本和错误维度；保存原子替换，保留合法旧格式。真实动作例32—37须显式`--run`；38只检查视觉契约。实现、自动化与实物结果分别记录，见[验证记录](verification.md)。

## SD 测试文件 API 与媒体显示（本次未发布扩展）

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

## SDMMC 只读探测 API（本次未发布扩展）

需要本次源码 SDK 及声明 `sd_probe=true` 的教学固件。当前 PCB 以参考项目 `hardware_pins.h` 为准：SD 四位 `CLK1/CMD8/D0=13/D1=2/D2=9/D3=12/CD5`；屏幕使用 `SCLK10/MOSI11/RST7/DC21/CS14/BL6`。完整接线及最短程序见 [SD指南](开发指南.md#sd-卡只读探测本次未发布扩展) 和 [PCB测试配置](SD卡测试与接线.md)。

| 接口 | 参数、返回与行为 |
|---|---|
| `robot.sd.probe(*, clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5, frequency_khz=20000)` | 控制会话内单次探测；六根总线 GPIO 须为互异、有效且非保留的整数，CD同样互异，实际未接检测时才允许 `cd=-1`；频率为整数400～20000kHz，固定四位。卡检测低有效；卡初始化后用DMA内存读第0扇区、算CRC32并释放引脚；返回下述报告，不写卡、不挂载文件系统、不保存配置。 |
| `robot.sd.status()` | 无参数；读取上次缓存报告，不刷新CD或操作GPIO，可用于只读Robot。 |
| `robot.sd.release()` | 无参数；控制会话内重试释放SDMMC和遗留GPIO，成功返回更新报告；失败抛 `DeviceError(code="HARDWARE_ERROR")`并保留故障占用，可查询status，不能复用相关引脚。 |

三者返回字典：`tested:bool`、`present:bool|None`、`initialized/read_ok/cleanup_ok/pins_claimed:bool`、`card_type`、`capacity_bytes:uint64`、`sector_size:uint32`、`sector0_crc32:uint32`、`error:str`、`pins`、`frequency_khz`、`bus_width=4`、`filesystem_mounted:bool`、`physical_verified=False`。probe结果的 `filesystem_mounted=False`，本轮文件扩展的挂载状态可为True，卸载成功为False。容量指物理卡，不能当成FAT可用空间；CRC32未与已知值比较时不能当成整卡内容验收。无卡或底层读失败通过报告的 `error` 表示，必须 `read_ok and cleanup_ok` 才算本次自动探测通过。

缺能力抛 `UnsupportedCapability`；SDK非法参数抛 `ValueError`；无效回执抛 `ProtocolError`；板端非法参数、会话、维护或占用问题返回 `DeviceError`，冲突不改已有配置。报告故障码为 `NO_CARD/SD_HOST_FAILED/SD_SLOT_FAILED/SD_INIT_FAILED/DMA_ALLOCATION_FAILED/SD_READ_FAILED/SD_CLEANUP_FAILED`。同步探测可能持续数秒，示例的 `timeout=15`只是SDK等待上限，IDF同步调用没有本项目统一总deadline。超时不表示取消，板端可能仍在执行；status是缓存，旧报告不能证明本轮完成或未执行，动作不自动重试。只读连接不能执行probe/release，动作录制及保存Program也不包含SD指令。

可复制程序：[30_sd_probe.py](../examples/portable/30_sd_probe.py)；命令行硬件检查：[05_sd.py](../tests/hardware/05_sd.py)。上一轮probe-only固件的 `sd_files=false` 不提供文件接口，本轮 `sd_files=true`另见上节；probe本身保持只读。格式化和热插拔服务仍未提供。探测的实现、自动化检查与实物确认分别见 [验证记录](verification.md#sdmmc-只读探测本次未发布扩展)，历史只读结果不推广为本轮写卡或显示通过。

当前本地为 **SDK0.12.0 / 教学固件0.11.0**。新能力 `session_pin_claims=true`按当前程序声明引脚，旧接线定义不预占；原子配置、兼容保存、错误及生命周期见第1、4、5、9节和[开发指南](开发指南.md#每个程序只申请自己使用的引脚)。本轮软件/目标编译、实板回执及实物效果分别见[验证记录](verification.md)，新版本未发布。以下0.11.0/0.10.1等段落为历史增量说明。

本地SDK0.11.0 / 固件0.10.0新增：`program.start(interactive=True)`、`program.show_page(id)`、`program.set_page_text(page_id,index,text)`、页面`display.clock(...)`及`robot.clock.configure/status/sync`。完整参数、错误、清理规则和[综合联动示例](../examples/portable/28_ai_pages_clock.py)见[开发指南](开发指南.md#ai页面计时与网络时间联动)。交互标志与文字覆盖只在RAM，时钟/Wi-Fi设置持久保存。普通start保持旧行为，AI仍由电脑调用。

历史SDK0.10.1 / 教学固件0.9.1新增 `Robot.restore_defaults(keep_wifi=False, boot_original=False)`。默认清课程数据和Wi-Fi、安排重启当前固件；成功返回四个布尔字段并本地关闭连接。`keep_wifi=True`保留网络；`boot_original=True`需要预装并验证原教学还原镜像。调用、参数、异常、重启后连接及回工作固件步骤见[开发指南](开发指南.md#restore-defaults)和[本地恢复](教学固件本地恢复.md)。

历史固件0.9.0 / SDK0.10.0引入固化页面；导入名仍为 `ai_robot`、USB协议仍v1。公开旧版[0.9.0](https://github.com/moran-007/Class_ESP_AI/releases/tag/v0.9.0)保留。固化页面需要 `standalone_page_program=true`；完整示例见[开发指南](开发指南.md#program-pages)，本地安装与回退见[教学固件恢复](教学固件本地恢复.md)。

## 固化页面与后台变量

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

## 0.9.1 推荐命名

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

## 1. 安装、连接及组合顺序

Python 3.11+；Windows 完整工程只需运行 [安装Python环境.cmd](../安装Python环境.cmd)，使用工程根目录的 `.venv`。单独分发脚本时才安装对应的 [SDK wheel](跨电脑安装与直接导入_V0.5.md)，带图片/Turtle 时用 `[drawing]` 并安装 Python 自带的 Tcl/Tk。安装后用同一个解释器即可在任意文件夹 `from ai_robot import Robot`。

```python
from ai_robot import Robot

with Robot(port="COM5") as robot:
    print(robot.get_info())
```

不强制with，等价管理方式是创建Robot后用try/finally执行close。COM5改为当前电脑实际端口；AUTO只接受唯一USB候选，不扫描探测全部串口。`Robot("COM5")`不是正确缩写，因为第一个位置参数是connection。

**SDK0.12.0 / 固件0.11.0的 `session_pin_claims=true`：每个控制会话从空外设声明开始。** `display.set/servo.set/audio.set`只申请本次使用的引脚，不因历史接线定义占脚；冲突先返回 `RESOURCE_CONFLICT`，保留原输出，单次配置不停止无关GPIO。屏幕/舵机set只写RAM，兼容configure额外保存明确目标的参数，两者都保持原维护状态。系统保留脚、ADC能力和PWM通道限制继续保留。

推荐顺序仍为 **audio/display/servo.set → robot.start → digital/analog/pwm.set → 动作**；新固件也可先设置普通GPIO，再添加无冲突外设。`start()`必要时退出维护并初始化屏幕/音频，不移动舵机。旧固件没有此能力，SDK沿用先配置映射并保持维护的旧流程，所有外设set仍须放在start前。多外设共用一个Robot。完整示例：[29_session_pins.py](../examples/portable/29_session_pins.py)。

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

## 2. Robot主接口

构造：`Robot(connection="usb", port="AUTO", *, baudrate=115200, timeout=2.0, transport=None, heartbeat_interval=1.0)`。构造时打开串口、握手并取得会话；不会自动移动舵机。connection目前仅usb；原生USB的baudrate数字不是其实际数据吞吐。transport供测试/自定义传输注入并把关闭责任交给Robot；通常不填写。heartbeat_interval=None关闭自动心跳，适合受控测试，课堂默认保留1秒。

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

## 3. 数字IO、模拟输入及PWM

GPIO参数是真正整数，通常拒绝bool、浮点、字符串。数字输出值为0/1；建议按钮状态用 `int(pressed)` 转换。模式在当前会话有效；退出释放。ADC候选1～20中仍要排除系统保留脚和其他外设占用。

| 接口 | 参数/返回/前提 |
|---|---|
| `digital.set(pin, mode="input", *, pull=None, initial=None)` | 支持 `input/input_pullup/input_pulldown/output/output_open_drain`。`mode="input"` 时可用 `pull="none"/"up"/"down"` 选择输入偏置。返回 `pin` 和实际 `mode`。 |
| `digital.setup(pin, mode="input", *, pull=None, initial=None)` | `digital.set` 的别名 |
| `digital.read(pin)` | int0/1；先配置；输出模式读的是最后指令值，不是电压测量 |
| `digital.write(pin, value)` | 返回 `pin`、`value`；值为整数 `0/1`，适用于推挽和开漏。开漏 `0` 拉低，`1` 释放。 |
| `digital.release(pin)` | dict；释放该脚运行模式，不删除外设持久映射 |
| `analog.set(pin)` / `analog.setup(pin)` | 配置ADC输入模式；ADC候选1～20，板端再检查保留和占用 |
| `analog.read(pin)` | int原始12bit计数0～4095；未校准电压；须先配置input |
| `analog.write(pin, value)` | 抛UnsupportedCapability；当前不提供真正DAC模拟电压输出，不会伪装PWM |
| `pwm.set(pin, *, frequency=None)` | 分配 PWM 并从 0% 开始。默认 1000 Hz；显式频率接受 `50～100000` 的整数 Hz，回执含 `requested_hz`、`frequency_hz`、`resolution_bits`。 |
| `pwm.write(pin, duty)` / `pwm.set_duty(pin, duty)` | `duty` 为 `0～100` 的有限数值。旧固件使用整数。返回 `pin`、指令值 `duty`、`frequency_hz`。 |
| `pwm.set_pulse_us(pin, pulse_us)` | 写入 `0～20000` 的整数微秒高电平时间，且须不超过当前周期。返回同上，另含 `pulse_us`。 |
| `gpio.setup(pin, mode, *, initial=None)` | 通用入口；支持数字模式和 `pwm`，通过 `mode` 选择上下拉。 |
| `gpio.read(pin)` / `gpio.write(pin, value)` / `gpio.release(pin)` | 兼容旧数字操作，约束同digital |
| `adc.read(pin)` | 兼容analog.read，返回原始计数 |

PWM是高低电平占空比，不是直接模拟电压。I²S音频也不是普通PWM。`list_pins`新增digital_input/digital_output/analog_input/analog_output/pwm_output，还要结合reserved和owner判断可用性；GPIO有ADC能力不等于现在可抢占。相关接线和边界见 [IO与音频说明](数字模拟IO与音频测试_V0.5.md)。

显式频率、小数占空比和微秒脉宽需要 `pwm_configurable=true`，旧固件会由 SDK 提前报告 `UnsupportedCapability`。通用 PWM 最多 4 路，GPIO 背光预留后最多 3 路，50 Hz 和 1 kHz 之外可同时用两种频率。再次 `set()` 会重置目标脚占空比，参数和资源冲突在重配之前检查。`get_status()["gpio"]` 可查看配置频率、分辨率和占空比指令值。新增参数用于实时调用，原有固化和录制流程用默认 1 kHz 与整数占空比。[PWM 示例](../examples/portable/66_pwm_frequency.py)

`initial` 仅接受数字输出的整数 `0` 或 `1`，推挽默认 `0`，开漏默认 `1`。开漏外接 3.3V 上拉。使用开漏或 `initial` 需要当前源码 SDK 和声明 `gpio_extended_output=true` 的固件，否则抛 `UnsupportedCapability`。`pull` 会映射为原有模式，因此当前 SDK 可以对旧教学固件使用 `pull`。参数错误抛 `ValueError`，板端保留脚、冲突和配置失败返回 `DeviceError`。新增输出选项用于 USB 实时操作。[GPIO 示例](../examples/portable/65_gpio_modes.py)

### TRIG/ECHO 测距

| 接口 | 参数/返回/前提 |
|---|---|
| `ultrasonic.measure_cm(trigger_pin, echo_pin, *, timeout_us=30000)` | 两个不同、未占用且实际可用的 GPIO 号。`timeout_us` 为 `1000～30000` 的整数，包含等待和接收。返回估算厘米值 `float`，ECHO 初始为高或未收到完整回波时返回 `None`。 |

需要当前源码 SDK 和 `ultrasonic=true` 教学固件，需要控制会话且已退出维护。SDK 参数错误抛 `ValueError`，固件缺少能力抛 `UnsupportedCapability`，板端错误抛 `DeviceError`，非法回执抛 `ProtocolError`。每次调用后释放两脚，连续触发间隔至少 60 ms。US-100 使用 3.3V 脉冲模式，5V HC-SR04 的 ECHO 需降压。完整接线和限制见 [开发指南](开发指南.md#trigecho-超声波测距)及 [测距示例](../examples/portable/64_ultrasonic.py)。

## 4. 舵机、板载RGB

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

## 5. 屏幕、丝印与图片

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

## 6. 页面保存与默认页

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

## 7. 音频设备接口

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

## 8. AudioClip和本地/云端一致性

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

## 9. 维护与配置

| 接口 | 说明 |
|---|---|
| `maintenance.enter()` | 停止输出，保存维护标记；成功确认后才断电换线 |
| `maintenance.exit()` | 保存退出维护；不自动移动舵机或开始音频 |
| `config.get()` | 返回revision及持久config：schema_version、servos、可选display；新固件另有当前session_config，音频映射在audio.info里；历史定义不代表当前占用 |
| `config.apply(config, *, expected_revision)` | 维护中按最新revision保存并明确声明完整批量配置；拒绝未知字段、重复/系统脚/整组冲突；失败保留旧有效映射 |

物理换线：enter确认 → 断电 → 换线改代码 → 上电 → 配置 → start/exit → 显式测试。删除持久舵机定义仍需修改servos列表，release只停止本会话信号。新固件set是先检查冲突的单设备声明，不停止无关输出；旧固件set及显式完整config.apply保留原维护流程。关闭会话释放临时声明，保存参数仍在；清理失败保留故障owner待重试。

## 10. 包内Turtle和绘图工具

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

## 11. 异常及传输扩展

从ai_robot导入RobotError、DeviceError、ProtocolError、RequestTimeout、ConnectionLostError、UnsupportedCapability、VoiceError。DeviceError提供code/message/request_id；RequestTimeout表示动作执行结果可能未知，不应自动再发；ValueError通常是本地参数/格式问题。robot.ai已通过电脑接入原AI网关，见第18节；robot.web仍明确报UnsupportedCapability。URL音频仅下载已知音频文件，AI请求使用VoiceClient或robot.ai。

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

旧classroom.connect便捷入口会把SDK错误转换为易读SystemExit，捕获原始异常时直接用Robot。通常不需要自行操作以下传输接口：

| 传输接口 | 合同 |
|---|---|
| `Transport` | Protocol：write(data:bytes)、read(size:int,timeout:float)->bytes、close()；由Robot串行使用 |
| `SerialTransport(port, baudrate=115200, write_timeout=2.0)` | 立即打开指定串口；实现write/read/close；通常直接让Robot创建 |

常见错误：PIN_RESERVED/RESOURCE_CONFLICT核对list_pins；MAINTENANCE_REQUIRED核对start与即时GPIO设置顺序；CONFIG_REVISION_MISMATCH重新读配置；STORAGE_ERROR保留证据、不自动擦整板；HARDWARE_ERROR需检查driver_ok/cleanup_required，失败的音频释放必须完整release恢复，不能用stop假装修复。

## 12. 测试位置与验收

可复制的14个文件在 [examples/portable](../examples/portable/README.md)，按功能解释的主教程为 [开发指南](开发指南.md)，音频菜单为工程根目录运行音频测试.cmd。IO/格式/接线见 [数字模拟IO与音频测试](数字模拟IO与音频测试_V0.5.md)，实际验证记录见 [verification.md](verification.md)。V0.5历史应用位于build/audio-native-usb/ai_maker_s3.ino.bin并有GitHub Release；V0.6请核对本地构建清单，不存在已发布0.6附件的承诺。应用升级只适用匹配当前板与分区的流程，不能把参考merged镜像直接覆盖当前板。

软件、构建、实际板端配置及物理收音/出声分别验收；FakeHardware合成的PCM或仅driver_ok=true不证明真实麦克风/扬声器工作。当前用户将自行调整接线，实际声音质量仍待其测试。


## 13. Program：构建离线硬件流程（0.6新增）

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
| `program.display.counter(...)`（0.7新增） | 根流程最后唯一的持续累加显示控件；完整参数和行为见第16节，保存loop=False |

这些构建方法返回Program，便于顺序添加；不是动作回执。Program不提供gpio/adc别名、servo.configure、display.configure/begin/clear/image/bitmap、audio、pages、web或ai等未列入口，不应照搬全部Robot方法。显示set会自动插入begin；不要把robot.start当成Program初始化步骤。

限制：紧凑UTF8模型≤3072字节、源节点≤64（所有分支合计）、条件≤4层。普通Python循环可用于在电脑生成重复步骤，但仍受数量/大小限制；需要整个流程持续循环时用save(loop=True)。条件按板端实时值判断，不是上传时捕获。先设置输入/输出/PWM模式，路径相关错误在板端执行时停止并报告。

## 14. robot.program：保存、控制和查询（0.6新增）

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

固化范围不包含音频、Turtle/图片、云端或任意 Python 源码执行。固件仍使用 C++，路线比较见 [MicroPython说明](MicroPython与当前方案.md)。历次构建、屏幕固化、清除恢复结果见 [验证记录](verification.md)；回执不能代替实物验收。

## 15. 开始/结束同步录制（SDK0.6.1新增，固件仍0.6.0）

| 接口 | 参数、返回与作用 |
|---|---|
| `robot.program.begin()` | None；检查固化能力、非维护/程序未运行，快照当前屏幕和舵机映射；新能力下取session_config，旧固件取config；开始新轮并作废旧隐式save快照，不改NVS |
| `robot.program.end()` | 返回独立Program，另保留独立隐式save快照；不保存、不停止屏幕预览。无begin、空录制、wait未完成、录制失败时拒绝 |
| `robot.program.cancel()` | None；丢弃录制及隐式save快照，不撤销实际动作，不删除板端保存程序 |
| `robot.program.save(loop=True, autostart=True)` | SDK0.6.1可省略Program，保存最近成功end快照；显式save(Program)兼容 |

支持原Robot的白名单动作：led.set/off，gpio.setup/write/release，pwm.write，servo.move/release，display.begin/fill/text/rect/line/brightness/release及wait。clear会成为fill；首次屏幕绘制为回放补begin。屏幕/舵机set和start须在begin前，GPIO/PWM的set须在begin内；不快照已有GPIO模式/当前像素。

状态查询和心跳不计入动作。配置更改、页面、图片、音频及GPIO/ADC读取在录制期间拒绝；动态条件使用原Program构建器。发送前校验候选，成功回执后才提交；设备失败/超时不能结束为成功流程。wait仍真实等待并录入请求时长（0秒不加步骤），wait期间不允许并发end或动作。cancel/close不复活草稿；robot.stop始终可用，取消进行中录制并发送原停止命令，已完成end快照不因普通stop而丢失。

需要手动画多页时，只记录clear与重画顺序，没有自动page ID；要命名页/更新数字用既有pages模板，但此类pages操作不属于录制固化白名单。详情及完整代码见 [begin/end录制教程](绘图录制与固化_V0.6.1.md) 和 [portable15](../examples/portable/15_screen_record.py)。

## 16. 板端持续累加显示（SDK/固件0.7新增）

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

## 17. robot.wifi：USB 配网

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

## 18. AI 语音服务器（SDK 0.9.0；0.9.1 扩展任务与录音控制）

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

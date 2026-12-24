# 本地版本验证记录

## 通用通信到自主反馈（本地扩展）

- **已实现**。GPIO 上下拉、开漏与输出初始值，TRIG/ECHO 超声波，50 Hz～100 kHz PWM，以及 I²C、SPI、UART1、PCNT 编码器。会话管理覆盖重复声明、引脚冲突和清理失败。旧 PWM 接口默认 1 kHz。
- **已复用**。屏幕、音频、SD、舵机和板端 Program 沿用已有接口。加入局域网 CAM 快照客户端和视觉门控。无线配套 SDK、固件和事件在 [多设备分支](https://github.com/moran-007/Class_ESP_AI/tree/codex/multidevice-integrated)。
- **独立只读复核**。核对 PWM 定时器和背光冲突、PCNT、外设会话仲裁及 UART TX FIFO 发送回执。按审查修正了最高 PWM 分辨率下的 100% 电平输出和 UART 阻塞及回执问题。
- **自动化验证通过**。在 GitHub 主分支基线上重建主机 C++ 核心，SDK 467 项中 466 项通过、1 项跳过。课程配置 20 项、编辑器 6 项与 AI 实验 50 项通过。交付保留主分支 SDK 0.18.0 与依赖。
- **ESP32-S3 编译通过**。原生 USB、RGB48，应用 BIN 1,475,024 字节，符合 3 MiB 应用分区。
- **实物确认待验证**。本次整理和验证源码，未连接或覆盖实板应用。设备驱动回报仍为 `physical_verified=False`。[接线与例程](开发指南.md#通用通信到自主反馈本地扩展)

## 2026-12-12 — SDK0.18.0安装时包含图像与手势模型

- **已实现**。GitHub的同一条pip指令取得SDK及两份预训练模型，依赖使用清华镜像。首次识别核对包内模型SHA256，在本地加载。52和53号示例可独立使用电脑摄像头预览。
- **自动化检查通过**。视觉相关测试运行21项，其中20项通过、1项因原生核心测试环境未启用而跳过。22份包内示例与源码一致。用清华镜像构建wheel并安装到独立中文目录，核对85个源码与资源逐字节一致、六项基础依赖、两份模型、许可和来源声明均在包内。
- **离线推理通过**。以空用户缓存运行安装后的SDK，禁止Python下载，以MediaPipe真实CPU后端运行固定图片和公开手势样图。图像分类返回三个候选，连续手势帧返回`Thumb_Up`。第一轮复现Windows中文路径在原生文件加载时失败，改由Python读取已核验的模型字节后，两种推理在相同中文安装目录通过。
- **实物确认待运行**。本轮使用静态图和注入的测试帧。电脑摄像头画面、识别准确率及7P屏幕效果由用户在实物上观察。

本地核验wheel为`ai_maker_robot-0.18.0-py3-none-any.whl`，大小23,812,042字节，SHA256为`06f59a6868f483a2e41a5e369e3fd518b338973b789aae3b34befa6ed55651bc`。两份模型的原始来源、许可及各自SHA256见[模型声明](../sdk/python/src/ai_robot/resources/models/NOTICE.txt)。

## 2026-12-11 — 普通电脑一条命令安装

- **已实现**：统一推荐GitHub ZIP的`#subdirectory=sdk/python`安装地址，pip读取SDK依赖清单并通过清华镜像自动安装，无需先下载项目或安装Git；系统Python/用户目录/自选虚拟环境均不绑定本机工程路径。已下载源码也可直接用`python 安装SDK.py`。
- **自动化与安装检查通过**：用相同归档地址、清华镜像及`pip install --dry-run --report`实际下载1.9MB归档、构建元数据并解析全部依赖，结果`Would install ai-maker-robot-0.17.0`。再用该地址实际构建、通过`--no-deps --target`安装到隔离目标目录，核对导入路径来自目标目录、版本0.17.0、十二课堂、20示例、六项基础依赖元数据与延迟导入均通过。第二步复用下载缓存，首次连接曾TLS重试后成功。没有执行全局安装，也没有在新系统重复下载整套二进制依赖；当前环境已有库，不能将其写作所有系统验收。
- **独立只读审查通过**：`new_eval_hardware_survey`确认ZIP跳转到codeload、两入口HTTP200、子目录安装与国内镜像地址正确；全局解释器、平台/权限、Tk/驱动、模型权重及旧GUI/cv2迁移边界已明确。建议补列单独opencv-python/headless旧包情况，已修改，无未解决阻断。
- **未改变**：SDK运行源码/版本、硬件协议和固件不变；不发布PyPI，不刷新设备，不声称实物确认。本次仅安装文档，不需要重新运行整个模型/固件测试集。

远端归档构建的本地核验wheel SHA256：`63a3cbaa5033ef66e895f29433e5ab42b5c2fefce884af3a110fb63b92f10135`。该值对应检查时的e80dec6归档，不是持续更新main地址的固定校验；不上传此临时wheel。当前没有CI。文档更改可用本次提交的`git revert`回退；后续由本人用所选系统Python运行[一条安装指令](跨电脑安装与直接导入_V0.5.md)。

## 2026-12-10 — SDK0.17.0统一课堂、可视化训练与预览

- **已实现**：同一SDK包含十二GUI和依赖元数据、ImageTrainer采集/训练、Vision课堂NPZ加载和无模型capture、显式电脑preview/preview_wait、open_lab/open_labs与20个附带示例。图像GUI支持手动相机采集、类别标注、分组、训练/预测/保存；原入口兼容。
- **必要自动化检查通过**：`test_image_trainer.py`7项、`test_vision_preview_api.py`1项、GUI假相机`test_image_capture.py`3项、`test_function_preview.py`10项、示例退出1项、45/46到生产C++模拟屏幕/RGB联调1项，共23项。运行于项目Python3.14/Tk8.6；没有访问真实摄像头、麦克风或串口。原图像7项及Vision13项由实现代理另行通过。
- **可视窗口与完整流程**：主代理运行真实Tk图像课堂的合成45图→轻量训练2轮→NPZ保存→Vision加载推理→预览，观察本窗口截图；低分正确拒识，不将这个小演示的准确率当作教学验收。照片/类别/采集组、训练按钮、状态、预测与退出信息可见；2轮仅验证路径。独立代理对650/698高客户区与三种横竖图尺寸共6组合复核，字段与退出提示全部可见，Q/q/Esc仅关闭自有窗口且不会复活。取消/阻塞读取后的释放只使用假相机验证。
- **安装/实际包**：使用清华镜像完成统一SDK可编辑安装，`scripts/check_python.py`、`scripts/check_ai_labs.py`与`pip check`通过。wheel正常构建并安装到独立目标目录；79个源码/资源逐字节一致，含十二实验和32—51号20个示例；导入/构造保持无NumPy/Pillow/Tk/OpenCV/MediaPipe加载副作用。复制示例和默认保留已有文件已验证，`scripts/sync_sdk_examples.py --check`通过。未带权重、学习模型、照片、录音、个人配置或环境。
- **固件证明复用**：本轮只改电脑端。当前37个固件C++/头文件与此前SD媒体已通过ESP32目标编译的build/sketch副本逐行一致（忽略Arduino生成#line），分区CSV一致，应用SHA256与下方历史证据一致；不重复编译/烧录，不把历史SD硬件结果用于当前无SD的7P套件。
- **实物确认待本人运行**：本轮没有真实摄像头识别准确率、7P屏幕方向/图文或动作确认，`physical_verified=False`不变。软件检查和模拟C++回执不代表实物通过。

wheel：`ai_maker_robot-0.17.0-py3-none-any.whl`，SHA256：`8b1f8c9767cc79dd6bf1af856ac81c8ce9e5f34ce0b063d08ee3663955122f1f`。仅作为本地核验文件，不随本次源码提交；GitHub交付不等于PyPI发布。

**上传隔离**：未推送旧本地基线包含个人网络配置，直接推其历史会公开该内容。因此从`origin/main`建立独立交付工作树，复制经核对源码，使用远端原有的通用18号示例；保留本机原main/原文件/学员改动。排除个人hardware_defaults.py并提供公开预设及缺本地配置时回退，不修改本人的COM4/rotation3。当前仓库没有CI，本轮证据为本地重点验证。

**独立审查通过**：`new_eval_hardware_survey`核对真实NPZ复用、资源、统一wheel内容、示例保留与安装迁移，Looks good，无未解决阻断；旧GUI卸载与cv2重叠分发清理顺序由mock验证，不操作真实环境。完整交付范围、隔离、限制与回退见[GitHub交付记录](GitHub交付记录_0.17.0.md)。

## 2026-12-10 — SDK0.15.0直接Python识别函数（本地未发布）

按用户要求增加“函数返回值→自己的if→显示或动作”，不以CMD为入口。保留当前用户手改的COM4、rotation3以及全部旧模块测试/原SDK行为；本轮不改固件、USB协议或SD能力。

- **已实现**：`Vision.image/gesture`及单次`recognize_image/recognize_gesture`，独立结果图像、明确拒识/来源/时效、懒加载与资源关闭；`prepare_vision_models/check_vision_models`显式准备或只读校验。新增portable45/46直接Python程序，配置屏幕后按结果if显示照片/文字/RGB，不让识别器操作Robot。
- **本机就绪**：原项目`.venv`已安装MediaPipe1.3.0及OpenCV-contrib4.14.0.94；移除先前由本任务安装的opencv-python，SDK/Labs依赖统一为单一cv2提供包。`pip check`和`scripts/check_python.py`通过。两个固定模型已从此前校验过的本地文件复制到用户`AI_Maker_Models`缓存，未覆盖不同文件；函数默认可用，不要求CMD或额外配置路径。
- **红绿证明**：最初`from ai_robot import Vision,recognize_image`失败；新增接口后通过。17项新识别/模型测试覆盖最小导入、文件/PIL/Frame、独立RGB所有权、同次3帧/9帧限制、无手/多手/低分/过期、失败清理、显式有界下载、原文件保护和并发准备。
- **独立审查**：发现并修复P2“bool/数字字符串关键点被float转换接受”、P3“并发发布合法模型被误报损坏”，均观察到失败后修复。独立只读复核13项识别＋4项模型测试全部通过，最终Looks good，无已知未解决阻断；未访问摄像头/串口/网络或凭据。
- **SDK全量**：设置AI_MAKER_NATIVE后，`python -X utf8 -m unittest discover -s sdk/python/tests -v`共**437项运行、1项跳过、0失败**。包括45/46短程序的返回值if分支→生产C++模拟屏幕/灯光，确认无接受结果时灯光关闭、结果图片关闭。日志`output/vision_functions/sdk-final.log`。
- **界面回归**：`python -X utf8 -m unittest discover -s tests/ai_labs -v` **36项通过**。旧模块自动检查使用显式屏幕fixture，不把本人已改COM/rotation当作必须恢复的默认值。用户硬件参数文件未改。
- **真实模型到模拟屏幕**：通过公开`recognize_image`对合成灰图执行本地EfficientNet推理，正确走低分未知分支，再用真实SDK→生产C++核心显示原图与“未确定”。手势真实模型对注入空白帧返回no_single_hand；两者关闭正常。本轮不是识别准确率或实物验收，模型初始化的上游日志不作为失败/成功替代。
- **最小安装/包检查**：新的SDK0.15.0和Labs0.2.1 wheel在独立最小环境安装，构造/关闭Vision不导入NumPy/Pillow/OpenCV/MediaPipe/Tk/torch。wheel逐字节匹配SDK35个、GUI21个模块/资源；未打入模型、录音、配置、缓存或虚拟环境。全部示例语法与新增文档链接通过。
- **实物确认**：本轮没有打开真实摄像头、串口或操作真实屏幕/灯光，保留physical_verified=False。同步驱动读取/推理的阻塞时间和真实识别/色彩/方向仍待本人运行确认。原课程配置检查中11_image.py硬编码PORT的已知失败仍保留，不能将本轮SDK/GUI通过写作整仓全部检查通过。

本地wheel只用于核验，位于忽略目录`output/vision_functions/wheels/`，未发布或烧录；固件逻辑未改，因此不重复ESP32目标编译。接口/模型配置/最短代码/返回错误/限制见[Python识别函数](Python识别函数.md)。

| 本地文件 | SHA256 |
| --- | --- |
| ai_maker_robot-0.15.0-py3-none-any.whl | 80d981a939b5e7527e58e42c01778bf72acef7d40ac381cedcd161b70eb87b97 |
| ai_maker_labs-0.2.1-py3-none-any.whl | f85374dacd20b747ccc85646684572ee9d9180dd435437fd66d4808cfdd874b0 |

检查点：隔离/红绿/证明完成，独立change-review通过；无发布授权，不进入shipping。下一项：无，本轮函数封装交付完成；实物结果待本人运行观察。

## 2026-12-10 — 电脑识别与7P ST7789模块测试（无SD、本人稍后运行）

范围：独立测试“电脑摄像头手势→屏幕文字/手部关键点图”及“静态图片/摄像头快照分类→屏幕文字/原图结果”。按用户指定的已有7P ST7789/M200T预设：SCK4/MOSI5/CS15/DC7/RST6、backlight=-1、rotation1、invert=True。保留个人config/hardware.json和学员文件；不改SDK公开API、固件、USB协议或Program。

- **已实现**：`tests/modules/pc_vision_screen/gesture_screen.py`、`image_screen.py`、共同显示/稳定门控及硬件默认值；根目录准备/运行CMD。无参数与--check只检查条件，--preview只开电脑预览，--run才连接默认COM5（可显式改）。手势连续3帧/1秒时效、未知和多手拒识；图片按空格取单张快照，不将上次结果冒充实时分类。长文字只缩短屏幕可见部分，完整识别结果保留。
- **隔离安装与模型**：`output/pc_vision_screen/env`为专用Python3.14.0环境，MediaPipe1.3.0、OpenCV-contrib4.14.0.94、Pillow13、NumPy2.5.5；原项目.venv未安装MediaPipe或另一套cv2，避免破坏原实验环境。`pip check`通过；两个脚本在-I模式下--check均available=true，不打开设备。
- **模型校验与实际计算**：从Google固定版本地址取得gesture_recognizer.task（8373440字节，SHA256 97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482）与efficientnet_lite0.tflite（18582189字节，SHA256 6c7ab0a6e5dcbf38a8c33b960996a55a3b4300b36a018c4545801de3a3c8bde0）。两模型在本机CPU加载及合成空白/灰图推理完成：手势无目标、图片低分拒识。此项验证模型接口，不证明真实手势或物品准确率。MediaPipe上游运行库会打印初始化/engine注册日志；两次推理均正常返回且退出码0。
- **自动化检查**：本轮新增图片模块7项、共同显示/手势门控5项，合计12项通过；与原24项GUI/硬件协调回归一起运行`python -X utf8 -m unittest discover -s tests/ai_labs -v`，共**36项通过**。覆盖默认不打开设备、静态文件不使用摄像头、单次空格分类、低分/空结果、窗口X退出、图片副本释放、异常finally释放、7P接线和不回退持久配置。
- **C++模拟屏幕**：设置AI_MAKER_NATIVE后，`python -m unittest discover -s sdk/python/tests -p test_pc_screen_module_native.py -v` **1项通过**：真实SDK→生产C++核心的7P 320×240文字、手势图和原图显示。不是实物屏幕；physical_verified=False。
- **只读审查**：独立代理追踪共同显示与手势的稳定/时效/未知输入/设备退出路径，复跑5项检查；无P0/P1/P2。P3“--check仍显示默认串口”已修为显示当前CLI串口，并用COM17离线复核。Python语法与模块README本地链接通过。Windows启动菜单实测发现UTF-8批处理LF换行解析异常，已改为CRLF；重新运行菜单选项7，两个模型哈希及两程序available均通过，全程未打开设备。
- **实物确认待验证**：按用户“稍后自己运行”要求，本轮未打开真实摄像头、真实串口或实体屏幕，未上传图片/画面、未保存录像、未烧录/发布。7P画面方向、颜色、真实手势/物品效果与驱动退出仍由本人观察。模型仅在忽略目录output，不作为源码或发布资产。

使用方法：[模块测试说明](../tests/modules/pc_vision_screen/README.md)。检查点：实施与证明完成，独立只读审查无未解决阻断；无发布授权，停在本地模块测试交付。下一项：由本人按说明运行并记录实物效果。

## 2026-12-10 — SDK0.14.0 / Labs0.2.0 十二实验融合（本地未发布）

本轮在当前工作区原六实验集成之上，参考用户提供的“项目”目录与阅读文档增量融合。保留已有SD、显示、音频、课程与学员修改；本轮未改变固件运行逻辑、USB命令或分区，未操作真实串口、烧录或发布。

- **已实现**：新增图像训练、评价、视觉、手势、多模态和智能硬件，共十二入口。图像界面基于实际提供的image_core补齐；声音、网关与视觉不再维护多份核心。共享模型、工作目录、教师操作开关及HardwareConnection/ActionExecutor。课程仍32课×120分钟，新增资源以活动替换/回访方式融入原作品。
- **行为红绿与衔接**：先观察十二目录缺失、HSV无分数结果被拒及显式大JSON保存缺失；后以实际Vision导出→Hardware导入、Image训练报告→Evaluation导入暴露image_size/split_counts格式差异并修正。新增跨实验测试包含生产C++核心的建议→预检→单次确认执行，不使用替代Python硬件算法。
- **SDK自动化**：设置`AI_MAKER_NATIVE=build-native/ai_maker_native.exe`后，`python -X utf8 -m unittest discover -s sdk/python/tests -v`运行**418项，1项明确跳过，0失败**。覆盖原六实验回归、严格文件/NPZ读写、分组划分、拒识、原图框/来源/时间、真实HTTP合成服务边界、静态报告和已有C++核心。日志在忽略目录`output/new_lab_integration/sdk-final.log`。
- **界面与关闭**：Tk真实控件构造、本地教学流程、共享面板和确认后二次检查通过；多模态采集改为自有InputStream，可取消并退出，不调用全局stop；摄像头无法中断读取时显示正在释放，finally后关闭。模拟退出异常明确保留释放状态未确认。`python -X utf8 -m unittest discover -s tests/ai_labs -v`共**24项通过**，含旧六实验、新六入口及采集退出异常检查；日志在`output/new_lab_integration/gui-final.log`。
- **独立只读审查**：两个独立代理分别检查图像/多模态与视觉/手势/评价/硬件及调用路径；无P0/P1，发现三项P2：阈值重算丢来源、长中文标签NPZ不可回读、关闭窗口后采集继续。均已增加行为回归并修复；主代理读取接口与实现后执行全量/跨实验验证。后续审查代理因配额不可用，最终采集退出错误提示由主代理复现红绿并核对。
- **可复制示例**：39—44号默认离线路径通过，覆盖六项新能力；44只有显式`--run`、本板串口和本人确认才执行。所有portable脚本AST语法与新增文档链接检查通过。Image/Vision/Multimodal窗口用本应用窗口绘制结果检查布局；没有摄像头或录音内容。
- **最小安装与包核对**：只安装SDK/Labs wheel与pyserial的全新环境中，基础导入不加载NumPy、Pillow、OpenCV、Tk、sounddevice或重模型；十二目录可列出，缺少可选依赖明确报告。完整轻量环境同样关闭system site-packages，在源码目录之外成功构造十二界面、运行复制的39—44号六个短例；`pip check`通过。`PIP_NO_INDEX=1`下根启动器直接列出十二入口，不重复安装。最终wheel逐字节核对SDK包33个模块/资源、GUI包21个模块/资源，无缓存、私密配置、录音、权重或虚拟环境。
- **编辑器回归**：6项通过。
- **既有配置问题仍保留**：带native核心运行`tests/configuration`共20项，`test_shared_lessons_use_shared_pins_and_close_the_real_core`的`11_image.py`子项仍因原有`Robot(port="PORT")`硬编码得到PORT而非TEST-SHARED失败。本轮未改该学员文件，也未绕过/删除该检查，因此不能把整仓测试报告为全绿。未设置native时此套件有2项跳过，不能用该结果掩盖此失败。
- **实物确认仍待验证**：没有调用生产网关、真实Ollama、摄像头、麦克风、YOLO/MobileNet/MediaPipe权重或真实GPIO/舵机/屏幕。合成数据、替代采集流、隐藏Tk和C++模拟外设均不构成实物验收；`physical_verified=False`保留。Windows真实驱动异常/阻塞与具体模型许可/效果仍由目标套件验证。

本轮未改固件逻辑，因此不重新编译ESP32目标；C++联调用上一轮已通过主机编译的当前生产核心。以上本地包不等于发布资产。接口、配置、参数、短例、返回/错误与限制见[融合说明](新增实验融合说明.md)、[十二入口](../labs/README.md)及[主机契约](../protocols/host-ai-v1.md)。

### 本轮本地包核对

本地文件位于忽略目录`output/new_lab_integration/wheels/`，仅作为安装核验产物；尚未上传或发布。

| 文件 | SHA256 |
| --- | --- |
| ai_maker_robot-0.14.0-py3-none-any.whl | f3be8a94d8353ede9350b4b35ceb72c922385c6f4028bd5d21b9c16866e5d55d |
| ai_maker_labs-0.2.0-py3-none-any.whl | 906fb9da490c0c2de819890c1ed65b576a9b4a04b60dcf07b959b0359fdc3533 |

检查点：implementation的隔离、行为红绿和证明完成；独立change-review无未解决阻断项，三项P2已修并回归。无发布授权，不进入shipping。下一项：无，本轮本地融合序列完成；真实设备和可选模型按分项验证状态继续记录。

## 2026-12-10 — SDK0.13.0 六AI实验与硬件协同（本地集成，未发布）

本轮以`main`现有工作区为基线增量集成，保留既有SD、音频、显示、课程文件及学员改动。新增主机算法与适配，不修改本轮基线固件代码、USB命令或分区，不烧录设备。SDK源码与包版本为0.13.0，独立GUI包ai-maker-labs为0.1.0；使用的原生核心为当前固件0.11.0源码。

- **已实现**：六实验GUI及共享学习/检索/规划/单轮Agent/网关核心，严格有界模型JSON与原子保存、文本模型存取、AudioClip到声音特征的显式转换、共享Robot的ActionExecutor、有限票据及部分执行报告、Frame/Detection/VisionProvider主机契约。portable32—37提供六条协同路径，38为明确标记的测试后端。原`robot.ai`与合法原算法行为保留。
- **算法与接口检查通过**：ADC在K=1/3/5下穷举4096值与参考结果一致；Text默认训练、教学测试与边界句预测一致；Sound合成音、11维特征、训练集标准化、邻居与合法偶数K行为对照通过。有界文件、错误种类、非法维度/类型/非有限值、AudioClip缩放、重复JSON、未知工具与权限负例均覆盖。
- **原生C++与SDK协同通过**：`scripts/build_native.ps1 -Compiler g++`成功，生产核心/显示/音频/Program/SD及HAL故障组通过。`test_ai_lab_hardware_native.py`通过六条portable真实SDK调用路径，并在同一连接上完成ADC、RGB、舵机和屏幕四工具。这里的电气硬件由native后端模拟，不是实板确认。
- **最终Python回归通过**：项目`.venv`安装本地SDK/GUI及可选NumPy、sounddevice后，设置`AI_MAKER_NATIVE=build-native/ai_maker_native.exe`：SDK **367项运行，1项既有可修改学员例跳过，其余通过**；实验界面 **11项通过**；编辑器 **6项通过**。GUI测试创建隐藏的真实Tk控件并执行本地教学流程，不打开串口、麦克风或生产网关。详细机器结果在本地忽略目录`output/ai_integration/final-tests.json`。
- **最小依赖与跨目录安装通过**：分别构建SDK与GUI wheel，在新的隔离虚拟环境安装，只拉取基础串口依赖。离开源码目录后，基础导入不加载NumPy/Tkinter/sounddevice；六实验目录和非声音依赖检查正常，声音缺依赖可明确提示。复制32、34—38号到临时目录可离线运行，33号在最小环境检查帮助入口；含声音依赖的完整路径已由项目环境和native测试覆盖。wheel实际模块/资源逐字节匹配源文件，无缓存、私密配置、录音或虚拟环境被打包。启动入口另以`PIP_NO_INDEX=1`验证环境就绪时直接列出实验，不重复安装或访问包索引。
- **独立审查与修复**：代理只读审查动作/感知/GUI，根代理复核算法、网关适配、打包与最终释放路径。已修复取消prepare时旧票据复活、同尺寸屏幕改线未使票据失效、非法UTF-8元数据、确认弹窗期间数据改变、Agent板端录音来源识别，以及并发resume覆盖活动任务号。窗口关闭先同步失效，再由非daemon线程释放，慢close/晚到结果/重连阻断均有确定性事件测试。新增代码无已知未解决阻断项。

### 已有测试基线问题（未覆盖用户改动）

完整`./scripts/test.ps1 -Compiler g++`的原生核心与SDK套件通过，但配置套件20项中有1个既有失败：`test_shared_lessons_use_shared_pins_and_close_the_real_core`的`11_image.py`子案例期望`TEST-SHARED`，当前用户文件`tests/guide_shared/11_image.py`使用`Robot(port="PORT")`字符串，实际得到`PORT`。该文件在本轮集成前已修改，本轮保留其内容；没有改测试绕过，也未恢复用户代码。编辑器与新增GUI套件随后已独立执行通过。因此不能写为“整个主测试入口全部通过”。

### 包验证产物（仅本地验证，无发布）

| 文件 | SHA256 |
| --- | --- |
| ai_maker_robot-0.13.0-py3-none-any.whl | fae36b8adc8999a7102a38b7e8ba375363d17cb078cb6417b5ff963983491911 |
| ai_maker_labs-0.1.0-py3-none-any.whl | ef4dfcbf0be44d1574828797d1f43844b592e062cd5087abe82a8c36557fffe7 |

产物在忽略目录`output/ai_integration/wheels`，不是发布资产。SDK wheel 29项文件、GUI wheel 20项文件，含六GUI和只读演示CSV/来源清单。源码、示例和文档留在项目对应目录；当前未创建Release或上传包。

### 实物确认状态

本任务没有连接真实串口、启用真实麦克风或访问生产网关，没有实物观察。新协同功能的真实旋钮/舵机/屏幕/录音、供电共地、动作范围、停止/断线效果均为**待确认**。`physical_verified=False`保持；既往SD或音频的实物记录不自动覆盖本轮新装配。视觉仅完成接口与测试数据契约，没有真实摄像头或模型验收。

用法见[开发指南](开发指南.md#ai-host-sdk)、[完整AI接口](AI实验与硬件协同.md)、[六GUI](../labs/README.md)及[主机契约](../protocols/host-ai-v1.md)。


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

## COM4主教学0.11.0烧录与简单测试（2026-12-06）

- **授权与设备**：用户指定COM4直接烧录并简单测试，明确“不需要备份已有程序”。只读查询发现同一MAC尾号CB:54设备当时运行无线分控开发版0.12.0-dev.1；说明会移除该版无线分控与运行中旋转接口后，用户明确选择“按本次主教学版0.11.0覆盖COM4”。未备份旧应用、NVS或导出旧Program模型；仅记录版本、接线/策略状态和分区/启动元数据核对结果。
- **烧录及校验通过**：实读分区表通过项目`validate_partitions`检查，16MiB教学布局，factory地址0x10000、容量3MiB；otadata为8192字节全FF。只写入`build/session-pins-native-usb/ai_maker_s3.ino.bin`的1,363,136字节应用；写入摘要校验与单独`verify-flash`均通过，SHA256与前述构建清单一致。烧录后返回固件0.11.0、`session_pin_claims=true`；分区表和启动元数据前后逐字节相同，未写bootloader、还原区或清除课程数据。
- **引脚实板合同检查通过**：新控制会话中24个非保留候选GPIO均无owner，普通PWM预算为4路。屏幕仍实际连接时仅把GPIO4设为不带上下拉的输入，不以普通输出驱动屏幕信号；随后屏幕/舵机/音频配置均先返回含GPIO4与gpio占用者的`RESOURCE_CONFLICT`，原输入和配置不变。释放GPIO输入并显式声明屏幕后，反向GPIO申请也被拒绝；背光预算变3路。关闭测试会话后所有临时声明释放、预算恢复4路；GPIO19/20/48继续返回`PIN_RESERVED`。本轮没有发出舵机或电调移动指令。
- **外设板端回执通过**：按实际ST7735S、SPI4/5/15/7/6、BLK16，依次测试rotation0/1/2/3，返回128×160/160×128/128×160/160×128，文字与边框命令成功、driver_ok=true；测试后恢复rotation1和亮度60。RGB低亮度红/绿/蓝命令后熄灭。I²S使用42/41/21/40/39，发送440Hz、880Hz各0.25秒提示音，每声4000样本。麦克风采集4800样本（0.3秒），实际耗时0.378秒、peak163、RMS约42.03、非全零且无削波；只记录统计值，不保存录音。释放音频未中断屏幕。
- **原流程恢复通过**：测试未写持久屏幕/舵机定义，测试前后持久修订号29及定义相同，原页面包CRC仍c70fa309，保存Program的enabled/loop/schema策略不变。测试结束复位后，全程只读确认原schema2程序自主运行status页、屏幕160×128且active/driver_ok=true，间隔2秒elapsed由27增至29；无控制会话、音频未配置，maintenance/storage_fault均false。旧固件查询正在运行Program时返回其ST7735S执行配置；新接口另外显示原持久ST7789/rotation3定义，此为持久与执行映射分离，不能把两次不同语义的config字段直接判为烧录改写接线。
- **实物确认边界**：上述是实际开发板回执及录音数据统计；屏幕四向画面、RGB真实灯色、提示音听感待用户独立反馈，`physical_verified=false`继续保留。短环境采样不代替人声识别、连续收音质量或音频底噪验收；未测试舵机/电调动作。记录和临时测试脚本位于本机忽略目录`output/session_pins_com4_20261206/`，不作为源码或发布资产。未提交或发布。

## SDK0.12.0 / 教学固件0.11.0：独立程序按需申请引脚（2026-12-06）

本节为烧录前的软件实现与构建验证；后续COM4实板操作单列于上节。

- **已实现**：保存的屏幕/舵机参数与当前执行映射分离，新控制会话从空外设声明开始；未调用的外设不占普通GPIO或背光PWM通道。`set()`只声明本次引脚，兼容`configure()`额外保存明确目标的参数。显式begin/move/pages.show按需申请保存定义；系统保留脚及硬件能力限制不变。冲突包含GPIO和占用者，在停止输出或保存之前拒绝；无关输出继续运行。会话结束释放临时声明，清理失败保留实际owner供重试。
- **修改前失败证据**：原生产核心保存屏幕/舵机定义后关闭会话，再打开独立程序且不调用屏幕，GPIO4仍返回`RESOURCE_CONFLICT`；原SDK先进入维护会停止GPIO，之后的冲突未被正确报告。新增回归在旧核心上出现预期失败，再验证新实现通过。
- **自动化检查通过**：20个生产C++核心/驱动测试程序通过，包括12组新引脚合同、13组页面运行、失败清理与Program上下文。完整SDK247项，246通过、1个历史学员实验按规则跳过；配置/课程20项、编辑器6项通过。新增SDK5项通过生产核心模拟板验证持久定义不占新程序、双向冲突原子性、不相交外设不中断、录制当前接线及portable29。拒绝非法begin/无页面包启用，以及默认页保存失败时，均不引入新屏幕声明；最大双配置响应仍在4096字节JSONL范围内。
- **检查命令与日志**：`scripts/test.ps1`完成全部本机C++构建/运行；更新旧维护/指令路径断言后，使用同一`build-native/ai_maker_native.exe`完整重跑`unittest discover -s sdk/python/tests`、`tests/configuration`及`editor/tests`，全部通过。日志分别为本地忽略目录下的`output/session_pins_regression_final.log`、`session_pins_sdk_final.log`、`session_pins_configuration_final.log`及`session_pins_editor_final.log`。SG90标准回归改用portable10，不修改学员`tests/quick/`接线或动作。
- **ESP32目标编译通过**：`firmware/build.ps1 -Transport native-usb -BuiltinRgbPin 48 -BuildDirectory build/session-pins-native-usb`通过，采用项目16MiB教学参考分区；应用BIN为1,363,136字节，小于3MiB应用槽。`build/session-pins-native-usb/build-manifest.json`记录固件0.11.0、依赖、分区及SHA256；应用SHA256为`cfcf7a71a1c1577f27e668c3cc660dd0a08b14abfd9b0443154a25572388c347`。编译参考分区不作为已连接开发板分区的确认，merged仅供匹配空白板流程使用。
- **文档与示例**：固定开发指南、完整API、CHANGELOG、USB/屏幕/页面/音频协议、安装接线说明已同步；89个Python代码块语法及全部相对文件链接检查通过，[portable29](../examples/portable/29_session_pins.py)已在生产核心模拟板执行。保存过重叠持久定义时的旧固件降级限制单列在安装兼容说明。
- **独立只读审查通过**：`session_pins_review`完成运行路径、持久化、兼容与故障边界审查，判定`Looks good`，无未解决阻塞项；独立重跑12组引脚、13组页面及5项SDK联调通过。审查指出的提前认领问题已修复并补充回归，`git diff --check`通过。修改前工作区干净，隔离、失败信号、验证与审查检查均完成。
- **实板回执 / 实物确认待完成**：本轮未打开真实串口、未烧录、未改变现有板上配置或固化程序、未提交或发布。裸板/真实接线的GPIO电平、屏幕、舵机和音频效果需在匹配新固件后另行观察；`physical_verified=false`保持原义，模拟板及目标编译不代替实物验收。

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

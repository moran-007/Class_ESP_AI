# 电脑识别 → 7P ST7789 模块测试

直接写Python程序优先使用[SDK识别函数](../../../docs/Python识别函数.md)和45/46号短例：函数返回值后自行if判断，不需要下方CMD菜单。当前硬件参数以本人已修改的hardware_defaults.py为准，该个人文件不提交。新下载默认读取[公开预设](hardware_defaults_example.py)，可复制为hardware_defaults.py后自行修改；文中COM5/rotation1是初始示例说明。

这两个小程序供本人运行测试，独立于十二实验界面；不增加SDK/固件接口。不用SD卡、不保存Program、不刷固件、不调用云服务、不录音、不保存摄像头画面。识别在电脑运行，经USB把文字或图像送到现有屏幕。

## 已准备的本机环境

根目录双击 [运行摄像头与屏幕测试.cmd](../../../运行摄像头与屏幕测试.cmd)，选择：

| 选项 | 输入与屏幕输出 |
| --- | --- |
| 1 | 电脑摄像头手势 → 中文名称 |
| 2 | 电脑摄像头手势 → 手部关键点图＋中文名称 |
| 3 | 摄像头按空格拍一帧 → 图片分类文字 |
| 4 | 摄像头按空格拍一帧 → 原图＋分类结果 |
| 5、6 | 只在电脑预览，完全不连接开发板 |
| 7 | 只检查依赖、模型文件和哈希，不打开设备 |

**先检查串口。** 公开预设顶部为`PORT='COM5'`、`CAMERA=0`，不是自动检测的本机端口。端口不同时在个人hardware_defaults.py修改它，或命令行传`--port COMx`；不自动寻找/选择开发板。不要同时运行串口监视器或其他控制程序。

已采用项目原有 **7针ST7789 / M200T 240×320** 预设，与 [屏幕预设说明](../../../docs/屏幕测试与自定义引脚_V0.3.md) 一致：

| 信号 | GPIO |
| --- | --- |
| SCL/SCK/CLK | 4 |
| SDA/MOSI/DIN | 5 |
| CS | 15 |
| DC | 7 |
| RES/RST | 6 |
| 独立背光GPIO | -1，无独立BLK |
| rotation / invert | 1 / True，横屏320×240 |

不读取或修改`config/hardware.json`中原有的其他屏幕设置。这里只对本次会话`display.set()`，要求固件声明`display`与`session_pin_claims`，图像模式还要求`display_bitmap`；缺能力明确拒绝，不回退成持久配置。正常连接会接管当前板端流程；关闭按现有SDK规则释放，不自动恢复Program。

## 手势测试

```powershell
# 仅检查，不开摄像头或开发板
.\output\pc_vision_screen\env\Scripts\python.exe -I tests/modules/pc_vision_screen/gesture_screen.py --check

# 只看电脑；先确认光线、摄像头编号与单手入镜
.\output\pc_vision_screen\env\Scripts\python.exe -I tests/modules/pc_vision_screen/gesture_screen.py --preview

# 真实屏幕文字，或将text改为image显示手部图
.\output\pc_vision_screen\env\Scripts\python.exe -I tests/modules/pc_vision_screen/gesture_screen.py --run --port COM5 --mode text
```

使用官方本地GestureRecognizer，识别：握拳、张掌、食指向上、拇指向下、点赞、胜利手势、ILoveYou。不是挥手轨迹、双手爱心或手语翻译。画面中保持恰好一只完整手；默认分数至少0.65、连续3帧稳定、本进程读取结果1秒内有效才显示类别。空结果、None、多手、低分和陈旧帧清除候选；等待时不继续假称上一个手势有效。

文字/图卡只在状态变化时更新，并限制发送间隔；图像经USB分块传送，属于结果图卡，不能当作实时视频帧率。图卡画的是本次手部关键点，未保存原始画面。

## 图片测试

```powershell
# 不传image时打开电脑摄像头，按空格识别当前一帧
.\output\pc_vision_screen\env\Scripts\python.exe -I tests/modules/pc_vision_screen/image_screen.py --run --mode image

# 识别电脑上的静态图片；此路径完全不打开摄像头
.\output\pc_vision_screen\env\Scripts\python.exe -I tests/modules/pc_vision_screen/image_screen.py --image "我的图片.jpg" --run --mode text
```

使用官方EfficientNet-Lite0整图分类，按其训练类别返回英文名称，控制台保留完整名称及前三候选。它不是目标检测/OCR，也不适用于所有物体；单一主体、背景简单的图片更适合模块检查。默认最高分小于0.65显示Unknown，不沿用旧结果。`score_kind='model_score'`不声称校准概率。

模式`text`发送文字；`image`发送原图并叠加分类结果。屏幕长名称按可见行换行/省略，控制台完整结果不截断。摄像头预览中的`Last snapshot`明确表示上次空格快照，不冒充当前每帧分类。

两程序按 **Q/Esc** 或关闭预览窗口退出，默认60秒自动结束；`--duration 120`可改最长时间，最多3600秒。失败停止，不自动重发屏幕命令。驱动同步读取/USB请求正在等待时，退出可能需等其返回；`finally`负责摄像头、模型和SDK会话释放。

## 安装与模型

本机已经准备了隔离环境`output/pc_vision_screen/env`；模型也仅放在忽略目录`output/pc_vision_screen/`，不进入源码或发布包。与项目原`.venv`分开，避免OpenCV与OpenCV-contrib同时提供`cv2`。

复制项目到其他电脑时，先运行根目录 [准备视觉模块测试.cmd](../../../准备视觉模块测试.cmd)。该准备步骤会安装依赖并从Google固定地址下载约26MiB模型，逐个验证长度及SHA256。普通测试脚本只读本地模型，不在运行时下载。

| 模型 | 字节数 | SHA256 |
| --- | --- | --- |
| gesture_recognizer.task | 8373440 | 97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482 |
| efficientnet_lite0.tflite | 18582189 | 6c7ab0a6e5dcbf38a8c33b960996a55a3b4300b36a018c4545801de3a3c8bde0 |

模型来源与接口依据：[官方手势说明](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer?tab=Python)、[官方图像分类说明](https://developers.google.com/edge/mediapipe/solutions/vision/image_classifier?tab=Python)、[手势模型卡](https://huggingface.co/litert-community/MediaPipe-GestureRecognizer)。固定下载URL及SHA256在 [prepare_models.py](prepare_models.py)；需再分发模型时按上游模型许可办理，本项目不把模型并入wheel。

## 当前验证状态

- 已实现：两个独立程序、预览/真实输出开关、7P屏幕预设、退出释放、准备与启动入口。
- 自动化：依赖检查与两个真实模型的本地加载/合成画面推理通过；离线分类/稳定/拒识/异常释放检查及生产C++模拟屏幕文字/图像联调通过，详见 [验证记录](../../../docs/verification.md)。
- 实物：本轮没有打开真实摄像头或开发板；实际手势识别、物品识别和7P屏幕画面由本人稍后运行观察。`physical_verified=False`保持，模型成功加载和命令回执均不替代实物确认。

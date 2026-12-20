# 直接用Python识别、判断和控制

适用于SDK **0.18.0+distributed**。识别返回结果，自己的`if`决定怎样显示或控制设备。调用`ai.preview(result)`打开电脑预览。默认模型随包安装，第一次识别时离线加载。

用[一条命令安装](AI实验室分支使用说明.md)后，在IDE中选择同一Python解释器。直接运行[52 图像预览](../examples/portable/ai_labs/52_image_preview.py)或[53 手势预览](../examples/portable/ai_labs/53_gesture_preview.py)。两个示例只用电脑摄像头和弹窗。

## 板载摄像头与电脑识别

CAM 板保存相机配置并接入与电脑互访的 Wi-Fi，启用板载相机网页。电脑用当前分布式分支 SDK 取图和推理。需要上屏时，让另一块已保存屏幕接线的板通过 USB 接电脑。下面的 IP 和 COM 按实际设备替换。CAM 的地址可以从路由器或 [54 号只读例程](../examples/portable/54_board_web.py) 查询。

```powershell
# 只在电脑返回一个颜色结果
.\.venv\Scripts\python.exe examples/portable/63_board_vision.py --camera-ip 192.168.3.132 --mode color --once

# 连续识别物体类别和颜色，更新 COM4 屏幕
.\.venv\Scripts\python.exe examples/portable/63_board_vision.py --camera-ip 192.168.3.132 --screen-port COM4
```

| 模式 | 推理与输出 |
| --- | --- |
| `--mode object`（默认） | 内置 EfficientNet-Lite0 分类和颜色。可用 `--image-model 路径.npz` 换成课堂训练的分类模型。 |
| `--mode gesture` | 现有 MediaPipe 单手手势和颜色，结果写入 `pose.kind="hand_gesture"`。 |
| `--mode pose --image-model 路径.npz` | 用已有的课堂 NPZ 朝向分类模型识别离散标签，例如正面、侧面，结果写入 `pose.kind="orientation"`。 |
| `--mode color` | 只检查画面中央一半宽、一半高的固定窗口，适合测试红、橙、黄、绿、青、蓝、紫、粉色。 |

各模式的颜色字段均使用同一中央窗口。把单个目标放在中间并尽量盖住窗口，保持光照均匀。首版只接受占窗口至少 35% 且占参与颜色统计像素至少 60% 的颜色，白灰、暗部和混色可能返回空。白平衡可用 `--white-balance R G B` 调整，默认 `1 1 1`。模型分值阈值默认 `--min-score 0.65`，标签默认需 `--stable-frames 3` 个不同的处理帧连续一致。各字段独立确认，换物体或失去目标时清掉对应的上次结果。

终端输出一行一个 JSON。关键字段有 `status`、`source`、`frame_id`、`object`、`pose`、`color`。模型结果携带 `label`、`name`、`score`、`score_kind` 和 `model_id`。颜色有 `label`、`name` 和 `coverage`，后者是颜色在固定窗口里的像素占比。没有确认的字段为 `null`。连续模式按 Ctrl+C 释放会话。 `--once` 只输出一条，等到所选模式的主字段有效时退出 0，默认等待 12 秒，到时输出最近状态并退出 2。带屏幕的单次成功结果停留约 1.5 秒。连接配置或程序错误走标准错误，退出码 1。

相机格式默认 `--format auto`。可固定 `jpeg` 或 `rgb565`。CAM 板保持普通网页服务状态，USB 控制接管 CAM 会暂停取流。屏幕脚本使用保存的面板与方向，打开控制会话会临时接管屏幕和正在运行的 Program。相机错误及长期无新帧时清掉屏幕旧值。退出后按现有固件策略恢复默认页。 [参数与 SDK 合同](SDK函数说明与示例_V0.6.md#板载摄像头的电脑推理接口) · [验证记录](verification.md#board-camera-host-vision)

要在同一块屏幕看实时画面与结果，在上面的连续运行命令加 `--live-screen`。需要支持原生 JPEG 的 CAM、已配网并声明 `camera_display_live` 的屏幕板。屏幕板通过 Wi-Fi 直接接收 JPEG，电脑通过 USB 更新底部两行文字。同一 CAM 的两个观看槽位分别供电脑与屏幕板使用。运行结束释放 USB 会话及临时画面，保留板卡保存的配置。屏幕画面与标签各自取最新有效数据。短时抖动时电脑继续等待，标签按原有 1.5 秒时效清除。连续约 4 秒没有可用于识别的新帧，底部显示「识别重连中」，收到正常帧后自动恢复。

## 只配置屏幕，然后调用和判断

以下程序运行会打开电脑摄像头并改变真实屏幕。串口和方向采用当前用户选择的 **COM4、rotation=3**，不改原`hardware_defaults.py`。

```python
from ai_robot import Robot, Vision

with Vision() as ai, Robot(port="COM4") as robot:
    robot.display.set(panel="st7789_240x320", SCL=4, SDA=5,
                      CS=15, DC=7, RES=6, rotation=3)
    robot.start()

    result = ai.gesture()  # 相机采集、模型推理、连续3帧稳定检查已封装
    try:
        if ai.preview(result):
            if result["label"] == "Thumb_Up":
                robot.display.text("点赞！", x=8, y=8)
            elif result["label"] == "Open_Palm":
                robot.display.text("你好！", x=8, y=8)
            else:
                robot.display.text(result["name"] or "未识别到稳定手势", x=8, y=8)
            ai.preview_wait(3)
    finally:
        result["image"].close()
```

只需在自己的分支里调用`robot.led.color(...)`等已有方法，即可执行本人写出的动作。识别结果不会自动选择引脚、配置或工具。舵机仍须先按实物配置逻辑名、供电、共地与角度范围，不能由一个识别标签推定这些条件。

7P屏幕仍为GPIO4/5/15/7/6，无独立背光GPIO，默认无需SD卡。完整可直接运行的短程序：

- [45_image_function.py](../examples/portable/ai_labs/45_image_function.py)：`ai.image()`→`if`类别→照片/文字/灯光。
- [46_gesture_function.py](../examples/portable/ai_labs/46_gesture_function.py)：`ai.gesture()`→`if`手势→文字/灯光。

两个示例直接运行会弹出电脑预览并操作设备；有限循环次数由代码决定（保留本人对手势示例的500轮修改）。Q/Esc、关闭预览窗口或Ctrl+C退出时释放自有窗口、相机/模型及Robot会话。没有命令行运行开关或菜单，导入示例文件本身不执行`main()`。

## 电脑预览窗口

45/46号示例已加入弹窗，显示本次识别画面、中文显示名/英文类别、模型分数、是否通过及拒识原因；手势可叠加关键点。保留自己的if判断：

```python
while True:  # 放在上面的with Vision、Robot上下文内
    result = ai.gesture()  # 或ai.image()
    try:
        if not ai.preview(result, title="手势识别：Q/Esc退出"):
            break
        if result["label"] == "Thumb_Up":
            robot.display.text("点赞！")
    finally:
        result["image"].close()
    if not ai.preview_wait(.2):
        break
```

`preview(result,*,title='AI识别预览')`返回True继续，Q/q/Esc或窗口X关闭后返回False，不在下一轮偷偷重开。`preview_wait(seconds=0)`在等待期间处理窗口事件，参数须为0～3600有限秒；应在preview之后使用。使用普通`time.sleep`或`robot.wait`等待时，窗口不能处理事件，因此示例改用preview_wait。

预览在主线程运行，需要Python的Tcl/Tk及Pillow。首次显式调用才创建窗口；普通识别、导入和Vision构造仍不打开UI。窗口显示最近一次返回的识别帧；同步推理、摄像头读取及USB传图期间可能稍有等待，不是独立后台视频流。窗口只使用缩放副本，不修改或关闭result的原图；Vision.close关闭自己拥有的预览，不关闭其他程序窗口。窗口不可用/线程错误会清晰报错，不冒充已显示。

## 图像函数

```python
from ai_robot import recognize_image

result = recognize_image("我的图片.jpg")  # 不打开摄像头
try:
    print(result["label"], result["score"])
    if result["label"] == "banana":
        print("这是需要处理的类别")
finally:
    result["image"].close()
```

`recognize_image()`不传图片时从电脑摄像头拍一帧。循环中使用`with Vision() as ai:`和`ai.image()`，即可复用模型与相机，避免每轮重新加载。

| API | 参数与返回 |
| --- | --- |
| `Vision(camera=0,model_dir=None,*,image_model=None)` | 构造不打开任何设备；模型首次需要时加载，相机只在需要拍照时打开。image_model可指定自己的课堂NPZ；一个实例由一个线程调用。 |
| `ai.image(image=None,min_score=.65)` | `min_score`仅限关键字；image为本地路径、Pillow图片或SDK Frame；None从本相机取一帧。返回结果字典，不猜NumPy数组的RGB/BGR顺序。 |
| `recognize_image(image=None,camera=0,model_dir=None,min_score=.65)` | 后三个参数仅限关键字；单次调用，返回前关闭本次模型与相机；结果图片仍可使用。 |

使用本地EfficientNet-Lite0整图分类，返回英文类别；不是目标检测、OCR或任意物品百科。模型低分时`label=None,accepted=False`，候选仍保存在`candidate/candidates`中。不要绕过拒识直接用候选驱动动作。

## 手势函数

| API | 参数与返回 |
| --- | --- |
| `ai.gesture(min_score=.65,stable_frames=3)` | 参数仅限关键字；每次调用最多9帧，要求1～9帧内指定数量的连续相同单手类别。每次从新状态开始，不复用上一调用的候选。 |
| `recognize_gesture(camera=0,model_dir=None,min_score=.65,stable_frames=3)` | 全部仅限关键字；单次调用并关闭自有资源。循环推荐`Vision`。 |
| `ai.gesture_frame(frame, min_score=.65)` | 对单个外部 SDK `Frame` 调用现有手势模型。返回与 `gesture()` 相同形状的结果，返回图像由调用方关闭。连续帧的稳定判断可交给 `BoardVision`。 |
| `ai.close()` / `with Vision()` | 关闭自有相机及两个已加载模型，幂等；返回的图片由调用者拥有，不会被close偷偷关闭。 |

可识别标签为`Thumb_Up`、`Open_Palm`、`Closed_Fist`、`Pointing_Up`、`Thumb_Down`、`Victory`、`ILoveYou`，对应中文在`name`。无手、多手、未知类别、低分、未稳定、关键点出框或推理后帧超过1秒会拒识。时刻是本机读取帧后的单调时钟，不能证明摄像头驱动没有缓冲延迟。同步驱动读取/推理没有硬实时截止时间，9帧上限不等于固定秒数保证。

## 结果字段和图片所有权

| 字段 | 含义 |
| --- | --- |
| `label` / `name` | 通过阈值和时效检查的英文类别及显示名；拒识均为None。 |
| `accepted` / `reason` | 是否接受；拒识原因为`below_threshold/no_single_hand/unknown_gesture/incomplete_hand/unstable_gesture/stale_frame/no_classification`等。 |
| `score` / `score_kind` | 0～1模型分数或None；`model_score`不代表已校准概率。 |
| `candidate` / `candidates` | 原候选与最多三个图像候选，不等于已接受标签。 |
| `image` | 当前输入的独立Pillow RGB图片，可直接`robot.display.image(result["image"])`；用完调用`.close()`。不能把含图片的整个字典直接JSON编码。 |
| `points` | 已接受手势的21个归一化二维关键点；其他情况为None。 |
| `source/static/captured_at/frame_id` | 文件/传入图片为静态，captured_at=None；相机或Frame保留来源及单调时刻。导入静态图片不会被伪装为刚采集帧。 |
| `model_id/physical_verified` | 模型名称；physical_verified始终False。 |

合法拒识返回字典；非法参数/图片/后端结果抛`ValueError`，模型不存在抛`FileNotFoundError`，缺依赖、相机错误或资源清理失败明确报错，不降级为合成数据、不自动重试。即使一个资源关闭失败，仍尝试关闭其他自有资源；正文已有异常时清理错误作为warning保留，不覆盖正文异常。

## 内置模型和本地覆盖

内置模型在首次使用时核对长度和SHA256。教师需要查看状态或将权重复制到单独目录时可调用：

```python
from ai_robot import prepare_vision_models, check_vision_models
print(check_vision_models())           # 默认检查内置模型的路径和SHA256
print(prepare_vision_models('模型备份'))  # 从包内复制并校验，保留已有不同文件
```

选择顺序为`model_dir`、环境变量`AI_MAKER_MODEL_DIR`、包内模型。覆盖目录由使用者管理，缺文件会报错。旧源码缺少包内资源时沿用`~/AI_Maker_Models`，只有显式调用准备函数才会尝试官方源。完整安装的包内模型若校验失败，请重装SDK。来源、许可和校验值见[模型声明](../sdk/python/src/ai_robot/resources/models/NOTICE.txt)。

MediaPipe使用OpenCV-contrib，项目视觉依赖已统一到同一`cv2`提供包，避免同时安装opencv-python和opencv-contrib-python。统一SDK自动安装所需Python依赖；普通导入仍不加载相机、NumPy、Pillow或模型框架。旧菜单程序作为独立模块测试保留，本页函数为直接写程序的入口。

## 验证状态

已实现：直接函数/复用对象、返回值判断、原图返回和资源管理。自动化及模型CPU离线推理、短例→生产C++模拟屏幕/RGB结果见[验证记录](verification.md)。本轮仍未打开真实摄像头或串口，实际识别、7P画面方向与动作由本人运行观察；回执和合成/模拟检查均不替代实物确认。

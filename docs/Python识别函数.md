# 直接用Python识别、判断和控制

适用于本地SDK **0.17.0**。识别封装成普通函数，返回值交给自己的`if`判断；识别函数本身不操作开发板、不自动弹窗口或下载模型；调用`ai.preview(result)`明确打开电脑预览。电脑相机、模型和关闭流程由SDK管理，屏幕/灯光/舵机仍用已有SDK接口。

本机项目`.venv`已安装识别依赖，固定模型已放入当前用户`AI_Maker_Models`目录；在IDE中选择项目`.venv/Scripts/python.exe`，直接运行Python示例即可，不需要CMD菜单。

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

- [45_image_function.py](../examples/portable/45_image_function.py)：`ai.image()`→`if`类别→照片/文字/灯光。
- [46_gesture_function.py](../examples/portable/46_gesture_function.py)：`ai.gesture()`→`if`手势→文字/灯光。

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

## 安装与显式模型准备

本版本尚未发布；其他环境需安装当前本地源码或已核对的0.17.0 wheel。当前源码的Python安装命令为：

```powershell
python -m pip install --index-url https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple -e ./sdk/python
```

也可在Python中显式准备固定模型：

```python
from ai_robot import prepare_vision_models, check_vision_models
print(prepare_vision_models())  # 仅显式调用时准备，已有正确文件直接离线复用
print(check_vision_models())    # 只读本地文件与SHA256，不联网
```

默认目录为当前用户`AI_Maker_Models`，`model_dir`/环境变量`AI_MAKER_MODEL_DIR`可指定另一目录。准备函数验证固定长度和SHA256，原有不同文件保留并报错；并发准备不覆盖已出现的其他文件。模型不打包进wheel、不写进SDK安装目录。

MediaPipe使用OpenCV-contrib，项目视觉依赖已统一到同一`cv2`提供包，避免同时安装opencv-python和opencv-contrib-python。统一SDK自动安装所需Python依赖；普通导入仍不加载相机、NumPy、Pillow或模型框架。旧菜单程序作为独立模块测试保留，本页函数为直接写程序的入口。

## 验证状态

已实现：直接函数/复用对象、返回值判断、原图返回和资源管理。自动化及模型CPU离线推理、短例→生产C++模拟屏幕/RGB结果见[验证记录](verification.md)。本轮仍未打开真实摄像头或串口，实际识别、7P画面方向与动作由本人运行观察；回执和合成/模拟检查均不替代实物确认。

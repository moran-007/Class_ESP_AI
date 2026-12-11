# 可视化训练与统一SDK（0.17.0）

## 一次安装

普通电脑不用先下载工程，已有Python 3.11+和pip后，在任意目录执行一条指令即可安装统一SDK和全部Python依赖：

```powershell
python -m pip install --upgrade --index-url https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple "https://github.com/moran-007/Class_ESP_AI/archive/refs/heads/main.zip#subdirectory=sdk/python"
```

用系统Python执行即可安装到该系统Python，之后任意目录可导入；不强制使用项目`.venv`。源码来自GitHub，第三方库优先清华镜像。旧包迁移、离线整套依赖与系统限制见[跨电脑安装](跨电脑安装与直接导入_V0.5.md)。

SDK统一包含十二个实验界面、图像采集/训练/推理、识别预览和课堂示例。教师在准备使用的Python解释器中运行根目录[安装SDK.py](../安装SDK.py)一次，再运行[启动AI课堂.py](../启动AI课堂.py)。不需要学生分别安装NumPy、Pillow、OpenCV、MediaPipe或声音库；pip会按SDK依赖自动安装。Windows标准Python需要勾选Tcl/Tk；其他系统仍需系统提供Tk和相应设备驱动。

安装默认使用[清华PyPI镜像](https://mirrors.tuna.tsinghua.edu.cn/help/pypi/)的HTTPS地址，可用环境变量`AI_MAKER_PIP_INDEX`更换。不会修改电脑全局pip配置。源码安装等价于：

```powershell
python -m pip install --index-url https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple ./sdk/python
```

已有项目环境可继续运行`安装Python环境.cmd`，IDE选择项目`.venv`，这是可选入口。源码安装器先卸载旧0.1/0.2版独立GUI，再安装统一SDK；如检测到多个OpenCV分发重叠提供cv2，会先清理并统一重装opencv-contrib-python。统一SDK也保留`ai_maker_labs`模块和`ai-maker-labs`命令；旧`ai-maker-labs`分发只作为兼容依赖，不再持有另一套界面代码。SDK本身不会启动安装器、下载模型或打开设备。

这里的“一次安装”是自动处理依赖，不是把所有平台的二进制库塞进一个wheel；首次安装需要网络和目标Python/操作系统可用的依赖发行包。没有发布至PyPI，本次交付为GitHub源码。

## 低年级：点击操作

```python
from ai_robot import open_lab
open_lab('image')
```

也可调用`open_labs()`打开十二实验选择窗口。在主线程运行，窗口关闭后函数返回；不需要开发板或SD卡。

图像课堂按“输入类别 → 开启摄像头 → 采集样本 → 换类别继续采集 → 训练 → 测试 → 保存模型”操作。也保留图片文件导入和明确标记的合成数据演示。使用不同拍摄位置、背景和光照分别采集，训练与验证按采集组拆分；不要把同一连拍当作多次独立验证。采集与打开模型均由学生主动点击，默认不会使用摄像头。

保存的`.npz`是本地课堂模型，可以在高年级程序中继续使用；它不是MediaPipe的`.task`文件。默认轻量特征和小型分类模型无需额外下载权重。图像只是整图分类，不提供目标定位、OCR或任意物品问答。

## 高年级：用代码采集、训练和判断

下面是三个独立阶段。采集使用摄像头，模型和照片保存在自己指定的目录；反复改变物体、背景和位置采集后再训练。

```python
from pathlib import Path
from ai_robot import ImageTrainer

with ImageTrainer(Path.cwd() / 'AI_Maker_Training', camera=0) as trainer:
    for label in ('铅笔', '橡皮'):
        for group in range(3):
            input(f'放好{label}并换位置／背景，按Enter采集第{group + 1}组')
            trainer.capture(label, count=10)
    report = trainer.train('classroom_model.npz', epochs=20)
print(report)
```

正式分类时直接调用函数取返回值，再用自己的条件决定显示或动作：

```python
from ai_robot import Vision

with Vision(camera=0, image_model='classroom_model.npz') as ai:
    while True:
        result = ai.image()
        try:
            if not ai.preview(result):
                break
            if result['accepted'] and result['label'] == '铅笔':
                print('识别到铅笔，可在这里调用屏幕或动作函数')
        finally:
            result['image'].close()
        if not ai.preview_wait(0.1):
            break
```

屏幕仍使用原来的`Robot`接口。当前无SD卡的7P ST7789用已有默认接线，先配置屏幕再`robot.start()`；示例49展示完整的模型识别、电脑预览和屏幕显示。识别失败时`label=None`，不要把`candidate`当成已通过的分类。

## 接口、错误和限制

| 接口 | 参数、返回与注意事项 |
| --- | --- |
| `open_lab(name='image', workspace=None)` | 名称见十二入口；workspace为学习文件根目录，省略使用用户目录`AI_Maker_Labs`。仅主线程打开窗口，正常结束返回0；未知实验抛ValueError。 |
| `open_labs(workspace=None)` | 图形选择实验，取消返回0；选中后进入对应课堂，设备仍需主动启用。 |
| `ImageTrainer(root=None,*,camera=0)` | root省略使用当前目录AI_Maker_Training；构造不启动相机。学习照片不写入SDK安装目录，使用with或close释放持有的相机。 |
| `trainer.add(image,label,source='import',group=None)` | 保存一张标注样本，新增返回True、重复False；参数source/group仅限关键字，原图仍由调用者拥有。 |
| `trainer.capture(label,count=1,interval=.1,group=None,cancelled=None)` | 显式保存1～100帧，间隔0～5秒；一次调用使用同一采集组。返回label/group/requested/added/paths/physical_verified字典；count、间隔和取消回调仅限关键字，连续调用复用相机，with退出或close时释放，取消/失败保留已存照片。 |
| `trainer.train(model_path,report_path=None,...)` | 训练并保存NPZ，返回评价报告；支持原图像训练参数（epochs、batch、lr、seed、threshold、margin等），报告可另存JSON。样本不足或参数不合法会报错。 |
| `Vision(camera=0,image_model=None)` | image_model仅限关键字；指定课堂NPZ后图像分类使用它，不需要MediaPipe固定图像权重。加载仍为延迟执行。手势接口保持原行为。 |
| `ai.capture()` | 无需模型，返回独立RGB Pillow图片；用完调用`.close()`。相机仍由Vision上下文负责关闭。 |
| `ai.image(image=None,min_score=.65)` | 传入图片或从相机取帧；课堂模型保留存档ROI、margin和threshold，min_score可以进一步收紧；返回原识别结果字典。 |
| `copy_examples(directory,overwrite=False)` | 将SDK附带的32—51号示例复制到目录，返回实际写入的Path列表，不执行示例；默认跳过已有同名文件。 |

非法参数和模型内容抛ValueError；缺文件抛FileNotFoundError，设备不可用/清理失败明确报错。模型路径须为.npz，报告须为.json且不能覆盖dataset.json；模型与报告分别保存，报告保存失败时模型可能已经保存。采集取消抛InterruptedError，已采集照片保留。图像结果由调用者关闭，预览使用独立缩放副本。`preview`与`preview_wait`在Q/Esc或关闭窗口后返回False，程序应在下一次硬件动作前检查它。窗口与采集必须由一个主线程协调，长训练阶段不表示准确率可靠；模型分数不是已校准概率。

课堂模型和照片默认留在本地，不随源码上传。预训练图像/手势权重仍由`prepare_vision_models()`显式准备，镜像只覆盖Python依赖；不会把未知模型源当作已校验国内镜像。YOLO、MobileNet和Ollama扩展仍需对应本地资源，不是统一SDK默认附送的权重。

## 示例与验证状态

根目录`examples/portable/47_image_collect.py`、`48_image_train.py`、`49_custom_image_function.py`、`50_visual_classroom.py`、`51_bundled_examples.py`可直接用Python运行。SDK包含32—51号示例，通过`copy_examples('我的AI示例')`复制后修改；编写源位于`examples/portable/`，打包前用`scripts/sync_sdk_examples.py --check`核对一致。

已实现、必要自动化检查和包检查见[验证记录](verification.md)。本轮不访问真实摄像头、串口或屏幕，实际识别准确率、弹窗体验和7P显示效果由本人运行确认；`physical_verified=False`保持不变。SDK升级不自动刷新固件，也不改变当前无SD硬件的接线。

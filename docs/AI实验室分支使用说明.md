# AI 实验室分支使用说明

多设备整合分支 `codex/multidevice-integrated` 使用源码 SDK **0.18.0+distributed.2**。十二个实验室、内置图像和手势模型及 32—53 号 AI 示例来自同一套电脑端实现。使用本分支源码可同时获得这些模型与分布式设备接口。

在本分支目录用目标 Python 运行一次：

```powershell
python 安装SDK.py
```

安装脚本从清华镜像下载所需 Python 库。随后运行 `python 启动AI课堂.py`，也可在任意目录写 `from ai_robot import open_labs; open_labs()`。用 `copy_examples('AI示例')` 导出可修改的脚本。查看[本分支 AI 示例](../examples/portable/ai_labs/)。

52 号图像识别和 53 号手势识别使用电脑摄像头和随 SDK 安装的模型。`open_lab('image')` 打开图像训练工具，`ImageTrainer` 可用代码采集训练，`Vision(image_model='模型.npz')` 可识别自己训练的模型。

电脑端训练、识别和模拟无需开发板。实验室的硬件面板通过 USB 控制本地教学板。临时配置屏幕、舵机或音频时，面板要求设备声明 `session_pin_claims`。旧板如果缺少该能力，可以做模拟或尝试只启用 ADC、RGB 等不依赖临时接线的实验。分布式能力继续通过各自的固件与无线接口使用。

详细操作见[十二个实验](../labs/README.md)、[可视化训练和代码接口](可视化训练与统一SDK.md)及[图像与手势示例](Python识别函数.md)。本分支验证结果见[验证记录](verification.md)。

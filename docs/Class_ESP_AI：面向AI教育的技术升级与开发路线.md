# **Class_ESP_AI：面向AI教育的技术升级与开发路线**

**建议保留现有固件和 Python SDK，在其基础上增加独立的 AI 数据、训练、推理和教学实验模块，而不是重新开发整套机器人系统。**

这次开发的范围限定为前32节课程，面向小学五至六年级，每节120分钟。N节点异构协作、农业应用和高阶机器人暂时不作为本轮开发的必要条件。

我重新读取了你的 [Class_ESP_AI GitHub仓库](https://github.com/moran-007/Class_ESP_AI?utm_source=chatgpt.com)，包括实际 Python SDK 源码、固件目录、USB协议、发布记录及分支信息。你的现有工程已经具备比较适合增量开发的结构。

# **一、现有GitHub工程基础分析**

## **1. 当前分支情况**

| 分支                         | 当前定位                 | 本次开发建议                   |
| ---------------------------- | ------------------------ | ------------------------------ |
| `main`                       | 固件0.8.0、SDK 0.9.0基线 | 保留稳定版本及兼容测试         |
| `codex/sdk-0.11.0`           | 更新后的SDK发布分支      | 作为AI教学接口的候选基础       |
| `codex/wireless-multidevice` | 无线及多设备研发分支     | 保留独立演进，不阻塞AI课程开发 |

其中 [v0.11.0 Release](https://github.com/moran-007/Class_ESP_AI/releases/tag/v0.11.0?utm_source=chatgpt.com) 已经包含多页面Program、跨页变量、交互音频、NTP、教学恢复以及AI异步任务相关SDK能力。

但该发布分支没有包含最新0.10.0固件的完整实现，不能直接认为其中所有接口都可以运行在旧版教学固件上。

另一个重要发现是，你的 `codex/wireless-multidevice` 分支已经包含实际的无线协议、固件实现、设备配对和相关测试，不再只是之前讨论的架构规划。

## **2. 可以直接复用的模块**

| 现有文件           | 已有职责                 | AI课程中的用途           |
| ------------------ | ------------------------ | ------------------------ |
| `client.py`        | Robot连接及硬件控制      | 模型输出控制硬件         |
| `transport.py`     | 通信抽象                 | 保持AI与传输方式解耦     |
| `audio.py`         | PCM/WAV、录放、峰值及RMS | 声音数据集和特征分析     |
| `voice.py`         | 原AI语音网关             | 大模型及语音交互实验     |
| `program.py`       | 有界板端流程             | AI应用的固定规则执行     |
| `pages.py`         | 页面定义及验证           | AI识别结果展示           |
| `drawing.py`       | 图片绘制                 | 图像及可视化实验         |
| `turtle.py`        | Turtle绘图               | 坐标、像素及图形实验     |
| `editor/server.py` | 本地Web服务              | 参考本地AI实验室架构     |
| `device_core.cpp`  | 固件核心及命令处理       | 继续执行硬件动作         |
| `tests/native/`    | C++生产核心测试          | 保证原有硬件功能不受影响 |

源码参考：[Python SDK](https://github.com/moran-007/Class_ESP_AI/tree/main/sdk/python/src/ai_robot?utm_source=chatgpt.com) · [固件实现](https://github.com/moran-007/Class_ESP_AI/tree/main/firmware/ai_maker_s3?utm_source=chatgpt.com) · [USB通信协议](https://github.com/moran-007/Class_ESP_AI/blob/main/protocols/usb-v1.md?utm_source=chatgpt.com)。

现有工程最值得保留的不只是功能接口，而是已经建立的版本握手、能力查询、资源冲突检查、会话心跳、异常退出、教学恢复及软件回归测试机制。

这些对于中小学课堂教学尤其重要。

## **3. 需要特别注意无线开发分支的边界**

我进一步读取了 [wireless-v1.md](https://github.com/moran-007/Class_ESP_AI/blob/codex/wireless-multidevice/protocols/wireless-v1.md?utm_source=chatgpt.com) 和 `wireless.py`。

目前仓库可见的实现包括 ESP-NOW、LAN UDP、认证握手、HMAC校验、消息分片、重复执行防护、在线探测、远程GPIO及运行态屏幕控制。

但是该分支文档仍然明确限定为单peer、固定构建角色，未声明支持自动发现、多主仲裁和自动切换。

你此前说明已经在实物上实现了双设备自主切换和自动连接，因此你的本地开发进度可能已经领先于当前仓库。后续应以最新本地代码及测试记录为准。

**本轮AI课程开发不需要等待多设备功能成熟，可以两条研发路线并行。**

# **二、整体技术架构调整**

新增教学层

新增AI层

已有技术

核心原则是将两个系统分开：

| 现有 `ai_robot`  | 新增 `ai_lab`          |
| ---------------- | ---------------------- |
| 控制机器人的身体 | 提供机器学习与智能判断 |
| 连接硬件         | 管理数据               |
| 读取传感器       | 提取特征               |
| 控制执行器       | 训练模型               |
| 显示和播放       | 模型推理               |
| 板端流程         | 模型评价               |
| 设备异常处理     | AI预测及拒判           |

学生可以只使用 `ai_lab` 学习人工智能，也可以同时使用 `ai_robot` 制作真实机器人作品。

这样未来即使更换硬件平台，AI教学内容仍然可以继续使用。

# **三、GitHub工程目录调整**

建议在同一研发工程内增加独立Python包，而不是直接将NumPy、OpenCV和机器学习框架全部塞入原有SDK。

```
Class_ESP_AI/
│
├── firmware/                  # 已有，保留
├── protocols/                 # 已有，保留
├── editor/                    # 已有页面编辑器
├── config/                    # 已有配置
├── scripts/                   # 已有工具
├── tests/                     # 已有测试
│
├── sdk/
│   └── python/
│       └── src/ai_robot/      # 已有硬件SDK
│
├── ai_lab/                    # 新增AI教学平台
│   ├── pyproject.toml
│   ├── src/ai_lab/
│   │   ├── __init__.py
│   │   ├── dataset.py
│   │   ├── features.py
│   │   ├── prediction.py
│   │   ├── evaluation.py
│   │   ├── model_store.py
│   │   ├── bridge.py
│   │   ├── ml/
│   │   │   ├── knn.py
│   │   │   └── tree.py
│   │   ├── vision/
│   │   │   ├── camera.py
│   │   │   ├── features.py
│   │   │   └── classifier.py
│   │   ├── sound/
│   │   │   ├── recorder.py
│   │   │   ├── features.py
│   │   │   └── classifier.py
│   │   └── llm/
│   │       ├── classroom.py
│   │       └── tools.py
│   ├── tests/
│   └── README.md
│
├── lab_editor/                # 新增可视化实验室
│   ├── server.py
│   └── web/
│
├── examples/
│   ├── portable/              # 已有示例
│   └── ai/                    # 新增AI实验示例
│
├── curriculum/
│   └── foundation_32/         # 32节课程
│
└── docs/
    ├── AI教学开发指南.md
    ├── AI模型格式与接口.md
    └── AI实验验证记录.md
```

以上新增文件名均为建议，不是现有仓库已经存在的文件。

我建议独立打包：

```
# 现有硬件控制
from ai_robot import Robot

# 未来AI实验接口
from ai_lab import Dataset, Classifier
```

原来使用 `from ai_robot import Robot` 的所有学生程序不需要因为AI功能增加而修改。

# **四、完整研发路线**

P0

**基线冻结与兼容性整理**

固件、SDK、无线分支、教学环境

P1

**数据与机器学习核心**

Dataset、KNN、训练、测试、模型保存

P2

**计算机视觉实验**

摄像头、图片样本、图像分类、硬件反馈

P3

**声音识别实验**

WAV、特征提取、声音模型、机器人动作

P4

**大模型及受限智能体**

复用VoiceClient、知识问答、工具调用

P5

**AI Lab教学软件**

可视化采集、训练、评价、作品导出

P6

**32节课程产品化**

教师样机、实物验收、试课、标准化发布

## **P0：现有工程基线整理**

在研发AI功能之前，先确保现有版本不会受到影响。

具体工作：

| 任务         | 实施要求                             |
| ------------ | ------------------------------------ |
| 确认教学固件 | 记录真实板端版本及能力列表           |
| 确认SDK版本  | 固定本轮课程使用的SDK基线            |
| 整理分支     | AI功能与无线研发分别管理             |
| 现有测试     | 运行已有C++、Python及联调测试        |
| Python环境   | 建议以3.11或3.12作为首期课堂验证目标 |
| 依赖管理     | AI依赖与基础硬件依赖隔离             |
| 发布管理     | 记录固件、SDK、AI Lab及课程版本关系  |
| 知识产权     | 明确新增核心源码和课程资源的公开范围 |

建议建立新的研发分支，例如：

```
git switch codex/sdk-0.11.0
git switch -c feature/ai-education-foundation
```

这只是分支创建示例。实际操作前，需要确认你的最新本地SDK是否已经包含更新的固件适配和双设备功能，不应盲目从旧分支覆盖新成果。

现有的测试入口继续保留：

```
.\scripts\test.ps1
```

现有教学固件编译入口：

```
.\firmware\build.ps1 -Transport native-usb
```

仅新增电脑端AI能力时，不需要重新烧录ESP32。

# **五、P1：数据与机器学习核心开发**

这是整个32节课程升级最重要的部分，主要对应调整后的第9～14节。

## **1. 技术库选型**

| 技术库       | 用途                   | 优先级   |
| ------------ | ---------------------- | -------- |
| NumPy        | 数值计算、特征数组     | P0       |
| scikit-learn | KNN、决策树、分类评估  | P0       |
| Matplotlib   | 散点图、曲线、混淆矩阵 | P0       |
| Pillow       | 图像加载及处理         | P0       |
| OpenCV       | 摄像头及图像处理       | P1       |
| SciPy        | 声音频谱及特征分析     | P1       |
| PyTorch      | 神经网络及迁移学习     | 后续可选 |
| ONNX Runtime | 部署预训练模型         | 后续可选 |

scikit-learn已经提供分类模型、数据预处理流水线和测试集划分工具，适合直接作为教学实验的底层实现，无需重新开发一套机器学习框架。

scikit-learn 1.9.1 documentation+2



首期不要引入CUDA和复杂GPU训练环境。普通教学电脑能否满足训练要求，需要用实际学校设备进行测试。

## **2. 数据集管理模块**

新增 `ai_lab/dataset.py`。

需要支持三类数据：

| 类型    | 数据内容                  | 对应课程   |
| ------- | ------------------------- | ---------- |
| Tabular | 数值、重量、颜色、ADC特征 | 第9～14节  |
| Image   | JPEG、PNG等图片           | 第15～17节 |
| Audio   | PCM、WAV等音频            | 第18～20节 |

建议采用统一的数据结构：

```
{
  "schema_version": 1,
  "dataset_id": "fruit_classification",
  "task": "classification",
  "modality": "image",
  "classes": [
    "apple",
    "banana"
  ],
  "samples": [
    {
      "id": "sample_001",
      "label": "apple",
      "file": "images/apple_001.jpg",
      "group": "capture_session_01",
      "split": "train"
    }
  ]
}
```

`group` 字段用于区分不同物体或不同采集批次，避免把几乎相同的连续拍摄图片分别放入训练集和测试集，导致虚假的高准确率。

数据集需要支持新增、删除、修改标签、训练测试分组、样本数量统计和导入导出。

## **3. 第一个可实现的AI模型：KNN**

建议第一阶段同时实现两个版本：

- 教学版：可视化最近邻计算，帮助学生理解算法。
- 应用版：使用scikit-learn，实现统一训练及预测接口。

以下为拟开发的学生API。

```
from ai_lab import Dataset, Classifier

data = Dataset(task="classification")

data.add([2, 3], label="apple")
data.add([3, 4], label="apple")
data.add([4, 2], label="apple")

data.add([7, 8], label="banana")
data.add([8, 7], label="banana")
data.add([9, 8], label="banana")

model = Classifier(algorithm="knn", k=3)
model.fit(data)

result = model.predict([8, 8])

print(result.label)
print(result.score)
```

这是计划中的接口，当前GitHub SDK尚未提供。

### **KNN算法可视化**

**拟开发的KNN实验界面**

类别A

类别B

待预测样本

特征1

**5**

特征2

**5**

最近邻数量 K

135

模型预测

# **类别A**

邻居投票支持率

# **67****%**

| 最近样本 | 类别 | 距离 |
| -------- | ---- | ---- |
| 1        | A    | 1.41 |
| 2        | B    | 2.00 |
| 3        | A    | 2.24 |

本交互采用模拟样本演示算法，是未来教学软件的功能参考，不是GitHub中已有的实现。

学生应该能够看见模型为什么作出判断，而不只是看见判断结果。

## **4. 模型评估模块**

新增 `evaluation.py`。

第一版需要支持：

| 指标             | 教学意义               |
| ---------------- | ---------------------- |
| 样本数量         | 训练需要数据           |
| 训练集准确率     | 对已知样本的表现       |
| 独立测试集准确率 | 对未知样本的表现       |
| 混淆矩阵         | 哪些类别容易混淆       |
| 单次预测分数     | 本次判断的模型支持程度 |
| 推理耗时         | AI判断速度             |
| 拒判次数         | 模型不确定时的处理     |
| 错误样本列表     | 为改进提供依据         |

### **模型测试报告示意**

独立测试样本

# **30**

正确分类

# **26**

准确率

# **86.7%**

以上为模拟测试数据。实际准确率由学生采集的独立测试集决定。

## **5. 模型保存与加载**

首期模型文件建议使用经过严格校验的JSON及数值数组格式。

例如KNN可以保存样本特征、标签、K值及归一化参数，不一定需要pickle。

```
student_model/
├── model.json
├── features.json
├── labels.json
├── evaluation.json
└── README.md
```

不要直接加载来自学生或外部网络的不可信 `.pkl`、`.joblib` 模型，因为这类反序列化过程可能执行代码。

### **P1验收要求**

数据集能够正常导入导出；训练集和测试集可分离；可视化算法与应用版结果在约定条件下保持一致；模型可保存并恢复；完成至少5个可供学生独立操作的Python实验。

# **六、P2：视觉AI开发**

对应第15～17节，以及后续综合作品。

这是最适合做成产品展示的AI功能。

## **1. 摄像头技术路线**

[Vcubie for AI Learning Kids | VIA Ideali](https://images.openai.com/static-rsc-4/1eqKsrne_LFmXqH5wN6-BKNmQMP2OC7Z4Pa_elpKy3sv_dEWGSbRYIYTx8NuhM8EqKeTDh4Ox3VBfYmRTaqkKrPGk1vyAkHi0rjpfgF91SGuZUBs4Eh9cai3Ff7ZSBgW_8SGGhOFwrA9QQ3lfiXcb3Dnf_oblyMqINL4tqk0GYg?purpose=inline)

**方案A：电脑USB摄像头**

第一版优先

OpenCV直接取图，研发成本低，不修改ESP32固件。

[Shopee Singapore | Cheaper, Faster On Shopee](https://images.openai.com/static-rsc-4/dy1p0WTvzpHC3rQdszWGK-QIq3DTIxEMXN3jQE9bPUo5SgmHCh_u3qzeEGGRtfbHEUyVDINAxsorFkx4U6GbpPJu8uCmr5K8ZsOunmR5ks8b5KJNUsSu72TQhBG-e2qcDbetY7IfSE2ptqo09B3smAChMgaVlx355G0GyI_KqYA?purpose=inline)

**方案B：ESP32-S3-CAM**

后续扩展支持独立摄像头节点，需要新增图像传输及设备管理。

建议第一版使用电脑摄像头完成机器学习课程，不要因为摄像头固件或无线视频传输问题阻塞整个AI教学研发。

## **2. 摄像头接口抽象**

拟新增 `vision/camera.py`。

```
class CameraSource:

    def open(self):
        raise NotImplementedError

    def capture(self):
        raise NotImplementedError

    def close(self):
        raise NotImplementedError
```

针对不同设备实现：

```
CameraSource
├── USBCamera
├── ImageFileCamera
└── ESP32Camera（后续）
```

这样以后接入S3-CAM时，不需要修改模型训练代码。

## **3. 图像识别分成三个技术等级**

| 等级 | 实现方式                   | 教学价值         |
| ---- | -------------------------- | ---------------- |
| V1   | 颜色、轮廓等人工特征 + KNN | 理解特征和分类   |
| V2   | HOG等图像特征 + 分类模型   | 理解图像形状信息 |
| V3   | 预训练神经网络 + 迁移学习  | 理解深度学习应用 |

OpenCV已经提供HOG等图像特征处理机制，可以作为第二阶段视觉实验的参考。

OpenCV Tutorials



对小学五至六年级而言，V1更容易解释，但实际识别效果容易受光照、角度及背景影响。V3通常更适合复杂物品分类，不过需要额外模型、依赖及性能测试。

建议V1和V3最终都保留，让学生比较两种模型，而不是只使用一个黑盒。

## **4. 视觉教学SDK设计**

```
# 拟开发接口

from ai_lab.vision import Camera, ImageClassifier

camera = Camera(source=0)

model = ImageClassifier.load("fruit_model")

with camera:
    image = camera.capture()
    result = model.predict(image)

    print(result.label)
    print(result.score)
```

## **5. 视觉识别与现有机器人联动**

下面使用拟开发的视觉接口和仓库中已经存在的机器人接口组合：

```
from ai_robot import Robot
from ai_lab.vision import Camera, ImageClassifier

model = ImageClassifier.load("fruit_model")
camera = Camera(source=0)

with Robot(port="COM5") as robot:
    robot.start()

    with camera:
        image = camera.capture()
        result = model.predict(image)

        if not result.accepted:
            robot.led.color("red")

        elif result.label == "apple":
            robot.led.color("green")

        elif result.label == "banana":
            robot.led.color("yellow")

        robot.wait(2)
```

其中 `Robot`、`start()`、`led.color()`、`wait()` 均可在现有SDK源码中找到。`Camera`、`ImageClassifier`、`accepted` 是本次计划新增的部分。

`accepted` 应根据验证数据及拒判策略产生，不能简单地把模型预测分数视为真实概率。

## **6. 视觉数据流**

现有USB协议每行最大4096字节，不适合直接作为大规模图像流的传输协议。首期只发送识别结果对应的普通控制命令即可。

# **七、P3：声音AI开发**

这部分可以最大程度复用你现有的 `audio.py`。

仓库当前的 `AudioClip` 已经统一为16kHz、单声道、16bit PCM格式，具备WAV导入导出、峰值和RMS计算能力。

这正好为声音机器学习建立了数据基础。

## **1. 音频能力扩展**

| 功能         | 当前状态     | 开发内容          |
| ------------ | ------------ | ----------------- |
| 音频录制     | 已有         | 复用              |
| WAV保存      | 已有         | 复用              |
| PCM数据      | 已有         | 复用              |
| RMS及峰值    | 已有         | 复用              |
| 波形显示     | 需教学工具   | 新增              |
| 频谱显示     | 未见教学实现 | 新增              |
| 音频特征提取 | 新增         | FFT、能量、频带等 |
| 声音分类     | 新增         | KNN或其他分类模型 |
| 模型评估     | 新增         | 声音测试集        |
| 分类动作联动 | 新增         | 复用现有硬件SDK   |

## **2. 第一版声音识别场景**

建议先识别非人声的三类声音：拍手、敲桌子、摇铃，并增加背景噪声样本。

这样不需要首先开发复杂语音识别模型，也可以减少学生个人语音数据采集带来的隐私问题。

### **声音特征教学示意**

**拍手**

**敲击**

**摇铃**

合成波形，仅用于说明不同声音可以具有不同时间及频率特征，不代表真实麦克风测量数据。

可以使用NumPy和SciPy实现频谱及短时傅里叶变换实验。SciPy提供了 `ShortTimeFFT` 等相应处理能力。

SciPy v1.18.0 Manual+1



## **3. 直接复用现有录音接口**

根据仓库中的 [02_audio_record.py](https://github.com/moran-007/Class_ESP_AI/blob/main/examples/portable/02_audio_record.py?utm_source=chatgpt.com)，已有录音方法可以这样使用：

```
from ai_robot import Robot

with Robot(port="COM5") as robot:
    robot.audio.set(
        bclk=42,
        ws=41,
        din=21,
        dout=-1,
        sd=-1
    )

    robot.start()

    clip = robot.audio.record(seconds=3)
    clip.to_wav("clap_001.wav")

    print(clip.levels)
```

上述接线沿用仓库示例，需要根据实际板型、供电及引脚占用确认。

新增的声音分类器则负责处理这个AudioClip：

```
# 拟新增AI接口

from ai_lab.sound import SoundClassifier

model = SoundClassifier.load("sound_model")

result = model.predict(clip)

print(result.label)
print(result.score)
```

## **4. 声音实验开发重点**

固定录音时长；检测静音及严重削波；保持训练和推理预处理一致；支持不同声音强度；测试未知声音；防止扬声器播放的声音再次触发模型。

由于当前仓库验证记录仍然区分音频命令回执与实际麦克风、扬声器效果，首期需完成真实声学验收，不能只依靠I²S回执。

电脑麦克风及教师提供的WAV文件可以作为备用教学方案。

# **八、P4：大模型与受限智能体开发**

对应第23～24节。

你的项目已有 `VoiceClient`，不需要重新开发完整的AI对话接口。

我核对了SDK 0.11.0的 `voice.py`，其中已经具备：

| 实际方法                          | 用途               |
| --------------------------------- | ------------------ |
| `VoiceClient.ask()`               | 文本问答           |
| `VoiceClient.dialogue()`          | 音频交互           |
| `submit_text()`                   | 提交异步文本任务   |
| `submit_audio()`                  | 提交异步音频任务   |
| `get_job()`                       | 查询任务状态       |
| `wait_job()`                      | 等待结果及分段处理 |
| `RobotVoice.talk()`               | 机器人语音交互     |
| `record_start()` / `record_end()` | 交互式录音流程     |

参考：[SDK 0.11.0 voice.py](https://github.com/moran-007/Class_ESP_AI/blob/codex/sdk-0.11.0/sdk/python/src/ai_robot/voice.py?utm_source=chatgpt.com)。

## **1. 新增的不是聊天功能，而是教学功能**

建议设计三个实验：

| 实验           | 学习目标                           |
| -------------- | ---------------------------------- |
| 词语预测实验   | 理解语言模型根据上下文预测后续内容 |
| 有依据的AI问答 | 理解资料来源、错误答案和信息核验   |
| AI控制机器人   | 理解AI如何选择工具及调用外部能力   |

第一个实验甚至可以使用本地词频模型，不需要联网，也不需要学生使用开放式生成服务。

第二、第三个实验则通过教师控制的网关执行。

## **2. 将AI输出与硬件操作隔离**

例如AI只允许提出这样的结构化请求：

```
{
  "tool": "led.color",
  "arguments": {
    "color": "green",
    "duration_seconds": 2
  }
}
```

电脑端检查颜色、持续时间及权限后，才调用现有SDK。

第一版不允许大模型直接生成并执行任意Python代码，不允许访问任意GPIO，不允许任意联网，也不允许未经确认的危险动作。

注意，目前读取到的 `VoiceClient` 主要是文字及语音任务接口，不能据此确认原云端服务器已经支持JSON Schema约束或原生工具调用。如果没有，需要新增服务端接口，或者先采用教师预设任务和严格本地解析实现。

# **九、P5：开发AI Lab可视化教学软件**

现有 `editor/server.py` 已使用Python本地HTTP服务，默认监听 `127.0.0.1:8765`，可以参考其前后端结构。

我建议增加独立的 `lab_editor`，不直接破坏已有页面编辑器。

## **AI小创客 · AI Lab**

拟开发界面

数据实验室

模型训练

视觉实验

声音实验

硬件联动

**数据集**

[Red apple on an isolated white background.](https://images.openai.com/static-rsc-4/OS6BffHSYq7cWJAeTSBYetprBHixHtuyYEsT3tO3kBz1xOH9uNLfkbybVfrf6pVM7C5kkNGRTAFc0xhYt_h9LHqCiAx-W_p0T4PRUus_-w08OgSfRjaRb9Yc3DKvt8rYBFkzU7YB6XjW9LSTpBnQHqiS6Xuz5EbpP7GKhnX_qfjolO_bDKrLbDbHkGPRYkxV?purpose=inline)

苹果

**40张**

[banana isolated on white background with clipping path and full depth of field.](https://images.openai.com/static-rsc-4/r3txGbaOsfg0MFpIjSJJpyv6CQS1okkEZdBkz06CrgaaL67tN7IOqo7tcH-vRYmt6VraPD_0Ep7EJ_BAQZrEKGqTzq9lgCCpRFoyVjVtuCIi86vatW-bTfE459r_TEb9LTEzuRduH8sbb8J19CngswPS2AD3Th2t4VqJ26Of-WaPyObJferXU3sFuHu0_1y8?purpose=inline)

香蕉

**40张**

**模型训练**

算法：KNNK：3

**测试结果**

测试样本：20

# **90%**

正确18 / 错误2

模型版本：model-001

**机器人联动**

**ESP32-S3**

COM5 · 教学固件

设备连接示意

| 苹果 | 绿灯           |
| ---- | -------------- |
| 香蕉 | 黄灯           |
| 未知 | 停止或等待确认 |

功能布局概念示意，设备、数据集及预测结果均为模拟内容。

## **软件第一版必须实现的页面**

| 页面           | 功能                       | 优先级 |
| -------------- | -------------------------- | ------ |
| 实验导航       | 按课程打开指定实验         | P0     |
| 数据集管理     | 添加、标注、删除及分组     | P0     |
| 模型训练       | 算法选择及参数修改         | P0     |
| 模型测试       | 准确率、错误样本、混淆矩阵 | P0     |
| 摄像头         | 图像预览和采集             | P0     |
| 声音实验       | 波形、频谱及录音           | P1     |
| 机器人连接     | COM、版本、能力检测        | P0     |
| 动作绑定       | 将预测类别绑定到预设动作   | P1     |
| Python代码导出 | 从实验过渡到真实编程       | P1     |
| 实验报告       | 保存模型结果及学生结论     | P1     |

建议Web界面与Python代码使用同一套AI Lab核心API。

教师可以用图形界面演示，学生随后使用Python实现同样的任务，避免图形化工具和代码工具变成两套互不兼容的系统。

## **本地服务接口设计**

```
GET    /api/health
GET    /api/datasets
POST   /api/datasets
POST   /api/datasets/samples
POST   /api/datasets/split

POST   /api/models/train
GET    /api/models/jobs/{id}
POST   /api/models/predict
POST   /api/models/evaluate

POST   /api/camera/open
POST   /api/camera/capture
POST   /api/camera/close

POST   /api/robot/connect
POST   /api/robot/action
POST   /api/robot/stop
POST   /api/robot/disconnect
```

以上是建议接口，需要新增实现。

训练任务应在受管理的工作线程或进程中执行，避免模型训练时阻塞串口心跳和退出处理。摄像头、麦克风及串口也需要独占资源管理，不能由页面编辑器与AI Lab同时争用同一个硬件连接。

# **十、前32节课程与研发任务对应关系**

我重新核对了原始Excel课程规划。以下是建议的新课程对应研发内容，不涉及112项后续项目库。

| 课次 | 新课程名称           | 主要技术依赖            | 状态       |
| ---- | -------------------- | ----------------------- | ---------- |
| 1    | 认识AI与智能机器人   | Robot、设备查询、AI演示 | 部分新增   |
| 2    | 我的第一盏彩灯       | RGB                     | 已有       |
| 3    | 机器人的灯光节奏     | Python循环              | 已有       |
| 4    | 机器如何感知世界     | Digital GPIO            | 已有       |
| 5    | 让机器根据规则判断   | 条件判断                | 已有       |
| 6    | 规则与AI的区别       | 教师模型演示            | 新增       |
| 7    | 从指令到机器动作     | PWM、Servo              | 已有       |
| 8    | 让机器采集数据       | ADC、数据保存           | 部分新增   |
| 9    | 用规则进行分类       | 特征与阈值              | 部分新增   |
| 10   | 收集和标注样本       | Dataset                 | 新增       |
| 11   | 机器怎样学习相似性   | KNN可视化               | 新增       |
| 12   | 我的第一个AI模型     | Classifier              | 新增       |
| 13   | 让AI接受考试         | Evaluation              | 新增       |
| 14   | 为什么AI会判断错误   | 模型测试、数据改进      | 新增       |
| 15   | 机器眼中的图片       | Pillow、像素工具        | 部分新增   |
| 16   | 训练图像识别模型     | Vision、Dataset         | 新增       |
| 17   | 给视觉AI出难题       | 独立测试及拒判          | 新增       |
| 18   | 声音如何变成数据     | AudioClip、波形         | 部分新增   |
| 19   | 训练声音分类模型     | SoundClassifier         | 新增       |
| 20   | 让机器人识别声音     | Sound、RGB、Display     | 部分新增   |
| 21   | AI模型控制机器人     | Robot Bridge            | 部分新增   |
| 22   | 本地AI与云端AI       | Wi-Fi、VoiceClient      | 部分新增   |
| 23   | 大语言模型的基本原理 | 词语预测及受控问答      | 新增       |
| 24   | AI工具调用与安全     | Tool Router             | 新增       |
| 25   | AI机器人功能和尺寸   | 实物测量                | 原课程复用 |
| 26   | 纸板结构原型         | 结构设计                | 原课程复用 |
| 27   | CAD外壳建模          | CAD                     | 原课程复用 |
| 28   | 切片及小样打印       | 3D打印                  | 原课程复用 |
| 29   | 优化模型与感知条件   | 结构和AI测试            | 部分新增   |
| 30   | AI与硬件联合调试     | SDK、AI Lab             | 部分新增   |
| 31   | 完成装配与综合验收   | 软件、硬件和模型测试    | 部分新增   |
| 32   | AI创新作品发布会     | 实验报告、成果展示      | 部分新增   |

表中的“已有”表示底层能力在现有仓库中有相应实现，不代表所有修改后的教案都已完成或已通过课堂测试。

另外，原有课程第17～21节中的页面恢复、Program和计数器等内容，可以作为第22节离线运行实验及综合工程环节的可选资源继续保留。

# **十一、建议的AI教学API最终形式**

我建议学生代码保持和现有 `ai_robot` 一样简单，但底层过程必须可以被观察。

| 拟新增教学API               | 用途               |
| --------------------------- | ------------------ |
| `Dataset.add()`             | 添加训练样本       |
| `Dataset.split()`           | 划分数据           |
| `Dataset.summary()`         | 数据集统计         |
| `Classifier.fit()`          | 训练模型           |
| `Classifier.predict()`      | 单次预测           |
| `Classifier.evaluate()`     | 模型测试           |
| `Classifier.save()`         | 保存模型           |
| `Classifier.load()`         | 加载模型           |
| `Camera.capture()`          | 采集图像           |
| `ImageClassifier.fit()`     | 训练视觉模型       |
| `SoundClassifier.fit()`     | 训练声音模型       |
| `SoundClassifier.predict()` | 声音分类           |
| `Prediction.accepted`       | 是否接受本次判断   |
| `RobotBridge.run()`         | 执行通过校验的动作 |

学生最终应能够编写类似这样的代码：

```
# 拟开发的综合课程示例

from ai_robot import Robot
from ai_lab.vision import Camera, ImageClassifier

model = ImageClassifier.load("my_model")
camera = Camera(source=0)

with Robot(port="COM5") as robot:
    robot.start()

    with camera:
        result = model.predict(camera.capture())

        if not result.accepted:
            robot.led.color("red")

        elif result.label == "apple":
            robot.led.color("green")

        elif result.label == "banana":
            robot.led.color("yellow")

        print(result.label)
        print(result.score)

        robot.wait(2)
```

这种设计有一个很大的教学优势：学生前8节学习的条件判断、循环和硬件控制没有被废弃，而是直接用于后面的AI应用开发。

# **十二、未来软件是否需要支持双设备协作？**

可以支持，而且不需要让AI模型层知道主从关系。

首期定义简单的执行器适配接口，后续分别适配现有 `Robot` 和无线分支中的 `RemoteNode`。

但无线分支目前公开的命令白名单不包含远程舵机、音频和Program，所以不能直接宣称全部AI动作都可以在远程节点执行。只应开放经过对应能力检测及实际测试的操作。

你的双设备自主切换功能可以在后续接入适配层，无需重新训练AI模型。

# **十三、测试体系如何建设？**

你的仓库已经有比较完善的测试开发思路：使用真实生产C++核心进行主机测试，并让Python SDK与相同核心联调。

AI模块也应该沿用这种验证方式。

| 测试层级     | 主要测试内容                         |
| ------------ | ------------------------------------ |
| 数据单元测试 | 空数据、错误标签、重复数据、损坏文件 |
| 模型单元测试 | 已知样本、边界条件、K值、模型恢复    |
| 特征测试     | 图像尺寸、颜色通道、音频采样率       |
| 模型评价测试 | 防止训练测试泄漏、正确统计指标       |
| 硬件模拟测试 | 模型输出是否产生正确SDK调用          |
| 固件联调测试 | AI动作是否兼容真实DeviceCore         |
| 实物测试     | 灯光、屏幕、舵机、声学效果           |
| 异常测试     | USB断开、模型失败、摄像头占用        |
| 安全测试     | 非法动作、超范围参数、不可信模型     |
| 教学测试     | 学生能否完成实验并解释结果           |

建议增加独立入口：

```
.\scripts\test_ai_lab.ps1
```

不强制所有使用基础 `ai_robot` 的学生安装机器学习依赖。

对于动作控制，要保留现有会话心跳、输出释放和异常处理机制。模型推理超时、摄像头断开、AI程序退出时，应停止新的动作请求，并进入安全状态；现有6秒租约只是通信保护机制，不能替代高风险执行器的实时安全保护。

# **十四、建议研发周期与投入**

以下按一名熟悉Python和当前ESP32项目的开发者全职工作估算，包含软件开发、基本文档及测试，不包含完整班级试课的自然时间。

### **首期12周研发路线**

P0 · 基线整理

1周

P1 · 数据及KNN

2周

P2 · 视觉AI

2周

P3 · 声音AI

2周

P4 · 大模型及工具调用

1周

P5 · 教学实验平台

2周

P6 · 样机及课程验证

2周

0周2周4周6周8周10周12周

12周是建议的原型开发排期，未通过实际工作量评审。完整32节课堂验证还需额外安排。

| 开发阶段           | 预计投入   | 难度 |
| ------------------ | ---------- | ---- |
| 工程及环境整理     | 3～5人日   | 低   |
| 数据和模型核心     | 7～12人日  | 中   |
| 视觉AI             | 7～12人日  | 中   |
| 声音AI             | 7～12人日  | 中高 |
| 受限大模型应用     | 4～8人日   | 中高 |
| 可视化教学平台     | 10～20人日 | 中高 |
| 教师样机和课程适配 | 10～20人日 | 高   |
| 合计               | 48～89人日 | —    |

按2～3万元每人月、20个工作日计算，新增研发的情景成本约为4.8～13.4万元，不包含硬件、云服务、教学场地和长期维护。

# **十五、阶段性产品版本建议**

建议不要等全部功能开发完成后才发布，而是建立三条独立产品版本线。

| 产品          | 版本策略                   |
| ------------- | -------------------------- |
| `ai_robot`    | 沿用现有SDK版本            |
| 教学固件      | 沿用独立固件版本           |
| `ai_lab`      | 新建版本体系               |
| AI Lab Editor | 记录所需AI Lab版本         |
| 32节课程      | 使用独立课程版本及兼容清单 |

例如新增AI Lab可以按以下方式演进：

| 建议版本   | 交付内容                 |
| ---------- | ------------------------ |
| AI Lab 0.1 | 数据集、KNN、评价        |
| AI Lab 0.2 | 可视化模型实验           |
| AI Lab 0.3 | 图像分类                 |
| AI Lab 0.4 | 声音分类                 |
| AI Lab 0.5 | Robot Bridge             |
| AI Lab 0.6 | 受限AI工具调用           |
| AI Lab 0.9 | 完整课程配套预发布       |
| AI Lab 1.0 | 经过课堂验收的教学正式版 |

原硬件SDK可以继续保持公开教学使用，但考虑此前讨论的复刻风险，新增商业教案、核心产品管理系统及未公开的关键实现建议先放在私有研发环境，经过许可证及知识产权评估后再决定公开范围。

# **十六、最先应该开始开发什么？**

我建议把第一次开发任务控制在一个很小但完整的范围内。

**第一个研发里程碑：AI分类模型控制ESP32灯光。**

## **第一阶段开发任务清单**

**0****/****14**

环境

确定SDK与实板兼容基线

建立独立ai_lab Python包

数据

实现Dataset样本添加及标签管理

实现训练集与测试集分组

算法

实现KNN及模型预测

实现准确率和错误样本统计

实现模型保存与恢复

教学

实现二维KNN可视化

硬件

使用现有Robot SDK绑定RGB动作

测试

实现未知类别及低可信度拒判

完成模拟设备联调

完成真实ESP32灯光实验

交付

编写学生最短Python示例

编写教师实验指南及测试记录

 复制开发清单

完成这个里程碑，你就已经具备真正的AI教育实验闭环。

数据由学生提供，模型由学生训练，判断结果由学生测试，最终通过ESP32产生现实世界中的反馈。

后续图像、声音、智能体都可以在这个架构基础上扩展。

# **十七、最终产品形态**

## **AI小创客**

AI Maker Education Platform

**Robot SDK**

硬件控制能力

已有基础

**Robot Network**

分布式设备协作

已有研发成果

**AI Lab SDK**

数据、模型、训练与推理

本轮重点开发

**AI Lab Editor**

可视化实验与应用开发

本轮重点开发

**32节AI科学与机器人创新工程课程**

编程 → 数据 → 模型 → 智能应用 → 实体产品

## **总结**

你的GitHub项目现在缺少的并不是更加复杂的ESP32固件，而是位于机器人控制层之上的AI模型层。

现有固件已经提供了丰富的输入输出能力，Python SDK已经解决了硬件控制问题，双设备研发又为未来的多设备协作提供了基础。

接下来应当集中解决三个问题：

1. 如何让学生利用真实数据训练自己的AI模型。
2. 如何让学生观察、理解、测试和改进AI模型。
3. 如何将AI模型的输出连接到现有机器人及实际设备。

**首期无需增加新的主控芯片，无需重新设计PCB，无需强制部署端侧神经网络，也无需重新开发现有AI服务器。**

先利用电脑完成AI模型训练和推理，再使用现有ESP32-S3平台执行动作，是成本较低、课程落地难度较小、技术复用程度较高的开发路线。

本次已读取实际GitHub分支、源码接口、协议和原32节课程规划，但未修改仓库、未运行新增AI代码，也未取得你最新本地双设备自动切换实现。因此，新增目录、接口、版本及排期均为研发设计建议，需通过后续实现、软件测试、实机测试和学生试课完成验证。
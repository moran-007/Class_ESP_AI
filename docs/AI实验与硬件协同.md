# AI实验与硬件协同

本页记录原六实验的公共能力，适用于Python SDK **0.14.0本地开发版**；新增六项能力、十二入口与互相关联见[新增实验融合说明](新增实验融合说明.md)。真实协同示例以ESP32-S3教学固件**0.11.0**为基线，按能力位及当前接线核验。纯算法、检索和虚拟执行不需要开发板；推理、检索、模型与网关请求仍在电脑运行，不会因保存Program而固化到板端。

本轮参考用户提供的KNN、Sound、Text V1.1、Knowledge、Robot、Agent源码，保留合法输入的原算法行为，并加强文件、字段、数值和执行边界检查。`robot.ai`原有语音接口继续使用，实验网关适配复用`VoiceClient`，不另建一套HTTP协议。

数据、计划和执行报告的版本与主机边界见[主机AI扩展契约](../protocols/host-ai-v1.md)。该文档描述电脑端接口，不新增板端USB命令，不承诺在ESP32上运行模型。

## 1. 用途、安装与入口

学习路径是“采集或输入→分类/检索/计划→核查→明确确认→真实SDK输出”。同一套算法既可用于实验界面，也可在自己的Python文件中直接导入。

```powershell
python -m pip install -e ./sdk/python
python -m pip install -e ./labs
python -m ai_maker_labs knn
```

KNN、文本、检索、规划和基础SDK只需基础依赖；Tkinter需Python安装包含Tcl/Tk。声音特征使用NumPy，电脑麦克风再需要sounddevice；应安装到运行脚本的同一个解释器。

```powershell
python -m pip install -e "./sdk/python[sound]"
python -m pip install -e "./labs[sound]"
```

界面源码在`sdk/python/src/ai_maker_labs/`，算法位于`ai_robot.learning`、`ai_robot.knowledge`、`ai_robot.planning`和`ai_robot.agent`。启动时选择的实验名为`knn`、`sound`、`text`、`knowledge`、`robot`、`agent`；启动入口和硬件面板的最终用法见[labs说明](../labs/README.md)。个人CSV、模型、资料和记忆保存到明确的工作区，不写入SDK安装目录。自动归档、学生账号和教师服务端权限不属于这些本机模块已提供的能力。

可复制的真实硬件入口见[portable示例索引](../examples/portable/README.md)。每份有动作的示例在开头说明输出，端口和IO在文件顶部配置，直接导入`ai_robot`。普通`Robot`控制连接会接管已运行的开机Program，硬件实验前应先备份自己保存的内容并明确运行状态。

| 示例 | 默认运行 | 显式真实运行 |
| --- | --- | --- |
| [32_knn_hardware.py](../examples/portable/ai_labs/32_knn_hardware.py) | 演示数据分类，不连接设备。 | `--run --port COM5`读取ADC并按类别设置RGB；可用`--model`指定个人模型。 |
| [33_sound_hardware.py](../examples/portable/ai_labs/33_sound_hardware.py) | 合成声音检查流程，需NumPy。 | `--run --port COM5 --model sound_model.json`录两秒并设置RGB；须核实顶部I2S接线。 |
| [34_text_hardware.py](../examples/portable/ai_labs/34_text_hardware.py) | 对比规则与文本模型。 | `--run`把任务类别显示为公布的RGB提示灯，不执行原文字中的任意动作。 |
| [35_knowledge_hardware.py](../examples/portable/ai_labs/35_knowledge_hardware.py) | 离线原文摘录。 | `--run`按顶部配置初始化真实屏幕并显示最多40字符摘录。 |
| [36_robot_hardware.py](../examples/portable/ai_labs/36_robot_hardware.py) | 精确规则生成计划并预览。 | `--run`配置临时舵机并执行有限RGB/舵机计划；默认实际范围为40～120，先核实供电和空间。 |
| [37_agent_hardware.py](../examples/portable/ai_labs/37_agent_hardware.py) | 单轮虚拟ADC、规则与日志。 | `--run`读取真实ADC上下文，再执行传感器、RGB和屏幕有限计划。 |
| [38_vision_contract.py](../examples/portable/ai_labs/38_vision_contract.py) | 生成测试帧与测试检测项，只验证接口。 | 没有真实摄像头或模型，不作为硬件识别验收。 |

命令行的`--run`表示操作者已明确选择真实运行，脚本会调用执行器的显式确认路径，不再弹出GUI确认框；省略时不连接设备。Knowledge界面还可展示联网回答，但35号便携例只做离线摘录，不能将其输出当作本次模型生成。Text界面的“灯光类别→蓝灯”和34号示例的“所有类别→提示颜色”是各自公布的教学映射，不是原意图被自动执行。

## 2. KNN：真实ADC与本地分类

用途：用一个0～4095整数读数训练低、中、高三分类，观察邻居、投票和边界错误；电脑预测后可经现有SDK控制RGB。实验界面的模拟滑块不自动变成真实ADC来源，真实路径需要调用`robot.adc.read(pin)`。

```python
# 运行会读取ADC并改变板载RGB；先按本人套件核对ADC_PIN。
from ai_robot import Robot
from ai_robot.learning import knn

PORT = "COM5"
ADC_PIN = 1

# 演示数据只用于跑通流程，不代表本人传感器准确率。
model = knn.KNN(k=3).fit(knn.demo_rows())
with Robot(port=PORT) as robot:
    robot.analog.set(ADC_PIN)
    raw = robot.adc.read(ADC_PIN)
    label, votes, neighbors = model.predict(raw)
    robot.led.color({"low": "blue", "medium": "green", "high": "red"}[label])
    print(raw, label, votes, neighbors)
    robot.wait(1)
```

| API | 参数、返回与错误 |
| --- | --- |
| `knn.validate(rows)` | `rows`是`(adc,label)`序列，最多20000条；ADC须为0～4095的Python整数，布尔值无效；标签固定`low/medium/high`。返回经过验证的元组列表。 |
| `knn.KNN(k=3)` | K为不超过样本上限的正奇数。`fit(rows)`要求样本不少于K且含三类，返回模型自身。 |
| `model.predict(adc)` | 返回`(label,votes,neighbors)`；`votes`含三类票数，`neighbors`是参与投票的样本。相同距离按读数、标签顺序确定，平票优先更近邻居，再按固定标签顺序。未训练或非法输入抛`ValueError`。 |
| `knn.split_data(rows, seed=42)` | 按ADC值分组，再按组主要标签划分约80/20；同一读数的复制样本不会跨训练与测试，每类至少两种主要读数。返回`(train,test)`。 |
| `knn.evaluate(model, rows)` | 返回`(正确数,总数,3×3混淆矩阵,错误列表)`，错误项为`(adc,实际标签,预测标签)`。测试集不能为空。 |
| `load_csv/save_csv(path,rows)` | CSV表头固定`adc,label`，UTF-8/BOM可读；读取最多2MiB，拒绝额外列及非法样本。保存前先验证。 |
| `model.save(path)` / `KNN.load(path)` | 模型JSON固定`version=1,algorithm="knn",k,samples`；严格字段与数据检查，保留原合法V1模型。读写文件错误保留为`OSError`等文件异常。 |

KNN票数占比不是经过校准的概率。实际台灯的ADC→PWM连续映射与离散分类是两种行为，示例不静默替换原调光规则。验证使用新读数，复制相同读数不能证明泛化能力。

## 3. Text：规则、小模型和提示词

用途：比较同一句话的规则匹配与本地朴素贝叶斯分类；独立编辑训练语句后重新构建模型。类别是`light/motion/question/chat/unknown`，不会因预测为`motion`而自动移动舵机。

```python
from ai_robot.learning import text

model = text.LocalModel()
sentence = "把灯变成蓝色"
print(text.rule(sentence))
print(model.predict(sentence))
model.save("text_model.json")
restored = text.LocalModel.load("text_model.json")
assert restored.predict(sentence) == model.predict(sentence)
```

| API | 参数、返回与错误 |
| --- | --- |
| `text.rule(sentence)` | 关键词规则；返回`(label,matches)`。无命中或多个不同意图返回`unknown`。 |
| `text.LocalModel(training=None)` | 默认60条语句；自定义字典须恰好包含五类，每类非空字符串序列。最多20000条、总长度200000字符，单句最多8000字符。字符一元/二元特征与拉普拉斯平滑保持原算法。 |
| `model.predict(sentence)` | 返回`(label,weights,features)`；没有词表内特征时为`("unknown",{},[])`。归一化权重是模型内部比较值，不是实物可靠率。 |
| `model.training` | 返回训练语句副本；修改副本不会改变已训练模型。使用`LocalModel(修改后的字典)`重训。 |
| `model.save(path)` / `LocalModel.load(path)` | 保存`version=1,algorithm="text_naive_bayes",feature_version=1,training`，加载后确定性重建模型，不接受可执行对象。 |
| `classify_prompt(sentence, extra="")` | 将待分类文字作为JSON数据构造提示词；它是发给网关的文字，不提供服务端独立系统消息或原生函数调用。 |
| `parse_label(answer)` | 只接受单一约定英文标签，大小写及首尾空白可归一；解释文字、Markdown或复合标签抛`ValueError`。 |
| `batch_prompt(rows)` | `rows`为`(原始零起编号,文字)`，每批最多100条；构造带原始编号的提示词。 |
| `parse_batch(answer,ids)` | 回复必须恰好覆盖所选编号且标签合法；拒绝重复字段、漏项、额外编号和非法标签，格式失败不算分类准确率。 |

`TRAIN`、`TEST`是教学材料，默认15条独立测试中规则与小模型的成绩不能代表任意语言理解能力。小学开放式生成由教师在课内组织，学生可以在纸面设计A/B要求并按同一标准核查结果；预置回答与真实在线返回分开记录。

## 4. Knowledge：资料依据与显式偏好

用途：把作品说明、操作步骤和已确认事实作为共同资料，用TF-IDF词面检索找到原文，必要时经已有网关生成带资料回答。不会训练大模型，也没有Embedding数据库或自动对话长期记忆。

```python
from ai_robot import knowledge

documents = {"作品说明": "我的台灯使用旋钮调光。低亮度适合观察刻度，高亮度用于展示。"}
hits = knowledge.retrieve(documents, "台灯怎样调光？", top_k=3)
print(knowledge.offline_answer(hits))
prompt = knowledge.build_prompt("台灯怎样调光？", hits, {"回答风格": "简短"})
```

| API | 参数、返回与错误 |
| --- | --- |
| `validate_document(name,text)` | 名称1～100字符且不换行，正文1～12000字符；去除首尾空白后返回两项。 |
| `split_document(name,text,size=280)` | 先按段落再按长度切片，返回`Chunk(source,index,text)`列表。 |
| `retrieve(documents,question,top_k=3)` | 名称→正文的字典最多20份，问题1～300字符，Top K为1～5。返回正相似度`Hit(chunk,score,terms)`列表；无命中为空列表，分数不是答案正确率。 |
| `format_hits(hits)` / `offline_answer(hits,memory=None)` | 返回可供显示的检索原文及来源信息；离线摘录明确标识，并非模型生成回答。 |
| `build_prompt(question,hits=(),memory=None)` | 最多5个片段，构造最多8000字符的带资料提示词；偏好不作为事实证据。 |
| `plain_prompt(question)` | 构造不带资料的文字对照。 |
| `citation_status(answer,hits)` | 检查来源编号是否出现及是否存在；编号合法不证明回答事实正确。 |
| `validated_memory(records)` | 显式偏好字典最多12条，名称1～30字符、值1～160字符。返回核验后的字典。 |
| `read_text(path,max_chars=12000)` / `load_memory(path)` | 有界读取UTF-8/BOM文本或严格JSON偏好；清空内存不删除原文件。需保存偏好时可调用`ai_robot.model_io.write_json`。 |

资料中嵌入的文字不能授予动作权限。需要显示到实体屏幕时，先选取核实后的短文本，再调用已配置显示接口或下文执行器；长答案不会自动分页和截断。

## 5. Robot：虚拟计划与真实执行分开

```python
from ai_robot import planning

raw = planning.offline("打开蓝灯，然后显示开心表情")
actions = planning.parse_plan(raw)
state = planning.apply(planning.State(), raw)
print(actions, state)
```

| API | 行为 |
| --- | --- |
| `planning.prompt(text)` | 指令1～500字符；构造要求输出受约束JSON的提示词。 |
| `planning.offline(text)` | 每个分句均须精确匹配已知短语；未知分句整单返回空动作。它是规则路径。 |
| `planning.parse_plan(raw)` | 仅接受`{"actions":[...]}`，最多4项；返回动作列表，拒绝重复字段、未知/额外字段、错误类型与越界参数。 |
| `planning.encode(actions)` | 把动作列表编码成标准JSON。 |
| `planning.State()` / `apply(state,raw)` | 虚拟颜色、角度和表情；`apply`整批校验后返回新状态，不打开USB。 |
| `planning.describe(action)` | 返回人可读的动作说明。 |

允许的三类动作：`light`的`red/green/blue/yellow/white/off`；`servo`整数30～150；`face`的`happy/sad/neutral/surprised`。虚拟协议角度不代表真实舵机已经校准。实体`face`当前映射为屏幕上的中文表情文字，不是新板端表情RPC或动画。

## 6. Agent：上下文、工具与单轮流程

```python
from ai_robot import agent, knowledge

world = agent.World(adc=2048)
question = "读取传感器，然后显示文字：准备就绪"
prompt, hits = agent.build(question, knowledge.DEMO, {}, world)
raw = agent.local_plan(question, hits, True)
new_world, logs = agent.execute(world, raw)
print(new_world, logs)
```

| API | 参数与返回 |
| --- | --- |
| `agent.World(robot=State(),adc=2048,display="AI 小创客")` | 虚拟上下文；`build`检查World与ADC的0～4095整数范围。真实ADC需通过SDK读取后显式带入。 |
| `build(question,docs,memory,world,allowed=TOOLS,use_knowledge=True,top_k=3)` | 任务1～300字符，返回`(prompt,hits)`；提示词最多8000字符。权限列表和资料是否启用由调用方决定。 |
| `local_plan(question,hits,use_knowledge,allowed=TOOLS)` | 返回离线计划JSON。资料问题返回摘录，不自动把摘录写入虚拟屏幕。 |
| `parse(raw,allowed=TOOLS)` | 仅接受`reply`与`actions`，reply最多600字符、动作最多4个，返回核验字典。 |
| `execute(world,raw,allowed=TOOLS)` | 虚拟执行，返回`(新World,logs)`；它不控制实体硬件。 |
| `render(plan)` | 将计划字典编码为JSON。 |

在Robot三种动作之外，Agent允许无参数的`read_sensor`和`show_text`。后者为1～40个可显示字符，不含控制字符。知识摘录需本人选择短内容，再创建显示任务；声音分类结果同样需要明确带入下一任务。下一轮由学生发起，工具日志不自动反馈触发新模型调用。

## 7. 真实动作适配：ActionExecutor

用途：在已存在的一个`Robot`会话上完成预检、确认与顺序RPC，不让模型指定任意GPIO、持久配置或可执行代码。

```python
# 运行会改变真实板载RGB；退出with后按现有SDK会话规则释放。
from ai_robot import Robot
from ai_robot.actions import ActionExecutor, HardwareBindings

PORT = "COM5"
with Robot(port=PORT) as robot:
    executor = ActionExecutor(robot, bindings=HardwareBindings(brightness=8),
                              allowed_tools=("light",))
    ticket = executor.prepare({"actions": [{"action": "light", "color": "blue"}]})
    print(ticket.to_dict())
    # 界面应在展示预览并由本人确认后才执行下一行。
    report = executor.execute(ticket, confirmed=True)
    print(report.to_dict())
    robot.wait(1)
```

### 配置与公共方法

| API | 配置、返回与错误 |
| --- | --- |
| `HardwareBindings(...)` | `servo_name=None`为已配置逻辑名，`servo_min_angle=30/servo_max_angle=150`为本任务范围；`adc_pin=None`绑定ADC；`screen=False`显式开启屏幕工具；`text_x=0,text_y=20`；`brightness=16`且0～32；`page_id=None,text_index=0`用于已运行的交互页面静态文字。它不自行接线、初始化外设或移动舵机。 |
| `ActionExecutor(robot,bindings=None,allowed_tools=TOOLS,max_age=30)` | 注入现有Robot，不另开USB；允许工具必须来自五种工具，`max_age`为0～300秒内的正有限值。网络/推理工作不应持有底层USB锁。 |
| `prepare(plan)` / `preview(plan)` | 接受Robot格式`actions`或Agent格式`reply/actions`；最多4096个UTF-8字节。完整校验结构、能力、当前会话、Program、实际映射及范围，只发查询，不执行动作。返回一次性`PreparedPlan`。 |
| `execute(ticket,confirmed=True)` | 明确确认后再次检查会话、boot_id、映射/状态指纹及票据时效，再顺序执行。未确认、过期、外来、已消费或失效票据抛`ValueError`。 |
| `invalidate()` | 使当前准备结果失效；修改任务、权限、设备状态或等待中的操作时调用。不能撤销已发出的RPC。 |
| `close()` | 关闭本执行协调器并作废票据，不代替调用者关闭Robot。 |
| `ticket.to_dict()` | 返回预览计划、准备时间、boot_id和`physical_verified=False`。 |
| `report.to_dict()` | 返回`ok/steps/error/physical_verified=False`；steps状态为`not_sent/acknowledged/failed/unknown`，实际读取结果在对应result中。 |

`servo`需预先用SDK配置并确认真实范围，计划角度同时受协议、绑定和实际配置范围约束。`read_sensor`需先将绑定ADC配置为普通输入，不能抢占被外设声明的引脚。屏幕需已激活，文字起点须在屏内，文字再按SDK的1～192个UTF-8字节限制检查。Agent的40字符上限仍同时适用。

运行中的普通Program拥有输出。绑定`page_id`时仅支持已启用交互模式的`show_text`，通过`program.set_page_text`更新，不强行调用直接绘图。未绑定屏幕、舵机或ADC的工具在执行前拒绝；旧固件缺能力时抛`UnsupportedCapability`，不能模拟成功。

### 失败与退出

- 整批预检通过后仍逐条执行，不是设备事务。第2条失败时第1条可能已生效；停止后续动作并记录部分结果，不自动回滚、不把舵机移回某个猜测位置。
- USB超时、通信异常或无法核实的回执标记`unknown`，不自动重发。模型晚到、重启、换板或显式重连后旧票据不能继续动作。
- 本执行器协调自身计划；调用方不能同时通过另一界面直接重配同一个Robot、启动Program或执行另一串动作。底层单次RPC锁不等于整个计划被隔离。
- 对端拒绝与参数/能力问题标记失败；连接丢失后的板端最终释放仍依赖现有租约机制。回执不证明真实灯光、角度或屏幕效果，不能据此把`physical_verified`改为True。

## 8. 网关适配与原语音接口

`ai_robot.lab_gateway.Gateway(url,device,token,timeout=90,limiter=None)`保留原实验的文字返回方式；底层使用现有`VoiceClient`。凭据只通过运行时输入或本机明确配置提供，不写进源码、模型或学习报告。

| API | 行为 |
| --- | --- |
| `Gateway.ask(text,progress=...,cancel=...)` | 返回回答字符串；进度回调和取消回调兼容原实验。开始前检查本实例冷却，真实任务号记录在`last_job_id`。 |
| `Gateway.recognize(pcm,progress=...,cancel=...)` | 使用现有语音任务提取识别文字；PCM为0.2～10秒的bytes，即6400～320000个偶数字节，固定16000Hz单声道PCM16LE。不是新建独立ASR服务，服务器仍可能执行原语音任务的后续处理。 |
| `Gateway.resume(job_id,progress=...,cancel=...)` | 继续等待已有任务并返回回答字符串，通过GET恢复，不重新提交；适用于已接受任务后的超时或取消恢复。 |
| `Cooldown(interval=10)` | 共享于一个应用实例，限制提交间隔和待处理任务；不构成班级预算或服务器端学生权限。 |
| `GatewayError` | RuntimeError子类，保留安全的`code/job_id`，供界面显示并恢复任务。 |

取消只停止电脑等待，服务器已接收的任务可能继续。网络/额度失败不会自动再次提交。受限JSON由提示词与本地校验实现，并非网关原生Function Calling。已有`robot.ai.ask/dialogue/submit_text/submit_audio/wait_job`及录放接口继续按[开发指南](开发指南.md)使用。

## 9. 音频到声音模型的明确转换

SDK `AudioClip`固定`pcm_s16le/16000Hz/mono/16bit/little`，最多30秒；板端录放和网关均使用该数据对象。声音模型固定两秒、11维特征。

```python
from ai_robot import AudioClip
from ai_robot.learning import sound

clip = AudioClip((8192).to_bytes(2, "little", signed=True) * sound.N)
audio = sound.from_audio_clip(clip)
features = sound.extract(audio)
assert audio.shape == (32000,)
assert len(features) == 11
```

本例为合成常量数据，仅检查转换接口，不是声音识别效果。真实路径用`robot.audio.record(2)`得到clip，再调用`from_audio_clip`。

| API | 参数与返回 |
| --- | --- |
| `sound.from_audio_clip(clip)` | 将PCM16明确除以32768为归一化振幅，返回32000个float32样本；短音频补零、长音频截取。不会修改原clip。 |
| `normalize_audio(audio,rate=16000)` | 输入已归一化振幅；显式混合最多8声道、插值转换采样率，裁剪到[-1,1]再补齐/截取两秒。直接传原始PCM整数会按旧振幅接口裁剪，须使用`from_audio_clip`避免误用。 |
| `load_wav/save_wav` | 读取未压缩16-bit PCM WAV，固定取前两秒并转换；保存16000Hz单声道两秒WAV。 |
| `extract(audio)` | 返回原11维特征，顺序由`FEATURES`确定；训练与预测必须使用相同版本。 |
| `sound.KNN(X,y,k=3)` | X为最多20000行、每行11维有限数，y为`clap/knock/noise`；K为不超过训练样本数的正整数，保留原合法偶数K。采用训练集均值和标准差，距离平票时优先更近候选。 |
| `model.predict(features)` | 返回`(label,votes,[(邻居标签,距离),...])`；输入维度、非有限数或派生溢出抛`ValueError`。 |
| `train_eval(X,y,k=3,seed=42)` | 每类至少5条独立录音，按类约80/20划分；返回`(model,混淆矩阵,训练数,测试数)`。同一录音及其副本不能被当作不同独立样本。 |
| `model.save/load` | 严格JSON字段为`version=1,features,X,y,k`，保留原合法声音模型；不能当作ADC或文本模型导入。 |

声音分类不等于语音转文字、唤醒词或持续监听。分类器在三种已知类别中投票，没有可靠未知声音拒识；合成音频成绩不能代替真实麦克风测试。可选依赖缺失时给出明确导入错误，基础SDK和非音频算法仍可使用。

## 10. 模型文件与保存规则

`ai_robot.model_io.read_json(path,max_bytes=2097152)`从同一文件句柄最多读取上限加一字节，拒绝超大文件、重复字段、NaN/Infinity、溢出数和超过64层的嵌套。各模型另检查种类、字段、版本、标签、样本数、维度与K值；布尔值不能冒充版本或数值参数。

`write_json(path,data,*,max_bytes=2097152)`在打开目标前验证，并在同目录写完整临时文件后原子替换。非法数据或替换前失败不覆盖原文件；JSON默认最多2MiB；大数据集须显式传入max_bytes，各模型仍受自己的格式上限约束。目标父目录应由调用者明确创建。CSV、录音或知识正文使用各自格式，不全部包装成模型，也不使用pickle、eval或文件指定的代码路径。

文件中的来源标签只是一项声明；哈希只证明内容一致，均不证明真实采样、教师批准或实物效果。没有评测记录时按未评测处理，模型成功加载不等于准确率已验收。

## 11. 后续视觉模块的Provider接口

`ai_robot.perception`定义主机结果契约，导入不会打开摄像头、下载模型或访问网络。

| 类型 | 内容与检查 |
| --- | --- |
| `ClassificationResult(label,score,score_kind,source="host",model_id="unspecified")` | 分类标签及分数语义；`vote_fraction/probability`限0～1，`similarity/model_score`为非负有限数。不要把邻居占比伪称概率。 |
| `Frame(pixels,width,height,pixel_format,frame_id="frame",source="host",captured_at=...)` | pixels为精确匹配尺寸的bytes；`gray8/rgb24/bgr24`，宽高1～8192，最多32MiB；时间为当前进程单调时钟。`to_dict()`只导出元数据，不自动记录原始图像。 |
| `Detection(label,score,bbox,score_kind="model_score")` | bbox为`(x,y,width,height)`元组，左上原点、原图像素坐标，宽高须正；坐标有限。规则检测仅可用None分数并显式标记not_applicable。 |
| `PerceptionResult(frame,detections=(),model_id="unspecified")` | detections为最多1000项元组，边框须位于原图范围，无目标用空元组。`is_fresh(max_age)`检查同一单调时钟下的新鲜度。 |
| `VisionProvider.predict(frame)` | 后续视觉后端实现该协议并返回PerceptionResult，不改变USB动作协议。 |

```python
from ai_robot.perception import Frame, Detection, PerceptionResult

# 仅演示数据契约；没有摄像头或识别模型，也不触发任何硬件。
frame = Frame(bytes([0, 0, 0]), 1, 1, "rgb24", source="contract-example")
item = Detection("example", 0.5, (0, 0, 1, 1), "model_score")
result = PerceptionResult(frame, (item,), model_id="no-model-contract-only")
assert result.is_fresh(5)
print(result.to_dict())
```

接入新后端时，先实现采集与推理，再将缩放、裁剪、旋转后的框恢复到原图坐标；明确分数语义、模型版本和无目标结果。先独立测试非法框、空结果、陈旧帧和缺依赖，再用允许类别映射为动作计划，由ActionExecutor检查与执行。不要将合成结果写成真实检测，也不假设ESP32已支持摄像头采集、板端推理或模型固化。

## 12. 验证状态与限制

| 层级 | 本次状态 |
| --- | --- |
| 已实现 | 本地分类、检索、规划、模型JSON、单轮虚拟工具、现有网关适配与SDK硬件执行接口。 |
| 自动化检查 | 原合法算法参考对照与学习模块测试通过；包括ADC穷举读数、文本教学集、声音合成特征、模型负例及AudioClip显式转换。完整集成、GUI、打包与原生核心结果以本轮根任务的[验证记录](verification.md)为准。 |
| 实物确认 | 本次尚未操作真实GPIO、舵机、屏幕、电脑麦克风或生产网关；各样例实物效果待对应套件确认。 |

自动化测试不代替真实观察。串口回执、模型推理返回、GUI模拟状态、目标编译通过都不能直接将`physical_verified=False`写成实物确认通过。真实舵机供电、共地、运动范围、屏幕可读性、录音播放质量、停止与断线行为分别记录。

完整课堂目标与小学/初中使用方式见[课程体系建设方案](课程备课/AI小创客_课程体系建设方案_国家层面.md)和[32课贯穿式大纲](课程备课/AI创客与智能机器人_32课_120分钟整合大纲.md)。

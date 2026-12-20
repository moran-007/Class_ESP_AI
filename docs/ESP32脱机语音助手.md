# ESP32 脱机语音助手

ESP32 上电后连接已保存的 Wi-Fi 并校时。按一下按钮，设备用 I²S 麦克风录音，经 HTTPS 访问已配置的语音和问答服务，在屏幕显示识别文字和回答，再用功放播放语音。首次安装和配置通过 USB 完成，使用时给 ESP32 独立供电并保持它能访问服务器。

```text
按钮 → ESP32 录音 → Wi-Fi / HTTPS → 语音与问答服务
屏幕和扬声器 ← ESP32 ← 识别文字、回答和音频 ← 服务端
```

## 准备固件和接线

使用 N16R8 通用固件 `0.12.0-dev.21`、源码 SDK `0.18.0+distributed.2` 与固件回报的 `standalone_voice` 能力。本节使用普通 ESP32-S3 N16R8 板、ST7789 SPI 屏、INMP441、MAX98357A、扬声器及一个常开按钮。先保存屏幕的型号、SPI 引脚和方向。已有可用屏幕配置时，助手会使用该配置。先按实际分区安装匹配的通用固件。 [固件安装与版本兼容](固件安装与版本兼容.md) · [屏幕设置](SDK函数说明与示例_V0.6.md#robotdisplay--屏幕与绘图)

| 外设 | ESP32 示例连接 | 对应配置 |
| --- | --- | --- |
| 按钮 | GPIO2 与 GND，或板载 BOOT | 外接按钮用 `button_pin=2`。板载 BOOT 通常接 GPIO0，选 `button_pin=0`，等设备启动并就绪后短按 |
| INMP441 和 MAX98357A 共用时钟 | BCLK 接 GPIO42，WS/LRCLK 接 GPIO41 | `bclk=42`、`ws=41` |
| INMP441 数据 | 麦克风 SD 接 GPIO21，L/R 接 GND | `din=21`、`mic_channel="left"`。L/R 接高电平时用 `"right"` |
| MAX98357A 数据与使能 | 功放 DIN 接 GPIO40，SD/EN 接 GPIO39 | `dout=40`、`sd=39`。模块硬件保持使能时可用 `sd=-1` |
| 屏幕 | 使用已保存的 ST7789 SPI 映射 | 屏幕方向与背光沿用该配置 |

表中的 GPIO 是例值。按自己的接线填写，避开同板相机、SD、屏幕和已占用引脚。使用 BOOT 时，保持按键松开再上电或复位，GPIO0 在启动时决定是否进入下载模式。 [ESP32-S3 启动模式](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html)

INMP441 使用 3.3 V，各模块与 ESP32 共地。扬声器接功放的扬声器端子，初次播放先用低音量。 [I²S 接线与测试](开发指南.md#i²s-麦克风与功放)

## 填写服务器设置

先按服务器提供的 API 选协议，再填写 HTTPS 地址、API 密钥和协议需要的其他参数。用户名可选，供自己的服务器按用户执行规则。

| 协议 `protocol` | 服务器地址 `url` | 需要额外填写 |
| --- | --- | --- |
| `voice_gateway_v1` | 兼容网关的 HTTPS 源站或 `/voice-api/v1` 地址 | 原项目网关使用设备 Token 作为 API 密钥，必要时填已登记的 `device_id` |
| `openai_compatible` | 提供 `chat/completions` 的 API 基址，例如 `https://api.openai.com/v1` | 填聊天 `model`。如果问答供应商采用不同的音频接口，另填兼容的 `speech_url` 与 `speech_api_key` |
| `custom_json` | 自有服务器接收 JSON 的**完整端点**，例如 `https://ai.example.org/api/ask` | 填兼容的语音基址和语音密钥，按接口填写鉴权头、问题字段和回复路径 |

API 密钥可用 1～512 个可打印 ASCII 字符，且不含空格。网关、兼容聊天和语音请求使用 Bearer 鉴权，自定义聊天还可选 `X-API-Key` 或 `Api-Key`。可选用户名用 1～64 个 ASCII 字母、数字及 `._@:-`，随网关或聊天请求的 `X-User-Name` 发送。网关设备 ID 用 3～64 个 ASCII 字母、数字及 `._:-`，随 `X-Device-ID` 发送。密钥保存在板端配置中，使用命令行的隐藏输入提示填写。 [完整参数](SDK函数说明与示例_V0.6.md#robotai--脱机语音助手)

### 直连兼容 API

板端把录音打包成 WAV 调用 `audio/transcriptions`，把得到的文字送给 `chat/completions`，再调用 `audio/speech` 获取 PCM 语音。聊天与语音可用不同的供应商。语音服务需要支持兼容的转写与合成端点，合成按 24 kHz PCM 返回，由板子转换为 16 kHz 播放。 [转写接口](https://developers.openai.com/api/docs/guides/speech-to-text) · [合成接口和 PCM 格式](https://developers.openai.com/api/docs/guides/text-to-speech)

| 聊天服务 | API 基址与模型示例 |
| --- | --- |
| OpenAI | `https://api.openai.com/v1`，选择账号可用且支持 Chat Completions 的模型，例如 `gpt-6.1-terra`。 [模型端点](https://developers.openai.com/api/docs/models/gpt-6.1-terra) |
| DeepSeek | `https://api.deepseek.com/v1`、`deepseek-flash`。如使用 DeepSeek 的原生语音接口，需由你的服务器适配端点，或另填兼容语音服务。 [聊天配置](https://api-docs.deepseek.com/quick_start/agent_integrations/workbuddy/) · [原生转写接口](https://api-docs.deepseek.com/api/asr/) · [原生合成接口](https://api-docs.deepseek.com/api/tts/) |
| 通义千问 | 从百炼复制工作空间和地域对应的 `/compatible-mode/v1` 基址，模型例如 `qwen4-max`。聊天与兼容语音分别配置。 [地域端点与模型](https://www.alibabacloud.com/help/en/model-studio/qwen-api-via-openai-chat-completions) |

填写 `--stt-model`、`--tts-model` 和 `--tts-voice` 时看所选语音服务的模型与音色清单。OpenAI 官方计划在 **2027 年 1 月 6 日**停用 `tts-1`、`tts-1-hd` 和 `gpt-4o-mini-tts`，其后可把 `speech_url` 与 `speech_api_key` 指向提供上述兼容接口的语音服务，或用语音网关适配新的语音工作流。 [OpenAI 合成接口说明](https://developers.openai.com/api/docs/guides/text-to-speech)

例如，用 DeepSeek 聊天和独立兼容语音服务时，按真实地址和模型填写以下参数。脚本会分别提示输入两项密钥。

```powershell
python examples/portable/60_standalone_voice.py --port COM4 --enable --protocol openai_compatible --url https://api.deepseek.com/v1 --model deepseek-flash --speech-url https://speech.example.org/v1
```

### 对接自己的 JSON 问答接口

例如服务器接收 `POST https://ai.example.org/api/ask`。请求体中的问题字段叫 `question`，回答位于响应的 `data.reply`，配置如下。若回答放在数组中可用数字下标，例如 `data.items.0.reply`。

```powershell
python examples/portable/60_standalone_voice.py --port COM4 --enable --protocol custom_json --url https://ai.example.org/api/ask --auth-header X-API-Key --prompt-field question --reply-path data.reply --speech-url https://speech.example.org/v1
```

脚本分别提示填写聊天和语音密钥。自定义接口接收转写后的文字，输出可解析的 JSON 回答。加 `--username student1` 可让服务端通过请求头 `X-User-Name` 或 JSON 字段 `username` 读取用户名。填写自己的语音模型名称时，用 `--stt-model`、`--tts-model` 和 `--tts-voice`。 [直连和自定义请求](../protocols/voice-gateway-v1.md#兼容直连与自定义-json)


## 一次配置并独立运行

1. 给板子接上 USB，保存能联网的 Wi-Fi。使用 ESP-NOW 的板按网络说明切换到可连接路由器的工作方式。 [USB Wi-Fi 配网](开发指南.md#usb-wi-fi-配网)
2. 查能力与状态，再显式启用。将 `COM4`、地址和引脚改成你的实际设置。示例在终端隐藏输入密钥。自动配置可从当前环境读取 `AI_MAKER_VOICE_API_KEY` 与 `AI_MAKER_SPEECH_API_KEY`。 [配置脚本](../examples/portable/60_standalone_voice.py)

   ```powershell
   python examples/portable/60_standalone_voice.py --port COM4
   python examples/portable/60_standalone_voice.py --port COM4 --enable --url https://ai.example.org --protocol voice_gateway_v1 --button-pin 2
   ```

   用自建网关的用户名规则时，加 `--username student1`。原项目网关要求设备登记时，加 `--device-id class-s3-01` 并在密钥提示处输入对应的 Token。

3. 结束 USB 控制会话后给板子独立供电。屏幕进入就绪状态后按一下按钮，再对着麦克风说话。每次按下启动一段固定时长的录音，默认为 4 秒，可配 1～10 秒。录音完成后自动请求服务器，回答显示在屏幕并通过扬声器播出。下一轮先松开按钮，再按一次。

也可在自己的 Python 程序中调用 SDK。已有 Wi-Fi 与屏幕设置时，下面的代码只配置助手。

```python
from getpass import getpass
from ai_robot import Robot

with Robot(port="COM4") as robot:
    settings = robot.ai.configure_standalone(
        enabled=True,
        url=input("AI 网关的 HTTPS 地址：").strip(),
        protocol="voice_gateway_v1",
        api_key=getpass("API 密钥："),
        username=input("用户名（可选）：").strip() or None,
        device_id=input("设备 ID（按服务器要求）：").strip() or None,
        button_pin=2, record_seconds=4,
        bclk=42, ws=41, din=21, dout=40, sd=39,
        mic_channel="left", volume=20,
    )
    print(settings["enabled"], settings["state"])
```

启用时，助手优先使用屏幕与音频资源。USB 控制会话可接管，接管会中断当前板端问答。会话结束后按板端模式恢复，原有 CAM 接收和 Program 保存内容可在关闭助手后继续按各自的开机设置加载。只读会话适合查询运行情况。关闭助手用 `--disable` 或 `robot.ai.configure_standalone(enabled=False)`，同时清除板端保存的助手凭据。

## 测试按键、屏幕与整轮问答

最短测试脚本默认读取 `state` 和 `error`。首次配置或更换服务时，把脚本顶部的 `SAVE_CONFIG` 改为 `True`，填写串口、服务地址和凭据选项，再从终端运行。音频沿用 SDK 的默认 GPIO，屏幕使用板上已保存的接线。配置后可把 `SAVE_CONFIG` 设回 `False`，重复运行即可读状态。 [最短测试脚本](../examples/portable/61_standalone_voice_test.py)

```powershell
python examples/portable/61_standalone_voice_test.py
```

COM4 在 `ready` 后短按 BOOT 即可提问。可基于状态写自己的测试逻辑。手写的 `Program` 页面在固化 Program 模式运行，语音助手模式使用固件绘制的问答页面。 [手写页面与固化程序](开发指南.md#自定义固化页面与后台整数变量)

## 运行状态与排查

`robot.ai.standalone_status()` 返回状态、资源活动标记与最近的错误。启用后还返回地址、协议和接线参数。回报用于检查公开配置和运行情况。密钥用于板端向配置的服务器认证。语音助手自动使用已保存的网络时钟服务器与时区，缺省使用固件的网络时间服务器。有效时间用于校验网关证书。

| 现象或状态 | 检查方法 |
| --- | --- |
| `disabled` | 用 `--enable` 保存配置 |
| `paused` | 结束仍在使用板子的 USB 控制会话 |
| `waiting_wifi` | 检查已保存的 Wi-Fi、路由和板端地址。切出 ESP-NOW 后会重新加载配网与校时 |
| `waiting_clock` | 检查网络时间服务器是否可达。用 `robot.ai.standalone_status()` 看助手是否进入 `ready`。已开启独立时钟功能时，也可查询 `robot.clock.status()` |
| `ready`、`recording` | 等到就绪后按键并说话。若状态未切换，核对按钮 GPIO 和共地 |
| `waiting_reply`、`playing` | 分别表示等待服务端结果和正在播报 |
| `error` | 读取 `error`。`RESOURCE_CONFLICT` 时检查已保存的屏幕和当前 GPIO 占用，包括 USB 结束后仍待清理的 SD 资源。`GATEWAY_CREDENTIALS` 时检查服务密钥，`GATEWAY_PROTOCOL` 时核对接口路径、返回 JSON 或音频格式，`GATEWAY_NETWORK` 与 `GATEWAY_TIMEOUT` 时检查 DNS、路由、证书和服务延迟 |

语音按 16 kHz、单声道、16 位小端 PCM 录制与播放。网关模式每轮提交一次任务，轮询完成后下载完整语音。直连模式依次转写、问答、合成。屏幕展示可容纳的识别文字及回答开头，字符使用固件 GB2312 字体。已取得文字回复但音频合成或下载失败时，屏幕仍显示回复并提示未播报。 [数据格式及端点限制](../protocols/voice-gateway-v1.md#esp32-脱机语音助手)

## 验证记录

| 范围 | 本轮状态 |
| --- | --- |
| 实现 | 通用固件、Python 配置与只读查询、便携示例 |
| 自动化 | 统一板 C++ 测试覆盖按键、录音、回复显示与播报状态，以及 USB 取消和释放。SDK 语音测试 58 项通过 |
| ESP32-S3 构建 | N16R8 通用固件目标编译通过 |
| 实板回执 | COM4 启动 dev.21，读到助手能力。短按 BOOT 后完成录音并发起服务器请求 |
| 本地实物 | 已确认本地麦克风收音及喇叭回放，短提示音与回放人声都听清 |
| 服务器联动 | COM4 配置新 HTTPS 网关后，拔掉电脑并独立供电，现场确认 BOOT 触发录音、屏幕显示正确回答并播报。协议回报 `physical_verified=false` |

固件、配置和测试数据的分项结果见验证章节。 [拔线实测](verification.md#2026-12-18-com4-语音助手拔线实测) · [初次验证](verification.md#2026-12-17-esp32-脱机语音助手)

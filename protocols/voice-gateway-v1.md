# AI 网关接口

电脑 SDK 复用原项目 `cloud_server` 的 HTTP 接口。板端语音助手可直接访问网关、OpenAI 兼容的 HTTP API 或自定义 JSON 聊天端点。旧 `pc_server` 使用独立的 `/v1/job` 和 `/v1/audio` 路由。 [USB 音频协议](audio-v1.md) · [ESP32 脱机语音助手](#esp32-脱机语音助手)

| 操作 | 路径（`/voice-api/v1` 前缀） | 内容 |
|---|---|---|
| 语音问答 | `POST /dialogue` | `audio/L16`，按本服务约定为 16 kHz、单声道、16-bit 小端裸 PCM，来自 `AudioClip.pcm`。不是 WAV。 |
| 文字问答 | `POST /text-dialogue` | JSON `{"text": "你好"}`；最多 8000 字符。 |
| 查询进度 | `GET /jobs/{job_id}` | 提交返回 202 和 32 位小写十六进制任务号。轮询 `queued/transcribing/generating`，`completed/failed` 停止。读取 `recognized_text`、`answer_text` 和非负整数 `segment_count`。 |
| 查询已就绪的分段 | `GET /jobs/{job_id}/segments?after=N` | 启用 `on_text` 或 `on_segment` 时使用。从 `after=-1` 开始，按连续 `index` 读取 `text`。续取时 `N` 是已处理的最后一个段号。逐段播报时还校验 `sample_rate` 和 `byte_count`。文字和音频回调均在完成后查询任务详情，核对最后段号加一等于 `segment_count`。 |
| 下载单段回复 | `GET /jobs/{job_id}/segments/{index}/audio` | 启用 `on_segment` 时逐段下载，按 16 kHz PCM 解析。以校验过的任务号和段号构造路径。`robot.ai.record_end()` 下载后立即调用设备播放，不等待整段音频接口。 |
| 下载完整回复 | `GET /jobs/{job_id}/audio` | 任务完成后下载已拼接 PCM，要求 `audio/L16`、`X-Audio-Sample-Rate: 16000`，大小最多 960000 字节。 |

电脑 SDK 的网关请求带 `X-Device-ID` 和 `Authorization: Bearer <设备 Token>`。远程使用 HTTPS；HTTP 仅允许回环地址。SDK 不跟随重定向或服务返回的 URL，固定由配置地址与已验证的任务号构造请求；不请求设备本地动作。服务器可能记录录音、文字和用量，按管理员设置决定。

网关本地模拟测试可在原项目启动 `cloud_server` 的 mock 模式、注册一个测试设备，再在示例选择相应服务器地址。mock 使用模拟识别、回复和合成音，适合验证 HTTP 与接口；真实 ASR/LLM/TTS 和音频实物效果须分别验证。

客户端把 HTTP 401 归为 `invalid_credentials`。HTTP 402、带有明确额度错误的 HTTP 429 或带有明确额度错误的失败任务归为 `quota_exhausted`，普通 HTTP 429 归为 `rate_limited`。任务未报告原因时，客户端提示任务失败并给出任务号。原始服务错误正文不输出到控制台。

## SDK 0.9.1 的任务控制

`VoiceClient` 和 `robot.ai` 的 `submit_text(text)`、`submit_audio(clip)` 只提交一次 POST，拿到任务号即返回；`get_job(job_id)` 只发一次 GET。`wait_job(job_id, ...)` 只轮询和下载，不重新提交任务，也不新增网关路由。`ask()` / `dialogue()` 仍是一次提交后等待的兼容入口。

`get_job()` 校验请求和响应任务号、状态、文字类型及非负段数，仅返回 `job_id/status/recognized_text/answer_text/segment_count/error`。等待中的文字允许为空。失败状态可以查询，`error` 是 SDK 的通用失败或额度提示，不返回数据库历史字段、供应商错误正文或服务端 URL。`wait_job()` 遇到失败则抛出 `VoiceError`。

在拿到有效任务号之后，网关异常的 `VoiceError.job_id` 保留该编号。超时后可用相同服务器和同一设备凭据再次 `wait_job(job_id)`，每次调用使用新的等待预算；在客户端重建或电脑程序重启后也可恢复，前提是应用保存了任务号且服务端尚未清理任务。POST 没拿到有效编号时结果可能未知，不能据此自动重发。

`wait_job(..., after_segment=N, on_segment=...)` 或 `on_text=...` 只处理 `N` 之后的段；初始值为 `-1`。调用者保存已成功处理的最后段号，以避免播放重复。最终返回的识别和回复文字仍是完整任务内容。两种同步回调均暂停网关等待计时，回调自己的异常向上传递，SDK 不重发提交。

`ask()`、`dialogue()` 与 `wait_job()` 可传 `threading.Event` 给 `cancel_event`。事件置位后停止本地等待并抛出 `VoiceError(code="cancelled")`；已置位的事件阻止快捷入口提交 POST。在网络读取和回调之间检查事件，轮询等待可由事件唤醒；已经阻塞的网络调用或正在执行的同步回调需要先返回。清除事件或换一个事件后可以凭编号继续等待。

当前对话网关没有任务取消路由。SDK 不发送 DELETE、不保证停止服务端生成，也不回滚已经显示的文字或已经播放的音频。`robot.ai.cancel_recording()` 只停止尚未提交的本地采集，等待采集线程释放后丢弃录音，不发 HTTP 请求；已经进入 `finish_recording()` 的一轮不能再用它取消。

`ask(..., on_segment=...)` 允许文字提问后逐段获取音频；`dialogue(..., on_text=...)` 允许只处理语音任务的文字段。`talk(stream=True)` 与默认的 `finish_recording()` 复用同一分段端点播放，返回的 `VoiceReply.audio` 为 `None`。单段和整段 `AudioClip` 均有 30 秒上限，长回答应选分段，不能把多段拼接后假定仍符合单段限制。`play=False` 仅省去电脑端下载/播放，语音问答仍由服务器执行完整流程，不是独立 ASR 接口。

以上电脑 SDK 任务接口复用原有网关端点。历史本地 HTTP 回归及独立审查结果见 [验证记录](../docs/verification.md)。

## ESP32 脱机语音助手

板端以 HTTPS 请求服务端并校验目标证书。地址为配置中保存的 API 地址。配置由 USB 保存，录音和语音回复在运行时直接经过板端 Wi-Fi。 [配置及接线](../docs/ESP32脱机语音助手.md) · [USB 配置协议](usb-v1.md#脱机语音助手)

网关模式 `voice_gateway_v1` 使用以下完整一轮流程。

| 步骤 | 请求和回报 |
| --- | --- |
| 提交录音 | `POST /voice-api/v1/dialogue`，`Content-Type: audio/L16`。内容为 16 kHz、单声道、16 位小端裸 PCM。提交成功返回 HTTP 202 与 32 位小写十六进制 `job_id` |
| 等待回答 | `GET /voice-api/v1/jobs/{job_id}`，HTTP 200。回报的任务号须匹配。`queued`、`transcribing`、`generating` 继续等待；`completed` 时读取 `recognized_text` 和 `answer_text`；`failed` 结束当轮 |
| 下载语音 | `GET /voice-api/v1/jobs/{job_id}/audio`，HTTP 200，带 `Content-Type: audio/L16` 和 `X-Audio-Sample-Rate: 16000`。非空、长度为偶数的 PCM，最多 960000 字节 |

三步都使用 `Authorization: Bearer <api_key>`。如果填写了对应配置，还发送 `X-User-Name` 和 `X-Device-ID`。原项目网关使用设备 Token 和设备 ID，自建网关可按需校验这些请求头。

### 兼容直连与自定义 JSON

`openai_compatible` 把识别文字送往聊天基址的 `POST /chat/completions`，传 `model` 与当前问题的 `messages`，从 `choices.0.message.content` 读取回答文字。聊天和语音可以使用不同的基址与密钥。 [Chat Completions 参考](https://developers.openai.com/api/reference/resources/chat)

`custom_json` 向配置的完整 HTTPS 端点发 JSON。用 `prompt_field` 指定问题字段，`reply_path` 选取回复字符串，支持点分字段和数字数组下标。填写用户名时，聊天请求带 `X-User-Name`，自定义 JSON 也包含 `username` 字段。若问题字段本身命名为 `username`，该字段用于问题，用户名通过请求头发送。`auth_header=Authorization` 使用 Bearer 值，`X-API-Key` 和 `Api-Key` 使用密钥原值。

例如，`prompt_field=question`、`reply_path=data.reply` 对应下面的请求体与响应体。

```json
{"question": "你好"}
```

```json
{"data": {"reply": "你好，有什么想问的？"}}
```

两种直连模式的语音服务均需这两个端点，鉴权用语音服务的 Bearer 密钥。

| 步骤 | 请求和回报 |
| --- | --- |
| 转写 | `POST /audio/transcriptions`，multipart 表单含 `model` 与 16 kHz 单声道 PCM WAV 的 `file`，HTTP 200 JSON 的 `text` 返回文字 |
| 合成 | `POST /audio/speech`，JSON 含 `model/voice/input/response_format`，其中 `response_format=pcm`。HTTP 200 回传非空、偶数字节的 24 kHz 16 位小端 PCM，媒体类型为 `audio/pcm` 或 `application/octet-stream`。板端最多接收 1440000 字节，转换至 16 kHz 后最多 960000 字节 |

板端 JSON 回报上限为 16 KiB，问答使用 90 秒的网络预算。HTTPS 连接和数据读写使用 8 秒的单次 I/O 等待上限，直连模式等待转写、聊天或合成响应头最多 30 秒。遇到重定向或 HTTP 失败时返回错误。等待或下载过程可由 USB 接管在本地中断。HTTP 失败、校验失败和等待超时通过助手状态字段报告。 [OpenAI 转写接口](https://developers.openai.com/api/docs/guides/speech-to-text) · [OpenAI 合成及 PCM 格式](https://developers.openai.com/api/docs/guides/text-to-speech)

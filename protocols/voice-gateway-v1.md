# 电脑端 AI 网关接口

SDK 复用原项目 `cloud_server` 的 HTTP 接口。这里不改变 [USB 音频协议](audio-v1.md)。旧 `pc_server` 的 `/v1/job` 和 `/v1/audio` 路由是另一套协议，不应填作本客户端的网关。可为原 `cloud_server` 使用本机模拟提供方或现有生产提供方，不需要新增服务器。

| 操作 | 路径（`/voice-api/v1` 前缀） | 内容 |
|---|---|---|
| 语音问答 | `POST /dialogue` | `audio/L16`，按本服务约定为 16 kHz、单声道、16-bit 小端裸 PCM，来自 `AudioClip.pcm`。不是 WAV。 |
| 文字问答 | `POST /text-dialogue` | JSON `{"text": "你好"}`；最多 8000 字符。 |
| 查询进度 | `GET /jobs/{job_id}` | 提交返回 202 和 32 位小写十六进制任务号。轮询 `queued/transcribing/generating`，`completed/failed` 停止。读取 `recognized_text`、`answer_text` 和非负整数 `segment_count`。 |
| 查询已就绪的分段 | `GET /jobs/{job_id}/segments?after=N` | 启用 `on_text` 或 `on_segment` 时使用。从 `after=-1` 开始，按连续 `index` 读取 `text`。续取时 `N` 是已处理的最后一个段号。逐段播报时还校验 `sample_rate` 和 `byte_count`。文字和音频回调均在完成后查询任务详情，核对最后段号加一等于 `segment_count`。 |
| 下载单段回复 | `GET /jobs/{job_id}/segments/{index}/audio` | 启用 `on_segment` 时逐段下载，按 16 kHz PCM 解析。以校验过的任务号和段号构造路径。`robot.ai.record_end()` 下载后立即调用设备播放，不等待整段音频接口。 |
| 下载完整回复 | `GET /jobs/{job_id}/audio` | 任务完成后下载已拼接 PCM，要求 `audio/L16`、`X-Audio-Sample-Rate: 16000`，大小最多 960000 字节。 |

每次请求带 `X-Device-ID` 和 `Authorization: Bearer <设备 Token>`，不使用管理员或厂商凭据。远程使用 HTTPS；HTTP 仅允许回环地址。SDK 不跟随重定向或服务返回的 URL，固定由配置地址与已验证的任务号构造请求；不请求设备本地动作。服务器可能记录录音、文字和用量，按管理员设置决定。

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

验证边界：以上为电脑 SDK 对既有端点的组合，不改变 USB 协议或固件。本地 HTTP 回归及独立审查结果见 [验证记录](../docs/verification.md)，真实声音效果需按实物记录分别确认。

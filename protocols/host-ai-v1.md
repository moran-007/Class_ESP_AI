# Host AI contracts v1

## 局域网 CAM 与视觉反馈（本地扩展）

`read_camera_frame` 向显式局域网 IPv4 上的 CAM 发送 `GET /frame?format=jpeg`。接受 HTTP 200 和 `image/jpeg`，以 `Content-Length` 读取最多 160 KiB。要求唯一的 `X-Camera-Format: jpeg`，以及宽、高、帧编号、传感器、CRC32、帧龄头 `X-Camera-Width/Height/Frame/Sensor/Crc32/Age-Ms`。宽高须为 320×240，帧编号为正整数。校验 CRC32 和 JPEG 后返回 `Frame(rgb24)`。来源含 CAM 地址和端口，时间戳以本地请求开始时间减去设备报告的帧龄计算，使读取耗时计入新鲜度判断。

`VisionGate` 根据 `Frame` 和 `Vision.image` 的同一来源、ID 与时间戳判断连续证据。需两或三张不同的新鲜帧、识别结果 `accepted=True`、`static=False`、类别在显式映射中。返回映射值或 `None`。同一来源最多记录 1024 个 ID，达到预算后可显式 `reset()` 或切换来源。它不拥有 USB 会话或动作执行器。

These are Python host contracts added in SDK 0.13.0, not new ESP32 USB commands.
The existing USB JSONL protocol, heartbeat, lease, audio PCM and firmware 0.11.0
remain unchanged. No inference model is uploaded to the board by these APIs.

## Classification and future image providers

`ClassificationResult(label, score, score_kind, source='host', model_id='unspecified')`
exports `schema_version=1`, `kind='classification'` and `physical_verified=False`.
`score_kind` is `vote_fraction`, `similarity`, `model_score` or `probability`.
The last name is a provider declaration, not proof of calibration. Vote fractions
are not calibrated probabilities. All scores are finite and nonnegative; fractions
and probabilities are at most one. Text metadata must encode as valid UTF-8.

`Frame(pixels, width, height, pixel_format, frame_id='frame', source='host',
captured_at=monotonic())` accepts immutable, tightly packed `gray8/rgb24/bgr24`
bytes, exact byte count, dimensions 1..8192 and a maximum 32MiB buffer. Time is
the producing host's monotonic time, not wall-clock time or a cross-host timestamp.

`Detection(label, score, bbox, score_kind='model_score')` uses original frame
pixels `(x,y,width,height)`, top-left origin, positive extent and finite coordinates.
The provider must undo resize/crop/rotation. `PerceptionResult(frame, detections,
model_id)` accepts a tuple of at most 1000 detections, all within the frame.
An empty tuple means no detection. `is_fresh(max_age, now=None)` rejects future
and expired timestamps; the application must check it before deriving actions.

`VisionProvider.predict(frame)->PerceptionResult` is a structural Python protocol.
It does not supply a camera, framework, model, automatic tool registration or a
device-side vision feature. `to_dict()` includes image metadata, never raw pixels.
The deterministic portable example is explicitly a contract test.

## SDK 0.14 host extensions

Rule detections may use `score=None` only with `score_kind="not_applicable"`. Numeric detection and classification semantics remain unchanged; a rule match is not a fabricated confidence. Vision adapters convert half-open original-image `xyxy` to SDK `xywh`, without rescaling YOLO output a second time.

Imported reports are static evidence, with `captured_at=None` and separate import time/source declarations. They are not recreated as fresh `Frame` objects. Suggestions cannot select GPIO, change bindings, authorize tools or bypass preparation and explicit confirmation. Images/audio remain host-side; no new USB operations or board inference are implied. See [integrated modules](../docs/新增实验融合说明.md) for file formats, optional backends and limitations.

## Action requests

The executor accepts strict UTF-8 JSON up to 4096 bytes in either format:

```json
{"actions":[{"action":"light","color":"blue"}]}
```

```json
{"reply":"Ready","actions":[{"action":"read_sensor"},{"action":"show_text","text":"Ready"}]}
```

At most four actions; duplicate JSON keys, non-finite constants, extra fields,
unknown tools, bool-as-integer and unknown enum values are rejected. Supported:

| Action | Data | Physical mapping |
| --- | --- | --- |
| light | color: red/green/blue/yellow/white/off | `robot.led.color`, bound brightness 0..32 |
| servo | integer angle 30..150 | configured logical name; also limited by binding and actual calibration |
| face | expression: happy/sad/neutral/surprised | fixed Chinese expression text on bound screen; not a new face RPC |
| read_sensor | no fields | one explicitly bound ADC in plain input mode |
| show_text | 1..40 displayable characters | also at most 192 UTF-8 bytes; bound screen origin or interactive page text |

The action vocabulary is deliberately restricted. A plan cannot choose pins,
change device wiring, save a Program, run Python, select a network destination,
install a provider or grant itself tools. Application bindings and allowed tools
are created separately by trusted application code.

## Prepare, confirm and execute

`ActionExecutor(robot, bindings=HardwareBindings(), allowed_tools=TOOLS,
max_age=30).prepare(plan)` queries the existing device; it does not send output
commands or create another serial connection. It checks the whole plan, capability
flags, active session, maintenance/Program state, actual servo configuration,
screen configuration and ADC ownership/mode. It does not acquire pins or configure
peripherals. The caller must explicitly set up each bound peripheral beforehand.

A `PreparedPlan` is immutable and valid only in its creating executor. It binds
the normalized plan, current session, boot ID, relevant device configuration and
creation time. Only the latest ticket is valid; editing application inputs must
call `invalidate()`. A new prepare, cancellation, close or elapsed age invalidates
old tickets. Cancellation during prepare cannot reinstall a ticket. The default
expiry is 30 seconds and can be configured in (0,300] seconds.

`execute(ticket, confirmed=True)` rechecks the current device and configuration
before the first output. It consumes the ticket and issues existing SDK operations
sequentially without retries. `confirmed=True` is an explicit application action,
not an authenticated teacher role or server-side approval.

The executor serializes its own plans without holding the Robot's RPC lock across
the plan; background heartbeat remains available. Code outside the executor must
coordinate direct SDK commands and configuration changes. No host-side preflight
can make multiple USB requests a firmware transaction.

If Program is running, the only supported action is `show_text` with an explicit
`page_id/text_index` binding on a healthy interactive Program. Other running or
cleanup-pending programs are rejected. The executor never replaces a saved Program.

## Execution reports and lifecycle

`ExecutionReport.to_dict()` returns `ok`, per-step `action/status/result`, an
optional safe error summary and `physical_verified=False`. Status values:

- `not_sent`: not attempted, including steps after failure or cancellation.
- `acknowledged`: the existing SDK operation returned a valid reply.
- `failed`: explicit device or validation rejection during execution.
- `unknown`: timeout, connection/protocol failure or I/O uncertainty; it may have acted.

On the first failure or uncertainty, later actions are not sent. Earlier effects
remain; there is no automatic rollback or servo motion to a presumed home position.
An in-flight request cannot be retracted by cancellation. An empty valid plan has
no actions; `ok` is not proof the user's goal was achieved. No result is promoted
to physical verification based on a reply, simulator, classifier or GUI preview.

`invalidate()` prevents pending or subsequent steps; `close()` invalidates this
executor and never closes the injected Robot. The caller owns `Robot.close()`.
Reconnect explicitly and prepare/confirm a fresh plan. Old plans and late network
results must not be automatically replayed. Cancelling a network wait does not
cancel an already accepted server job; preserve its `job_id` for GET-only resume.

## Existing gateway adapter

`ai_robot.lab_gateway.Gateway` adapts the lab string-returning interface to the
existing `VoiceClient`. HTTP parsing, origin restrictions and job validation remain
in the SDK. Local cooldown, a single pending request, attempt limits and observed
429 retry delays are client controls, not classroom budgets or authorization.
`recognize()` uses the existing dialogue endpoint and extracts recognized text;
the server may still perform the rest of its dialogue task. No standalone new ASR
or TTS endpoint is implied. It does not read local production credentials.

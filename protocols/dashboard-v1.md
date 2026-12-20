# 板载网页与相机配置 v1

通用 N16R8 固件声明 `web_dashboard` 与 `camera_config`。普通板默认无相机，已配网的设备各自运行同网段的 TCP 80 服务。ESP-NOW 模式下 STA 不可用，使用 LAN 或无线角色 off 后可以配网。

## USB

| 请求 | 参数 | 返回 |
| --- | --- | --- |
| `web.status` | 空对象，无需会话 | `enabled`、`active`、`ip`、`port`、`editable`、`error` |
| `web.configure` | 控制会话。`enabled` 必填布尔值，`token` 可选字符串 | 同状态回执。令牌省略保留，空串清除 |
| `web.dashboard.get` | 空对象，无需会话 | `title`、`widgets` |
| `web.dashboard.set` | 控制会话。`title` 和 `widgets` | 保存后的布局 |
| `camera.config.get` | 空对象，无需会话 | `profile`、`pins`，配置错误时附 `error` |
| `camera.config.set` | 控制会话和维护状态。`profile` 必填，外接相机可传 `pins` | 保存后的配置。未启用时 `pins` 为空对象 |
| `camera.sensor.get` | 空对象，无需会话。需 `camera_sensor_config` | `model` 为 `auto` 或 `ov3660` |
| `camera.sensor.set` | 控制会话和维护状态。必填 `model`，线上取值为 `auto`、`ov3660` | 保存后的型号预设 |

网页状态和配置回执不返回令牌。配置无效返回 `INVALID_ARGUMENT`，相机引脚与保存的教学功能冲突返回 `RESOURCE_CONFLICT`，存储失败返回 `STORAGE_ERROR`。板型、GPIO 映射和令牌约束见 [使用说明](../docs/N16R8通用固件与板载网页.md)。原 `camera.web.set` 只切换网页取帧，与整站开关独立。此处 USB 请求未加入无线远程命令。

## HTTP

| 请求 | 返回 |
| --- | --- |
| `GET /` | 供浏览器加载的 UTF-8 HTML |
| `GET /api/dashboard` | 标题及按显示顺序排列的组件 |
| `GET /api/status` | `firmware`、`board`、`ip`、`camera`、`camera_available`、`program_saved`、`program_running`、`editable`、`program_action_result`。从 dev.13 起，启用相机时附 `camera_preview_default`。dev.14 的 OV3660 预设附 `camera_jpeg_photo_max` |
| `GET /frame` | [RGB565 原始帧](camera-v1.md#通用固件的分辨率与拍照)，默认 160×120，可请求 320×240 和新帧。相机未启用或已被 USB 接管时为 503 |
| `GET /frame?format=jpeg` | `0.12.0-dev.12` 的 320×240 原生 JPEG 帧。需镜头支持 JPEG，响应为 `image/jpeg` |
| `GET /preview` | dev.14 分批连续 JPEG，按帧给出长度和 CRC32。 [预览记录格式](camera-v1.md#高速预览与原生-jpeg-照片) |
| `GET /stream` | dev.19 JPEG 长连接，每帧含长度、CRC32 和采集序号，使用 TCP 80。 [长连接记录格式](camera-v1.md#jpeg-长连接) |
| `GET /stream?format=rgb565&size=160x120` 或 `size=320x240` | RGB565 长连接，沿用帧记录头并声明字节序与行距。 [格式与并发限制](camera-v1.md#rgb565-长连接) |
| `GET /photo?size=…` | `0.12.0-dev.11` 原生分辨率新照片，分块 RGB565。尺寸和限制见 [相机协议](camera-v1.md#通用固件的分辨率与拍照) |
| `GET /photo?size=…&format=jpeg` | dev.14 单张原生 JPEG，由相机临时切到所选分辨率。 [照片档位](camera-v1.md#高速预览与原生-jpeg-照片) |
| `POST /api/dashboard` | 保存布局，JSON 参数与 USB 设置相同 |
| `POST /api/program` | `{"action":"start"}` 或 `{"action":"stop"}`，操作已固化的 Program |

`camera_preview_default` 给出网页初选格式。保存 OV3660 预设时为 `jpeg`，其他相机配置为 `rgb565`。客户端可忽略此字段，并以自己的取帧请求指定格式。

相机模块的「预览帧率」只控制当前网页的绘制上限，支持最高、5、10、15、20、25、30 帧/秒。切档时保留原取流连接，浏览器绘制最新一帧。这个设置不写入设备配置，网页状态和相机帧协议的其他客户端可继续使用现有接口。

接收板从 dev.15 起在已启用接收时增加 `camera_display` 对象，字段与 USB `camera.display.status` 一致。 [接收与刷屏状态](camera-v1.md#esp32-屏幕接收)

所有请求使用板的 IPv4 作 `Host`（可带 `:80`），源地址须与板在同一子网。API 和帧接口校验客户端提供的 `Origin` 与 `Sec-Fetch-Site`。POST 需 `Content-Type: application/json` 和 `Authorization: Bearer <token>`，请求体最多 768 字节。返回 202 代表进入主循环队列，最终结果经查询读取。无权为 401/403，队列忙返回 409。布局标题最多 48 UTF-8 字节，标签最多 32，类型只能是 `status`、`camera`、`program`，每种最多出现一次。无 USB 控制会话且未进入维护时，受授权的 POST 才能在主循环应用。HTTP 接受的程序操作限已保存 Program 的启停。

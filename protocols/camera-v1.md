# USB v1 CAM 单帧接口

设备声明 `capabilities.camera=true` 时可用。相机请求仅本地 USB 控制会话可发，沿用现有维护、输出仲裁及租约。每个会话最多保留一帧。请求完成或失败后，主机发 `camera.release`；会话关闭、租约到期、维护和停止也会释放。释放失败返回 `HARDWARE_ERROR`，需要清理成功才能再次拍摄。

| 操作 | 参数 | 回执 |
| --- | --- | --- |
| `camera.capture` | `format` 为 `auto`、`jpeg` 或 `rgb565` | `frame_id`、`sensor_pid`、`pixel_format`、`width`、`height`、`bytes`、`crc32`。RGB565 另有 `byte_order=big` 和 `stride_bytes=2*width`。 |
| `camera.read` | `frame_id`、字节 `offset` | 同一 `frame_id`、`offset`、实际 `bytes`、Base64 `data`。单块最多 768 原始字节，末块可短。 |
| `camera.release` | 空对象 | `released=true`，可重复调用。 |

帧大小上限 160 KiB，CRC32 与 SD 文件相同。JPEG 320×240，RGB565 160×120，驱动按传感器能力协商并返回实际格式。自动模式仅在驱动报告格式不支持时尝试 RGB565。未知、过期帧为 `CAMERA_FRAME_UNAVAILABLE`，非法偏移为 `INVALID_ARGUMENT`，重复拍摄须先释放。初始化、格式、取帧或校验问题分别返回 `CAMERA_INIT_FAILED`、`CAMERA_FORMAT_UNSUPPORTED`、`CAMERA_CAPTURE_FAILED`、`CAMERA_FRAME_INVALID` 等。SDK 会校验分块及整帧再解码。USB 单行仍限 4096 字节。

## Wi-Fi 二进制帧

`camera_wifi=true` 且 STA 已取得 IPv4 时，USB 控制会话可调用 `camera.wifi.start {format}`，返回本板 `ip`、HTTP `port`（本构建 8492）及临时 128 位十六进制 `token`。HTTP 端点仅在会话运行期间启用。客户端发送 `GET /frame` 和 `Authorization: Bearer <token>`，每次只取一帧，可复用连接。HTTP 传输用于可互信局域网，令牌不能放到 URL 或日志。无授权返回 401，未取到帧为 503。USB `camera.wifi.stop {}` 返回 `stopped=true`，可重复调用。停止、会话关闭、租约到期和 Wi-Fi 断线处理都会收回端点。

| HTTP 头 | 数据 |
| --- | --- |
| `Content-Type`、`Content-Length` | `application/octet-stream` 和原始二进制帧长度，最大 160 KiB |
| `X-Camera-Frame` | 当前 Wi-Fi 会话内递增的帧序号（32 位，跳过 0） |
| `X-Camera-Format` | `rgb565` 或 `jpeg` |
| `X-Camera-Width`、`X-Camera-Height` | 像素尺寸 |
| `X-Camera-Stride`、`X-Camera-Byte-Order` | RGB565 专用，`stride=2*width` 和 `big` 高字节先行 |
| `X-Camera-Sensor`、`X-Camera-Crc32`、`X-Camera-Age-Ms` | 十进制的传感器 PID、整帧校验与板端帧龄 |

RGB565 从首行开始紧密逐行排列，每像素 16 位按 R5/G6/B5。接收端可以在校验后逐行绘制。JPEG 负载是完整 JPEG 文件字节，需要先解码。传输为按需拉帧，板端保留一个采集缓冲，不积压历史帧。接收板可以按照帧龄决定是否绘制。

## 脱机网页接口

通用固件将相机画面嵌入 [通用面板](dashboard-v1.md)，同一 `/frame` 数据格式沿用，旧开关只控制相机画面。

固件声明 `camera_web=true` 时支持以下本地 USB 请求。

| 操作 | 参数 | 说明 |
| --- | --- | --- |
| `camera.web.status` | 空对象 | 只读，无需控制会话。返回 `enabled`、`active`、STA `ip`、`port=80`、`error`。 |
| `camera.web.set` | `enabled` 布尔值 | USB 控制会话保存开关，默认开启。回执格式同查询，关闭控制会话后才会重新启用监听。 |

存储失败返回 `STORAGE_ERROR`。已配网、未处于维护且没有 USB 控制会话时，自动启动 TCP 80。Wi-Fi 断开后释放服务，再次入网时重开。相机或 HTTP 启动失败会通过 `error` 回报并延时重试。`ip` 可能因 DHCP 变化，未分配时为空。

HTTP 仅提供 `GET /` 和 `GET /frame`，客户端源 IPv4 须在 CAM 板的 STA 子网，`Host` 为板子 IP（可带 `:80`）。画面请求的浏览器 Fetch Metadata 需为同源或地址栏导航，省略该头的普通 HTTP 客户端可直接取帧。同网段访问不需要令牌，无权限时返回 403。帧接口沿用上表的二进制元数据，固定 RGB565 160×120、38,400 字节、行宽 320 字节。帧序号在每次服务重启后重新计数。网页的颜色显示修正不写入帧负载。

### 通用固件的分辨率与拍照

通用固件 `0.12.0-dev.10` 上，不带参数的 `GET /frame` 和 `GET /frame?size=160x120` 都返回原尺寸协议的 160×120 RGB565。若传感器已提供 QVGA，低档由 320×240 按行列各取一半像素得到，两个档位共用视野。 `GET /frame?size=320x240` 返回传感器采集的 153,600 字节、行宽 640 字节、RGB565 大端数据。其余 HTTP 帧字段沿用。传感器无法提供 QVGA 时返回 503 与 `CAMERA_QVGA_UNAVAILABLE`，未知 `size` 返回 400。

`GET /frame?size=320x240&fresh=1` 要求新帧。板端按首个 DMA 数据的时间戳判断是否早于请求，最多丢弃一帧后重取。仍无法得到新帧时返回 503。网页下载的 PNG 在请求端浏览器编码，保存到浏览器所在的设备。

`0.12.0-dev.11` 的 GC2145 预览使用全感光面取景，`X-Camera-View: wide` 表示已应用宽视野模式。若该模式初始化失败则回退到驱动原有模式，原接口的尺寸和编码保持一致。

`0.12.0-dev.12` 的 `GET /frame?format=jpeg` 请求 320×240 原生 JPEG。成功时 `Content-Type: image/jpeg`、`X-Camera-Format: jpeg`，`Content-Length` 和 `X-Camera-Crc32` 描述完整 JPEG 数据。帧号与 RGB565 由同一计数器分配。普通 `/frame` 和 `/frame?format=rgb565` 返回 160×120 RGB565。无效格式返回 400，传感器无法初始化原生 JPEG 时返回 503。驱动识别的 PID 与已保存的 OV3660 预设不符时可返回 `CAMERA_SENSOR_MISMATCH`。服务同一时间使用一个采集模式，切换格式可能增加下一帧等待。 [型号预设接口](dashboard-v1.md#usb)

`0.12.0-dev.13` 的网页读取状态的 `camera_preview_default`，按选档重复请求单张 JPEG 或 RGB565。相机返回 `CAMERA_FORMAT_UNSUPPORTED` 时，网页转为 RGB565 320×240。 [板载状态字段](dashboard-v1.md#http)

`GET /photo?size=320x240` 或 `size=640x480`、`800x600`、`1024x768`、`1600x1200` 请求原生尺寸的新帧。高于 320×240 时暂时切到所选采集模式，结束后恢复预览取帧。响应使用 HTTP 分块，负载是原始大端 RGB565。`X-Camera-Bytes` 等于宽 × 高 × 2，`X-Camera-Crc32` 对完整帧计算。最大负载为 3,840,000 字节。尺寸不在列表返回 400，无法完成拍摄或相机不可用返回 503。连接中断、超时或校验失败时，客户端须丢弃整帧。照片发送阶段最多等待 150 秒（另计初始化与取帧时间），同端口的预览和状态响应可能暂时等待。

### 高速预览与原生 JPEG 照片

通用固件 dev.14 的 `GET /preview` 返回 `application/octet-stream` 和 `X-Camera-Format: jpeg`，宽高头为 320 和 240。HTTP 分块体有 1～6 条记录。每条记录先给出两个大端 uint32，分别表示 JPEG 字节数和该 JPEG 的 CRC32，紧接指定长度的完整 JPEG 数据。每帧最大 160 KiB。客户端按记录长度读，记录边界独立于 HTTP 分块边界。每发送一帧后再判断批次时间预算，预算为 1.2 秒，单次取帧或网络发送另有等待超时。JPEG 预览约 6 秒空闲后会释放相机。

`GET /photo?size=2048x1536&format=jpeg` 请求单张原生 JPEG。允许的 `size` 为 `320x240`、`640x480`、`800x600`、`1024x768`、`1600x1200`、`2048x1536`。相机初始化和传感器能力决定能否采集。成功时 `Content-Type: image/jpeg`，`X-Camera-Bytes` 指定长度，`X-Camera-Crc32` 校验整张照片，负载最多 1 MiB。固件同时校验 JPEG 编码的宽高。尺寸参数无效返回 400，无法取得该尺寸或相机被接管返回 503。

仍可用 `/frame?format=jpeg` 读取单张 320×240 JPEG，用 `/photo?size=…` 读取原始 RGB565 照片。预览与拍照共用一个传感器，拍照时客户端可结束当前预览批次，照片接完再继续预览。 [网页默认和最大尺寸字段](dashboard-v1.md#http)

### JPEG 长连接

通用固件 dev.19 的 `GET /stream` 不带参数，使用和其他板载接口相同的 Host、来源校验及 TCP 80。成功时返回 `application/octet-stream`、`X-Camera-Stream: latest-v1`、`X-Camera-Format: jpeg`、`X-Camera-Width: 320`、`X-Camera-Height: 240` 和 `Transfer-Encoding: chunked`。HTTP 解分块后，每条记录使用下表的字段。

| 大端字段 | 字节数 | 语义 |
| --- | ---: | --- |
| JPEG 长度 | 4 | 4～163840 |
| CRC32 | 4 | 对此条记录的完整 JPEG 计算 IEEE CRC32 |
| 采集序号 | 4 | 同一次采集供各客户端共享，丢帧时跳号，回绕跳过 0 |
| JPEG | 由长度字段指定 | 实际 320×240 的完整原生 JPEG |

接收端按记录长度读满再校验。记录边界和 HTTP 分块无关。每个发送任务在下一次发送前获取最新帧，已经发出部分数据的帧仍须完成，写超时则关闭连接。单台 CAM 提供两个 JPEG 观看槽位，`/stream` 和 `/preview` 共用槽位，超限返回 HTTP 503 与 `CAMERA_STREAM_BUSY`。相机网页未启用或被 USB 控制接管时返回 503 与 `CAMERA_STREAM_UNAVAILABLE`，缓冲区或任务分配失败为 `CAMERA_STREAM_MEMORY`，首帧等候超时为 `CAMERA_STREAM_START_TIMEOUT`。镜头缺少 JPEG 或型号预设不符时报 `CAMERA_FORMAT_UNSUPPORTED` 或 `CAMERA_SENSOR_MISMATCH`。采集故障使用相机驱动的错误码。连接中断、校验失败或持续无帧时重新连接。高分辨率单拍与 RGB565 可能暂停 JPEG 生产。已保存 OV3660 预设的板在相机网页可用时提前启动采集。其他传感器可用支持原生 JPEG 的镜头请求 `/stream` 或 `/preview` 启动，之后保持采集直到相机网页停用或被接管。旧 `/preview` 保留每条记录的两个大端字段及最多 6 帧边界。

电脑识别用的 `BoardCameraFeed` 消费这些已有 HTTP 帧。默认先请求 `/stream`，路由不可用（404、405、501）时依次尝试 JPEG 批帧和单帧，镜头明确不支持 JPEG 时使用 RGB565 `/frame`。`CAMERA_STREAM_BUSY` 只重连当前请求，不切换采集格式。SDK 保留最新一帧待解码，JPEG 序号跳过旧帧不会累积识别任务。识别结果通过电脑的 JSON 和可选 USB 屏幕输出。 [便携示例](../examples/portable/63_board_vision.py)

### RGB565 长连接

新版通用固件在现有 `GET /stream` 增加 `?format=rgb565&size=160x120` 和 `?format=rgb565&size=320x240`。省略 `size` 使用 160×120。返回分块 HTTP 流，沿用 `X-Camera-Stream: latest-v1` 和 12 字节长度、CRC32、序号记录头。响应另声明 `X-Camera-Format: rgb565`、宽高、`X-Camera-Byte-Order: big` 和 `X-Camera-Stride`。每帧分别为 38,400 或 153,600 字节。固件在可用时从同一 QVGA 视野缩采 160×120。旧 JPEG 长连接和 RGB565 单帧入口继续可用。

两种长连接共用一个采集任务和两个观看槽位。已有观看者时，同格式同尺寸可以共享最新帧，请求其他格式或尺寸会返回 503 和 `CAMERA_STREAM_FORMAT_BUSY`。槽位已满时为 `CAMERA_STREAM_BUSY`。最后一个 RGB565 观看者离开后，连续采集停止。相机不支持 320×240 时返回 `CAMERA_QVGA_UNAVAILABLE`，网页选择 160×120 后重试。SDK 遇到旧固件缺少 RGB565 流路由时改用同档单帧请求。

## ESP32 屏幕接收

屏幕板声明 `camera_display_live=true` 时，USB 控制会话可发送 `camera.display.live {host}`。使用保存的 TFT 映射和既有 JPEG 收流，底部 40 像素用作文字区。 `camera.display.overlay {lines:[first,second]}` 替换该区文字，每行 0～96 UTF-8 字节。响应 `state="queued"`。1.5 秒未更新时清除文字，视频停供 1.5 秒时清除旧画面。状态用 `camera.display.status` 读取，增加 `live` 和 `overlay_drawn`。输出停止、租约过期或会话结束释放临时画面。控制会话期间的模式与标签只存于 RAM。 [SDK 示例](../examples/portable/63_board_vision.py)

通用固件 dev.15 声明 `camera_display=true` 时支持下面的 USB 请求。接收设置独立保存。空来源关闭模式。启用期间，接收板在无 USB 控制会话、非维护、同网段且屏幕可用时主动向 CAM 的 TCP 80 请求帧。只访问同一 STA 子网内另一块板的单播 IPv4，不跟随重定向。两板可以独立启动。来源地址由各接收板保存。dev.17 的响应头网络读取超时设为 6.5 秒，帧体读取保留独立的网络超时和时间预算。失败后间隔约 1.8 秒重试。

| 操作 | 参数与回执 |
| --- | --- |
| `camera.display.set` | 控制会话保存 `host` 和 `format` 字符串。 `host` 为标准点分十进制 IPv4 或空字符串。 `format` 为 `jpeg` 或 `rgb565`。声明 `camera_display_mirror=true` 的 dev.16 可接受可选布尔字段 `mirror_x`，缺省沿用保存值，首次默认关闭。声明 `camera_display_spi_clock=true` 的 dev.18 接受可选整数 `spi_hz`。默认 `8000000`，ST7789 另支持 `12000000`，dev.20 声明 `display_spi_15mhz=true` 时可传 `15000000`。省略时沿用保存值。`spi_hz` 表示请求值，分频后的频率可由 `display.benchmark_spi` 读取。回执同查询。非法输入为 `INVALID_ARGUMENT`，无已保存的 TFT 时启用返回 `RESOURCE_CONFLICT`，写入失败返回 `STORAGE_ERROR`。 |
| `camera.display.status` | 可在只读 USB 连接查询，参数为空对象。 |

dev.19 接收板优先请求 `GET /stream`，旧 CAM 返回 404、405 或 501 时继续用 `GET /preview`，约 30 秒后重探新协议。dev.15～18 直接使用 `GET /preview`。按所用协议校验长度和 CRC32，支持基线 320×240 JPEG 并在接收板解码。RGB565 接收走 `GET /frame?format=rgb565`，核对大端、160×120、320 字节行距、38,400 字节和帧 CRC32。dev.19 让网络接收、解码和绘制分别运行，接收任务使用 Wi-Fi 非省电模式，避免在等帧时反复唤醒无线电。等待解码或绘制的帧各保留一张，新的待处理帧会替换旧帧。SPI 屏幕按保存的旋转居中显示，按需等比缩小。镜像打开时接收端反转每一行的像素顺序，最后按保存的旋转写入 TFT。

回执包含 `enabled`、`active`、`host`、`format`，dev.16 另附 `mirror_x`。dev.19 增加 `transport`，取 `jpeg_stream`、`jpeg_batch`、`rgb565`，未知时为空字符串。 `state` 取 `disabled`、`paused`、`screen_unconfigured`、`waiting_wifi`、`connecting`、`streaming` 或 `retrying`。 `active` 表示接收端占用本板显示驱动。`received`、`dropped`、`errors`、`drawn` 分别记录 CRC 校验成功的帧、因解码或刷屏忙而被替换的帧、失败的 HTTP 请求轮次和完成 TFT 写入的帧。计数从本次运行开始累计，控制接管或重启会清零。dev.18 的 `spi_hz` 返回当前写屏时钟档位请求值，`draw_total_ms` 返回成功写屏耗时的累计毫秒数。 `width`、`height` 和 `last_crc32` 记录最近一次刷屏尺寸和对应的传输帧校验值。 `http_status` 为最近一次 HTTP 状态或 0。 `error` 报告连接、解码、帧格式或屏幕错误，恢复后清空。`physical_verified` 为 false，驱动无法直接测量面板呈现。启用时可访问接收板的 `/api/status` 读取同一状态。

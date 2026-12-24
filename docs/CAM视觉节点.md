# ESP32-S3 N16R8 CAM 分布式测试

## SDK 单帧与视觉反馈

`read_camera_frame(host, *, port=80, timeout=6.0)` 使用已开启的 CAM 网页读取 320×240 JPEG，并返回带来源、帧号和帧龄的 RGB `Frame`。单帧最多 160 KiB，使用可信局域网。实时预览继续使用现有 `BoardCameraFeed`。可用 `VisionGate` 对连续有效帧做映射后反馈。[读取单帧](../examples/portable/68_camera_feed.py) · [视觉反馈](../examples/portable/70_camera_feedback.py)

通用分布式固件可在同一个 BIN 内选择本板相机预设或外接相机映射，见 [N16R8 通用固件与板载网页](N16R8通用固件与板载网页.md)。本页其余内容记录此前专用 CAM 构建的接线与兼容接口。

分布式固件 `0.12.0-dev.8-cam` 使用 `s3-n16r8-cam-rgb48-v1` 板型，配套本分支 SDK 源码。用于板载 DVP 取图、USB 或 Wi-Fi 电脑预览、脱机网页、GPIO48 通信绿灯和 microSD 只读探测。现有分布式角色、消息和远程文字接口沿用。构建命令为 `./firmware/build.ps1 -Board n16r8-cam`，使用 16MB Flash、8MB OPI PSRAM 与原生 USB。

| 固定外设 | GPIO |
| --- | --- |
| 相机 SCCB 与时钟同步 | SIOD4、SIOC5、XCLK15、PCLK13、VSYNC6、HREF7 |
| 相机 D0～D7 | 11、9、8、10、12、18、17、16 |
| 板载 microSD | CLK39、CMD38、D0=40，一位 SDMMC，10 MHz，无独立 CD |
| 板载 WS2812 | GPIO48 |

CAM 板型在 `pins.list` 中固定保留相机和卡槽线路。7P 屏旧预设 4/5/15/7/6 与板载相机冲突。本轮由电脑预览。若电脑同时经 USB 连接另一块 ESP32，可用该板的 `robot.display.image()` 显示解码图像。ESP32 直接接收画面的开发入口是下方的 Wi-Fi 帧接口。

## 脱机网页预览

首次用 [17_wifi.py](../examples/portable/17_wifi.py) 把 CAM 板接入可互访的局域网。板子上电并连上已保存的 Wi-Fi 后自动提供网页。同网段的浏览器打开 `http://<CAM 板 IPv4>/`，TCP 端口为 80。摄像头、网页和帧接口都在 CAM 板上运行，供电即可，无需电脑运行串口程序或中转服务。IP 可从路由器的 DHCP 列表或串口只读查询获得，可能随 DHCP 分配变化。

```powershell
python examples/portable/53_camera_web.py --port COM11
```

```python
from ai_robot import Robot

with Robot(port="COM11", read_only=True) as robot:
    print(robot.camera.web_status())
```

`web_status()` 返回已启用状态 `enabled`、正在监听 `active`、板子 `ip`、`port` 和最近的启动 `error`，无错误时为空字符串。USB 控制会话打开时网页暂时暂停，会话关闭或租约到期后自动恢复。需要停止局域网共享时，用有控制权限的 `robot.camera.configure_web(enabled=False)` 写入开关，或在例程中加 `--disable`。用 `enabled=True` 或 `--enable` 恢复。默认启用，恢复出厂设置清除开关记录，保留 Wi-Fi 时会随配网恢复启动。

网页使用浏览器 Canvas，支持暂停与自动重试。对其他 ESP32 提供同一只读 `GET /frame`，每帧为 160×120、38,400 字节的 RGB565 高字节优先数据。网页对绿色通道应用 0.94 增益，原始帧可以直接供屏幕端解码。普通 HTTP 无账户校验，任意同网段设备均可请求画面。帧请求由服务器顺序处理，多个客户端会共享取帧和带宽。GPIO48 在最近 4 秒有成功取帧时显示绿灯，已有分布式 RGB 指示和板载 Program 运行优先。[帧协议](../protocols/camera-v1.md#脱机网页接口) · [验证记录](verification.md)

### 电脑本地解码与预览

通用固件启动后会先启用 HTTP，第一次请求 `/frame` 才初始化相机。之后取帧复用初始化，浏览器在前台连续请求；暂停或转到后台会停止该网页的取帧请求。Wi-Fi 断开或 USB 控制会话接管时会释放相机。可用下面的本地中转把 CAM 的原始 RGB565 帧送到电脑解码并编码成无损 PNG。

```powershell
python -I -S examples/portable/55_camera_relay.py --camera-ip 192.168.3.132 --port 8765
```

把地址换成 CAM 板的 IP，在运行脚本的电脑打开 `http://127.0.0.1:8765/`。中转在进程运行期间持续取帧，用一个 HTTP 连接向浏览器连续发送 PNG（`/stream`）。多个浏览器共享同一次取帧。单张图用 `/frame.png`，采样帧率和分段耗时用 `/api/status`。Wi-Fi 方式只用 Python 标准库，附加依赖为零。Windows 实测本机中转脚本约 14 KiB，当前 Python 安装排除第三方包和缓存文件约 140 MiB。预览服务保留在本机环回地址，浏览器不需要插件。

电脑已有本地取帧服务时，可用 `--upstream-port 8765 --port 8766` 复用已解码的 PNG，为浏览器新增连续流入口 `http://127.0.0.1:8766/`。这个方式不增加 CAM 取帧连接。

需要验证纯 USB 时，先关闭本地 Wi-Fi 中转，再用当前 SDK 环境运行以下命令。USB 方式额外使用项目 SDK 和 `pyserial`。本机 `pyserial 3.5` 安装约 0.9 MiB。RGB565 路径无需 Pillow、NumPy 或 OpenCV，即可完成帧解码与 PNG 编码。现有 SDK 环境可直接复用。

```powershell
python examples/portable/55_camera_relay.py --usb COM11 --port 8765
```

当前 USB 每次单拍都会重新初始化相机，USB 控制会话会暂时暂停 CAM 板网页的取帧。两种默认方式均保留 160×120 源像素，电脑放大或无损编码不能增加原始分辨率。退出前台运行的中转可按 Ctrl+C。[例程](../examples/portable/55_camera_relay.py)

### 320×240 预览与网页拍照

通用固件 `0.12.0-dev.10` 的板载网页默认以 320×240 RGB565 取帧，并按原尺寸显示。点「适应窗口」可以等比放大，点「原尺寸」可查看实际像素。带宽有限时可选择 160×120。高低档共享相机取景，高档请求 153,600 字节，低档传 38,400 字节。若传感器无法返回有效 320×240 帧，网页提示并回到 160×120。兼容接口 `GET /frame` 仍返回低档。

同网段电脑打开 CAM 的 IP 后点「拍照」。板端丢弃早于请求的缓冲帧，浏览器把最新 320×240 RGB565 转成 PNG 并下载到当前电脑。即使预览暂停或切到低档，拍照仍请求 320×240。拍照完成后可用「下载照片」再次保存。同一大图选择不需要 JPEG、SD 卡或电脑端解码服务。真正的分辨率与网页 CSS 放大是两项不同设置。GC2145 的原厂驱动还会按分辨率选择传感器采样范围。[乐鑫 GC2145 驱动](https://github.com/espressif/esp32-camera/blob/master/sensors/gc2145.c)

本地电脑中转如果也需要 320×240，可给 Wi-Fi 模式加 `--size 320x240`。旧版输入和现有 USB SDK 仍按原分辨率工作。[HTTP 帧协议](../protocols/camera-v1.md#通用固件的分辨率与拍照)

### GC2145 宽视野和多档拍照

`0.12.0-dev.11` 对识别为 GC2145 的相机使用全感光面取景，再在传感器内采样成 320×240。预览的 160×120 档沿用同一视野。窗口内「适应窗口」只调整网页显示大小。更换镜头才会改变相机本身的光学视角。[乐鑫 GC2145 驱动](https://github.com/espressif/esp32-camera/blob/master/sensors/gc2145.c)

打开 CAM 网页，在「拍照分辨率」选档，再点击「拍照」。默认 800×600。相机临时换到所选的原生采集档，浏览器下载同尺寸 PNG。GC2145 的最大规格是 1600×1200（192 万像素，通常称 200 万像素级）。不同照片档位采用的传感器窗口可能不同。[传感器规格](https://components.espressif.com/components/espressif/esp32-camera/versions/2.2.0/readme)

| 拍照分辨率 | 每张通过 Wi-Fi 传输的 RGB565 字节数 |
| --- | ---: |
| 320×240 | 153,600 |
| 640×480 | 614,400 |
| 800×600 | 960,000 |
| 1024×768 | 1,572,864 |
| 1600×1200 | 3,840,000 |

网页显示拍摄和接收进度，校验整帧长度和 CRC32 后才生成 PNG。传输期间同一块板的网页请求可能等待，拍照结束后恢复原预览档。相机或链路无法完成所选档时，网页显示失败。其他镜头能用的档位取决于实际驱动和传感器。[本地验证记录](verification.md)

也可以从电脑命令行直接拍一张并保存。Wi-Fi 路径只用 Python 标准库，命令要求使用新文件名。

```powershell
python -I -S examples/portable/55_camera_relay.py --camera-ip 192.168.3.132 --photo 1600x1200 --output photo.png
```

领取当前相机的 IP 或查询相机板型仍可通过 `from ai_robot import Robot`、`robot.web.status()` 和 `robot.camera.board_config()`。拍照时需要释放 USB 控制会话。 [照片端点和错误](../protocols/camera-v1.md#通用固件的分辨率与拍照)

## 单拍接口和预览

```python
from ai_robot import Robot

with Robot(port="COM9", timeout=10) as robot:
    robot.led.color("green", brightness=8)
    robot.camera.set(model="auto", format="auto")
    shot = robot.camera.capture()
    print(shot.sensor_model, shot.pixel_format, shot.frame.width, shot.frame.height)
```

将 COM9 换成设备管理器里的运行态串口。预览用 [52_board_camera.py](../examples/portable/52_board_camera.py)，Q/Esc 或关闭窗口退出。脚本在 USB 控制会话建立且核对 GPIO48 后亮绿，退出或租约失效由固件熄灯。分布式配对后的板间互通指示仍可使用原 `wireless.configure_indicator`，它启用时专用同一 RGB 灯。

本次提供的 GC2640（排线 RHYX M21-45）选择 `--format rgb565`。该镜头输出原始彩色像素，电脑端按 RGB565 解码。传感器的实际识别结果以板端返回的 `sensor_pid` 为准。[GC2640 与 ESP32-S3 CAM 资料](https://www.cnblogs.com/YourCee/articles/21196182)

`format` 可选 `auto`、`jpeg`、`rgb565`。自动模式优先原生 JPEG（320×240），驱动明确报告不支持 JPEG 时改用 RGB565（160×120）。`CameraShot.frame` 是解码后的 `rgb24` SDK Frame。`pixel_format` 是传输格式，`sensor_pid` 和 `received_bytes` 分别记录传感器号与解码前字节数。每次只保留一帧，使用 PSRAM 单缓冲。传感器 PID 为 `0x2145` 时，采集会先跳过四帧，再把一帧交给电脑。帧时间用主机开始取图的时间作为保守下限。`Vision.image()` 对实时 Frame 检查一秒时效，较慢的 USB 单拍可将像素转成 Pillow 图像后按静态图片识别。未声明相机能力时抛出 `UnsupportedCapability`，格式或驱动故障为 `DeviceError`，回执或图像校验失败为 `ProtocolError`。[相机 USB 协议](../protocols/camera-v1.md)

## 型号、传输格式和颜色修正

`robot.camera.set()` 为当前 Robot 保存主机端默认值并返回 `CameraSettings`。可直接使用现有 CAM 固件。板端仍通过 SCCB 识别镜头。手动指定型号时，SDK 先校验板端 PID 后才下载帧。型号不匹配时抛 `ProtocolError` 并释放该帧，设备保持可用。

| 参数 | 取值与作用 |
| --- | --- |
| `model` | 默认 `auto`。可选 `ov2640`、`ov3660`、`ov5640`、`gc2145`、`gc2640`、`ov7725`、`gc0308` 等驱动表内名称，忽略大小写。本次 RHYX M21-45 的 `gc2640` 对应实测 PID `0x2145`，回执名称为 `gc2145`。若资料写作 OV3360，可先核对是否为驱动表中的 OV3660，或使用 `auto` 读取 PID。 |
| `format` | `auto`、`jpeg`、`rgb565`。自动模式下，明确指定的非 JPEG 传感器直接请求 RGB565。对已设置的非 JPEG 型号显式请求 JPEG，抛 `UnsupportedCapability`。`capture(format="…")` 可覆盖单次请求，返回的 `pixel_format` 表示实际传输格式。 |
| `byte_order` | RGB565 的 `auto`、`big` 或 `little`。默认按板端回执，确有字节错位时可覆盖做对照。 |
| `channel_order` | `rgb` 或 `bgr`，仅改变 RGB565 解码中的红、蓝通道顺序。 |
| `white_balance` | 解码后对 R/G/B 分别乘以指定增益，范围 0.25～4，默认 `(1, 1, 1)`，JPEG 和 RGB565 都可用。原始高光已经截断的细节无法恢复。 |

绿色物体、光源偏色和相机自动白平衡都会改变三通道。排查整体偏绿时，可在同样的灯光下拍一张中性白纸或灰卡，用纸面同一区域的未过曝像素作为参照，再调低偏高的通道。红蓝对调时才使用 `channel_order="bgr"`。本次 `(1, 0.94, 1)` 用于轻度减绿对照，当前场景没有中性参照，准确校色仍待验证。[乐鑫传感器格式表](https://github.com/espressif/esp32-camera)

```python
from ai_robot import Robot

with Robot(port="COM11", timeout=10) as robot:
    robot.camera.set(model="gc2640", format="rgb565", white_balance=(1, 0.94, 1))
    shot = robot.camera.capture()
    print(shot.sensor_model, shot.pixel_format)
```

电脑预览也可指定同样的参数。

```powershell
python examples/portable/52_board_camera.py --port COM11 --model gc2640 --format rgb565 --white-balance 1 0.94 1
```

## 板载 SD

```python
from ai_robot import Robot

with Robot(port="COM9", timeout=15) as robot:
    result = robot.sd.probe_onboard()
    print(result["read_ok"], result["cleanup_ok"], result["capacity_bytes"], result["error"])
```

探测读取第 0 扇区及 CRC32，不挂载或写卡。没有独立卡检测脚，卡尚未初始化时 `present` 可为 `None`，例如空槽和总线故障都可能返回 `SD_INIT_FAILED`。成功需 `read_ok` 和 `cleanup_ok` 均为真。CAM 板型当前只提供板载卡槽只读探测，通用四位 SD 接口保留原行为。[SD 协议](../protocols/sd-v1.md)

## OV3660 取帧与测试

OV3660 的 DVP 驱动识别 PID 为 `0x3660`，支持原生 JPEG 和 RGB565。更换相机前按 CAM 板和相机模组资料核对排线方向及针序。相机接线使用当前 `n16r8-cam` 或正确配置的 `external`。传感器标称最大尺寸为 2048×1536，本节测试使用当前 SDK 帧尺寸。 [乐鑫传感器规格](https://components.espressif.com/components/espressif/esp32-camera/versions/2.2.0/readme?language=en)

```powershell
python examples/portable/54_board_web.py --port COM11 --sensor ov3660
python examples/portable/56_ov3660_test.py --port COM11 --output-dir output/ov3660
```

第一条命令保存板端型号预设，需要通用固件 `0.12.0-dev.12`。默认预设 `auto` 由驱动识别传感器，`ov3660` 要求识别到 `0x3660`。型号预设与接线配置分别保存。可通过 `--sensor auto` 恢复自动识别。识别到 OV3660 后，每次初始化跳过前 3 帧，让曝光和白平衡稳定。连续取帧只在初始化时等待。

第二条命令在电脑上用 `robot.camera.set(model="ov3660", format=...)` 检查实际型号和帧格式。默认各取一帧 JPEG 320×240 和 RGB565 160×120。可传 `--format auto|jpeg|rgb565`，用 `--count 3` 连拍，或用 `--transport wifi` 走已配网的 Wi-Fi 取帧。指定 `--output-dir` 时，把每种格式的末帧解码并保存成原尺寸 PNG。打印的字节数是解码前的数据量。实际 PID 或帧校验不符会报告错误并以非零状态结束。 [测试脚本](../examples/portable/56_ov3660_test.py)

USB 控制会话结束后，同一局域网从 `http://<CAM-IP>/frame?format=jpeg` 取单张原生 JPEG。重复请求可用于接收板预览。两种格式轮流请求时，CAM 需要切换采集模式，连续取帧时宜统一格式。当前测试范围为 CAM 采集和发送，两板投屏单独验收。 [JPEG 帧协议](../protocols/camera-v1.md#通用固件的分辨率与拍照) · [验证记录](verification.md#2026-12-15-ov3660-预设与-cam-真机测试)

## 网页 JPEG 预览

使用通用固件 `0.12.0-dev.13` 或更新版本。在同一局域网打开 CAM 板的 IP，相机组件下拉选项有 JPEG 320×240、RGB565 320×240 和 RGB565 160×120。已保存 OV3660 预设时默认 JPEG，其他配置默认 RGB565 320×240。切换只作用于当前打开的网页，刷新页面重新使用板端默认值。显示帧率为浏览器实际绘制的速率。

dev.13 的 JPEG 模式通过 `/frame?format=jpeg` 逐帧请求，dev.14 使用下面的批量取帧接口。浏览器在检查长度、CRC32 和尺寸后绘制。镜头明确报不支持原生 JPEG 时，页面自动选择 RGB565 320×240。浏览器缺少 JPEG 位图解码接口时显示两个 RGB565 档。短暂的链路或采集故障会在当前档重试。板端同一时间使用一种取帧格式，多个页面使用不同格式会增加重新初始化的等待。

在 JPEG 预览中也可以选择尺寸或暂停后点击「拍照」下载 PNG。恢复预览时沿用刚才的格式。可运行 `python examples/portable/54_board_web.py --port COM11` 查询板载 IP。 [帧协议](../protocols/camera-v1.md#通用固件的分辨率与拍照) · [实测记录](verification.md#2026-12-15-cam-网页-jpeg-预览)

## 高帧率预览与分档下载

通用固件 `0.12.0-dev.14` 的「JPEG · 320×240 高帧率」使用双缓冲与短批次 JPEG 回传。相机与手机或电脑处于同一局域网时，打开 CAM 的 IP 即可观看。连续 6 秒无新 JPEG 预览请求时释放相机，下一次请求会重新初始化。实际帧率受场景、无线链路、浏览器及并发观看人数影响。

在「拍照下载」一行选照片尺寸、JPEG 或 PNG，再点「拍照」。OV3660 预设的选项如下。选择高分辨率会暂时暂停预览，照片传完后继续原来的预览档。使用保存的 OV3660 预设会在网页提供最高档。 [乐鑫 OV3660 规格](https://components.espressif.com/components/espressif/esp32-camera/versions/2.2.0/readme?language=en)

| 下载格式 | 可选原生像素尺寸 |
| --- | --- |
| JPEG | 320×240、640×480、800×600、1024×768、1600×1200、2048×1536 |
| PNG | 320×240、640×480、800×600、1024×768、1600×1200 |

最短命令可从电脑直接保存一张原生照片。地址换成当前 CAM 板 IP。省略 `--camera-ip` 时例程通过本地 SDK 只读查询地址。

```powershell
python examples/portable/57_camera_jpeg_photo.py --camera-ip 192.168.43.15 --size 2048x1536
```

例程核对响应长度、CRC32 和 JPEG 自身的像素尺寸，再写入新的 JPG 文件。网页也只在校验成功后提供下载。若传感器无法采集所选分辨率，板端返回 503，可改选其他档。 [便携例程](../examples/portable/57_camera_jpeg_photo.py) · [接口](../protocols/camera-v1.md#高速预览与原生-jpeg-照片) · [验证记录](verification.md#2026-12-15-cam-高帧率预览与分档下载)

### JPEG 长连接

通用固件 dev.19 在相机网页的 JPEG 模式使用 `/stream`，屏幕接收端也优先使用该入口。旧 `/preview` 仍能供旧客户端逐批读取。拍照选档沿用原接口。需要同时打开网页和屏幕时，两边连 CAM 的同一个 IPv4。 [用法、限制与只读测试](开发指南.md#jpeg-长连接预览)

### 浏览器帧率与 RGB565 长连接

新版板载网页的「预览帧率」可选最高、5、10、15、20、25、30 帧/秒。最高档按实际来帧绘制。浏览器每次选择最新帧，切换档位不影响 TFT 的 SPI 设置。实际帧率由相机、Wi-Fi 和电脑处理速度决定。板端支持 RGB565 160×120 和 320×240 长连接，二者每帧分别约 38 KiB 和 150 KiB，网络有限时可以先选 160×120。切换格式或分辨率遇到格式占用时，关闭另一个不同档位的 CAM 观看连接再重试。 [帧协议](../protocols/camera-v1.md#rgb565-长连接)

电脑用现有固件也可以先试帧率选择。从分布式工作树启动本地预览，打开 `http://127.0.0.1:8765/`：

```powershell
.\.venv\Scripts\python.exe examples/portable/55_camera_relay.py --camera-ip 192.168.3.132 --format jpeg
```

相机支持原生 JPEG 时，这条命令直接把 JPEG 交给浏览器。用 RGB565 时可将最后的选项换为 `--format rgb565-stream --size 160x120`，新版 CAM 使用长连接，旧板则逐帧取图。电脑本地页的帧率选择仅限当前观看连接，状态显示相机到达电脑的帧率。 Ctrl+C 关闭预览。 [脚本](../examples/portable/55_camera_relay.py)

## Wi-Fi 预览与后续屏幕接收

板和电脑接入可互访的局域网后，用 USB 建立控制会话。首次配网可使用 [17_wifi.py](../examples/portable/17_wifi.py) 的本地隐藏密码输入。在 CAM 预览中指定 Wi-Fi 传帧。首次打开会初始化传感器，后续请求复用相机、帧缓冲和 HTTP 连接。GPIO48 绿灯和关闭语义沿用 USB 控制会话。

```powershell
python examples/portable/52_board_camera.py --port COM11 --transport wifi --model gc2640 --format rgb565 --white-balance 1 0.94 1
```

```python
from ai_robot import Robot

with Robot(port="COM11", timeout=10) as robot:
    robot.camera.set(model="gc2640", format="rgb565")
    with robot.camera.stream() as stream:
        shot = stream.capture()
        print(shot.pixel_format, shot.frame.width, shot.frame.height)
```

`stream(timeout=8.0)` 从当前相机设置创建 Wi-Fi 会话。每次 `capture()` 返回 `CameraShot`，与 USB 单拍使用同一解码和色彩设置。连接断开抛 `ConnectionLostError`，回执或数据损坏抛 `ProtocolError`。退出预览会停用网页取帧端点，USB 租约到期也清理。启动 Wi-Fi 取图时不可同时 USB 单拍，不在此模式下切换配网。当前服务使用局域网 HTTP 和会话 Token。电脑预览持有 USB 控制会话，实际帧通过 Wi-Fi 传回。

后续 ESP32 屏幕接收端可按 `/frame` 的每帧元数据拉取，用格式、宽高、序号检查数据。RGB565 的线序为高位字节在前，每行宽度×2，以行步幅校验和裁切，匹配屏幕驱动所需字节序后即可绘制。JPEG 需接收端解码。预览的 RGB 增益在接收端应用，屏幕若需相同颜色须应用同组参数。接收端可舍弃过期帧，让刷新节奏跟随屏幕和网络。板间令牌交接以及屏幕接收代码尚待两板联调。[Wi-Fi 帧格式](../protocols/camera-v1.md#wi-fi-二进制帧)

同一张实拍 160×120 图在电脑端测得 RGB565 为 38,400 字节，质量 85 的 JPEG 为 2,981 字节。该大小会随画面细节和压缩设置变化。GC2640 实板当前使用 GC2145 驱动，JPEG 需要额外软件编码，屏幕接收端也要解码。体积比较不包含这两段处理耗时。有原生 JPEG 输出的镜头适用于优先节省链路带宽的场景。[乐鑫传感器与格式表](https://github.com/espressif/esp32-camera)

电脑端预览使用一个后台取帧任务，窗口可在等待网络时响应键盘和关窗。退出后等待这一次请求清理。160×120 RGB565 的电脑端解码实测约 0.20 ms，实际刷新仍随局域网变化。[优化验证记录](verification.md#2026-12-13-cam-rgb565-预览优化)

## ESP32 屏幕直连

CAM 继续提供 dev.14 的 `/preview` JPEG 流。第二块 ESP32 用 dev.15 通用固件直接通过 Wi-Fi 拉帧，以 RGB565 刷 TFT。缺少原生 JPEG 的镜头可用 160×120 RGB565。 [配置和接线](N16R8通用固件与板载网页.md#另一块-esp32-直接显示) · [测试脚本](../examples/portable/58_camera_display.py)

## 安装与测试

先按下载模式实际识别出的串口核对芯片和布局，使用匹配的原生 USB/RGB48 CAM 构建。首次整套安装可能覆盖出厂应用和改变分区表，须取得本板写入授权。之后仅更新已确认的应用分区。完整安装规则见[固件安装](固件安装与版本兼容.md)。

实现、软件/编译回执和人工观察分别记在[验证记录](verification.md)。绿灯回执和相机解码不等同于灯色、实物颜色或画面方向的人工确认。

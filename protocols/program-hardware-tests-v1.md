# 固化硬件自检

通用 N16R8 开发固件 `0.12.0-dev.20-standalone.1` 声明 `standalone_hardware_tests=true` 时支持本扩展。继续使用 USB JSONL v1、已有 `program.save` 和板端 Program 槽。可在 schema 1 或 2 的主流程放置一项自检。自检程序需要 `loop=false`，以便每次上电执行一次。会话内可用 `program.start` 重新试跑，自检流程要求 `interactive=false`。

## 指令和回执

| 指令 | 完整参数 | 板端动作 |
| --- | --- | --- |
| `test.audio` | `mode,bclk,ws,din,dout,sd,mic_channel,volume,frequency,duration_ms,min_peak` | `tone` 生成 PCM16 测试音。 `record` 采样并判断峰值。 `echo` 先录再回放。时长 100～2000 ms，频率 80～4000 Hz，`volume` 0～100，`min_peak` 0～32767。声道为 `left` 或 `right`。未用的数据脚和可省略的功放 SD 设为 `-1`。 |
| `test.sd` | `mode`。 `probe`、`files` 另需 `clk,cmd,d0,d1,d2,d3,cd,frequency_khz`。 `files` 还需 `text`。 | `probe` 读取外接四位 SDMMC 的首扇区，`onboard` 读取 CAM 固定一位 SDMMC 卡槽的首扇区。 `files` 在外接四位卡的新测试目录写入 UTF-8、读回比对并卸载，可用 1～128 字节文本。 `cd=-1` 表示没有检测脚，频率 400～20000 kHz。 |
| `test.camera` | `format,show,min_luma,sensor_pid` | 使用已保存的相机映射拍一帧，格式 `auto`、`jpeg`、`rgb565`。 `sensor_pid=0` 沿用自动识别。 `show=true` 或非零 `min_luma` 使用 `rgb565`，显示需要前面的 Program 屏幕设置。亮度值和阈值为 0～255。 |
| `test.network` | `mode,timeout_ms` | 在 1000～30000 ms 内等待 `wifi` 取得 IPv4、`web` 启动本板服务，或 `clock` 获得有效 SNTP 时间。配网、网页和时间服务器使用板上已有设置。 |

`program.info` 和 `device.status.program` 的 `test` 对象包含 `state`、`kind`、`detail`、`value`。状态为 `idle`、`running`、`passed` 或 `failed`。 `kind` 对应指令名的后半部分。结果保存在 RAM，可在程序结束后用只读 USB 会话查询。新的试跑或重启更新结果。

| 自检 | `value` 的单位 |
| --- | --- |
| 音频 | 测试音为播放样本数，录音或回声为 PCM 峰值。 |
| SD | 首扇区或写读文本的字节数。 |
| 相机 | RGB565 为平均亮度，JPEG 为帧字节数。 |
| 网络 | Wi-Fi 或 Web 成功时为 1，时钟为 UTC epoch 秒。 |

板载 RGB 绿灯提示检查通过，红灯提示失败。可在自检后添加 `wait` 留出观察时间。schema 2 可再执行 `led.off`，同时保留当前页。 `physical_verified` 仍为 false，灯色、屏幕画面和出声需要实物观察。实时控制会话会接管已有 Program，只读会话可在执行期间查状态。

`detail` 示例包括 `AUDIO_PEAK_BELOW_THRESHOLD`、`SD_READBACK_MISMATCH`、`CAMERA_SENSOR_MISMATCH` 和 `WIFI_TIMEOUT`。主动停止正在采集或等待的自检产生 `TEST_INTERRUPTED`。SD 文件成功时报告本次文件路径。JPEG 校验帧结构、标记与尺寸，RGB565 可在同板屏幕观察画面。

## 存储、资源与限制

外设沿用板型的保留脚、实际引脚冲突和驱动清理规则。SD 文件模式只在 `/ai_maker_test/` 下新建独立目录，保留测试文件供核对。相机预设、Wi-Fi、网页和 SNTP 地址沿用各自的持久配置接口，不进入自检 Program 的 JSON。固化槽与原 Program 共用，保存新模型会替换之前的流程。

USB 传输、Python 识别、互联网服务和实时播放 API 在原入口继续使用。 `Program.test` 只执行上表列出的板上检查。

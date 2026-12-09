# 主教学固件0.11.0 / Python SDK0.12.0

本版让每个独立控制程序只申请自己使用的教学外设引脚。未调用的历史接线定义不预占普通GPIO；set/configure先检查冲突并指出GPIO和占用者，失败保留原输出。系统、板载和通信保留脚继续受保护。

下载：[国内下载页](https://voice.bsnlch.xyz/downloads/ai-maker-sdk/)。新增SDK0.12.0目录，保留此前0.11.0下载。SDK和固件版本分别编号。

| 文件 | 用途 |
|---|---|
| ai_maker_robot-0.12.0-py3-none-any.whl | Python3.11+，导入ai_robot |
| ai-maker-sdk-0.12.0.zip | SDK、pyserial基础离线依赖、安全示例及文档；Pillow按平台另装 |
| ai-maker-s3-0.11.0-native-usb-rgb48.bin | 已核对为教学布局且从factory启动的板，只更新0x10000应用 |
| ai-maker-s3-0.11.0-native-usb-rgb48.zip | 应用、bootloader、分区表、地址和安装限制；首次安装先核对匹配板型 |
| Class_ESP_AI-teaching-0.11.0-sdk-0.12.0-source.zip | 本公开分支的源码、测试与文档，不含现场私密实验 |
| manifest.json / SHA256SUMS.txt | 版本、适用条件、资产大小与SHA256 |

硬件目标为ESP32-S3 N16R8、16MiB Flash、8MiB OPI PSRAM、原生USB、板载RGB GPIO48。应用1,363,136字节，小于教学3MiB factory槽。已有板不覆盖分区表、还原区或NVS；不能将空白板参考布局直接套用其他板。SDK安装不自动刷固件。

主机C++核心/驱动、SDK、配置及编辑器检查通过。COM4应用写入摘要、引脚冲突和释放、屏幕四向尺寸、RGB/音频命令、麦克风采样及原固化流程恢复已获板端回执；画面、灯色与听感仍待独立人工反馈，physical_verified=false保持原义。舵机/电调动作未在本轮测试。

保存过跨外设重叠定义后，降级旧固件前需整理为整组互斥配置或恢复匹配数据；详见[安装兼容](docs/固件安装与版本兼容.md)。本版源代码在独立分支，不合并main，不发布PyPI或改写历史版本。

## 历史发布说明

# Class_ESP_AI v0.8.3 教学预发布

本版包含 **Python SDK 0.8.3** 和 **ESP32-S3 教学固件 0.8.0**，使用 USB 协议 v1。适合使用电脑 Python 做 GPIO、舵机、屏幕、音频及 Wi-Fi 配网实验。

## 下载哪一个

| 附件 | 用途 |
|---|---|
| `Class_ESP_AI-0.8.3-source.zip` | 完整工程、固件源码、文档和可运行示例。Windows 解压后运行 `安装Python环境.cmd` 一次即可。 |
| `ai_maker_robot-0.8.3-py3-none-any.whl` | 只需要 Python SDK 时使用。Python 3.11+，导入 `ai_robot`。 |
| `ai-maker-s3-0.8.0-native-usb-rgb48.bin` | 单独应用镜像，仅用于已核对分区的设备。 |
| `ai-maker-s3-0.8.0-native-usb-rgb48.zip` | 固件应用、引导程序、分区表、写入地址和安装说明。 |
| `release-manifest.json`、`SHA256SUMS.txt` | 核对版本、适用板型、附件大小和 SHA-256。 |

完整工程会在根目录创建并复用 `.venv`，不用再装 wheel。只安装 SDK 时，在自己的 Python 环境中运行：

```powershell
python -m pip install ./ai_maker_robot-0.8.3-py3-none-any.whl
```

需要图像或 Turtle 时，用 `python -m pip install "./ai_maker_robot-0.8.3-py3-none-any.whl[drawing]"` 替换上面的命令，并使用带 Tcl/Tk 的 Python。使用现成附件无需安装 Arduino 编译环境。

## 本版变化

- USB 配网支持中文 Wi-Fi 名称、连接进度、IPv4 查询、清除网络和开机重连。Wi-Fi 屏幕测试用电脑时间刷新。
- 屏幕绘图可预览并录制；支持将限定流程固化到板上，运行开机页和独立计数器。
- 使用统一的 Python 环境和双击入口；配网、绘图、硬件配置和测试带有可复用示例。

## 固件兼容性

附件适用于 **ESP32-S3、16 MiB Flash、8 MiB OPI PSRAM、原生 USB、GPIO48 板载 RGB**。应用为 1,283,712 字节，旧 1 MiB 应用分区装不下。已迁移到 3 MiB factory 应用区、仍从 factory 启动的板，经核对和备份后可仅更新 `0x10000` 的应用。空白板使用固件 ZIP 的分段安装说明。**不要用 Arduino 通用 Upload 或 `boot_app0.bin` 刷本项目分区。** 布局不同的板先查看 [分区与版本兼容](https://github.com/moran-007/Class_ESP_AI/blob/v0.8.3/docs/固件安装与版本兼容.md)。

软件回归与 ESP32 构建通过；已有实机配网、复位后自动重连以及板端计数验证。实际音频收放质量仍待验收；OTA 仅预留分区。附件不含 Wi-Fi 凭据、NVS 备份或整板读回。回退时请使用自己的备份和匹配原分区的固件。

[开发指南](https://github.com/moran-007/Class_ESP_AI/blob/v0.8.3/docs/开发指南.md) · [验证记录](https://github.com/moran-007/Class_ESP_AI/blob/v0.8.3/docs/verification.md)

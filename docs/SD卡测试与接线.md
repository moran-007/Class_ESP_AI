# SD 卡测试与当前 PCB 接线

本次以参考项目 `fixed_robot_sd_20261028/esp32_multi_mic_device/hardware_pins.h` 为当前 PCB 的测试基线。不同 PCB 不共用默认接线；现有旧板示例与学员文件保留，运行前使用当前板的显式参数。

本轮增加受限的SD文件写入与媒体显示，另需 `sd_files=true`。上一轮 `probe()`只读行为保留；不能把旧只读测试通过当作本轮文件或画面验收。焊接线路能否复用的条件单列在 [PCB引脚占用与复用说明](PCB引脚占用与复用说明.md)，本轮不进行引脚复用、重映射或SD模式切换。

## 当前 PCB 信号表

| 外设 | 信号 | GPIO / 设置 |
|---|---|---|
| SDMMC，4位 | CLK / CMD | 1 / 8 |
| SDMMC，4位 | D0 / D1 / D2 / D3 | 13 / 2 / 9 / 12 |
| 卡检测 | CD | 5，输入上拉，低有效 |
| SDMMC时钟 | frequency_khz | 20000（20MHz） |
| TFT | SCLK / MOSI | 10 / 11 |
| TFT | RST / DC / CS / BL | 7 / 21 / 14 / 6 |
| I²S | BCLK / WS / MCLK | 15 / 16 / 39 |
| 麦克风 | MIC_DATA | 17 |
| 功放 | AMP_DATA / AMP_SD / AMP_MUTE | 42 / 38 / 18 |
| Codec控制 | SDA / SCL | 40 / 41 |
| 按键 | TALK / BOOT | 0 |
| 未启用按键/麦克风 | ABORT / MIC3_BCLK / MIC3_WS / MIC3_DATA | -1 |
| 共享ADC、舵机 | SHARED_ADC、各舵机 | -1，参考配置未启用 |

本表记录参考项目的信号定义，不代表本次SD接口启用了全部外设，也不新增SDK对Codec、MCLK或MUTE的控制能力。SD信号为3.3V逻辑，设备共地；模块供电以实物标识为准。不要依据信号表推断电源脚允许5V或把GPIO当电源。换线前断电。

当前TFT的MOSI11与SD的CD5不冲突。旧板屏幕默认MOSI5、ADC实验GPIO1、某些舵机GPIO8与本表SD信号冲突，不能混用；不应为迁就旧示例而改接当前正确PCB的屏幕。

## 最短测试

安装包含本次扩展的源码SDK，板端须运行声明 `sd_probe=true` 的教学固件。SDK不会自动刷固件；已有设备的安装仍按 [安装与版本兼容](固件安装与版本兼容.md) 核对实际分区和备份要求，不能用编译参考分区直接覆盖现板。

```python
from ai_robot import Robot

PORT = "COM5"
with Robot(port=PORT, timeout=15) as robot:
    result = robot.sd.probe(clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12,
                            cd=5, frequency_khz=20000)
    print(result)
    if not (result["read_ok"] and result["cleanup_ok"]):
        raise RuntimeError(result["error"])
```

完整可复制程序为 [30_sd_probe.py](../examples/portable/30_sd_probe.py)。命令行硬件检查需要显式执行开关：

```powershell
python tests/hardware/05_sd.py --port COM5 --run
```

`probe()`在当前控制会话中检查引脚占用，再配置CD、初始化四位SDMMC，在显式DMA内存中读取首扇区并算CRC32，然后释放总线与引脚。不挂载文件系统，不创建参考项目的目录，不格式化、不写卡或NVS，也不启动屏幕、音频或舵机。普通控制会话仍会按现有规则接管板端Program；关闭测试不自动恢复被接管的流程。

`status()`只取上次缓存报告，不刷新插卡状态，可用 `Robot(port=PORT, read_only=True)` 查询；`release()`重试卸载/故障资源清理，成功返回更新报告，失败抛 `DeviceError(code="HARDWARE_ERROR")`并保留占用，可再查询status。无卡/读失败仍返回诊断报告，只有 `read_ok=True`且 `cleanup_ok=True` 才表示本次probe读取与清理自动检查通过；文件挂载应检查 `filesystem_mounted`。`capacity_bytes`为物理卡容量，并非可用文件空间；CRC32没有与已知内容比较时不构成整卡数据完整性测试。`physical_verified=False`保持原义。

## 写入图片、文字和音频并显示

用途：验证当前PCB上SD文件创建、分块写入、读回一致性，以及读回数据能否通过电脑中继正确送到屏幕。需要包含本轮 `sd_files` 文件能力的源码SDK和教学固件；SDK不会自动升级固件。默认SD接线继续使用表中4位/20MHz，不改为1位或SPI。

完整示例 [31_sd_media.py](../examples/portable/31_sd_media.py)无需Pillow或本机素材文件，会生成彩色BMP、中文UTF-8 TXT和短WAV。测试入口：

```powershell
python tests/hardware/06_sd_media.py --port COM12 --run
```

没有 `--run` 时不连接；执行后新建 `/ai_maker_test/<随机十六进制名称>`，只以独占新建方式向该次会话创建的目录写文件，现有同名目录/文件会拒绝。资产留在卡上，不自动删除。不会覆盖旧文件、格式化、清空卡、修改旧目录或开放整卡任意路径。

SDK先 `mount()`并检查 `filesystem_mounted=True`，再 `create_test_directory()`。`write_bytes()`每文件最多1MiB，`write_text()`按UTF-8写入；上传按768字节有序分块，提交检查总长度和CRC32。示例逐个读回并比较SHA256，通过 `list_files()`核对文件；失败关闭上传并保留部分文件，不自动重发。手动恢复同样应新建目录，不以重试覆盖现场。

显示路径为SD→USB→电脑解码→USB→TFT；屏幕参数显式为 `panel="st7789_240x320"`、SCLK10/MOSI11/RST7/DC21/CS14/BL6、rotation1。示例显示BMP图片、中文文字和WAV名称/字节数/时长，不是板端脱机媒体程序，不启动当前PCB的Codec/功放播声。SD和TFT使用不同线路，因此本轮不需要复用或重新分配它们的引脚。

结束时 `release()`卸载并清理，清理失败保留owner，正常会话退出也会尝试清理。`status()`允许只读连接，其余文件操作都需要当前控制会话。错误类型、文件名规则、返回结构及最短代码见 [开发指南](开发指南.md#sd-文件写入与媒体显示本次未发布扩展) 和 [完整API](SDK函数说明与示例_V0.6.md#sd-测试文件-api-与媒体显示本次未发布扩展)。

文件操作或清理通过CD首次观察到拔卡后，本次挂载锁存 `NO_CARD`；重新插卡也不续用旧上传或旧挂载，必须先成功 `release()`再 `mount()`。清理按文件系统、主机、GPIO分阶段，失败保留owner；release耗时也补偿控制租约。该保护不等于热插拔无损或掉电恢复：未被采样观察到的瞬间拔插不能保证检测，无卡/读写异常可能留下部分文件，动作不自动重发，不进行本轮现场拔插实验。

主分支本轮写卡、复位后读回和人工画面确认已通过，其他分支的软件/编译状态分别见 [验证记录](verification.md)。本次文件保留于 `/ai_maker_test/375d22694eca45978339c7bf1aea2223`；API回执的 `physical_verified=False`不自动改写。SHA256读回通过不等同掉电耐久或整卡完整性，屏幕命令成功不等同人工看到正确画面，`physical_verified=False`保持原义。

## 参数、错误与范围

六根SD总线GPIO必须为互异、有效且非系统保留的整数；CD同样不得重复，只有实际未接卡检测时才设 `cd=-1`。`frequency_khz`允许400～20000的整数，默认20MHz，固定四位。`probe/release`需要控制会话，动作不自动重发。同步探测可能持续数秒，示例 `timeout=15`只是SDK等待上限；底层IDF同步调用没有本项目统一总deadline。超时不表示已取消，板端可能仍在执行；status只是旧缓存，不能用旧报告证明本轮已结束或未执行，恢复通信后先核对状态。

缺固件能力抛 `UnsupportedCapability`；SDK参数不符抛 `ValueError`；回执不符抛 `ProtocolError`；会话、板端参数及占用等错误抛 `DeviceError`。`RESOURCE_CONFLICT`保留原配置，不通过自动释放别的外设来掩盖冲突。探测报告的 `error`区分无卡、主机/slot/卡初始化、DMA分配、读取与清理失败；清理失败 `pins_claimed=True`，先查询并成功 `release()`，再复用GPIO。

上一轮probe-only固件的 `sd_files=false`只提供基础只读探测；本轮 `sd_files=true`增加上述受限测试文件操作，probe本身仍保持只读。格式化、删除、热插拔服务、Program固化SD指令与任意引脚复用仍未提供。各阶段准确结果在 [验证记录](verification.md)，协议见 [sd-v1](../protocols/sd-v1.md)。参考项目的历史测试不替代本轮当前PCB、教学固件和SD卡的实板/实物确认。

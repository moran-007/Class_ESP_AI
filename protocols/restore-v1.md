# 教学数据清理与本地还原

教学固件0.9.1 / SDK0.10.1，仍使用USB协议v1。通过设备能力`restore_defaults`和`recovery_boot`查询支持情况。没有网络下载或外部升级服务。

## 数据清理

拥有控制会话的客户端发送`device.restore_defaults`，args必须精确包含两个布尔值：`keep_wifi`和`boot_original`。

- `keep_wifi=false`：清空`ai-maker-v1`命名空间中的全部课程数据，包括state、Program、页面、接线及Wi-Fi和将来新增的用户键。
- `keep_wifi=true`：清理同一命名空间，仅恢复其原wifi键。密码不回显，不写电脑日志。
- `boot_original=false`：保持当前启动固件并重启。
- `boot_original=true`：先核验预装原教学0.8.0镜像，清理完成后选择该镜像启动。

清数据不擦应用、还原镜像、分区表、文件系统或其他NVS命名空间。当前教学用户数据都在上述命名空间，未来增加文件系统用户资源时需要扩展这一清理合同。

调用先校验参数、会话、能力和可选镜像，再停止输出及Wi-Fi。进入清理后设置`reset_pending`，停止自动任务，拒绝配置等写操作，防止旧内存状态写回。只读查询、会话收尾及显式清理重试仍可用；默认页也不在等待重启期间恢复。

独立`ai-maker-sys/pending`保存有界、版本化且含CRC的任务记录，记录提交及读回验证后才清用户命名空间。中途失败保留任务；下次启动在载入Program/Wi-Fi/页面之前处理，显式重试也可继续。损坏任务阻止自动运行，不扩大擦除范围。CRC仅检测意外损坏，不是安全签名或安全擦除保证。

成功回执data精确为`{restored:true,keep_wifi:bool,boot_original:bool,reboot_scheduled:true}`。它表示清理已确认且已安排重启，不表示设备已经启动完成。串口完整发送回执并flush后由主loop重启。SDK收到回执后只本地关闭连接，不再补发心跳或session.close；超时/传输故障结果未知，不自动重试。明确DeviceError保留连接供查询与修复。

## 固定还原镜像

保留现教学分区表：factory为工作应用，`ota_1`固定用作本地还原区，地址`0x610000`、容量3MiB；`otadata`地址`0x910000`、容量8KiB。名字来自现有表，不表示提供网络升级。原版镜像为1,283,712字节，整文件SHA256：

`d46f1b3afba83ba333bce3f9d719dc2a86434a4797cb2928d45e59ed59355661`

切原版前核验分区类型/标签/地址/容量、当前运行槽非还原区，再流式读取整文件长度进行SHA256比较；实际选择还会由ESP-IDF校验应用合法性。摘要不符或镜像缺失，在清理用户数据前拒绝。切换后回读未确认时不声称启动选择未生效。

旧0.8.0没有新的还原RPC。需要返回factory工作固件时，在确认同一教学分区布局后通过本地USB擦除`0x910000`起的`0x2000`字节启动选择记录；下次启动会使用factory。不得擦旧2.X布局的`0xe000`，该地址在教学布局中属于NVS。

错误码：参数错误`INVALID_ARGUMENT`、会话错误`SESSION_REQUIRED/DEVICE_BUSY`、缺能力`UNSUPPORTED_CAPABILITY`、原镜像未就绪`RECOVERY_NOT_READY`、清理未确认`STORAGE_ERROR`、输出/启动选择失败`HARDWARE_ERROR`、等待重启时写入`DEVICE_RESTART_PENDING`。

完整步骤与实板记录见[本地恢复](../docs/教学固件本地恢复.md)、[验证记录](../docs/verification.md)。

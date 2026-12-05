# 双板无线普通引脚协议 v1（开发分支）

用途：两块相同 ESP32-S3-WROOM-1 N16R8 之间的一主一从实验。主机通过 USB 接电脑，主从选择 ESP-NOW 或同一路由器局域网 UDP。SDK 0.12.0.dev0、固件 0.11.0-dev；不改变原 USB v1 协议和普通引脚信号含义。首版每板只配置一个 peer，未实现多主仲裁、mesh、自动发现或自动切换传输。

## 角色、配置与身份

`firmware/build.ps1 -WirelessRole standalone|master|slave` 构建角色，默认 standalone。角色由构建确定，传输由 NVS `ai-maker-v1/wireless` 配置确定；空记录关闭链路。恢复教学数据会清除该配置，`keep_wifi` 只保留路由器凭据。

会话外允许 `wireless.status {}`，返回 `role/mode/configured/ready/mac/peer/channel/port/ip/error/physical_verified`，未配置时 `mode="off"`、`peer=""`；`physical_verified=false`。`ready` 只说明本机驱动条件就绪，不代表 peer 在线或已经观察到外设效果。

USB 控制会话内允许：

```json
{"op":"wireless.configure","args":{"mode":"espnow","peer":"02:11:22:33:44:55","key":"<32个十六进制字符>","channel":6,"port":8765}}
```

此处仅展示 op/args，实际需要完整 USB v1 请求信封。`mode` 为 `espnow` 或 `lan`；ESP-NOW 的 peer 是对方 STA 单播 MAC，LAN 是对方 IPv4。key 为两端相同的随机 16 字节密钥，以 32 个十六进制字符提交，不返回在状态或错误中；channel 1～13，port 1024～65535（默认 8765）。首版无子网掩码，LAN 保守拒绝首字节 0/127/224 以上及尾字节 0/255，要求固定 DHCP 租约；不接受广播、回环或主机名。

成功返回 `{"saved":true,"reboot_required":true}`，只保存配置，状态仍描述当前活动配置。两端需手动复位后启用。ESP-NOW 模式占用固定信道，暂停现有路由器配网和网络时钟，但不删除 Wi-Fi 凭据；LAN 模式复用已有 Wi-Fi 配网，UDP 使用当前 STA 信道，配置/状态中的 `channel` 只作 ESP-NOW 参数，不表示路由器实际信道。切换模式必须保存并复位，不在动作超时后自动换路重发。

## 主机 USB 桥接

`wireless.request` 需要主机 USB 会话，args 只包含一个 `request` 对象。内部请求和应答均使用现有 USB v1 JSON 格式，包括独立 `session_id/request_id`，成功桥接返回 `{"response":<从机完整response对象>}`。外层成功只代表收到了合法的从机回执，仍须检查内层 `ok/code`。

白名单：`device.info`、`device.status`、`pins.list`、`session.open`、`session.heartbeat`、`session.close`、`outputs.stop`、`gpio.setup/read/write/release`、`adc.read`、`pwm.write`。禁止递归桥接、维护/配置、servo、固化程序、音频、屏幕和恢复操作。引脚列表使用原有分页，避免超长应答。

无线 ADC 首版只接受 ADC1 GPIO1～10，并继续执行保留脚/资源映射/模式检查；数字和 PWM 复用从机 DeviceCore。`gpio.read` 对输出仍是 `source="commanded"`，不能当作电气回读；ADC 原始值 0～4095，PWM 占空比 0～100、1 kHz，不提供 DAC。

从机网络入口与 USB 共用一个 DeviceCore，控制会话互斥；已有本地会话返回 `DEVICE_BUSY`。独立远端租约为 6000 ms，默认 SDK 每秒续租；从机本地 tick 在失联后释放普通 GPIO 和 PWM 为输入高阻，不依赖最后一条停止报文，也不切外设电源。会话结束可能恢复原有默认页面，已有页面/servo/audio 占用仍受保护。

## 两种承载使用同一二进制分片

所有多字节整数为小端；不是 C++ 内存结构直传。每个数据报最多 250 字节：34 字节头，最多 200 字节 payload，16 字节认证标签。完整应用 JSON 最多 4096 字节，最多 21 片；750 ms 内有界重组，支持乱序，重复片不重复计数，冲突重复、元数据冲突、CRC 错误、过期消息拒绝。

| 偏移 | 字节 | 字段 |
| --- | ---: | --- |
| 0 | 4 | ASCII `AMW1` |
| 4 | 1 | 帧版本 1 |
| 5 | 1 | 类型：request=1，response=2，hello=3，helloAck=4 |
| 6 | 1 | 分片序号，从 0 开始 |
| 7 | 1 | 分片总数 |
| 8 | 8 | 来源本次启动随机 nonce，非零 |
| 16 | 8 | 目标本次启动 nonce；hello 为 0 |
| 24 | 4 | 非零请求序号 |
| 28 | 2 | 完整应用 payload 字节数 |
| 30 | 4 | 完整 payload 的 IEEE CRC32 |
| 34 | 0～200 | 本片 payload |
| 后续 | 16 | HMAC-SHA256(header+本片payload) 的前 16 字节 |

hello/helloAck 无 payload，单片，CRC32 对空串。主机每次 exchange 先认证握手取得从机当前启动 nonce，再发送请求；从机启动变化使旧请求失效。主机检查来源地址、目标 nonce、对方 nonce、请求序号和内层 request_id，迟到应答不能满足后续请求。

ESP-NOW 使用配置 MAC 的单播，加密 peer 的 LMK 及应用 HMAC 均取配置 key；不执行广播配对。接收回调仅复制到有界队列，验签、JSON 解析和引脚动作都在主循环。LAN UDP 绑定配置 port，仅接收配置 peer IP 与 port，逐片校验相同 HMAC。LAN 提供消息认证，不加密 payload；用于可信课堂局域网。

从机按主机启动 nonce 和序号防重复执行；最近请求可返回缓存应答，旧序号拒绝。新序号会废弃未完成的旧消息，过期或校验失败的消息不能重新激活。Hello 只回 Ack，不切换或退休控制方；只有指向当前从机 nonce 的 Request 才参与主机启动标识选择。退休的主机启动 nonce 不再次激活；单次从机启动最多记录 16 个不同主机启动 nonce，达到后需要复位从机。序号耗尽需重启主机。身份和配对不会按 COM 顺序猜测。

去重保证以本次从机启动中已接收的主机启动标识和序号为边界；没有每次交换独立的随机挑战，不承诺拒绝所有被录制但此前从未到达从机的旧签名请求。首版面向可信课堂配对环境。

## 错误与验证边界

- `UNSUPPORTED_CAPABILITY`：普通固件、非主机转发或 ADC2；`UNSUPPORTED_OPERATION`：不在白名单。
- `INVALID_ARGUMENT`：配置、请求信封或字段非法；`STORAGE_ERROR`：配对保存失败，当前活动链路不变。
- `WIRELESS_NOT_READY`：未配置、驱动未就绪或 LAN 无 IP；`WIRELESS_SEND_FAILED` / `WIRELESS_TIMEOUT`：发送失败或未收到匹配应用应答。
- `WIRELESS_PROTOCOL_ERROR`：主机收到非法应用应答；`RESPONSE_TOO_LARGE`：从机应答超过有界长度。
- 从机原有 `SESSION_REQUIRED/DEVICE_BUSY/PIN_RESERVED/RESOURCE_CONFLICT/MAINTENANCE_REQUIRED/HARDWARE_ERROR` 等保留为内层错误。

超时或部分发送失败时，动作可能已执行。SDK 和固件均不自动重试动作，不把 MAC 层发送成功当成应用执行成功，更不声称实物效果已确认。应用回执、软件自动化、目标编译和实物确认分别记录。该协议不保证实时延迟，首版普通引脚租约不能用作电机运动停止指标。

验证状态：软件自动化和目标编译结果见 [双板测试说明](../docs/多设备无线主从测试.md)；尚未烧录观察两块实板，`physical_verified=false`。

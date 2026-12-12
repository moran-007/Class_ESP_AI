# 无线主从灯光与屏幕测试

当前使用多设备分支的 SDK **0.12.0.dev3** 和固件 **0.11.0-dev.4**，两块同款 ESP32-S3-WROOM-1 N16R8 分别安装 `master`、`slave` 角色。新增无线切页与文字要求两板的 `wireless_display=true`；旧 `0.11.0-dev.1` 只支持此前灯光等无线操作，屏幕功能需按[安装说明](../../docs/固件安装与版本兼容.md#无线主从开发分支的角色构建)升级两板。教学 `main` 保持原样。

在新分支工作目录的独立 `.venv` 安装editable SDK **0.12.0.dev3**，确认导入本分支src；pyserial使用 **3.5**。本轮改变固件运行时白名单，需要新的master/slave构建；此前dev2仅电脑API改动、无需重刷的结论不适用于屏幕。编辑器选择新分支 `.venv/Scripts/python.exe`；也可在新分支工程根目录运行：

```powershell
./.venv/Scripts/python.exe examples/portable/32_wireless_info.py
```

教学main及其SDK0.11.0保持原样，别用课堂解释器运行这些新脚本。默认先闪从机板载 RGB，无需接灯。若要测外接 LED，使用下表的37。

| 顺序 | 运行文件 | 顶部改什么 / 结果 |
|---|---|---|
| 查询 | [32_wireless_info.py](../../examples/portable/32_wireless_info.py) | `PORT` 填本板 COM；打印角色、MAC 和当前路由器 IP。两板各运行一次 |
| ESP-NOW简写配对 | [38_short_pair_now.py](../../examples/portable/38_short_pair_now.py) | 填主/从两个COM，双方NOW目标使用对端MAC，同一组用同一个共同码，再配对(1) |
| LAN简写配对 | [39_short_pair_lan.py](../../examples/portable/39_short_pair_lan.py) | 两板先联网，准备ip1/ip2等独立RAM槽，只保存选中的组1；当前不是1对多 |
| 旧接口配对，保留 | [34_wireless_pair.py](../../examples/portable/34_wireless_pair.py) | 两COM和MODE，旧wireless.configure接口仍可用；双端成功后显式start退出维护 |
| 应用配对 | 手动按两板 RESET | 配对脚本不自动重启。退出脚本后再复位，两板仍需各自供电 |
| ESP-NOW 闪灯 | [35_wireless_led_mac.py](../../examples/portable/35_wireless_led_mac.py) | 只改 `SLAVE_MAC`，从机板载绿灯闪三次 |
| LAN 闪灯 | [36_wireless_led_ip.py](../../examples/portable/36_wireless_led_ip.py) | 完成下面的联网/配对后，只改 `SLAVE_IP`，从机板载蓝灯闪三次 |
| 外接灯，可选 | [37_wireless_external_led.py](../../examples/portable/37_wireless_external_led.py) | 填 `SLAVE_ADDRESS`（MAC 或 IP），默认 `LED_PIN=12`；从机 GPIO12 经限流电阻接 LED 到 GND |
| LAN屏幕 | [40_wireless_screen.py](../../examples/portable/40_wireless_screen.py) | 填 `MASTER_PORT`、已配对的 `SLAVE_IP`、保存的页面ID与文字控件ID；切页、更新文字，最后直接清屏写字；不改接线或保存页面 |

首次认证配对需要同时读写两块板，不能只填目标MAC/IP完成。38/39用 `a.配对码(index=1)` 生成一次，再让 `b.配对码(code, index=1)` 使用同码，**不要在两板各自生成不同码**。密钥不打印、不写电脑文件；`配对(1)`只保存所选完整组，不自动start或复位。任一次配置发送尝试后，该对象的码已消费，不能再次调用配对()/pair或立即打开从机；原wireless.configure兼容保留；关闭连接，手动RESET并重新连接后再闪灯。失败可能仅一端保存，检查原因后重新完成双端流程。38/39完整脚本在双端保存成功后另外显式start准备，保留接线；这是脚本明确执行的步骤，配对API不自动start。若单独调用配对API且板仍处维护，按原USB流程显式准备。

配对后的简写为：ESP-NOW用 `xxx.NOW(从机MAC, index=1)`，LAN用 `xxx.ip1(从机IP)`，然后 `with xxx.从机(1) as node:`。这些地址setter只设RAM，不改板上配对；从机(1)核对当前活动模式、地址和信道/端口，不匹配就拒绝，不操作旧peer。

`xxx.ip()`返回本板当前路由器IP（无IP或ESP-NOW返回空串）；`xxx.ip1()`读组1预设，不是本机IP。可用 `xxx.ip2(address)`至 `xxx.ip16(address)`，或 `xxx.ip(编号, address)`准备其他独立槽；未设置为LAN或该组当前选NOW时，IP槽getter返回空串。每组的模式、地址、信道/端口和码不相互覆盖；同组最后设置NOW或IP决定模式，切换时保留本组码。配对默认组1，只消费所选码、不从NVS补齐，其他组码不受影响；close或恢复导致本地断开时清RAM，恢复被板端明确拒绝则保留暂存。16个槽不等于16台在线从机，现固件一次仅一个peer、一个活动从机，不能自动切换组2继续控制。

配对后，35/36/37运行时电脑只接主机USB，从机单独供电即可。`MASTER_PORT="AUTO"` 只适用于电脑唯一 USB 串口；若有多个候选，填写主机实际 COM。它们检查目标地址与保存的 peer 一致；改脚本地址不会自动改配对，地址不符会停止并要求重新配对。

## 改用路由器局域网

1. 两板当前未启用 ESP-NOW 时，分别运行 [33_wireless_wifi_ip.py](../../examples/portable/33_wireless_wifi_ip.py)，输入同一路由器的 Wi-Fi 名称和密码，控制台成功后打印本板 IP。密码默认隐藏输入，不写电脑文件。
2. 运行39，用实际联网IP设置双方ip1，使用同一组共同码后分别配对(1)；只保存组1，其他预设不发送。关闭两条连接后手动RESET两板。旧34的MODE="lan"流程仍保留。
3. 建议路由器为两板固定 DHCP 租约，关闭客户端/AP隔离。运行 36，只改从机实际 `SLAVE_IP`。

**若两板当前运行 ESP-NOW：** 先用 [31_wireless_lan_setup.py](../../examples/portable/31_wireless_lan_setup.py) 对两板显式保存 LAN 模式及你规划/已知的对端 IPv4，再手动复位；之后按33 → 39 → RESET → 36进行。31 的地址须自己明确规划，脚本不会偷偷填假地址。ESP-NOW 模式暂停路由器配网，直接运行 33 会拒绝，不自动改网络模式或配对。

33 只有收到 `provisioning="saved"`、`state="connected"` 和非空 IP 才提示本次成功；失败后的旧网络 IP 不算本次配网成功。

## 在屏幕看 MAC / IP

32、33 顶部的 `SHOW_ON_SCREEN=True` 可使用**板上已保存的屏幕映射**临时显示 15 秒；未配置屏幕或仍在维护时明确拒绝，不修改 IO 接线。不设置该选项时，32 只读查询，33 仅配网并打印 IP。

屏幕显示和配网会临时取得本板 USB 控制会话、停止原运行输出；若该板是从机，先结束无线控制再运行。显示结束关闭会话，按原设置恢复已启用的默认页面；MAC/IP 显示不保存为脱机页面。屏幕脚本退出后再无线闪灯。

## 从主机无线切页与发文字

当前推荐两板同步安装0.11.0-dev.4修正冷屏初始化预算；LAN v2最低dev.3，不能与LAN v1混用，屏幕白名单本身最低dev.2。ESP-NOW仍为v1。dev.4仅将pages.show/pages.text/display.begin/session.close的一次总无线交换预算设为1800ms，其余1000ms，SDK默认USB2秒不变。超时动作结果可能未知，不自动重试或降级；dev.3旧1秒预算下首次切页超时的历史和dev.4手工回归见验证表。

从机已接 ST7735s 160×128 屏幕时直接复用保存的映射，不重新 `display.set()` 或套用默认IO。先完成LAN双端配对与联网，结束从机USB控制；40运行时电脑控制主机USB，从机保持供电。例程顶部当前为 `MASTER_PORT="COM5"`、`SLAVE_IP="192.168.3.247"`；这是本轮设备值，复制到其他作品须按实际更改。

`PAGE_IDS=("home", "status")` 是已保存的页面ID，`TEXT_WIDGET="status"` 是各页已有文字控件ID，`MESSAGE="主机发来的文字"` 是发送内容。`PAUSE_SECONDS=3` 为每页停留，`HOLD_SECONDS=20` 为最后一屏停留；Ctrl+C可提前结束。脚本先 `master.ip1(SLAVE_IP, port=当前无线端口)`，再 `with master.从机(1) as slave:`；依次home→更新控件、status→更新控件，最后 `display.begin()/clear()/text()` 直接显示。可直接运行：

```powershell
./.venv/Scripts/python.exe examples/portable/40_wireless_screen.py
```

观察两页是否按顺序切换、中文是否正确、文字区域是否擦除正常，以及直接写字是否出现在屏幕内。每次 `pages.show()` 都清除RAM文字覆盖，因此每次切页后要重新 `pages.text()`；`pages.set_text()`同义。ID无效、未保存页面、未配置屏幕或处于维护状态会停止并明确报错，不自动上传页面或改NVS。两板若缺 `wireless_display` 能力会抛 `UnsupportedCapability`，不能只升级电脑SDK。

无线端仅开放 `display.begin/fill/text/brightness/release` 和 `pages.info/show/text`；display.clear是fill别名，pages.set_text是text别名。不开放配置接线、图片/图形传输、页面上传/下载/clear/startup、Program、舵机或音频。`pages.text`只改RAM，保留原页面文件、配置版本和Program。关闭/stop/约6秒租约到期仍释放显示，已启用默认页时按原规则恢复；默认页关闭时背光可能灭，不自动保存脱机画面。成功回执与人工观察分开记录，协议 `physical_verified=False` 保持原义；本轮软件、编译和实板结果见[验证表](../../docs/多设备无线主从测试.md#验证记录)。

2026-12-06最终LAN检查：用户保留COM5主/COM4从，两端USB均为dev.4，SDK0.12.0.dev3、默认USB超时2秒。冷home切页1.3124秒、热status切页0.0991秒，两页pages.text与display.begin/clear/text均有应用回执；从机只读USB观察shown_page=home/status、display.active/driver_ok均true。40次device.info全部成功（0.0426～0.0632秒），60秒保持完成，报告exit=0、success=True、17项全部通过。正常退出后从机display.active=False、driver_ok=True，符合原startup_enabled=False；COM5/COM4配置修订38/27及各自hash保持，双方页CRC均c70fa309且保持，Program保存/启用/循环/schema版本策略保持，未重新上传页面。

用户原话“切页和中文正常”，作为本块ST7735s 160×128切页与中文的独立人工确认。颜色/旋转的独立验收、退出/断链光学、引脚电气、其他屏幕、ESP-NOW实网和实际断电仍未确认；不把本轮LAN结果推广到这些项目。

以下dev2/dev1是前轮验证记录，不替代本轮屏幕检查。

前轮dev2编号简写与38/39流程已实现；SDK运行290项OK（跳过1项）、配置20项、编辑器6项、focused48项（20简写+18无线+10例程）、38个portable文件AST及文档链接/diff检查通过，独立API/秘密/并发/恢复与例程审查无阻断项。沿用此前0.11.0-dev.1主从产物/分区，不改固件运行逻辑或协议，当轮无需重编、未重编。此前dev1灯光接口的native全回归、SDK运行269项（跳过1项）、配置20项、编辑器6项、独立环境27项无线/例程focused检查、9项例程流程检查、36个portable文件语法与文档链接通过，独立审查无阻断项。master/slave目标编译及源码/产物SHA256核对通过，standalone当轮未重编；详见[验证记录](../../docs/多设备无线主从测试.md#验证记录)。两块实板闪灯、屏幕与断链效果当轮待确认。成功回执表示指令应答，不等于看到了灯；`physical_verified=False` 保持原义。详细 GPIO/ADC/PWM 接线见[双板测试](../../docs/多设备无线主从测试.md)；会话关闭、`stop()` 或从机约6秒租约到期会熄灭板载灯并释放显示和普通输出，不切断电源。


## 持续连接指示

新入口[41_wireless_indicator.py](../../examples/portable/41_wireless_indicator.py)：SDK0.12.0.dev4/两板0.11.0-dev.5，本地USB维护配置后start，退出Python仍由固件探测。RGB互通绿、交互蓝短闪、失联4秒灭；GPIO高有效模式互通亮/交互短灭/离线灭。先核对COM5主/COM4从和真实角色，默认指示关闭，本轮按用户要求启用RGB。配置及资源冲突、软件/编译/实板/实物结果均见[新验证表](../../docs/多设备无线主从测试.md#wireless-indicator-test)，不把dev.4屏幕成功当作状态灯通过。


[41例程](../../examples/portable/41_wireless_indicator.py)的自选颜色参数需要SDK0.12.0.dev5/固件dev.6：CONNECTED_COLOR/TRAFFIC_COLOR分别填原LED颜色名或0～32的RGB tuple；名称采用BRIGHTNESS，tuple为绝对通道，不二次缩放。默认仍绿常亮/蓝交互，GPIO无彩色。新颜色能力在两板进入维护前检查，失败不会自动启动。


dev.6已完成两板app-only升级/校验、自选黄/紫、32轮交互、重启保持和恢复默认绿/蓝；用户确认黄常亮/紫闪正常。配置/Program完整校验与页CRC保持，全native、SDK343项/跳过1项及三角色编译/交叉审查通过。GPIO电气、ESP-NOW和实际断电仍另验，所有物理反馈独立于physical_verified=False。


本轮统一分布式功能改用[分布式控制测试](../../docs/分布式控制.md#验证记录)。COM4/5刷同一BIN后按42设置角色，43验证互查和双向事件，再交换软件角色；不自动执行屏幕或灯光效果。历史多设备版本测试保留。


本轮42/43已在COM4/5真实运行：同BIN、主从热切、42轮并发双向查询、主动事件/队列与重启保持通过。两板最终COM5主/COM4从，原灯/屏幕/Program配置保持，不做效果展示。已知首轮栈/epoch问题已修并重测，证据与限制见[最终记录](../../docs/分布式控制.md#最终实板与交付记录2026-12-06)。

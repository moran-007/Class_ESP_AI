# 屏幕实现合同（协议仍为v1）

当前为统一固件0.12.0-dev.2 / SDK0.13.0.dev3，声明 `session_pin_claims=true`；基础屏幕接口始于V0.3。一个独占SPI屏幕，参考SCK4/MOSI5/CS15/DC7/RST6，BLK可选-1或合法空闲GPIO；所有信号可配置，MISO不使用。支持panel枚举 `st7789_240x320`、`st7789_240x240`、`st7735s_128x160`。7/8针ST7789使用相同控制器；有BLK且接GPIO时配置backlight，否则-1。rotation=0..3，invert布尔（ST7789通常true，ST7735通常false）。

## 配置与生命周期

已有schema_version=1与servos保留，新增可选display字段，缺失或null表示禁用，序列化禁用时省略：

```json
{"schema_version":1,"servos":[],"display":{"panel":"st7789_240x320","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":-1,"rotation":1,"invert":true,"brightness":100}}
```

display对象须具备全部字段，拒绝未知字段、类型不符、系统保留脚及内部重复脚。新控制会话从空外设声明开始；NVS历史屏幕定义不占引脚或PWM通道。显式配置屏幕时，与当前GPIO、舵机、音频及通道预算冲突须在任何释放或保存前返回 `RESOURCE_CONFLICT`，不停止原输出。当前屏幕声明存在时 `pins.list.owner=display`，即使还未begin也预占指定引脚；带GPIO背光再占用LEDC通道3，使通用PWM从4路变3路。无GPIO背光为-1且brightness必须100；带GPIO背光brightness=0..100、固定1kHz/14bit。

新增原子命令 `display.configure {panel,sck,mosi,cs,dc,rst,backlight,rotation,invert,brightness,persist?:bool}`，persist默认false：检查当前执行配置后，仅更新屏幕声明，保持原maintenance标志。persist=false只写RAM；persist=true额外保存此屏幕的参数，保留其他持久定义，不因未使用的历史舵机定义抢占当前GPIO。成功返回 `revision,config,persisted`，config为当前执行映射，revision为持久修订号。`config.get`分别提供持久config和当前session_config。旧 `config.apply`仍需维护，并按明确给出的完整批量配置检查整组互斥。

display.begin显式初始化SPI、清黑屏。若本会话未声明屏幕但有持久定义，begin先按该定义申请并检查冲突；pages.show同样按需申请。其余绘图先要求begin。release/stop/维护关闭显示和背光，但在本会话保留声明；正常会话关闭或租约到期清除临时声明，持久定义保留。清理失败保留故障占用供重试，不能重新分配。所有图像回执state=commanded,physical_verified=false；没有MISO读回或屏幕在场检测，正常回执不能确认实际接线/图像。

`display.unconfigure {persist?:bool}`新增原子删除，persist默认true：成功清理后删除当前屏幕声明；persist=true同时删除持久屏幕定义，并关闭不再匹配的开机页面策略。保留舵机和无关GPIO，保持原maintenance标志。用户显式启用pages.startup时会原子保存当前屏幕定义，以便开机按已连接屏幕恢复；裸板无需启用。

## 操作

- device.info: capabilities.display/configurable_display_pins=true；display_panels列举三个枚举，limits.display_text_bytes=192。
- device.status.display: configured,active,driver_ok,panel,width,height,brightness,physical_verified=false；width/height按rotation调整。
- display.begin {} -> width,height,panel,state,physical_verified。
- display.fill {color:0..65535} -> state,physical_verified。RGB565颜色。
- display.text {x,y,text,color} -> state,physical_verified。text为1..192 UTF8字节，禁止NUL、控制字符（仅允许换行），内置文泉驿12px GB2312字体；x,y按左上角计，行高16，不自动换行。
- display.rect {x,y,width,height,color,filled:bool} -> state,physical_verified。
- display.line {x0,y0,x1,y1,color} -> state,physical_verified。
- display.brightness {percent:0..100} -> brightness,state,physical_verified。有BLK才支持。
- display.release {} -> released:true，幂等，维护模式可用。
- display.configure / display.unconfigure：见上，当前控制会话的原子声明/移除。

坐标须为整数，落在当前可视范围；矩形须完整在屏内，w/h>0。color必须为整数RGB565。文字长度、UTF8合法性与控制字符需板端验证。只有本会话可操作；维护中允许原子配置、unconfigure和release，begin及绘图仍拒绝。begin失败释放已分配资源，driver_ok=false并返回HARDWARE_ERROR。失败清理不得阻止其余GPIO和舵机清理。

### SPI 写屏测速

`display.benchmark_spi` 在 USB 控制会话、`display.begin` 成功后接收整数 `spi_hz`，并连续写入 6 帧全屏 RGB565 彩条。ST7735 支持 `8000000`，ST7789 支持 `8000000` 和 `12000000`，dev.20 声明 `display_spi_15mhz=true` 时另支持 `15000000`。返回请求值 `spi_hz`、宽高、`frames` 和累计写入时间 `write_us`。dev.20 的 `actual_spi_hz` 按事务中的 SPI 分频换算。非法档位返回 `INVALID_ARGUMENT`，Program 占用时为 `RESOURCE_CONFLICT`，驱动写屏失败为 `HARDWARE_ERROR`。回执 `physical_verified=false`。

## SDK

`robot.display.configure(panel='st7789_240x320', *, sck=4,mosi=5,cs=15,dc=7,rst=6,backlight=-1,rotation=1,invert=None,brightness=None)`在新能力下调用原子命令persist=true，保存明确屏幕参数并声明本会话屏幕；`display.set(...)`调用persist=false，并标记后续start初始化。默认invert按panel，brightness无BLK100、有BLK60。没有新能力的旧固件仍沿用维护+config.apply；旧固件的set会保存并预占历史映射，不能获得新自由度。

`begin()`、`fill(color='black')`、`clear(color='black')`、`text(text, x=0,y=0,color='white')`、`rect(x,y,width,height,color='white',filled=False)`、`line(x0,y0,x1,y1,color='white')`、`brightness(percent)`、`release()`签名保留；`unconfigure()`在新能力下走原子删除，旧固件仍维护中删除。

SDK颜色接收常见名称black/white/red/green/blue/yellow/cyan/magenta、RGB565整数0..65535，或RGB三元组0..255转换为RGB565；拒绝bool/浮点/越界。SDK先检查capabilities.display，不支持则明确异常，不写配置。不改变现有led.color和led.set限幅。

portable示例直接导入ai_robot，不依赖项目配置窗口；[48_session_pins.py](../examples/portable/48_session_pins.py)说明不用屏幕时参考GPIO可作普通IO，并检查当前声明的双向冲突。历史quick学员实验不作为所有电脑的标准基线，不覆盖其接线或图形。一次连接一种屏幕，换屏断电，背光接法按模块确认。

Hardware接口已定义于device_core.h：beginDisplay(DisplaySpec)、fillDisplay、textDisplay、rectDisplay、lineDisplay、brightnessDisplay、releaseDisplay。ESP驱动封装BoardDisplay，提供begin/fill/text/rect/line/brightness/release，参数与Hardware对应。release为幂等，尽力关闭/释放所有自己的GPIO，即使个别失败也继续清理；无物理反馈。

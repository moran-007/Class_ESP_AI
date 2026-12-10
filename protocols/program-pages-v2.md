# 固化页面与后台变量协议 schema 2

SDK0.11.0 / 固件0.10.0扩展：能力`standalone_interactive_program`允许`program.start {interactive:true}`；普通`{}`仍独占。交互模式支持`program.page.show {id}`和`program.page.text {page_id,index,text}`（静态text步骤0起index，1～192 UTF8字节），不重置变量/PC/计时、不修改NVS。只放行既有映射的audio.begin/record.begin/read/record.end/play.begin/write/play.end/stop/release，其余在线硬件操作仍拒绝；停止/租约/关闭/维护/故障清交互标志与覆盖。

`program_clock`能力新增页面专用`display.clock {x,y,width,height,color,background,format}`。format为time/date/datetime，最小区域56×16/70×16/70×32；与value及其他clock区域不得重叠。读板端ClockSnapshot，未取得NTP同步时显示占位符，仅当前页变化字段重画。仍限schema2页面、64步/3072字节；主流程与schema1拒绝。

SDK 0.10.0、教学固件 0.9.0 的本地能力，USB 协议仍为 v1。必须查询到 `standalone_page_program=true`；旧 schema 1 程序、录制和末尾计数器继续使用原协议。新能力通过 USB 安装与恢复，沿用现有分区，不需要联网升级。

## 构建与保存

Python 页面函数在电脑构建时执行一次，生成有界绘图数据。开发板不保存、解释或执行 Python 源码。页面、变量定义、接线及主流程保存在同一份 Program 记录中，不依赖另外上传的 `robot.pages` 页面包。

schema 2 根字段精确为 `schema_version/config/variables/pages/steps`：

```json
{"schema_version":2,"config":{"schema_version":1,"servos":[],"display":{"panel":"st7735s_128x160","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":-1,"rotation":1,"invert":false,"brightness":100}},"variables":[{"name":"count","start":0,"step":1,"interval_ms":1000}],"pages":[{"id":"page1","steps":[{"op":"display.text","args":{"text":"计数","x":8,"y":8,"color":65535}},{"op":"display.value","args":{"name":"count","x":8,"y":32,"width":140,"height":20,"color":65535,"background":0}}]}],"steps":[{"op":"pages.show","args":{"id":"page1"}}]}
```

紧凑 UTF-8 JSON 仍最多 3072 字节；所有主流程、分支和页面绘图合计最多 64 步，主流程编译最多 128 指令，条件最多 4 层。页面最多 8 个、变量最多 8 个。定义再多也不能超过总字节/步骤预算。屏幕配置继续遵守原引脚、方向、背光与资源规则。

## 页面与变量定义

- `variables` 每项精确为 `name/start/step/interval_ms`。名称合法 ASCII、以字母开头，最长 24 字节，不能重复。`start` 为有符号 int64，`step` 为有符号 int32。`interval_ms` 为 0 或 50～60000；0 只允许 step=0，表示仅由主流程修改的变量。正间隔允许正、负及零步长。
- `pages` 每项精确为 `id/steps`。ID 同样采用合法名称且唯一，绘图列表非空。SDK 页号 1～8 转为 `page1`～`page8`；也可直接使用字符串 ID。
- 页面仅允许 `display.fill/text/rect/line/value`，静态绘图参数沿用 schema 1。没有图片、任意脚本、GPIO、等待、嵌套切页、音频或联网请求。
- `display.value` 参数精确为 `name/x/y/width/height/color/background`。引用已声明变量；区域必须在旋转后屏幕内，width≥7、height≥16。同一页的数值字段区域不能重叠。动态字段最后绘制，在自己的背景矩形上显示当前整数。
- 数值字段按每字符 7 像素保守预算；有符号十进制文字放不下时显示区域可容纳数量的 `#`。变量实际值不被截断或改写。要完整显示所有 int64 值，请预留 140 像素宽度。

未知字段、布尔/浮点/字符串冒充整数、越界坐标、重复定义、未声明引用、数值溢出及超预算模型均拒绝。验证失败不替换旧保存流程。

## 主流程动作

| op | args 与行为 |
|---|---|
| `pages.show` | `{id}`，显示本 Program 定义的页面；按当前值绘制，不修改变量和计时起点 |
| `variable.set` | `{name,value}`，设为合法 int64；保持后台定时相位 |
| `variable.add` | `{name,delta}`，delta 为 int32；加法溢出停止程序并报错 |
| `if.variable` | `{name,operator,value}`，支持 `< <= == != >= >`，then/else 结构沿用原条件 |

原 GPIO、舵机、等待和基本绘图操作继续支持，schema 2 不允许旧 `display.counter`。后台变量替代它承担可跨页运行的计数。页面动作可以放在数字输入、ADC 或变量条件分支内。

schema 2 主流程直接调用 fill/text/rect/line/release 时离开托管页面，后台变量继续更新但不覆盖直接绘图；再次 `pages.show` 恢复页面。重复 `display.begin` 在驱动健康且已启动时不重新初始化，避免根循环清屏；schema 1 保持旧行为。

## 运行与时序

1. 从 `program.start` 或开机自启开始初始化变量和计时；保存本身不执行。每次显式 start/重启均从 start 初值重新开始。
2. 每次 tick 先推进所有后台变量，再执行有界主流程，最后只绘制最终当前页。长 wait、隐藏页和主流程根循环都不暂停/重置变量。
3. 漏过多个周期时一次补算，保留未满周期的余数；单次 tick 只画最新值，不逐次补画。支持 uint32 毫秒回绕，不能跨越整个约 49.7 天计时回绕周期而完全不调度。
4. 首次切页绘制背景与静态内容，再显示最新变量值；相同页未改变时不重复整页绘制。变量变化仅擦除并重画当前页对应字段，隐藏页不绘制。
5. `loop=true` 只重复主流程。schema 2 在 `loop=false` 到达主流程末尾后继续保持页面及后台变量，直到停止、接管、会话结束或故障。schema 1 有限流程仍在末尾释放输出。
6. 运行值仅保存在 RAM，不逐秒写 NVS；停止后查询可见最后变量快照，start/重启重置。程序定义、初值、启用和循环策略持久保存。
7. 任一计时增量或主流程加法超出 int64，停止并记录错误，不静默回绕。当前页绘制失败同样停止；隐藏页不会触发绘图。

会话、6 秒租约、维护、清理失败和 USB 接管沿用原协议。无会话只读查询不接管；建立控制会话会停止开机流程。close/到期不自动恢复动作，仍需下次重启或显式 start。屏幕与舵机使用 Program 的配置快照，结束后恢复在线映射，不自动移动舵机。

## 查询与兼容

`program.info` 与 `device.status.program` 增加 `schema_version/page/variables`。`page` 是当前 Program 页 ID，variables 为名称到 int64 的对象；停止后 page 为空，变量快照可保留。旧 counter 字段保留。

`program.download` 返回整个 schema 2，SDK 验证并往返保存；公共 USB 行仍限 4096 字节。`standalone_page_program` 缺失时，SDK 在进入维护及写入之前拒绝保存新模型。旧 SDK 无法编辑新模型，应先安装匹配源码 SDK。

预置页通过 SDK 显式 `flow.pages.defaults(...)` 生成，可按页号替换或追加。不会在旧 Program 或旧 `robot.pages` 页面包中自动插入页面。固化页面不包含通用变量表达式、浮点、字符串变量、任意 Python、AI 或录放音流程。

恢复原始教学固件见 [本地固件恢复](../docs/教学固件本地恢复.md)。软件检查与实物效果分别记录于 [验证记录](../docs/verification.md)。

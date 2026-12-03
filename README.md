# AI小创客 SDK 0.11.0 发布分支

本分支用于SDK源码与下载分发，未合并到main，也不发布新固件BIN。

- 国内下载页：https://voice.bsnlch.xyz/downloads/ai-maker-sdk/
- GitHub Release：https://github.com/moran-007/Class_ESP_AI/releases/tag/v0.11.0
- SDK资料与基础离线ZIP：https://voice.bsnlch.xyz/downloads/ai-maker-sdk/0.11.0/ai-maker-sdk-0.11.0.zip

Python3.11+安装（绘图扩展可选）：

```powershell
python -m pip install --upgrade "ai-maker-robot[drawing] @ https://voice.bsnlch.xyz/downloads/ai-maker-sdk/0.11.0/ai_maker_robot-0.11.0-py3-none-any.whl"
```

SDK可离线安装的ZIP另包含pyserial、安全示例和说明；Pillow按自己的系统与Python版本另装。固件不会由SDK自动刷写。

## 源码范围与固件要求

本次同步SDK0.11.0的12个模块、安全portable示例、协议、文档和SDK测试。
本分支保留origin/main的历史firmware/与native测试资料，未包含最新教学固件0.10.0实现。不要把这里的历史固件误认为与新页面协作/NTP功能配套的0.10.0版本。
基础接口保留旧固件兼容，新交互Program/音频协作/板端NTP接口需要单独安装教学固件0.10.0及对应能力；设备缺能力时SDK明确拒绝。
文档中的0.10.0实板结果来自独立开发环境，不表示本分支历史firmware目录已经更新。

[开发指南](docs/开发指南.md) · [API手册](docs/SDK函数说明与示例_V0.6.md) · [可复制示例](examples/portable/README.md)

已在干净Python3.11/3.14环境安装wheel并验证导入；Python3.11安装版配合最新生产核心联调242项，241通过、1项历史实验跳过。此发布分支源码纯SDK套件242项：214通过、28项依赖外部测试环境而跳过；依赖最新native核心的测试需匹配外部测试程序，不能用历史firmware构建冒充。

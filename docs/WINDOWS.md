# Windows 10 / 11 x64

解压整个便携包到可写目录，双击 **start.cmd**。从源码运行请先安装 [uv](https://docs.astral.sh/uv/)，首次启动会下载 Python 3.12 和依赖。

首次启动会从 env.example 创建 .env 并打开记事本。任选一种方式填好配置，保存后关闭记事本。如果窗口已退出，再次双击 start.cmd。

| 服务 | .env 设置 | 默认按键 |
| --- | --- | --- |
| 豆包流式 | 填写 DOUBAO_APP_KEY 和 DOUBAO_ACCESS_KEY | Ctrl+F |
| OpenAI | 设置 TRANSCRIPTION_SERVICE=openai，填写 OFFICIAL_OPENAI_API_KEY | Ctrl+F |
| 离线 whisper.cpp | 填写 WHISPER_CLI_PATH 和 WHISPER_MODEL_PATH，例如 D:/whisper/whisper-cli.exe 和 D:/whisper/ggml-base.bin。需自行准备程序和模型 | Ctrl+I |

按一次开始，讲话至少一秒，再按一次结束。转写结果会覆盖剪贴板，并通过 Ctrl+V 粘贴到当前焦点。云端服务会上传录音，可能产生费用。录音和文本保存在 audio_archive，日志在 logs。请勿分享这些目录或 .env。只用本地模型时，请留空云端配置并确认系统没有设置云端密钥。

- 使用 Windows 默认录音设备。请在系统隐私设置中允许桌面应用使用麦克风。
- 只注册已配置的快捷键。Ctrl+F 会占用查找功能，可将 TRANSCRIPTIONS_BUTTON 改为其他英文字母。HOTKEY_MODIFIER 支持 ctrl、alt、shift、cmd（Windows 键）。避免和系统快捷键冲突。
- 右键托盘图标查看统计或退出。运行期间保持控制台开启。麦克风卡死并返回退出码 75 时，start.cmd 会重启程序。
- 管理员窗口和部分终端可能禁止模拟粘贴，可手动粘贴。Windows 版暂不包含 macOS 的交互统计图和登录自启脚本。

## English

Extract the entire portable folder to a writable location and run **start.cmd**. Source checkouts also require [uv](https://docs.astral.sh/uv/). Save the generated .env with one of the provider configurations in the table above, then close Notepad. Local mode requires a separate whisper-cli.exe and model. Use absolute paths with forward slashes.

Enable microphone access for desktop apps. Press the shortcut once to record from the default input and again to stop. Cloud modes send audio to the provider and may incur charges. The transcript replaces your clipboard and is pasted into the focused app. Keep the console open. Right-click the tray icon for usage totals or Quit. Keep .env, logs and audio_archive private.

## Development

From the repository root in PowerShell, run `uv sync --locked` and `uv run --locked python -X utf8 -m unittest discover -s test`. Run `.\scripts\build_windows.ps1` for a portable zip under dist. To smoke-test, focus Notepad, toggle a configured shortcut twice, check the inserted text and archive, and quit via the tray.

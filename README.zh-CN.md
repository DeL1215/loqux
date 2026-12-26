<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/hero-dark.svg">
    <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/hero-light.svg" alt="Loqux: the fast way to build voice agents that see, speak, and act." width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/DeL1215/loqux/blob/main/README.md">English</a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/README.zh-TW.md">繁體中文</a> ·
  <b>简体中文</b> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/README.ja.md">日本語</a>
</p>

<p align="center">
  <b>专为机器人和简单的 AI 助手打造。</b><br>
  会写 Python 函数，就能做出语音助手。
</p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-57606a?style=flat-square&labelColor=24292f" alt="Python 3.11+"></a>
  <a href="https://github.com/DeL1215/loqux/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-57606a?style=flat-square&labelColor=24292f" alt="License: Apache 2.0"></a>
  <a href="#项目状态"><img src="https://img.shields.io/badge/status-beta-3563e0?style=flat-square&labelColor=24292f" alt="Status: beta"></a>
</p>

<p align="center">
  <a href="#快速开始"><b>快速开始</b></a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/docs/guide.md"><b>使用指南</b></a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/docs/reference.md"><b>参考手册</b></a> ·
  <a href="https://github.com/DeL1215/loqux/tree/main/examples"><b>示例</b></a>
</p>

让你的机器人开口说话，或者做一个放在桌上的 AI 助手。Loqux 把麦克风、扬声器和摄像头变成一个语音助手，它能聊天、看东西，还能运行你的 Python 代码。每个步骤都是流式处理，回答的第一句话一准备好，它就会开口。模型都在云端运行，所以一台笔记本电脑或小型单板电脑就够用。

## 快速一览

```python
from typing import Literal
from loqux import Peripherals, VoiceAgent

agent = VoiceAgent(
    prompt="You are Pixel, a small robot on wheels.",
    mode="voice_control",            # 让 Claude 执行你的指令
    peripherals=Peripherals(),       # 默认的麦克风、扬声器和摄像头
)

@agent.command
def move(direction: Literal["forward", "back"], meters: float):
    """Drive forward or back. At most 2 meters."""
    print(f"Moving {direction} {meters} m")    # 换成你的电机代码

agent.open(keep_open=True)           # 持续聆听
agent.run()                          # 运行到按下 Ctrl+C
```

对它说 *“go forward one meter”*（前进一米），Pixel 会回答 *“Okay, moving forward one meter”*，并调用 `move(direction="forward", meters=1.0)`。

## 功能

<table>
  <tr>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/camera-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/camera-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>看得到</b><br>你说的每句话都会附上当下的照片，所以它能回答眼前有什么。</td>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/terminal-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/terminal-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>会动手</b><br>加上类型的 Python 函数就是 Claude 能调用的指令，可以在后台运行，也可以等待结果。</td>
  </tr>
  <tr>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/speech-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/speech-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>知道你说完了没</b><br>语音识别服务会根据说话内容判断，不只看停顿。</td>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/microphone-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/microphone-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>何时聆听由你决定</b><br>可以一直聆听，也可以由你的代码启动：按钮、唤醒词，什么都行。</td>
  </tr>
  <tr>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/plug-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/plug-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>会用在线工具</b><br>连接远程 <a href="https://modelcontextprotocol.io/">MCP</a> 服务器，使用搜索、天气和其他服务。</td>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/globe-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/globe-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>说你的语言</b><br>支持语音服务提供的所有语言。</td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/pipeline-dark.svg">
    <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/pipeline-light.svg" alt="A camera and a microphone feed a vision language model; it speaks through text to speech and a speaker, runs actions, and can call online tools." width="100%">
  </picture>
</p>

Claude 是大脑，语音识别和语音合成由 ElevenLabs 提供。[工作原理](https://github.com/DeL1215/loqux/blob/main/docs/how-it-works.md)（英文）说明了每个步骤。

## 为什么选择 Loqux

Loqux 只专心做一件事：让人能当面对话的机器人或简单助手。通用的语音 AI 框架几乎什么语音应用都做得出来，从电话客服到视频通话都可以。Loqux 刻意做得比较少，好让你更快完成：只要几行代码，不必自己组装整条流程。

- **不需要语音 AI 的背景知识。** 你只要写一个 `VoiceAgent`、一段提示词，以及加上 `@agent.command` 的函数。流式处理、判断对方是否说完、重新连接和播放都已经处理好。
- **直接在设备上运行。** 使用所在电脑的麦克风、扬声器和摄像头，不需要媒体服务器、WebRTC 房间或浏览器客户端。
- **不需要 GPU。** 所有模型都在云端运行，单板电脑就够用。
- **为真实环境设计。** 指令可以返回传感器数据和照片；每一轮对话都会附上设备的状态；助手随时可以停下来；网络中断时会通知你，让硬件能安全停止。

如果你需要电话或浏览器客户端、想从多家模型供应商中选择，或要用本地模型，请改用通用框架。Loqux 只支持 Claude 和 ElevenLabs。

## 安装

```bash
pip install loqux
```

你需要 Python 3.11 以上、一个 [Anthropic API 密钥](https://console.anthropic.com/)和一个 [ElevenLabs API 密钥](https://elevenlabs.io/app/settings/api-keys)，两项服务都按用量计费。Linux 还要执行 `sudo apt install libportaudio2`。

Loqux 可在 Windows 和 Linux 上运行，包括 ARM 单板电脑。macOS 尚未测试。

## 快速开始

```bash
loqux setup      # 输入 API 密钥并选择声音，会保存到 .env 并检查
loqux chat       # 用打字聊天（只需要 Anthropic 密钥）
loqux run        # 开口跟它说话
```

<p align="center">
  <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/terminal.png" alt="The terminal after loqux run: the Loqux portrait in colored text, then an example conversation. You: What am I holding? Assistant: A blue coffee mug, and it looks empty. Time for a refill?" width="720">
</p>

运行 `loqux run` 后，直接开口说话就好。它会用语音回答，并把双方的对话显示在屏幕上。它说话时按 Enter 可以停止回答；其他时候按 Enter 可以暂停或恢复聆听。按 Ctrl+C 退出。用 `loqux devices` 列出设备，用 `loqux run --microphone USB --camera 1` 选择设备，或用 `--camera none` 不开摄像头。

> [!NOTE]
> Loqux 说话时不会聆听，所以不会把自己的声音当成你的。你没办法用说话打断它，请按 Enter，或在自己的程序中调用 `agent.interrupt()`。

## 使用方法

### 聆听

```python
from loqux import Peripherals, VoiceAgent

agent = VoiceAgent(prompt="You are a friendly assistant. Keep your answers short.",
                   peripherals=Peripherals())
agent.open(keep_open=True)
agent.run()
```

调用 `open()` 之后，Loqux 才会开始聆听。加上 `keep_open=True` 会一直聆听，直到你调用 `close()`；不加的话，听完一句话或一个问题就停止，适合“按下才说话”的按钮。按钮、唤醒词和打断的做法请看[聆听与停止](https://github.com/DeL1215/loqux/blob/main/docs/guide.md#listening-and-stopping)（英文）。

`Peripherals` 是它用来听、说、看的设备。可以用名称或编号选择，例如 `Peripherals(microphone="USB", camera=1)`；`Peripherals.list()` 会列出可用的设备。

默认由 Claude Haiku 5.5 回答，因为它速度快。要换模型，请传入 `llm=AnthropicLLM(model="claude-sonnet-5-5")`。

### 动作

Claude 从类型提示和 docstring 了解每个指令的用途，所以请在那里写清楚单位和限制。只有设置 `mode="voice_control"` 时才会提供指令；默认的 `mode="voice_only"` 只能对话，所以你不必删掉指令，就能关闭控制功能。指令也可以返回信息给 Claude 使用，例如传感器数据或照片。请看[指令](https://github.com/DeL1215/loqux/blob/main/docs/guide.md#commands)（英文）。

### 视觉

只要有摄像头，视觉就会开启。你每说完一句话，它就会附上那一刻拍下的照片，所以你可以问 *“我手上拿的是什么？”*，或叫机器人 *“把杯子拿起来”*，让它先看到杯子在哪里。对话中只保留最近两张照片，所以聊得再久也不会变慢或变贵。没有摄像头时，Loqux 会提醒一次，然后在没有视觉的情况下继续运行。传入 `Peripherals(camera=None)` 就不会打开摄像头，也不会发送照片。

要让旁边的人知道摄像头正在使用，可以在每次拍照时做出反应：

```python
@agent.on_picture
def camera_in_use(picture):
    led.blink()
```

> [!IMPORTANT]
> 照片会和你说的话一起发送给 Anthropic。请让设备周围的人知道摄像头正在使用。

### 其他语言

在提示词里告诉 Claude 要用哪种语言，并设置语音服务的语言：

```python
from loqux import ElevenLabsASR, ElevenLabsTTS, Peripherals, VoiceAgent

agent = VoiceAgent(
    prompt="You are a friendly assistant. Reply in Simplified Chinese.",
    asr=ElevenLabsASR(language="zh", opencc=None),   # 保留简体
    tts=ElevenLabsTTS(language="zh"),
    peripherals=Peripherals(),
)
```

`ElevenLabsASR` 是语音识别服务，`ElevenLabsTTS` 是语音合成服务。设置 `language="zh"` 时，Loqux 默认会用 [OpenCC](https://github.com/BYVoid/OpenCC) 把识别结果转成台湾用的繁体中文；加上 `opencc=None` 就会保留简体。

## 隐私

Loqux 没有自己的服务器，但会把数据发送给它使用的服务：

| 数据 | 发送给谁 | 什么时候 |
|---|---|---|
| 麦克风的声音 | ElevenLabs，用于语音识别 | 只在聆听时，而且有人开始说话之后。检测有没有人说话是在你的设备上进行 |
| 说话的内容，以及到目前为止的对话 | Anthropic，让 Claude 回答 | 每一轮对话 |
| 摄像头的照片 | Anthropic | 视觉开启时的每一轮对话 |
| 回答的文字 | ElevenLabs，用于语音合成 | 每次回答 |
| Claude 对在线工具提出的请求 | 你连接的 MCP 服务器 | Claude 使用其中一个工具时 |

你自己处理的声音和照片（例如用来检测唤醒词）会留在设备上，除非你的程序把它们发送出去。请让设备周围的人知道它会听也会看。各服务如何处理数据，请看 [Anthropic](https://www.anthropic.com/legal/privacy) 和 [ElevenLabs](https://elevenlabs.io/privacy-policy) 的隐私政策。不想发送照片，请使用 `Peripherals(camera=None)`，或运行 `loqux run --camera none`。

## 故障排除

<details>
<summary><b>它听不到我说话，或从错的扬声器播放</b></summary>

用 `loqux devices` 列出设备，再用编号或名称的一部分选择：`loqux run --microphone USB`，或在 Python 中使用 `Peripherals(microphone="USB")`。

</details>

<details>
<summary><b>Linux 上出现 PortAudio 错误</b></summary>

运行 `sudo apt install libportaudio2`。如果提示无法连接到音频服务，请用 `pulseaudio --start` 启动；使用 PipeWire 的系统则运行 `systemctl --user start pipewire pipewire-pulse`。

</details>

<details>
<summary><b>出现 <code>No camera</code> 警告</b></summary>

Loqux 找不到摄像头，会在没有视觉的情况下运行。请接上摄像头，或用 `--camera` 或 `Peripherals(camera=...)` 选择；想隐藏警告，请使用 `--camera none` 或 `Peripherals(camera=None)`。

</details>

<details>
<summary><b>中文识别结果变成了繁体字</b></summary>

关闭转换：`ElevenLabsASR(language="zh", opencc=None)`。

</details>

<details>
<summary><b>密钥无法使用</b></summary>

运行 `loqux setup --check`，看看是哪个密钥有问题，以及原因。

</details>

其他问题请[提交 issue](https://github.com/DeL1215/loqux/issues)。

## 文档

以下文档为英文。

- [使用指南](https://github.com/DeL1215/loqux/blob/main/docs/guide.md)：聆听与停止、指令、视觉、设备、文字输入、在线工具（MCP）、配置文件、错误处理
- [参考手册](https://github.com/DeL1215/loqux/blob/main/docs/reference.md)：所有选项、装饰器和方法
- [工作原理](https://github.com/DeL1215/loqux/blob/main/docs/how-it-works.md)：如何判断对方说完、延迟、连接，以及自己编写 provider
- [示例](https://github.com/DeL1215/loqux/tree/main/examples)

## 项目状态

Loqux 目前是 beta 版。在 1.0 版之前，API 可能会改变。

## 许可证

Loqux 采用 [Apache License 2.0](https://github.com/DeL1215/loqux/blob/main/LICENSE) 许可证。

Copyright 2026 Ting-I Lu

标志中的人像使用生成式 AI 协助制作。

本文档译自[英文版](https://github.com/DeL1215/loqux/blob/main/README.md)，如有出入，以英文版为准。

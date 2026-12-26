<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/hero-dark.svg">
    <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/hero-light.svg" alt="Loqux: the fast way to build voice agents that see, speak, and act." width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/DeL1215/loqux/blob/main/README.md">English</a> ·
  <b>繁體中文</b> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/README.zh-CN.md">简体中文</a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/README.ja.md">日本語</a>
</p>

<p align="center">
  <b>專為機器人和簡單的 AI 助手打造。</b><br>
  會寫 Python 函式，就能做出語音助理。
</p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-57606a?style=flat-square&labelColor=24292f" alt="Python 3.11+"></a>
  <a href="https://github.com/DeL1215/loqux/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-57606a?style=flat-square&labelColor=24292f" alt="License: Apache 2.0"></a>
  <a href="#專案狀態"><img src="https://img.shields.io/badge/status-beta-3563e0?style=flat-square&labelColor=24292f" alt="Status: beta"></a>
</p>

<p align="center">
  <a href="#快速開始"><b>快速開始</b></a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/docs/guide.md"><b>使用指南</b></a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/docs/reference.md"><b>參考手冊</b></a> ·
  <a href="https://github.com/DeL1215/loqux/tree/main/examples"><b>範例</b></a>
</p>

讓你的機器人開口說話，或做一個放在桌上的 AI 助手。Loqux 把麥克風、喇叭和鏡頭變成一個語音助理，它能聊天、看東西，還能執行你的 Python 程式。每個步驟都是串流處理，回答的第一句話一準備好，它就會開口。模型都在雲端執行，所以一台筆電或小型單板電腦就夠用。

## 快速一覽

```python
from typing import Literal
from loqux import Peripherals, VoiceAgent

agent = VoiceAgent(
    prompt="You are Pixel, a small robot on wheels.",
    mode="voice_control",            # 讓 Claude 執行你的指令
    peripherals=Peripherals(),       # 預設的麥克風、喇叭和鏡頭
)

@agent.command
def move(direction: Literal["forward", "back"], meters: float):
    """Drive forward or back. At most 2 meters."""
    print(f"Moving {direction} {meters} m")    # 換成你的馬達程式

agent.open(keep_open=True)           # 持續聆聽
agent.run()                          # 執行到按下 Ctrl+C
```

對它說 *「go forward one meter」*（前進一公尺），Pixel 會回答 *「Okay, moving forward one meter」*，並呼叫 `move(direction="forward", meters=1.0)`。

## 功能

<table>
  <tr>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/camera-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/camera-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>看得到</b><br>你說的每句話都會附上當下的照片，所以它能回答眼前有什麼。</td>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/terminal-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/terminal-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>會動手</b><br>加上型別的 Python 函式就是 Claude 能呼叫的指令，可以在背景執行，也可以等待結果。</td>
  </tr>
  <tr>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/speech-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/speech-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>知道你說完了沒</b><br>語音辨識服務會依照說話內容判斷，不只看停頓。</td>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/microphone-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/microphone-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>何時聆聽由你決定</b><br>可以一直聆聽，也可以由你的程式啟動：按鈕、喚醒詞，什麼都行。</td>
  </tr>
  <tr>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/plug-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/plug-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>會用線上工具</b><br>連接遠端 <a href="https://modelcontextprotocol.io/">MCP</a> 伺服器，使用搜尋、天氣和其他服務。</td>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/globe-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/globe-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>說你的語言</b><br>支援語音服務提供的所有語言。</td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/pipeline-dark.svg">
    <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/pipeline-light.svg" alt="A camera and a microphone feed a vision language model; it speaks through text to speech and a speaker, runs actions, and can call online tools." width="100%">
  </picture>
</p>

Claude 是大腦，語音辨識和語音合成由 ElevenLabs 提供。[運作原理](https://github.com/DeL1215/loqux/blob/main/docs/how-it-works.md)（英文）說明了每個步驟。

## 為什麼選擇 Loqux

Loqux 只專心做一件事：讓人能當面對話的機器人或簡單助手。通用的語音 AI 框架幾乎什麼語音應用都做得出來，從電話客服到視訊通話都可以。Loqux 刻意做得比較少，好讓你更快完成：只要幾行程式，不必自己組裝整條流程。

- **不需要語音 AI 的背景知識。** 你只要寫一個 `VoiceAgent`、一段提示詞，以及加上 `@agent.command` 的函式。串流、判斷對方是否說完、重新連線和播放都已經處理好。
- **直接在裝置上執行。** 使用所在電腦的麥克風、喇叭和鏡頭，不需要媒體伺服器、WebRTC 房間或瀏覽器用戶端。
- **不需要 GPU。** 所有模型都在雲端執行，單板電腦就夠用。
- **為真實環境設計。** 指令可以回傳感測數據和照片；每一輪對話都會附上裝置的狀態；助理隨時可以停下來；網路中斷時會通知你，讓硬體能安全停止。

如果你需要電話或瀏覽器用戶端、想從多家模型供應商中選擇，或要用本地模型，請改用通用框架。Loqux 只支援 Claude 和 ElevenLabs。

## 安裝

```bash
pip install loqux
```

你需要 Python 3.11 以上、一組 [Anthropic API 金鑰](https://console.anthropic.com/)和一組 [ElevenLabs API 金鑰](https://elevenlabs.io/app/settings/api-keys)，兩項服務都依用量計費。Linux 還要執行 `sudo apt install libportaudio2`。

Loqux 可在 Windows 和 Linux 上執行，包括 ARM 單板電腦。macOS 尚未測試。

## 快速開始

```bash
loqux setup      # 輸入 API 金鑰並選擇聲音，會存到 .env 並檢查
loqux chat       # 用打字聊天（只需要 Anthropic 金鑰）
loqux run        # 開口跟它說話
```

<p align="center">
  <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/terminal.png" alt="The terminal after loqux run: the Loqux portrait in colored text, then an example conversation. You: What am I holding? Assistant: A blue coffee mug, and it looks empty. Time for a refill?" width="720">
</p>

執行 `loqux run` 後，直接開口說話就好。它會用語音回答，並把雙方的對話顯示在畫面上。它說話時按 Enter 可以停止回答；其他時候按 Enter 可以暫停或恢復聆聽。按 Ctrl+C 結束。用 `loqux devices` 列出裝置，用 `loqux run --microphone USB --camera 1` 選擇裝置，或用 `--camera none` 不開鏡頭。

> [!NOTE]
> Loqux 說話時不會聆聽，所以不會把自己的聲音當成你的。你沒辦法用說話打斷它，請按 Enter，或在自己的程式中呼叫 `agent.interrupt()`。

## 使用方式

### 聆聽

```python
from loqux import Peripherals, VoiceAgent

agent = VoiceAgent(prompt="You are a friendly assistant. Keep your answers short.",
                   peripherals=Peripherals())
agent.open(keep_open=True)
agent.run()
```

呼叫 `open()` 之後，Loqux 才會開始聆聽。加上 `keep_open=True` 會一直聆聽，直到你呼叫 `close()`；不加的話，聽完一句話或一個問題就停止，適合「按下才說話」的按鈕。按鈕、喚醒詞和打斷的做法請看[聆聽與停止](https://github.com/DeL1215/loqux/blob/main/docs/guide.md#listening-and-stopping)（英文）。

`Peripherals` 是它用來聽、說、看的裝置。可以用名稱或編號選擇，例如 `Peripherals(microphone="USB", camera=1)`；`Peripherals.list()` 會列出可用的裝置。

預設由 Claude Haiku 5.5 回答，因為它速度快。要換模型，請傳入 `llm=AnthropicLLM(model="claude-sonnet-5-5")`。

### 動作

Claude 從型別提示和 docstring 了解每個指令的用途，所以請在那裡寫清楚單位和限制。只有設定 `mode="voice_control"` 時才會提供指令；預設的 `mode="voice_only"` 只能對話，所以你不必刪掉指令，就能關閉控制功能。指令也可以回傳資訊給 Claude 使用，例如感測數據或照片。請看[指令](https://github.com/DeL1215/loqux/blob/main/docs/guide.md#commands)（英文）。

### 視覺

只要有鏡頭，視覺就會開啟。你每說完一句話，它就會附上那一刻拍下的照片，所以你可以問 *「我手上拿的是什麼？」*，或叫機器人 *「把杯子拿起來」*，讓它先看到杯子在哪裡。對話中只保留最近兩張照片，所以聊得再久也不會變慢或變貴。沒有鏡頭時，Loqux 會提醒一次，然後在沒有視覺的情況下繼續執行。傳入 `Peripherals(camera=None)` 就不會開啟鏡頭，也不會傳送照片。

要讓旁邊的人知道鏡頭正在使用，可以在每次拍照時做出反應：

```python
@agent.on_picture
def camera_in_use(picture):
    led.blink()
```

> [!IMPORTANT]
> 照片會和你說的話一起傳送給 Anthropic。請讓裝置周圍的人知道鏡頭正在使用。

### 其他語言

在提示詞裡告訴 Claude 要用哪種語言，並設定語音服務的語言：

```python
from loqux import ElevenLabsASR, ElevenLabsTTS, Peripherals, VoiceAgent

agent = VoiceAgent(
    prompt="You are a friendly assistant. Reply in Traditional Chinese.",
    asr=ElevenLabsASR(language="zh"),
    tts=ElevenLabsTTS(language="zh"),
    peripherals=Peripherals(),
)
```

`ElevenLabsASR` 是語音辨識服務，`ElevenLabsTTS` 是語音合成服務。ElevenLabs 的中文辨識結果是簡體字；設定 `language="zh"` 後，Loqux 會轉成台灣用的繁體中文。轉換使用 [OpenCC](https://github.com/BYVoid/OpenCC)；想保留簡體，請傳入 `ElevenLabsASR(language="zh", opencc=None)`。

## 隱私

Loqux 沒有自己的伺服器，但會把資料傳送給它使用的服務：

| 資料 | 傳送給誰 | 什麼時候 |
|---|---|---|
| 麥克風的聲音 | ElevenLabs，用於語音辨識 | 只在聆聽時，而且有人開始說話之後。偵測有沒有人說話是在你的裝置上進行 |
| 說話的內容，以及到目前為止的對話 | Anthropic，讓 Claude 回答 | 每一輪對話 |
| 鏡頭的照片 | Anthropic | 視覺開啟時的每一輪對話 |
| 回答的文字 | ElevenLabs，用於語音合成 | 每次回答 |
| Claude 對線上工具提出的請求 | 你連接的 MCP 伺服器 | Claude 使用其中一個工具時 |

你自己處理的聲音和照片（例如用來偵測喚醒詞）會留在裝置上，除非你的程式把它們傳送出去。請讓裝置周圍的人知道它會聽也會看。各服務如何處理資料，請看 [Anthropic](https://www.anthropic.com/legal/privacy) 和 [ElevenLabs](https://elevenlabs.io/privacy-policy) 的隱私權政策。不想傳送照片，請使用 `Peripherals(camera=None)`，或執行 `loqux run --camera none`。

## 疑難排解

<details>
<summary><b>它聽不到我說話，或從錯的喇叭播放</b></summary>

用 `loqux devices` 列出裝置，再用編號或名稱的一部分選擇：`loqux run --microphone USB`，或在 Python 中使用 `Peripherals(microphone="USB")`。

</details>

<details>
<summary><b>Linux 上出現 PortAudio 錯誤</b></summary>

執行 `sudo apt install libportaudio2`。如果訊息說無法連線到音訊服務，請用 `pulseaudio --start` 啟動；使用 PipeWire 的系統則執行 `systemctl --user start pipewire pipewire-pulse`。

</details>

<details>
<summary><b>出現 <code>No camera</code> 警告</b></summary>

Loqux 找不到鏡頭，會在沒有視覺的情況下執行。請接上鏡頭，或用 `--camera` 或 `Peripherals(camera=...)` 選擇；想隱藏警告，請使用 `--camera none` 或 `Peripherals(camera=None)`。

</details>

<details>
<summary><b>中文辨識結果是簡體字</b></summary>

設定語言：`ElevenLabsASR(language="zh")`。

</details>

<details>
<summary><b>金鑰無法使用</b></summary>

執行 `loqux setup --check`，看看是哪一組金鑰有問題，以及原因。

</details>

其他問題請[開 issue](https://github.com/DeL1215/loqux/issues)。

## 文件

以下文件為英文。

- [使用指南](https://github.com/DeL1215/loqux/blob/main/docs/guide.md)：聆聽與停止、指令、視覺、裝置、文字輸入、線上工具（MCP）、設定檔、錯誤處理
- [參考手冊](https://github.com/DeL1215/loqux/blob/main/docs/reference.md)：所有選項、裝飾器和方法
- [運作原理](https://github.com/DeL1215/loqux/blob/main/docs/how-it-works.md)：如何判斷對方說完、延遲、連線，以及自己撰寫 provider
- [範例](https://github.com/DeL1215/loqux/tree/main/examples)

## 專案狀態

Loqux 目前是 beta 版。在 1.0 版之前，API 可能會改變。

## 授權

Loqux 採用 [Apache License 2.0](https://github.com/DeL1215/loqux/blob/main/LICENSE) 授權。

Copyright 2026 Ting-I Lu

標誌中的人像使用生成式 AI 協助製作。

本文件譯自[英文版](https://github.com/DeL1215/loqux/blob/main/README.md)，如有出入，以英文版為準。

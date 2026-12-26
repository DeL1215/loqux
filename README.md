<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/hero-dark.svg">
    <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/hero-light.svg" alt="Loqux: the fast way to build voice agents that see, speak, and act." width="100%">
  </picture>
</p>

<p align="center">
  <b>English</b> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/README.zh-TW.md">繁體中文</a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/README.zh-CN.md">简体中文</a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/README.ja.md">日本語</a>
</p>

<p align="center">
  <b>Made for robots and simple AI assistants.</b><br>
  If you can write a Python function, you can build a voice agent.
</p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-57606a?style=flat-square&labelColor=24292f" alt="Python 3.11+"></a>
  <a href="https://github.com/DeL1215/loqux/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-57606a?style=flat-square&labelColor=24292f" alt="License: Apache 2.0"></a>
  <a href="#project-status"><img src="https://img.shields.io/badge/status-beta-3563e0?style=flat-square&labelColor=24292f" alt="Status: beta"></a>
</p>

<p align="center">
  <a href="#quick-start"><b>Quick Start</b></a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/docs/guide.md"><b>Guide</b></a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/docs/reference.md"><b>Reference</b></a> ·
  <a href="https://github.com/DeL1215/loqux/tree/main/examples"><b>Examples</b></a>
</p>

Give your robot a voice, or build an AI assistant for your desk. Loqux turns a microphone, a speaker, and a camera into a voice agent that can talk, see, and run your Python code. Every step streams, so it starts speaking as soon as the first sentence of its answer is ready. The models run in the cloud, so a laptop or a small single-board computer is enough.

## At a Glance

```python
from typing import Literal
from loqux import Peripherals, VoiceAgent

agent = VoiceAgent(
    prompt="You are Pixel, a small robot on wheels.",
    mode="voice_control",            # let Claude run your commands
    peripherals=Peripherals(),       # the default microphone, speaker, and camera
)

@agent.command
def move(direction: Literal["forward", "back"], meters: float):
    """Drive forward or back. At most 2 meters."""
    print(f"Moving {direction} {meters} m")    # replace with your motor code

agent.open(keep_open=True)           # listen continuously
agent.run()                          # run until Ctrl+C
```

Say *"go forward one meter"*. Pixel answers out loud, *"Okay, moving forward one meter"*, and calls `move(direction="forward", meters=1.0)`.

## Features

<table>
  <tr>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/camera-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/camera-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>It sees</b><br>Each thing you say is sent with a picture of the moment, so it can answer questions about what is in front of it.</td>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/terminal-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/terminal-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>It acts</b><br>Typed Python functions become commands Claude can call, in the background or waiting for a result.</td>
  </tr>
  <tr>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/speech-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/speech-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>It knows when you have finished</b><br>The speech recognition service decides from what was said, not only from a pause.</td>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/microphone-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/microphone-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>It listens on your terms</b><br>All the time, or started from your own code: a button, a wake word, anything.</td>
  </tr>
  <tr>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/plug-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/plug-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>It uses online tools</b><br>Connect remote <a href="https://modelcontextprotocol.io/">MCP</a> servers for search, weather, and other services.</td>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/globe-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/globe-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>It speaks your language</b><br>Any language the speech services support.</td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/pipeline-dark.svg">
    <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/pipeline-light.svg" alt="A camera and a microphone feed a vision language model; it speaks through text to speech and a speaker, runs actions, and can call online tools." width="100%">
  </picture>
</p>

Claude is the brain; speech recognition and synthesis come from ElevenLabs. [How It Works](https://github.com/DeL1215/loqux/blob/main/docs/how-it-works.md) explains each step.

## Why Loqux

Loqux is made for one job: a robot or a simple assistant that someone talks to in person. General voice AI frameworks can build almost any voice application, from phone support lines to video calls. Loqux does less, on purpose, so you get there fast: a few lines instead of a pipeline you assemble yourself.

- **No voice AI background needed.** You write a `VoiceAgent`, a prompt, and functions marked with `@agent.command`. Streaming, turn detection, reconnecting, and playback are handled for you.
- **Runs on the device.** It uses the microphone, speaker, and camera of the computer it runs on. No media server, WebRTC room, or browser client.
- **No GPU.** All models run in the cloud, so a single-board computer is enough.
- **Made for the real world.** Commands can return readings and pictures, the device's state is sent every turn, the agent can be stopped at any moment, and you are told when the network drops so hardware can stop safely.

Choose a general framework instead if you need phone or browser clients, many model providers to choose from, or local models. Loqux works with Claude and ElevenLabs only.

## Installation

```bash
pip install loqux
```

You need Python 3.11 or newer, an [Anthropic API key](https://console.anthropic.com/), and an [ElevenLabs API key](https://elevenlabs.io/app/settings/api-keys); both services charge by usage. On Linux, also run `sudo apt install libportaudio2`.

Loqux runs on Windows and Linux, including ARM single-board computers. macOS has not been tested yet.

## Quick Start

```bash
loqux setup      # enter your API keys and pick a voice; saved to .env and checked
loqux chat       # chat by typing (needs only the Anthropic key)
loqux run        # talk to it
```

<p align="center">
  <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/terminal.png" alt="The terminal after loqux run: the Loqux portrait in colored text, then an example conversation. You: What am I holding? Assistant: A blue coffee mug, and it looks empty. Time for a refill?" width="720">
</p>

With `loqux run`, just start speaking. It replies out loud and prints both sides of the conversation. Press Enter while it is speaking to stop the answer, or at any other time to pause and resume listening. Press Ctrl+C to quit. Use `loqux devices` to list your devices and `loqux run --microphone USB --camera 1` to choose them, or `--camera none` to leave the camera off.

> [!NOTE]
> Loqux doesn't listen while it is speaking, so it never mistakes its own voice for yours. You can't interrupt it by talking; press Enter instead, or call `agent.interrupt()` in your own program.

## Usage

### Listening

```python
from loqux import Peripherals, VoiceAgent

agent = VoiceAgent(prompt="You are a friendly assistant. Keep your answers short.",
                   peripherals=Peripherals())
agent.open(keep_open=True)
agent.run()
```

Loqux only listens after you call `open()`. With `keep_open=True` it keeps listening until you call `close()`; without it, it stops after one sentence or question, which suits a push-to-talk button. See [Listening and stopping](https://github.com/DeL1215/loqux/blob/main/docs/guide.md#listening-and-stopping) for buttons, wake words, and interrupting.

`Peripherals` are the devices it hears, speaks, and sees through. Choose them by name or number, such as `Peripherals(microphone="USB", camera=1)`; `Peripherals.list()` shows what is available.

Claude Haiku 5.5 answers by default because it is fast. Pass `llm=AnthropicLLM(model="claude-sonnet-5-5")` to use another model.

### Actions

Claude learns what each command does from its type hints and docstring, so describe units and limits there. Commands are offered only when `mode="voice_control"`; the default, `mode="voice_only"`, is conversation only, so you can switch control off without removing your commands. A command can also return information for Claude to use, such as a sensor reading or a picture. See [Commands](https://github.com/DeL1215/loqux/blob/main/docs/guide.md#commands).

### Vision

Vision is on whenever there is a camera. When a camera is connected, each thing you say is sent with a picture taken the moment you finish speaking, so you can ask *"what am I holding?"*, or ask a robot to *"pick up the cup"* and let it see where the cup is first. Only the two most recent pictures stay in the conversation, so long conversations do not grow slow or expensive. Without a camera, Loqux says so once and carries on without vision. Pass `Peripherals(camera=None)` to open no camera and send no pictures.

To show people nearby that the camera is in use, react to each picture:

```python
@agent.on_picture
def camera_in_use(picture):
    led.blink()
```

> [!IMPORTANT]
> Pictures are sent to Anthropic with what you say. Let the people around the device know that the camera is in use.

### Other Languages

Tell Claude which language to use in your prompt, and set the language of the speech services:

```python
from loqux import ElevenLabsASR, ElevenLabsTTS, Peripherals, VoiceAgent

agent = VoiceAgent(
    prompt="You are a friendly assistant. Reply in Traditional Chinese.",
    asr=ElevenLabsASR(language="zh"),
    tts=ElevenLabsTTS(language="zh"),
    peripherals=Peripherals(),
)
```

`ElevenLabsASR` is the speech recognition service and `ElevenLabsTTS` the speech synthesis service. ElevenLabs writes Chinese in Simplified characters; with `language="zh"`, Loqux converts them to Traditional Chinese as used in Taiwan. The conversion uses [OpenCC](https://github.com/BYVoid/OpenCC); pass `ElevenLabsASR(language="zh", opencc=None)` to keep Simplified.

## Privacy

Loqux has no server of its own, but it sends data to the services it uses:

| Data | Sent to | When |
|---|---|---|
| Microphone audio | ElevenLabs, for speech recognition | Only while listening, once someone starts speaking. Detecting speech happens on your device |
| What was said, and the conversation so far | Anthropic, for Claude's answer | Every turn |
| Camera pictures | Anthropic | Every turn, while vision is on |
| The answer's text | ElevenLabs, for speech synthesis | Every answer |
| What Claude asks an online tool | The MCP servers you connected | When Claude uses one of them |

Audio and pictures you handle yourself, such as for a wake word, stay on your device unless your code sends them. Let the people around your device know that it listens and sees. See the [Anthropic](https://www.anthropic.com/legal/privacy) and [ElevenLabs](https://elevenlabs.io/privacy-policy) privacy policies for how each service handles data. To send no pictures, use `Peripherals(camera=None)` or run `loqux run --camera none`.

## Troubleshooting

<details>
<summary><b>It can't hear me, or plays on the wrong speaker</b></summary>

List your devices with `loqux devices`, then choose them by number or part of their name: `loqux run --microphone USB`, or `Peripherals(microphone="USB")` in Python.

</details>

<details>
<summary><b>A PortAudio error on Linux</b></summary>

Run `sudo apt install libportaudio2`. If the message says the audio service cannot be reached, start it with `pulseaudio --start`, or `systemctl --user start pipewire pipewire-pulse` on systems that use PipeWire.

</details>

<details>
<summary><b>A <code>No camera</code> warning</b></summary>

Loqux found no camera and works without vision. Connect one, choose it with `--camera` or `Peripherals(camera=...)`, or pass `--camera none` / `Peripherals(camera=None)` to hide the warning.

</details>

<details>
<summary><b>Chinese is transcribed in Simplified characters</b></summary>

Set the language: `ElevenLabsASR(language="zh")`.

</details>

<details>
<summary><b>A key doesn't work</b></summary>

Run `loqux setup --check` to see which one and why.

</details>

For anything else, please [open an issue](https://github.com/DeL1215/loqux/issues).

## Documentation

- [Guide](https://github.com/DeL1215/loqux/blob/main/docs/guide.md): listening and stopping, commands, vision, devices, text input, online tools (MCP), config files, errors
- [Reference](https://github.com/DeL1215/loqux/blob/main/docs/reference.md): every option, decorator, and method
- [How It Works](https://github.com/DeL1215/loqux/blob/main/docs/how-it-works.md): turn detection, latency, connections, and writing your own provider
- [Examples](https://github.com/DeL1215/loqux/tree/main/examples)

## Project Status

Loqux is in beta. The API may change before version 1.0.

## License

Loqux is licensed under the [Apache License 2.0](https://github.com/DeL1215/loqux/blob/main/LICENSE).

Copyright 2026 Ting-I Lu

The portrait in the logo was made with the help of generative AI.

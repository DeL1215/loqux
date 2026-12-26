# Guide

- [Starting and Stopping the Agent](#starting-and-stopping-the-agent)
- [Listening and Stopping](#listening-and-stopping)
- [Commands](#commands)
- [Vision](#vision)
- [Devices](#devices)
- [Text Input](#text-input)
- [Online Tools (MCP)](#online-tools-mcp)
- [Config Files](#config-files)
- [Errors and Lost Connections](#errors-and-lost-connections)

## Starting and Stopping the Agent

`run()` starts the agent. Before it does anything else, it:

1. checks your settings, such as API keys,
2. connects to Claude and the speech services, so the first reply doesn't wait for a connection,
3. opens the microphone, speaker, and camera, if you gave it `peripherals`.

Problems with keys or devices are therefore reported as soon as the program starts. `run()` keeps running until `stop()` is called or you press Ctrl+C.

| Form | Use |
|---|---|
| `agent.run()` | Start and block until stopped |
| `await agent.run_async()` | The same, for code that already uses `asyncio` |
| `async with agent:` | Start, and stop automatically when the block ends. Useful in tests, or when your program does other work after starting |
| `agent.stop()` | Stop the agent. Safe to call from any thread |

## Listening and Stopping

A running agent does not listen until you tell it to. This lets you choose exactly when it should hear the user: only while a button is held, after a wake word, or all the time.

| Method | What it does |
|---|---|
| `agent.open()` | Listen for one utterance, then stop listening |
| `agent.open(keep_open=True)` | Keep listening, turn after turn, until `close()` |
| `agent.close()` | Stop listening. If the user is in the middle of a sentence, what they said so far is answered |
| `agent.close(discard=True)` | Stop listening and ignore anything the user said so far |
| `agent.interrupt()` | Stop the current answer immediately |
| `agent.is_open` | Whether the agent is listening |
| `agent.speaking` | Whether the agent is answering |

A few things to know:

- **It never listens while it is speaking.** Otherwise it could hear its own voice through the speaker and answer itself. If listening is on, it resumes as soon as the answer finishes. To cut an answer short, call `interrupt()`.
- **The first word is not lost.** Loqux keeps the last 300 ms of audio, so if your trigger calls `open()` slightly after the user starts talking, the beginning is still heard.
- **Silence costs nothing.** Audio is only sent to speech recognition once someone starts speaking.
- **These methods are thread-safe.** You can call them from a button library's callback.

### Push to Talk

Press once to start listening, press again to stop:

```python
from gpiozero import Button

def toggle():
    if agent.is_open:
        agent.close()
    else:
        agent.open(keep_open=True)

Button(17).when_pressed = toggle
agent.run()
```

### Your Own Voice Detection or Wake Word

`peripherals.frames()` gives you your own copy of the microphone audio, so you can run any detector next to the agent:

```python
import asyncio
import webrtcvad
from loqux import Peripherals, VoiceAgent

devices = Peripherals()
agent = VoiceAgent(prompt="...", peripherals=devices)

async def listen_when_someone_speaks():
    vad, count = webrtcvad.Vad(2), 0
    async for frame in devices.frames():          # 20 ms of 16 kHz, 16-bit mono audio
        if agent.is_open or agent.speaking:
            count = 0
            continue
        count = count + 1 if vad.is_speech(frame, 16000) else 0
        if count >= 5:                          # 100 ms of speech
            agent.open()

async def main():
    await asyncio.gather(agent.run_async(), listen_when_someone_speaks())

asyncio.run(main())
```

### Emergency Stop

Loqux can stop talking and stop listening, but it cannot stop your motors. Wire a physical button to your own stop code first:

```python
def emergency_stop():
    robot.stop()                  # your code: stop the motors directly
    agent.interrupt()             # stop talking
    agent.close(discard=True)     # stop listening

stop_button.when_pressed = emergency_stop
```

Commands that were already running in the background are not cancelled by `interrupt()`; stop them in your own code.

When an answer is interrupted, Claude's conversation history keeps only the sentences the user actually heard, marked as interrupted, so Claude knows what it did not get to say.

## Commands

Commands are Python functions that Claude can run. They are available when `mode="voice_control"`.

```python
from typing import Literal

@agent.command
def move(direction: Literal["forward", "back"], meters: float):
    """Drive forward or back. At most 2 meters."""
    motors.drive(direction, meters)
```

Claude decides when to run a command from its name, its docstring, and the type hints of its parameters, so describe what it does, its units, and its limits there. Arguments are checked against the type hints before your function is called; if they don't match, Claude is told what was wrong and can try again.

### Waiting for a Result

By default Claude does not wait for a command to finish. It is told `ok` as soon as the command starts, and keeps talking. This suits actions such as driving, which take a while.

To give Claude information, such as a sensor reading, use `blocking=True`. Claude then waits for your function and sees what it returns:

| Your function returns | Claude sees |
|---|---|
| Nothing (`None`) | `ok` |
| Text | The text, such as `"The door is locked"` |
| A number, `bool`, list, or dict | The value as JSON, such as `42.0` or `{"temperature": 25}` |
| An `Image` | The picture |
| A list of text and `Image`s | All of them in order, such as a caption followed by a picture |
| Raises an exception | `Command failed:` and the error message |

```python
from loqux import Image

@agent.command(blocking=True)
def distance_ahead() -> float:
    """Distance to the nearest obstacle in front, in centimeters."""
    return sensor.read_cm()

@agent.command(blocking=True)
def arm_camera() -> Image:
    """Take a close-up picture with the camera on the robot arm."""
    return Image(arm.jpeg())
```

A plain `def` command runs in a worker thread, so a slow one (such as `time.sleep` while a motor turns) does not stop the agent from listening or speaking. An `async def` command runs on the event loop.

`Image(data)` takes JPEG bytes; for PNG, GIF, or WebP, pass the type too: `Image(data, "image/png")`. `Image.from_file("photo.png")` loads a file.

### Seeing Every Command

`@agent.on_command` is called for every command Claude runs, with its name and arguments. Use it to log commands, or to send them all to one place, such as a microcontroller:

```python
@agent.on_command
def forward(cmd):          # cmd.name, cmd.args, and cmd.raw (as JSON)
    serial_port.write(cmd.raw.encode() + b"\n")
```

## Vision

Vision is on whenever there is a camera. When a camera is connected, each thing the user says is sent together with a picture taken the moment they finish speaking, so Claude always knows what is in front of it. Text sent with `respond()` comes with a picture too.

- **Only recent pictures are kept.** The conversation keeps the two most recent pictures; older ones are replaced by a short note. Claude still remembers what was said, and requests do not grow slow or expensive.
- **No camera, no problem.** If no camera was chosen and none is found, Loqux logs this once and works without vision. If you chose a camera, such as `camera=1`, and it cannot be opened, the agent stops at startup with the reason.
- **Turning it off.** `Peripherals(camera=None)` opens no camera and sends no pictures. Commands can still return images.
- **Cost and speed.** Each picture is scaled down to 1024 pixels wide, which adds about a thousand tokens to each request. Set a different width with `Peripherals(picture_width=...)`.
- **Privacy.** Pictures are sent to Anthropic together with what the user says. `@agent.on_picture` is called with each picture that is sent, so you can show that the camera is in use:

```python
@agent.on_picture
def camera_in_use(picture):
    led.blink()
```

For more pictures than the main camera, such as a second camera or a screenshot, write a command that returns an `Image`. See [Waiting for a Result](#waiting-for-a-result).

## Devices

`Peripherals` are the devices the agent hears, speaks, and sees through. By default these are the computer's own microphone, speaker, and camera:

```python
from loqux import Peripherals

print(Peripherals.list())       # microphones, speakers, and cameras

devices = Peripherals(microphone="USB", speaker="USB", camera=1)
agent = VoiceAgent(prompt="...", peripherals=devices)
```

| Argument | Description |
|---|---|
| `microphone`, `speaker` | A device name (part of the name is enough) or number. Not given: the system default |
| `camera` | A camera number or path, such as `"/dev/video2"`. Not given: the default camera, if there is one. `None`: no camera |
| `picture_width` | Pictures are scaled down to this width before they are sent. Default `1024` |

If a microphone or speaker does not support 16 kHz audio (many USB microphones only support 44.1 or 48 kHz), Loqux converts the sample rate automatically. The camera is opened when the agent starts and read continuously, so a picture is ready the moment it is needed.

The devices need the `devices` extra: `pip install "loqux[devices]"`.

### Your Own Devices

Each of `microphone`, `speaker`, and `camera` also takes your own object, so audio and pictures can come from anywhere: a web page, a phone, or a robot's video stream. Replace only the device you need; the others stay as they are.

```python
from loqux import Peripherals

class RobotCamera:
    async def capture(self) -> bytes:
        return await robot.snapshot_jpeg()   # pictures from the robot's own camera

devices = Peripherals(camera=RobotCamera())  # the default microphone and speaker, the robot's camera
```

Your device needs no base class, only the methods below. Each can be a plain `def` or an `async def`; the optional ones can be left out.

| Device | Needs | Optional |
|---|---|---|
| Microphone | `frames()`: an async iterator of 16 kHz, 16-bit, mono PCM, in chunks of any size | `open()`, `close()` |
| Speaker | `play(pcm, sample_rate)` | `open(sample_rate)` to prepare it at startup; `drain()` if `play()` returns before the audio has been heard (the agent listens again only after `drain()`, so it does not hear itself); `clear()` to drop audio not yet heard when a reply is interrupted; `close()` |
| Camera | `capture()`: the current picture as an `Image` or JPEG bytes, or `None` | `open()`, `close()` |

When audio arrives through a callback or the network, use `PushMicrophone` and call `push(pcm)` from any thread:

```python
from loqux import Peripherals, PushMicrophone

mic = PushMicrophone()
devices = Peripherals(microphone=mic, speaker=MySpeaker(), camera=None)

def on_audio(pcm: bytes):     # e.g. a WebSocket handler
    mic.push(pcm)
```

The built-in devices are `Microphone(device)`, `Speaker(device)`, and `Camera(device, width=1024)`. Passing a name or number to `Peripherals` creates them for you.

## Text Input

`respond()` lets you send text in place of speech. The text goes through exactly the same steps as a spoken sentence, and the reply is spoken if the agent has a speaker:

```python
async with agent:
    reply = await agent.respond("Move forward one meter")
```

- Use it while the agent is running, for example from an on-screen text box.
- If the agent is already answering, that answer is interrupted and the new text is answered instead.
- Pass `speak=False` to get the reply as text only.
- If `interrupt()` stops it, it returns the part the user had already heard.

An agent created without `peripherals` is text only: it connects only to Claude, which makes it useful for tests:

```python
async with VoiceAgent(prompt="...") as agent:
    print(await agent.respond("Hello"))
```

## Online Tools (MCP)

[MCP](https://modelcontextprotocol.io/) servers give Claude extra abilities, such as web search or weather. Loqux passes them to Claude, and Claude calls them from Anthropic's servers during its answer.

```python
import os
from loqux import McpServer, VoiceAgent

agent = VoiceAgent(
    prompt="...",
    mcp=[McpServer("weather", url="https://example.com/mcp", token=os.environ["WEATHER_TOKEN"])],
)

@agent.on_mcp
def show_status(call):              # call.server, call.tool, call.args
    print(f"Checking {call.server}...")
```

| `McpServer` argument | Description |
|---|---|
| `name` | A name for the server (can be the first positional argument) |
| `url` | The server's URL |
| `token` | An auth token, if the server needs one |

- Because Claude calls the server from the cloud, the URL must be reachable from the internet. Servers running on your own computer or local network won't work. The token is sent to Anthropic with each request.
- All of the server's tools are available to Claude.
- Tools can take a few seconds. Set `output={"filler": "Let me check."}` to have the agent say something while it waits.
- This uses a beta feature of the Claude API.

## Config Files

Instead of passing arguments in code, you can keep settings in a YAML file. Every key has the same name as a `VoiceAgent` argument. See [`config.example.yaml`](../config.example.yaml).

```python
agent = VoiceAgent.from_config("config.yaml", peripherals=Peripherals())
```

Arguments passed to `from_config` override the file. `loqux chat` and `loqux run` use `config.yaml` in the current folder if there is one, or a path you give: `loqux run my-robot.yaml`.

API keys are read from environment variables or a `.env` file, never from the config file.

## Errors and Lost Connections

Every error is reported as a `ServiceError` with two attributes:

- `kind`: what went wrong
- `component`: which service failed: `asr` (speech recognition), `llm` (Claude), or `tts` (speech synthesis)

| `kind` | Meaning | What to do |
|---|---|---|
| `auth` | The API key is wrong, missing, or lacks a permission | Run `loqux setup --check` |
| `quota` | You have run out of credit | Check your account on the provider's website |
| `rate_limit` | Too many requests, or the service is busy | Nothing; it recovers by itself |
| `network` | The service can't be reached | Nothing; it recovers by itself |
| `service` | The service had an error | Nothing; it recovers by itself |
| `unknown` | Something else | Check the log |

Loqux plays no sounds of its own, so you decide how to tell the user. For example, play a recorded sound or light an LED:

```python
@agent.on_error
def on_error(err):
    if err.kind in ("auth", "quota"):
        play_sound("check_account.wav")

@agent.on_connection
def on_connection(online: bool):
    led.set("green" if online else "red")
    if not online:
        robot.stop()      # the robot can't hear voice commands while offline
```

When the network goes down, Loqux retries a few times, then goes offline: `on_connection(False)` is called and it stops sending audio. It checks again every 3 seconds and calls `on_connection(True)` when the network is back. A connection that silently stopped working, such as on weak Wi-Fi, is noticed within about 10 seconds.

If a key is wrong when the program starts, it exits right away with the reason, because that won't fix itself. If only the network is down, it starts anyway and waits.

`respond()` also raises the `ServiceError`, so code that sends text knows there was no answer.

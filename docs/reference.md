# Reference

- [VoiceAgent](#voiceagent)
- [Speech and Language Providers](#speech-and-language-providers)
- [Peripherals and Images](#peripherals-and-images)
- [Decorators](#decorators)
- [Methods and Properties](#methods-and-properties)
- [The System Prompt](#the-system-prompt)
- [Command Line](#command-line)
- [Environment Variables](#environment-variables)

## VoiceAgent

```python
VoiceAgent(prompt="", mode="voice_only", peripherals=None, ...)
```

| Argument | Default | Description |
|---|---|---|
| `prompt` | `""` | Instructions for Claude: who it is, how it should behave, which language to reply in |
| `mode` | `"voice_only"` | `"voice_only"`: conversation only. `"voice_control"`: Claude can also call the commands you register with `@agent.command` |
| `peripherals` | `None` | The microphone, speaker, and camera, usually `Peripherals()`. Without it the agent is text only. See [Devices](guide.md#devices) |
| `asr` | `"elevenlabs"` | Speech recognition provider: an object such as `ElevenLabsASR(...)`, a name, or a dict such as `{"provider": "elevenlabs", "language": "zh"}` |
| `llm` | `"anthropic"` | Language model provider, given the same way |
| `tts` | `"elevenlabs"` | Speech synthesis provider, given the same way |
| `mcp` | `[]` | Online tool servers, as `McpServer` objects or dicts. See [Online tools](guide.md#online-tools-mcp) |
| `effort` | `"low"` | The most thinking Claude may do before answering: `low`, `medium`, `high`, `xhigh`, or `max`. Claude thinks less on easy questions. Higher values can answer harder questions but respond more slowly |
| `turn_detection` | | When the user counts as finished speaking. See below |
| `output` | | Something to say while a slow answer is on its way. See below |
| `memory_turns` | `20` | How many recent exchanges Claude remembers |
| `max_tool_rounds` | `8` | The most commands or tools Claude may call in one answer |
| `turn_detector` | `None` | Your own end-of-speech logic. See [How it works](how-it-works.md#knowing-when-the-user-has-finished) |
| `env_file` | `".env"` | The `.env` file to load API keys from; `None` to skip |

`turn_detection` and `output` take a dict with just the values you want to change. Misspelled keys raise an error.

| Group | Options |
|---|---|
| `turn_detection` | `silence_ms=800`: if the speech service gives no signal, the user counts as finished after this much silence |
| `output` | `filler=None`: a short phrase, such as `"Let me think."`, said when no answer has started after `filler_after_ms=1500` milliseconds, or while a tool runs. At most once per answer |

### VoiceAgent.from_config

```python
VoiceAgent.from_config(path, *, env_file=None, **overrides)
```

Creates an agent from a YAML file whose keys match the arguments above. `overrides` win over the file; nested values are merged, so `llm={"model": "..."}` changes only the model. The `.env` file next to the config file is loaded by default.

## Speech and Language Providers

| Class | Arguments |
|---|---|
| `ElevenLabsASR` | `api_key`, `model="scribe_v3_live"`, `language=None` (detect automatically), `secondary_languages=[]` (other languages that may be mixed in), `keyterms=[]` (names and terms to recognize, such as your assistant's name), `commit_strategy="turn_prediction"` or `"vad"`, `opencc="auto"` |
| `AnthropicLLM` | `api_key`, `model="claude-haiku-5-5"`, `max_tokens=4096` |
| `ElevenLabsTTS` | `api_key`, `voice_id`, `model="eleven_flash_v2_5"`, `language=None` (detect automatically), `voice_settings=None` (such as `{"speed": 1.1}`) |

`api_key` and `voice_id` are read from environment variables when not given.

ElevenLabs returns Chinese transcripts in Simplified characters. With `language="zh"`, `opencc="auto"` converts them to Traditional Chinese with Taiwanese vocabulary. Pass `opencc=None` to keep Simplified, or another [OpenCC](https://github.com/BYVoid/OpenCC) conversion name.

## Peripherals and Images

| Class | Arguments |
|---|---|
| `Peripherals` | `microphone=None`, `speaker=None` (name, number, or your own device; system default when not given), `camera` (number, path, or your own camera; the default camera when not given; `None` for no camera), `picture_width=1024`. `Peripherals.list()` lists devices. See [Devices](guide.md#devices) |
| `Microphone`, `Speaker`, `Camera` | The local devices: `device` (name or number; for `Camera`, number or path), and for `Camera` also `width=1024` |
| `PushMicrophone` | A microphone you feed with `push(pcm)` (16 kHz, 16-bit, mono, from any thread); `end()` ends the audio. See [Your Own Devices](guide.md#your-own-devices) |
| `Image` | `data` (the encoded picture), `media_type="image/jpeg"` (or `image/png`, `image/gif`, `image/webp`). `Image.from_file(path)` loads a file |

## Decorators

Hooks change what the agent does through their return value:

| Decorator | Called | Return value |
|---|---|---|
| `@agent.command` | When Claude calls this command (`voice_control` mode) | Ignored, unless `blocking=True` |
| `@agent.context` | Once per turn, before Claude answers | Text Claude should know right now, such as battery level or sensor readings. Return `None` to skip |
| `@agent.filter` | On each sentence before it is spoken | The text to speak instead, for example with corrected pronunciation |
| `@agent.refusal` | When Claude declines to answer, with what the user said | Text to speak instead. Without a handler the agent stays silent |

`@agent.command` options:

- `name`, `description`: default to the function name and docstring.
- `blocking=False` (default): Claude is told the command started, and the function runs in the background. Use this for actions like moving.
- `blocking=True`: Claude waits for the function and sees its return value: text, a number, a list or dict, an `Image`, or a list of text and `Image`s. Use this for reading sensors or taking pictures. See [Commands](guide.md#waiting-for-a-result).

The function's parameters and type hints define the arguments Claude must provide. Arguments are checked before your function runs.

Events notify you; their return value is ignored:

| Decorator | Called with |
|---|---|
| `@agent.on_transcript` | `(text, is_final)` as speech is recognized. `is_final=False` results may still change |
| `@agent.on_text` | Each piece of Claude's answer as it streams |
| `@agent.on_command` | A `Command(name, args, raw)` for every command Claude calls. Useful for sending all commands to one place, such as a serial port |
| `@agent.on_mcp` | An `McpCall(server, tool, args)` when Claude starts using an online tool |
| `@agent.on_picture` | Each camera picture (an `Image`) sent to Claude |
| `@agent.on_metrics` | A `TurnMetrics` with the timing of each step, after each answer |
| `@agent.on_error` | A `ServiceError`. See [Errors](guide.md#errors-and-lost-connections) |
| `@agent.on_connection` | `False` when the network is lost, `True` when it is back |

Every decorator accepts plain or `async` functions. If your function raises, the error is logged and the conversation continues. Events can have several handlers; `context` and `refusal` keep only the last one registered.

## Methods and Properties

| Name | Description |
|---|---|
| `run()` | Start and block until stopped |
| `await run_async()` | Async version of `run()` |
| `async with agent:` | Start, and stop at the end of the block |
| `stop()` | Stop the agent |
| `open(*, keep_open=False)` | Start listening |
| `close(*, discard=False)` | Stop listening |
| `interrupt()` | Stop the current answer |
| `await respond(text, *, speak=True)` | Send text in place of speech and return the reply |
| `is_open` | Whether the agent is listening |
| `speaking` | Whether the agent is answering |
| `online` | Whether the services can be reached |
| `camera_on` | Whether a camera picture is sent with each thing the user says |
| `history` | The conversation so far, in the language model's own format |

`stop()`, `open()`, `close()` and `interrupt()` can be called from any thread.

## The System Prompt

Claude receives, in this order:

1. your `prompt`,
2. built-in voice rules: speak naturally in short sentences, and avoid markdown, lists, and emoji, because everything is read aloud,
3. when the camera is on, built-in vision rules: the picture is what the agent sees right now, so use it only when it helps and don't describe it unless asked,
4. in `voice_control` mode, built-in control rules: say what you are about to do before calling a command, ask when a request is unclear, and only claim to do things you have a command for.

The built-in rules are in English and don't choose a language, so the reply language comes from your prompt and from the user. Put information that changes, such as battery level, in `@agent.context` rather than in the prompt.

## Command Line

| Command | Description |
|---|---|
| `loqux setup` | Enter API keys and pick a voice; saves them to `.env` and checks them |
| `loqux setup --check` | Check the current keys without changing anything. Exits with 1 on problems |
| `loqux chat [config.yaml]` | Chat by typing. Needs only the Anthropic key |
| `loqux run [config.yaml]` | Talk using the default microphone, speaker, and camera. Enter stops an answer, or pauses and resumes listening |
| `loqux run --microphone USB --speaker 3 --camera 1` | Choose devices by number or part of their name. `--camera none` uses no camera |
| `loqux devices` | List microphones, speakers, and cameras |
| `loqux -v ...` | Show detailed logs, including the timing of each answer |

## Environment Variables

| Variable | Description |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API key. On your own computer you can log in with `ant auth login` instead |
| `ELEVENLABS_API_KEY` | ElevenLabs API key, used for both speech recognition and speech synthesis |
| `ELEVENLABS_VOICE_ID` | The ElevenLabs voice to speak with |

Variables already set in the environment take precedence over the `.env` file.

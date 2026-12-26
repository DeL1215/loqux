# How It Works

- [One Turn of Conversation](#one-turn-of-conversation)
- [Knowing When the User Has Finished](#knowing-when-the-user-has-finished)
- [Why It Doesn't Listen While Speaking](#why-it-doesnt-listen-while-speaking)
- [Latency](#latency)
- [Connections](#connections)
- [Writing Your Own Provider](#writing-your-own-provider)
- [Project Layout](#project-layout)

## One Turn of Conversation

1. **Listening.** After `open()`, Loqux waits for someone to start speaking, then streams the audio to the speech recognition service as it is recorded.
2. **End of speech.** Loqux decides the user has finished (see below) and takes the final transcript.
3. **Answer.** The transcript is sent to Claude, together with a picture from the camera, the conversation so far, and anything returned by `@agent.context`. Claude's answer streams back word by word.
4. **Speech.** As soon as the first sentence is complete, it is sent to the speech synthesis service, and its audio starts playing while Claude is still writing the rest.
5. **Commands.** If Claude calls one of your commands, Loqux checks the arguments, runs your function, and gives Claude the result so it can continue.

## Knowing When the User Has Finished

Waiting for silence alone works poorly: people pause in the middle of sentences, and waiting long enough to be safe makes every answer feel slow.

Loqux relies mainly on the speech recognition service. ElevenLabs' turn prediction looks at what was said, not just at pauses, to judge whether the user is done, and works in every language it recognizes. Loqux also checks locally that the microphone has been quiet for at least 150 ms, so it never cuts in while someone is still talking.

If the service gives no signal, the user counts as finished after `turn_detection.silence_ms` (800 ms) of silence.

To use your own logic, subclass `TurnDetector`, override `is_done(text, silence_ms, asr_end_of_turn)`, and pass an instance as `VoiceAgent(turn_detector=...)`.

## Why It Doesn't Listen While Speaking

A speaker next to a microphone means the agent hears its own voice. If it kept listening, it would take its own words as a new question and answer itself, or keep interrupting itself.

So Loqux only does one thing at a time: while it speaks, it ignores the microphone. The trade-off is that users can't interrupt it by talking over it. Use `interrupt()` instead, for example from a button.

## Latency

The delay a user notices is the time from when they stop speaking to when the agent starts talking. It has four parts:

| Field | Measures |
|---|---|
| `endpoint_ms` | User stops speaking → Loqux decides they have finished |
| `asr_ms` | Decided they have finished → final transcript received |
| `llm_ms` | Request sent to Claude → first words of the answer |
| `tts_ms` | First words of the answer → first audio playing |
| `total_ms` | User stops speaking → first audio playing |

Run `loqux -v run` to see these after every answer, or use `@agent.on_metrics` to record them. If a filler phrase was said, `filler` is `True` and the first audio may be the filler.

To reduce latency:

- keep `effort` low for casual conversation,
- keep the prompt short,
- use a nearby, stable network connection.

## Connections

Opening a connection to a service takes time, so Loqux opens them all when the agent starts and keeps them open between turns. After a disconnect or an interrupted answer, the next turn reconnects automatically. Each connection is checked every few seconds, so one that silently died is noticed within about 10 seconds.

## Writing Your Own Provider

Each of the three services sits behind a small interface in `loqux/providers/base.py`:

| Interface | Implement |
|---|---|
| `ASRProvider` | `stream(audio)`: take an async iterator of 16 kHz 16-bit mono PCM, yield `Transcript(text, is_final, end_of_turn)` |
| `LLMProvider` | `respond(history, *, system, tools, effort, mcp)`: yield `TextDelta`, `ToolCall` and `McpCall`, and finally `Done` |
| `TTSProvider` | `stream(texts)`: take an async iterator of sentences, yield audio chunks; set `sample_rate` |

An `LLMProvider` that can look at pictures sets `supports_vision = True`, accepts images in `user_message(text, images)` and in command results, and implements `image_count()` and `without_images()` so old pictures can be dropped from memory.

All three may also implement `validate()` to check settings, `warmup()` to connect ahead of time, and `close()`. Pass an instance directly, for example `VoiceAgent(asr=MyASR())`. To refer to it by name in config files, add it to the registry in `loqux/providers/__init__.py`.

## Project Layout

| File | Contents |
|---|---|
| `agent.py` | `VoiceAgent`: listening, answering, interrupting, starting and stopping |
| `peripherals.py` | `Peripherals`, and the built-in `Microphone`, `Speaker`, `Camera`, and `PushMicrophone` |
| `audio.py` | Audio frame format, sample rate conversion, and voice detection |
| `turn.py` | Deciding when the user has finished speaking |
| `chunker.py` | Splitting Claude's answer into sentences for speech, without breaking words |
| `commands.py` | Registering and running commands |
| `prompt.py` | The system prompt and built-in rules |
| `config.py` | Settings and YAML loading |
| `errors.py` | Error classification |
| `setup.py` | `loqux setup` |
| `cli.py` | The `loqux` command |
| `providers/` | Provider interfaces and the ElevenLabs and Anthropic implementations |

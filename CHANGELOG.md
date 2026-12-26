# Changelog

All notable changes to Loqux are listed here. The project follows [Semantic Versioning](https://semver.org/); while the version is below 1.0, minor releases may change the API.

## [0.1.0b1] - 2026-12-26

### Added

- Realtime voice conversations: streaming speech recognition (ElevenLabs), Claude, and streaming speech synthesis (ElevenLabs).
- End-of-speech detection using the speech service's turn prediction.
- Control over when the agent listens with `open()`, `close()`, and `interrupt()`.
- Vision: a camera picture is sent with each thing the user says; the two newest pictures are kept.
- Commands: Python functions Claude can run, which can return text, data, or images.
- Online tools through remote MCP servers.
- `Peripherals` for the microphone, speaker, and camera. Each can be replaced on its own with your own device; `PushMicrophone` takes audio pushed from callbacks or the network.
- `loqux setup`, `loqux chat`, `loqux run`, and `loqux devices`. `run` and `chat` greet you with the Loqux portrait drawn in text.

"""Loqux: voice agents that can act, from desktop assistants to robots."""

__version__ = "0.1.0b1"

from .agent import VoiceAgent
from .config import ConfigError, McpServer, OutputConfig, TurnConfig
from .errors import ServiceError
from .peripherals import Camera, Microphone, Peripherals, PushMicrophone, Speaker
from .providers.anthropic import AnthropicLLM
from .providers.elevenlabs_asr import ElevenLabsASR
from .providers.elevenlabs_tts import ElevenLabsTTS
from .types import Command, Image, McpCall, TurnMetrics

__all__ = [
    "VoiceAgent", "Peripherals", "Microphone", "Speaker", "Camera", "PushMicrophone",
    "Image", "Command", "McpCall", "TurnMetrics", "ConfigError", "ServiceError",
    "AnthropicLLM", "ElevenLabsASR", "ElevenLabsTTS", "McpServer",
    "TurnConfig", "OutputConfig",
]

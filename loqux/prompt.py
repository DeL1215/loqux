"""Build the system prompt: your prompt + the built-in rules.

The built-in rules are fixed, written in English, and do not specify a reply language:
the reply language is decided by your prompt and by what the user says.
"""
from __future__ import annotations

VOICE_RULES = """Your replies are converted to speech and played aloud. Follow these rules:
- Speak naturally and conversationally, in short sentences.
- Do not use markdown, lists, tables, code, or emoji.
- Write numbers, units, and symbols the way they are spoken.
- Keep replies to two or three sentences unless the user asks for more."""

VISION_RULES = """Messages from the user may include a picture from your camera, showing what is in front of you right now.
- The picture is what you see, not something the user sent you. Do not call it a photo or an image.
- Use it only when it helps you answer. Do not describe or mention it unless the user asks or it matters.
- If the picture is dark or blurry, ignore it unless the user asks what you see."""

CONTROL_RULES = """You can take actions with the provided tools, such as controlling devices.
- Before acting, briefly say what you are about to do, then call the tool.
- If the request is unclear, ask a short clarifying question instead of guessing.
- Only use the provided tools. Never claim to have done something you have no tool for."""


def build_system_prompt(prompt: str, mode: str, vision: bool = False) -> str:
    """Order: your prompt -> voice rules -> vision rules (camera on) -> control rules (voice_control mode)."""
    sections = [prompt, VOICE_RULES, VISION_RULES if vision else "",
                CONTROL_RULES if mode == "voice_control" else ""]
    return "\n\n".join(s.strip() for s in sections if s and s.strip())

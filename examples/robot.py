"""Robot example: everything configured in code, no config file needed.

  python examples/robot.py         voice
  python examples/robot.py chat    text chat (only ANTHROPIC_API_KEY needed)
"""
import asyncio
import sys
from typing import Literal

from loqux import ElevenLabsASR, ElevenLabsTTS, Peripherals, VoiceAgent

PROMPT = """You are Pixel, a friendly and slightly playful robot assistant."""
# To keep the prompt in a Markdown file: PROMPT = Path("persona.md").read_text(encoding="utf-8")
# For another language, say so in the prompt and set the ASR/TTS language, e.g.
#   prompt "... Reply in Traditional Chinese.", ElevenLabsASR(language="zh"), ElevenLabsTTS(language="zh")

agent = VoiceAgent(
    prompt=PROMPT,
    mode="voice_control",
    peripherals=Peripherals(),   # pick devices if needed, e.g. Peripherals(microphone="USB", camera=1)
    asr=ElevenLabsASR(language="en", keyterms=["Pixel"]),
    tts=ElevenLabsTTS(language="en"),
    effort="medium",
    output={"filler": "Let me think."},
)


@agent.command
def move(direction: Literal["forward", "back", "left", "right"], distance_m: float):
    """Move the robot. distance_m is in meters, at most 2."""


@agent.command
def set_led(color: Literal["red", "green", "blue", "off"]):
    """Set the color of the LED on the robot's head."""


@agent.command(blocking=True)
def read_distance() -> float:
    """Read the distance to the obstacle in front, in centimeters."""
    return 42.0   # replace with your sensor


@agent.context
def state():
    # Tells the LLM the current state every turn; replace with your sensors
    return "Battery: 80%"


@agent.on_command
def dispatch(cmd):
    # Connect your own protocol here: serial, ROS 2, the UNO Q Bridge...
    print("Sending command:", cmd.raw)


def emergency():
    """Wire this to a physical stop button, e.g. stop_button.when_pressed = emergency"""
    print("Emergency stop!")     # send the stop command to the motors directly, not through loqux
    agent.interrupt()            # stop talking
    agent.close(discard=True)    # stop listening


@agent.refusal
def refuse(text: str):
    return "Sorry, I can't help with that."   # this text is spoken; without a handler the agent stays silent


@agent.on_connection
def network(online: bool):
    if not online:
        print("Network is down; stopping the robot")   # voice commands cannot be heard offline, so stop first
    else:
        print("Network is back")


@agent.on_error
def error(err):
    print(f"[{err.kind}] {err}")   # e.g. [quota] LLM: quota or credit is used up...


async def chat():
    """Type instead of talking: test the prompt and commands without a microphone or speaker."""
    agent.peripherals = None                 # text only
    async with agent:
        while True:
            try:
                text = await asyncio.to_thread(input, "You: ")
            except EOFError:
                return
            if text.strip():
                print("Pixel:", await agent.respond(text, speak=False))


if __name__ == "__main__":
    if sys.argv[1:] == ["chat"]:
        asyncio.run(chat())
    else:
        # How listening is triggered is up to you. The simplest: listen continuously from the start.
        # For a button instead: button.when_pressed = toggle (see the README)
        agent.open(keep_open=True)
        agent.run()
